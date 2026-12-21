"""Fixture-basierte Tests aller Live-Adapter."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import parse_qs

import httpx
import pytest

from deutschland_cockpit.adapters import ADAPTERS, get_adapter


async def run_adapter(source_id: str, catalog, settings, handler) -> object:
    spec = catalog.get(source_id)
    adapter = ADAPTERS[spec.adapter](spec, settings)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await adapter.fetch(client)


async def test_nina_fixture(catalog, settings, fixture_json):
    data = fixture_json("nina.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/mowas/mapData.json"):
            return httpx.Response(200, json=data)
        return httpx.Response(200, json=[])

    result = await run_adapter("nina", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["active_count"] == 2
    assert result.summary["channels"] == {"mowas": 2, "katwarn": 0, "biwapp": 0}
    assert all(item["category"] == "warnungen" for item in result.items)
    assert all(item["severity"] == "low" for item in result.items)
    regions = {item["region"] for item in result.items}
    assert "Saarland" in regions or "Baden-Württemberg" in regions


async def test_dwd_fixture(catalog, settings, fixture_text):
    body = fixture_text("dwd.jsonp")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body)

    result = await run_adapter("dwd", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["active_count"] == 2
    assert result.summary["by_severity"] == {"moderate": 2}
    assert result.summary["updated_at"] == "2026-12-21T12:58:50+00:00"
    item = result.items[0]
    assert item["category"] == "wetter"
    assert item["severity"] == "moderate"
    assert "Bayern" in item["region"]
    assert item["starts_at"] and item["ends_at"]
    assert item["url"].startswith("https://www.dwd.de/")


async def test_dwd_rejects_invalid_jsonp(catalog, settings):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="kein json")

    with pytest.raises(RuntimeError):
        await run_adapter("dwd", catalog, settings, handler)


async def test_autobahn_fixture(catalog, settings, fixture_json):
    fixtures = {
        ("A1", "warning"): fixture_json("autobahn_A1_warning.json"),
        ("A1", "roadworks"): fixture_json("autobahn_A1_roadworks.json"),
        ("A1", "closures"): fixture_json("autobahn_A1_closures.json"),
        ("A2", "warning"): fixture_json("autobahn_A2_warning.json"),
        ("A2", "roadworks"): fixture_json("autobahn_A2_roadworks.json"),
        ("A2", "closures"): fixture_json("autobahn_A2_closures.json"),
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        parts = [part for part in request.url.path.split("/") if part]
        road = parts[-3]
        service = parts[-1]
        return httpx.Response(200, json=fixtures[(road, service)])

    result = await run_adapter("autobahn", catalog, settings, handler)
    assert len(result.items) == 3
    assert result.summary["roads_checked"] == 2
    assert result.summary["failed_requests"] == 0
    assert result.summary["warnings"] == 1
    assert result.summary["roadworks"] == 1
    assert result.summary["closures"] == 1
    by_kind = {item["kind"]: item for item in result.items}
    assert by_kind["traffic_warning"]["severity"] == "moderate"
    assert by_kind["traffic_warning"]["routine"] == 0
    assert by_kind["traffic_warning"]["lat"] == pytest.approx(51.03)
    assert by_kind["roadworks"]["routine"] == 1
    assert by_kind["closure"]["severity"] == "severe"
    assert "A1" in by_kind["traffic_warning"]["title"]


async def test_autobahn_partial_failures_are_tolerated(catalog, settings, fixture_json):
    fixtures = {
        ("A1", "warning"): fixture_json("autobahn_A1_warning.json"),
        ("A1", "roadworks"): fixture_json("autobahn_A1_roadworks.json"),
        ("A1", "closures"): fixture_json("autobahn_A1_closures.json"),
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        parts = [part for part in request.url.path.split("/") if part]
        key = (parts[-3], parts[-1])
        if key not in fixtures:
            return httpx.Response(503, text="down")
        return httpx.Response(200, json=fixtures[key])

    result = await run_adapter("autobahn", catalog, settings, handler)
    assert len(result.items) == 3
    assert result.summary["failed_requests"] == 3
    assert result.summary["errors_sample"]


async def test_autobahn_complete_failure_raises(catalog, settings):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    with pytest.raises(RuntimeError):
        await run_adapter("autobahn", catalog, settings, handler)


async def test_smard_fixture(catalog, settings):
    values = {
        "410": [1000.0, 1200.0],
        "1223": [100.0, 120.0],
        "1224": [0.0, 0.0],
        "1225": [50.0, 60.0],
        "1226": [100.0, 120.0],
        "1227": [200.0, 240.0],
        "1228": [10.0, 12.0],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        parts = [part for part in request.url.path.split("/") if part]
        filter_id = parts[-3]
        if parts[-1].startswith("index_"):
            return httpx.Response(200, json={"timestamps": [1000, 2000]})
        assert parts[-1] == f"{filter_id}_DE_hour_2000.json"
        return httpx.Response(
            200,
            json={"series": [[1000, values[filter_id][0]], [2000, values[filter_id][1]]]},
        )

    result = await run_adapter("smard", catalog, settings, handler)
    assert result.items == []
    assert result.summary["load_mw"] == 1200.0
    assert result.summary["renewable_mw"] == 432.0
    assert result.summary["renewable_share_pct"] == 36.0
    assert len(result.summary["mix"]) == 6
    assert len(result.data["series"]) == 2
    assert result.data["series"][-1]["timestamp"] == "1970-01-01T00:33:20+00:00"


async def test_pegel_fixture(catalog, settings, fixture_json):
    data = fixture_json("pegel.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data)

    result = await run_adapter("pegel", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["stations"] == 2
    assert result.summary["high"] >= 1
    high = [item for item in result.items if item["severity"] == "moderate"]
    assert high and high[0]["routine"] == 0
    assert all(item["lat"] is not None and item["lon"] is not None for item in result.items)
    assert any(item["routine"] == 0 for item in result.items)


async def test_lebensmittelwarnung_fixture(catalog, settings, fixture_text):
    body = fixture_text("lebensmittelwarnung.rss")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body)

    result = await run_adapter("lebensmittelwarnung", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["warnings"] == 2
    assert result.items[0]["category"] == "gesundheit"
    assert result.items[0]["severity"] == "moderate"
    assert result.items[0]["url"].startswith("https://www.lebensmittelwarnung.de/")
    assert "<img" not in result.items[0]["summary"]


async def test_strahlenschutz_fixture(catalog, settings, fixture_json):
    data = fixture_json("bfs.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data)

    result = await run_adapter("strahlenschutz", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["stations"] == 2
    assert result.summary["unit"] == "µSv/h"
    assert result.summary["average"] > 0
    assert result.data["histogram"]
    item = result.items[0]
    assert item["routine"] == 1
    assert item["lat"] is not None and item["lon"] is not None
    assert "µSv/h" in item["summary"]


async def test_travelwarning_fixture(catalog, settings, fixture_json):
    data = fixture_json("travelwarning.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data)

    result = await run_adapter("travelwarning", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["countries_total"] == 3
    assert result.summary["flagged_total"] == 2
    assert result.summary["warnings"] >= 1
    assert result.summary["partial_warnings"] >= 1
    severities = {item["severity"] for item in result.items}
    assert "severe" in severities
    assert all(item["category"] == "reisen" for item in result.items)


async def test_tagesschau_fixture(catalog, settings, fixture_json):
    data = fixture_json("tagesschau.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data)

    result = await run_adapter("tagesschau", catalog, settings, handler)
    assert len(result.items) == 2
    assert result.summary["news"] == 2
    assert result.items[0]["category"] == "nachrichten"
    assert result.items[0]["url"].startswith("https://www.tagesschau.de/")
    assert result.summary["ressorts"]


async def test_tagesschau_skips_video_without_article_url(catalog, settings):
    data = {
        "news": [
            {
                "sophoraId": "video-1",
                "externalId": "v1",
                "title": "Nur Video",
                "type": "video",
                "date": "2026-12-21T19:00:00+01:00",
                "shareURL": None,
            },
            {
                "sophoraId": "story-1",
                "externalId": "s1",
                "title": " Artikel mit Link ",
                "type": "story",
                "date": "2026-12-21T18:00:00+01:00",
                "shareURL": "https://www.tagesschau.de/story-1.html",
                "ressort": "inland",
            },
        ]
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api2u/news/"
        return httpx.Response(200, json=data)

    result = await run_adapter("tagesschau", catalog, settings, handler)
    assert len(result.items) == 1
    assert result.items[0]["title"] == "Artikel mit Link"
    assert result.items[0]["url"] == "https://www.tagesschau.de/story-1.html"
    assert result.summary["news"] == 1


async def test_feiertage_fixture(catalog, settings, fixture_json):
    f1 = fixture_json("feiertage_2099.json")
    f2 = fixture_json("feiertage_2100.json")

    async def handler(request: httpx.Request) -> httpx.Response:
        jahr = parse_qs(request.url.query.decode()).get("jahr", [""])[0]
        return httpx.Response(200, json=f2 if jahr.endswith("0") and jahr >= "2100" else f1)

    result = await run_adapter("feiertage", catalog, settings, handler)
    assert result.items == []
    upcoming = result.summary["next"]
    assert upcoming[0]["date"] == "2099-01-01"
    assert upcoming[0]["states"] == ["Bundesweit"]
    dreikoenige = next(entry for entry in upcoming if entry["name"] == "Heilige Drei Könige")
    assert dreikoenige["states"] == ["BY"]
    assert "BY" in result.data["by_state"]
    assert any(entry["name"] == "Heilige Drei Könige" for entry in result.data["by_state"]["BY"])


def test_all_live_adapters_registered(catalog):
    for spec in catalog.live_sources():
        assert get_adapter(spec.adapter) is not None
