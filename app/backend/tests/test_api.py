"""API-Tests mit TestClient, temporärer SQLite-DB und Mock-HTTP."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from deutschland_cockpit.adapters.base import iso_now, make_item
from deutschland_cockpit.db import Database
from deutschland_cockpit.main import create_app
from conftest import make_factory


def _seed(db: Database) -> None:
    fetched = iso_now()
    dwd = make_item(
        "dwd",
        "w1",
        category="wetter",
        kind="weather_warning",
        title="Amtliche WARNUNG vor GLÄTTE",
        summary="Glättegefahr im Landkreis",
        region="Kreis Straubing-Bogen (Bayern)",
        severity="moderate",
        starts_at="2026-12-22T00:00:00+00:00",
        url="https://www.dwd.de/",
    )
    travel = make_item(
        "travelwarning",
        "t1",
        category="reisen",
        kind="travel_warning",
        title="Libyen: Reise- und Sicherheitshinweise",
        summary="Reisewarnung",
        region="Libyen",
        severity="severe",
    )
    pegel = make_item(
        "pegel",
        "p1",
        category="wasser",
        kind="water_level",
        title="Pegel Celle",
        summary="205 cm · Aller · hoch",
        region="Aller",
        lat=52.62,
        lon=10.06,
        severity="moderate",
    )
    radiation = make_item(
        "strahlenschutz",
        "s1",
        category="umwelt",
        kind="radiation",
        title="Messstelle Großrinderfeld",
        summary="0.129 µSv/h",
        region="Deutschland",
        lat=49.66,
        lon=9.74,
        severity="info",
        routine=True,
    )
    db.store_success(
        "dwd",
        fetched_at=fetched,
        summary={"active_count": 1, "by_severity": {"moderate": 1}},
        data={"updated_at": fetched},
        items=[dwd],
        started_at=fetched,
        duration_ms=12,
    )
    db.store_success(
        "travelwarning",
        fetched_at=fetched,
        summary={"warnings": 1, "flagged_total": 1},
        data={},
        items=[travel],
        started_at=fetched,
        duration_ms=9,
    )
    db.store_success(
        "pegel",
        fetched_at=fetched,
        summary={"stations": 1, "high": 1},
        data={},
        items=[pegel],
        started_at=fetched,
        duration_ms=20,
    )
    db.store_success(
        "strahlenschutz",
        fetched_at=fetched,
        summary={"stations": 1, "unit": "µSv/h"},
        data={"histogram": [{"label": "0.10–0.15", "min": 0.10, "max": 0.15, "count": 1}]},
        items=[radiation],
        started_at=fetched,
        duration_ms=30,
    )


@pytest.fixture
def client(settings, fixture_json):
    dist = settings.frontend_dist
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text("<!doctype html><title>Deutschland Cockpit</title>", encoding="utf-8")
    db = Database(settings.db_path)
    db.init_schema()
    _seed(db)
    nina_data = fixture_json("nina.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/mowas/mapData.json"):
            return httpx.Response(200, json=nina_data)
        return httpx.Response(200, json=[])

    app = create_app(settings, make_factory(handler))
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_security_headers(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["sources"]["live"] == 10
    assert body["sources"]["ok"] == 4
    assert body["sources"]["pending"] == 6
    assert body["sources"]["catalog_total"] == 51
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    api_health = client.get("/api/health")
    assert api_health.json()["version"] == body["version"]
    assert api_health.headers["cache-control"] == "no-store"


def test_overview(client):
    response = client.get("/api/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["catalog"]["total"] == 51
    assert data["live"]["total"] == 10
    assert data["live"]["ok"] == 4
    assert data["totals"]["items"] == 4
    sources = {entry["id"]: entry for entry in data["sources"]}
    assert sources["dwd"]["status"] == "ok"
    assert sources["dwd"]["summary"]["active_count"] == 1
    assert len(sources["dwd"]["top_items"]) == 1
    assert sources["dwd"]["top_items"][0]["title"].startswith("Amtliche WARNUNG")
    assert sources["nina"]["status"] == "pending"
    assert sources["smard"]["status"] == "pending"


def test_catalog_filters(client):
    data = client.get("/api/catalog").json()
    assert data["counts"]["total"] == 51
    assert len(data["sources"]) == 51
    assert data["counts"]["live"] == 10
    live_dwd = next(entry for entry in data["sources"] if entry["id"] == "dwd")
    assert live_dwd["status"] == "ok"
    assert live_dwd["item_count"] == 1
    live_geo = next(entry for entry in data["sources"] if entry["id"] == "geo")
    assert live_geo["status"] == "catalog_only"

    key_required = client.get("/api/catalog", params={"kind": "key_required"}).json()
    assert len(key_required["sources"]) == 10
    assert all(entry["kind"] == "key_required" for entry in key_required["sources"])

    search = client.get("/api/catalog", params={"q": "destatis"}).json()
    assert any(entry["id"] == "destatis" for entry in search["sources"])


def test_items_and_detail(client):
    data = client.get("/api/items").json()
    assert data["total"] == 3  # Routine-Strahlungsmessungen sind standardmäßig ausgeblendet
    assert all(entry["source_id"] != "strahlenschutz" for entry in data["items"])

    by_source = client.get("/api/items", params={"source": "dwd"}).json()
    assert by_source["total"] == 1
    item = by_source["items"][0]
    detail = client.get(f"/api/items/{item['id']}").json()
    assert detail["item"]["id"] == item["id"]
    assert detail["source"]["id"] == "dwd"
    assert isinstance(detail["item"]["raw"], dict)
    assert client.get("/api/items/gibt-es-nicht").status_code == 404

    routine = client.get("/api/items", params={"include_routine": "true"}).json()
    assert routine["total"] == 4
    assert any(entry["source_id"] == "strahlenschutz" for entry in routine["items"])

    assert client.get("/api/items", params={"state": "Bayern"}).json()["total"] == 1
    assert client.get("/api/items", params={"severity": "severe"}).json()["total"] == 1
    assert client.get("/api/items", params={"q": "celle"}).json()["total"] == 1
    assert client.get("/api/items", params={"severity": "kaputt"}).status_code == 400
    assert client.get("/api/items", params={"sort": "kaputt"}).status_code == 422
    assert client.get("/api/items", params={"q": "%"}).json()["total"] == 0
    assert client.get("/api/items", params={"q": "_"}).json()["total"] == 0
    assert client.get("/api/items", params={"source": "dwd", "sort": "recent", "limit": 1}).json()["total"] == 1


def test_source_detail(client):
    response = client.get("/api/sources/dwd")
    assert response.status_code == 200
    data = response.json()
    assert data["source"]["id"] == "dwd"
    assert data["status"]["status"] == "ok"
    assert data["summary"]["active_count"] == 1
    assert data["data"]["updated_at"]
    assert len(data["runs"]) == 1
    assert data["runs"][0]["success"] == 1
    assert client.get("/api/sources/strahlenschutz").json()["data"]["histogram"]
    assert client.get("/api/sources/gibt-es-nicht").status_code == 404


def test_map(client):
    all_map = client.get("/api/map").json()
    assert all_map["count"] == 2
    assert {item["source_id"] for item in all_map["items"]} == {"pegel", "strahlenschutz"}
    pegel = client.get("/api/map", params={"sources": "pegel"}).json()
    assert pegel["count"] == 1
    assert pegel["items"][0]["lat"] == 52.62
    assert pegel["items"][0]["routine"] == 0
    unknown = client.get("/api/map", params={"sources": "gibt-es-nicht"}).json()
    assert unknown["count"] == 2  # unbekannte Filter werden ignoriert


def test_refresh_endpoint_and_cooldown(client):
    response = client.post("/api/refresh/nina")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["item_count"] == 2
    assert client.get("/api/overview").json()["live"]["ok"] == 5
    assert client.get("/api/sources/nina").json()["status"]["status"] == "ok"

    second = client.post("/api/refresh/nina")
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1

    assert client.post("/api/refresh/geo").status_code == 400
    assert client.post("/api/refresh/gibt-es-nicht").status_code == 404


def test_spa_fallback_and_api_404(client):
    root = client.get("/")
    assert root.status_code == 200
    assert root.headers["cache-control"] == "no-cache"
    assert "Deutschland Cockpit" in root.text
    deep = client.get("/karte")
    assert deep.status_code == 200
    assert "Deutschland Cockpit" in deep.text
    missing_api = client.get("/api/unbekannt")
    assert missing_api.status_code == 404
    # Fehlende Bundles werden nicht als HTML-SPA-Fallback ausgeliefert.
    assert client.get("/assets/nicht-da.js").status_code == 404
    assert client.get("/icons/fehlt.png").status_code == 404


def test_pwa_static_assets_and_cache_headers(settings):
    dist = settings.frontend_dist
    (dist / "assets").mkdir(parents=True, exist_ok=True)
    (dist / "icons").mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text("<!doctype html><title>Deutschland Cockpit</title>", encoding="utf-8")
    (dist / "manifest.webmanifest").write_text("{}", encoding="utf-8")
    (dist / "sw.js").write_text("// service worker", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (dist / "icons" / "icon-192.png").write_bytes(b"png")
    (dist / "assets" / "index-abc.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "assets" / "index-def.css").write_text("body{}", encoding="utf-8")

    with TestClient(create_app(settings)) as client:
        manifest = client.get("/manifest.webmanifest")
        assert manifest.status_code == 200
        assert manifest.headers["content-type"].startswith("application/manifest+json")
        assert manifest.headers["cache-control"] == "no-cache"

        sw = client.get("/sw.js")
        assert sw.status_code == 200
        assert "javascript" in sw.headers["content-type"]
        assert "no-store" in sw.headers["cache-control"]
        assert sw.headers["service-worker-allowed"] == "/"

        asset = client.get("/assets/index-abc.js")
        assert asset.status_code == 200
        assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert "javascript" in asset.headers["content-type"]
        css = client.get("/assets/index-def.css")
        assert css.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert "text/css" in css.headers["content-type"]

        icon = client.get("/icons/icon-192.png")
        assert icon.status_code == 200
        assert icon.headers["cache-control"] == "public, max-age=604800"
        assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
