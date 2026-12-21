"""Tests für Refresh-Service, Fehlerisolation und Ergebnisbegrenzung."""

from __future__ import annotations

import dataclasses
import json

import httpx
import pytest

from deutschland_cockpit import service
from deutschland_cockpit.adapters.base import make_item
from deutschland_cockpit.db import Database
from deutschland_cockpit.models import FetchResult
from conftest import make_factory


def test_limit_items_prefers_high_severity():
    items = [
        make_item("x", "1", category="c", kind="k", title="info", severity="info"),
        make_item("x", "2", category="c", kind="k", title="extreme", severity="extreme"),
        make_item("x", "3", category="c", kind="k", title="moderate", severity="moderate"),
    ]
    limited = service._limit_items(items, 2)
    assert [item["severity"] for item in limited] == ["extreme", "moderate"]


async def test_refresh_source_success(catalog, settings, fixture_json):
    db = Database(settings.db_path)
    db.init_schema()
    nina_data = fixture_json("nina.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/mowas/mapData.json"):
            return httpx.Response(200, json=nina_data)
        return httpx.Response(200, json=[])

    spec = catalog.get("nina")
    outcome = await service.refresh_source(spec, settings, db, make_factory(handler))
    assert outcome.ok is True
    assert outcome.item_count == 2
    assert outcome.error is None
    status = db.get_status("nina")
    assert status["item_count"] == 2
    assert status["last_success_at"]
    assert db.list_items(source="nina")["total"] == 2
    assert db.get_snapshot("nina")["summary"]["active_count"] == 2


async def test_refresh_source_failure_is_isolated(catalog, settings):
    db = Database(settings.db_path)
    db.init_schema()

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    spec = catalog.get("nina")
    outcome = await service.refresh_source(spec, settings, db, make_factory(handler))
    assert outcome.ok is False
    assert outcome.item_count == 0
    assert "503" in (outcome.error or "")
    status = db.get_status("nina")
    assert status["consecutive_failures"] == 1
    assert status["last_success_at"] is None
    assert db.get_snapshot("nina") is None


async def test_refresh_source_dedupes_and_limits(catalog, settings, monkeypatch):
    db = Database(settings.db_path)
    db.init_schema()

    class DummyAdapter:
        def __init__(self, spec, settings):
            self.spec = spec

        async def fetch(self, client):
            return FetchResult(
                summary={"ok": True},
                items=[
                    make_item("x", "same", category="c", kind="k", title="Info", severity="info"),
                    make_item("x", "same", category="c", kind="k", title="Duplikat", severity="info"),
                    make_item("x", "severe", category="c", kind="k", title="Schwer", severity="severe"),
                    make_item("x", "moderate", category="c", kind="k", title="Mittel", severity="moderate"),
                ],
            )

    monkeypatch.setattr(service, "get_adapter", lambda name: DummyAdapter if name == "nina" else None)
    small = dataclasses.replace(settings, max_items_per_source=2)

    async def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - nie aufgerufen
        return httpx.Response(200)

    outcome = await service.refresh_source(
        catalog.get("nina"), small, db, make_factory(handler)
    )
    assert outcome.ok is True
    assert outcome.item_count == 2
    stored = db.list_items(source="nina", limit=10)["items"]
    assert {item["title"] for item in stored} == {"Schwer", "Mittel"}


async def test_refresh_source_missing_adapter(catalog, settings):
    db = Database(settings.db_path)
    db.init_schema()
    spec = dataclasses.replace(catalog.get("nina"), adapter="gibt-es-nicht")

    async def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        return httpx.Response(200)

    outcome = await service.refresh_source(spec, settings, db, make_factory(handler))
    assert outcome.ok is False
    assert "Kein Adapter" in (outcome.error or "")
    assert db.get_status("nina")["consecutive_failures"] == 1
