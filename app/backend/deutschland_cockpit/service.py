"""Führt einen Quellen-Abruf aus, normalisiert und speichert das Ergebnis."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable

import httpx

from .adapters import get_adapter
from .adapters.base import dedupe_items, iso_now, json_safe
from .catalog import SourceSpec
from .config import Settings
from .db import Database
from .models import SEVERITY_RANK, FetchResult

logger = logging.getLogger("deutschland_cockpit.service")

ClientFactory = Callable[[], httpx.AsyncClient]


@dataclass
class RefreshOutcome:
    source_id: str
    ok: bool
    duration_ms: int
    item_count: int
    error: str | None
    fetched_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def make_client_factory(settings: Settings) -> ClientFactory:
    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(settings.http_timeout, connect=10.0),
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "application/json, application/geo+json, application/rss+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5",
                "Accept-Language": "de-DE,de;q=0.9,en;q=0.4",
            },
            follow_redirects=True,
        )

    return factory


def _limit_items(items: list[dict[str, Any]], max_items: int) -> list[dict[str, Any]]:
    if len(items) <= max_items:
        return items

    def priority(item: dict[str, Any]) -> tuple[int, str]:
        rank = SEVERITY_RANK.get(str(item.get("severity", "info")), 0)
        return rank, str(item.get("starts_at") or item.get("updated_at") or "")

    ordered = sorted(items, key=priority, reverse=True)
    return ordered[:max_items]


async def refresh_source(
    spec: SourceSpec,
    settings: Settings,
    db: Database,
    client_factory: ClientFactory,
) -> RefreshOutcome:
    started_at = iso_now()
    started = time.perf_counter()
    adapter_cls = get_adapter(spec.adapter) if spec.adapter else None
    if adapter_cls is None:
        message = f"Kein Adapter für '{spec.adapter or spec.id}' registriert"
        duration_ms = int((time.perf_counter() - started) * 1000)
        await asyncio.to_thread(
            db.store_failure, spec.id, error=message, started_at=started_at, duration_ms=duration_ms
        )
        return RefreshOutcome(
            source_id=spec.id,
            ok=False,
            duration_ms=duration_ms,
            item_count=0,
            error=message,
            fetched_at=iso_now(),
        )
    try:
        adapter = adapter_cls(spec, settings)
        async with client_factory() as client:
            result = await adapter.fetch(client)
        if not isinstance(result, FetchResult):
            raise TypeError("Adapter lieferte kein FetchResult")

        raw_items = [item for item in result.items if isinstance(item, dict) and item.get("id")]
        for item in raw_items:
            item["source_id"] = spec.id
            if not item.get("category"):
                item["category"] = spec.category
        items = _limit_items(dedupe_items(raw_items), settings.max_items_per_source)
        summary = json_safe(result.summary if isinstance(result.summary, dict) else {})
        data = json_safe(result.data if isinstance(result.data, dict) else {})
        fetched_at = iso_now()
        duration_ms = int((time.perf_counter() - started) * 1000)
        await asyncio.to_thread(
            db.store_success,
            spec.id,
            fetched_at=fetched_at,
            summary=summary,
            data=data,
            items=items,
            started_at=started_at,
            duration_ms=duration_ms,
        )
        logger.info(
            "Quelle %s aktualisiert: %s Einträge in %s ms", spec.id, len(items), duration_ms
        )
        return RefreshOutcome(
            source_id=spec.id,
            ok=True,
            duration_ms=duration_ms,
            item_count=len(items),
            error=None,
            fetched_at=fetched_at,
        )
    except Exception as exc:  # Adapter-Fehler werden pro Quelle isoliert
        duration_ms = int((time.perf_counter() - started) * 1000)
        message = f"{type(exc).__name__}: {exc}"[:900]
        logger.warning("Quelle %s fehlgeschlagen nach %s ms: %s", spec.id, duration_ms, message)
        await asyncio.to_thread(
            db.store_failure, spec.id, error=message, started_at=started_at, duration_ms=duration_ms
        )
        return RefreshOutcome(
            source_id=spec.id,
            ok=False,
            duration_ms=duration_ms,
            item_count=0,
            error=message,
            fetched_at=iso_now(),
        )
