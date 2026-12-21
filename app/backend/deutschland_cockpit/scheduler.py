"""Asynchroner Poll-Scheduler, Einzel-Refresh und SSE-Eventbus."""

from __future__ import annotations

import asyncio
import logging
import math
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from .adapters.base import iso_now, to_iso, utcnow
from .catalog import Catalog, SourceSpec
from .config import Settings
from .db import Database
from .service import ClientFactory, RefreshOutcome, refresh_source

logger = logging.getLogger("deutschland_cockpit.scheduler")


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        raw = str(value).strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SchedulerError(Exception):
    pass


class SourceNotFound(SchedulerError):
    pass


class SourceNotLive(SchedulerError):
    pass


class RefreshCooldown(SchedulerError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Quelle wurde gerade aktualisiert – bitte {retry_after} s warten.")
        self.retry_after = max(1, int(retry_after))


class RefreshBusy(SchedulerError):
    pass


class EventBus:
    """Einfacher In-Process-Bus für SSE-Verbindungen."""

    def __init__(self) -> None:
        self._queues: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._queues.discard(queue)

    @property
    def subscriber_count(self) -> int:
        return len(self._queues)

    def publish(self, event: dict[str, Any]) -> None:
        for queue in list(self._queues):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


class Scheduler:
    def __init__(
        self,
        catalog: Catalog,
        settings: Settings,
        db: Database,
        client_factory: ClientFactory,
        bus: EventBus,
    ) -> None:
        self.catalog = catalog
        self.settings = settings
        self.db = db
        self.client_factory = client_factory
        self.bus = bus
        self._locks: dict[str, asyncio.Lock] = {spec.id: asyncio.Lock() for spec in catalog.live_sources()}
        self._running: set[str] = set()
        self._scheduled: set[str] = set()
        self._last_manual: dict[str, float] = {}
        self._task: asyncio.Task[Any] | None = None
        self._stop_event: asyncio.Event | None = None
        self._semaphore: asyncio.Semaphore | None = None

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(max(1, self.settings.scheduler_max_concurrency))
        return self._semaphore

    async def start(self) -> None:
        if not self.settings.scheduler_enabled or self._task is not None:
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._loop(), name="deutschland-cockpit-scheduler")
        logger.info("Scheduler gestartet (%s Live-Quellen)", len(self.catalog.live_sources()))

    async def stop(self) -> None:
        task = self._task
        self._task = None
        if self._stop_event is not None:
            self._stop_event.set()
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # pragma: no cover - defensiver Shutdown
                logger.exception("Scheduler-Shutdown fehlgeschlagen")

    def _is_due(self, spec: SourceSpec, status: dict[str, Any] | None, now: datetime) -> bool:
        if status is None:
            return True
        next_run = _parse_dt(status.get("next_run_at"))
        if next_run is not None:
            return now >= next_run
        last_run = _parse_dt(status.get("last_run_at"))
        if last_run is None:
            return True
        interval = max(30, int(spec.poll_seconds or 300))
        return now >= last_run + timedelta(seconds=interval)

    async def _loop(self) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            try:
                statuses = await asyncio.to_thread(self.db.get_all_statuses)
                now = utcnow()
                for spec in self.catalog.live_sources():
                    if spec.id in self._running or spec.id in self._scheduled:
                        continue
                    if self._is_due(spec, statuses.get(spec.id), now):
                        self._scheduled.add(spec.id)
                        task = asyncio.create_task(self._periodic_job(spec), name=f"dc-refresh-{spec.id}")
                        task.add_done_callback(self._consume_task)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Scheduler-Schleife fehlgeschlagen")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass

    @staticmethod
    def _consume_task(task: asyncio.Task[Any]) -> None:
        try:
            exc = task.exception()
            if exc is not None:
                logger.warning("Hintergrund-Refresh fehlgeschlagen: %s", exc)
        except (asyncio.CancelledError, Exception):
            pass

    async def _periodic_job(self, spec: SourceSpec) -> None:
        try:
            outcome = await self._execute(spec)
            await self._schedule_next(spec, outcome)
        finally:
            self._scheduled.discard(spec.id)

    async def _schedule_next(self, spec: SourceSpec, outcome: RefreshOutcome) -> None:
        status = await asyncio.to_thread(self.db.get_status, spec.id)
        failures = int(status.get("consecutive_failures") or 0) if status else 0
        interval = max(30, int(spec.poll_seconds or 300))
        if outcome.ok:
            delay = float(interval)
        else:
            delay = float(min(interval * (2 ** min(failures, 5)), 3600))
        jitter = random.uniform(0.0, min(30.0, delay * 0.1))
        next_run = utcnow() + timedelta(seconds=delay + jitter)
        await asyncio.to_thread(self.db.set_next_run, spec.id, to_iso(next_run))

    async def _execute(self, spec: SourceSpec) -> RefreshOutcome:
        lock = self._locks.setdefault(spec.id, asyncio.Lock())
        async with lock:
            self._running.add(spec.id)
            self.bus.publish({"type": "source_refreshing", "source_id": spec.id, "at": iso_now()})
            try:
                async with self._get_semaphore():
                    outcome = await refresh_source(
                        spec, self.settings, self.db, self.client_factory
                    )
            finally:
                self._running.discard(spec.id)
            self.bus.publish(
                {
                    "type": "source_updated",
                    "source_id": spec.id,
                    "ok": outcome.ok,
                    "error": outcome.error,
                    "at": iso_now(),
                }
            )
            return outcome

    async def refresh_now(self, source_id: str) -> RefreshOutcome:
        spec = self.catalog.get(source_id)
        if spec is None:
            raise SourceNotFound(f"Unbekannte Quelle: {source_id}")
        if not spec.is_live or not spec.enabled or not spec.adapter:
            raise SourceNotLive(f"Quelle '{source_id}' ist kein aktiver Live-Adapter.")
        if spec.id in self._running or spec.id in self._scheduled:
            raise RefreshBusy("Für diese Quelle läuft bereits ein Abruf.")
        now_mono = time.monotonic()
        cooldown = max(0, int(self.settings.refresh_cooldown_seconds))
        last = self._last_manual.get(source_id)
        if cooldown and last is not None and (now_mono - last) < cooldown:
            raise RefreshCooldown(int(math.ceil(cooldown - (now_mono - last))))
        self._last_manual[source_id] = now_mono
        outcome = await self._execute(spec)
        await self._schedule_next(spec, outcome)
        return outcome
