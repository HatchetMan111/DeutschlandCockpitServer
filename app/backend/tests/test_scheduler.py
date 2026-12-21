"""Tests für Scheduler, Cooldown, Backoff und EventBus."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from deutschland_cockpit.adapters.base import iso_now
from deutschland_cockpit.db import Database
from deutschland_cockpit.scheduler import (
    EventBus,
    RefreshBusy,
    RefreshCooldown,
    Scheduler,
    SourceNotFound,
    SourceNotLive,
)
from deutschland_cockpit.service import RefreshOutcome
from conftest import make_factory


def _scheduler(catalog, settings, tmp_path, handler):
    db = Database(settings.db_path)
    db.init_schema()
    bus = EventBus()
    scheduler = Scheduler(catalog, settings, db, make_factory(handler), bus)
    return scheduler, db, bus


def test_eventbus_publish_and_unsubscribe():
    bus = EventBus()
    queue = bus.subscribe()
    assert bus.subscriber_count == 1
    bus.publish({"type": "source_updated", "source_id": "dwd"})
    event = queue.get_nowait()
    assert event["source_id"] == "dwd"
    bus.unsubscribe(queue)
    assert bus.subscriber_count == 0
    bus.publish({"type": "nobody_listens"})


def test_is_due(catalog, settings, tmp_path):
    async def handler(request):  # pragma: no cover
        return httpx.Response(200)

    scheduler, _, _ = _scheduler(catalog, settings, tmp_path, handler)
    spec = catalog.get("dwd")
    now = datetime.now(timezone.utc)
    assert scheduler._is_due(spec, None, now) is True
    assert scheduler._is_due(spec, {"next_run_at": (now + timedelta(seconds=60)).isoformat()}, now) is False
    assert scheduler._is_due(spec, {"next_run_at": (now - timedelta(seconds=1)).isoformat()}, now) is True
    assert scheduler._is_due(spec, {"last_run_at": (now - timedelta(seconds=999)).isoformat()}, now) is True
    assert scheduler._is_due(spec, {"last_run_at": (now - timedelta(seconds=10)).isoformat()}, now) is False


async def test_refresh_now_success_cooldown_and_events(catalog, settings, fixture_json):
    nina_data = fixture_json("nina.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/mowas/mapData.json"):
            return httpx.Response(200, json=nina_data)
        return httpx.Response(200, json=[])

    scheduler, db, bus = _scheduler(catalog, settings, None, handler)
    queue = bus.subscribe()
    outcome = await scheduler.refresh_now("nina")
    assert outcome.ok is True
    events = []
    while not queue.empty():
        events.append(queue.get_nowait())
    types = [event["type"] for event in events]
    assert types == ["source_refreshing", "source_updated"]
    assert events[-1]["ok"] is True
    status = db.get_status("nina")
    assert status["next_run_at"] is not None

    with pytest.raises(RefreshCooldown) as excinfo:
        await scheduler.refresh_now("nina")
    assert excinfo.value.retry_after >= 1

    scheduler._last_manual["nina"] = 0.0
    scheduler._running.add("nina")
    with pytest.raises(RefreshBusy):
        await scheduler.refresh_now("nina")
    scheduler._running.discard("nina")


async def test_refresh_now_validation(catalog, settings, tmp_path):
    async def handler(request):  # pragma: no cover
        return httpx.Response(200)

    scheduler, _, _ = _scheduler(catalog, settings, tmp_path, handler)
    with pytest.raises(SourceNotFound):
        await scheduler.refresh_now("gibt-es-nicht")
    with pytest.raises(SourceNotLive):
        await scheduler.refresh_now("geo")


async def test_failure_backoff_sets_later_next_run(catalog, settings):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    scheduler, db, _ = _scheduler(catalog, settings, None, handler)
    spec = catalog.get("nina")
    outcome = await scheduler.refresh_now("nina")
    assert outcome.ok is False
    status = db.get_status("nina")
    assert status["consecutive_failures"] == 1
    next_run = datetime.fromisoformat(status["next_run_at"])
    assert next_run > datetime.now(timezone.utc) + timedelta(seconds=spec.poll_seconds)


async def test_periodic_schedule_success_interval(catalog, settings, tmp_path):
    async def handler(request):  # pragma: no cover
        return httpx.Response(200, json=[])

    scheduler, db, _ = _scheduler(catalog, settings, tmp_path, handler)
    spec = catalog.get("dwd")
    db.set_next_run("dwd", iso_now())
    await scheduler._schedule_next(spec, RefreshOutcome("dwd", True, 10, 0, None, iso_now()))
    next_run = datetime.fromisoformat(db.get_status("dwd")["next_run_at"])
    assert next_run > datetime.now(timezone.utc) + timedelta(seconds=spec.poll_seconds - 5)
    assert next_run < datetime.now(timezone.utc) + timedelta(seconds=spec.poll_seconds + 60)
