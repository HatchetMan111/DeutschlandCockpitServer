"""Tests für SQLite-Speicher, Filter und Aufbewahrungsgrenzen."""

from __future__ import annotations

from datetime import datetime, timezone

from deutschland_cockpit.adapters.base import iso_now, make_item
from deutschland_cockpit.db import Database


def _item(source_id="dwd", external_id="w1", **overrides):
    data = dict(
        category="wetter",
        kind="weather_warning",
        title="Amtliche WARNUNG vor GLÄTTE",
        summary="Glättegefahr",
        region="Kreis Straubing-Bogen (Bayern)",
        severity="moderate",
    )
    data.update(overrides)
    return make_item(source_id, external_id, **data)


def _store(db, source_id="dwd", items=None, summary=None, data=None, fetched_at=None):
    fetched = fetched_at or iso_now()
    db.store_success(
        source_id,
        fetched_at=fetched,
        summary=summary or {"active_count": len(items or [])},
        data=data or {},
        items=items or [],
        started_at=fetched,
        duration_ms=10,
    )
    return fetched


def test_store_success_and_filters(tmp_path):
    db = Database(tmp_path / "cockpit.db")
    db.init_schema()
    dwd_item = _item("dwd", "w1")
    pegel_item = _item(
        "pegel",
        "p1",
        category="wasser",
        kind="water_level",
        title="Pegel Celle",
        summary="205 cm · Aller · normal",
        region="Aller",
        lat=52.62,
        lon=10.06,
        severity="moderate",
        routine=False,
    )
    bfs_item = _item(
        "strahlenschutz",
        "s1",
        category="umwelt",
        kind="radiation",
        title="Messstelle Test",
        summary="0.123 µSv/h",
        region="Deutschland",
        lat=49.66,
        lon=9.74,
        severity="info",
        routine=True,
    )
    _store(db, "dwd", [dwd_item], data={"x": 1})
    _store(db, "pegel", [pegel_item])
    _store(db, "strahlenschutz", [bfs_item])

    status = db.get_status("dwd")
    assert status["item_count"] == 1
    assert status["consecutive_failures"] == 0
    assert status["last_success_at"] == status["last_run_at"]
    snapshot = db.get_snapshot("dwd")
    assert snapshot["summary"] == {"active_count": 1}
    assert snapshot["data"] == {"x": 1}

    assert db.list_items(source="dwd")["total"] == 1
    assert db.list_items(category="wasser")["total"] == 1
    assert db.list_items(state="Bayern")["total"] == 1
    assert db.list_items(severity="moderate")["total"] == 2
    assert db.list_items(q="Celle")["total"] == 1
    assert db.list_items(q="glätte")["total"] == 1
    assert db.list_items(source="strahlenschutz")["total"] == 0  # routine standardmäßig ausgeblendet
    assert db.list_items(source="strahlenschutz", routine=1)["total"] == 1

    item = db.get_item(dwd_item["id"])
    assert item["raw"] == {}
    assert item["title"].startswith("Amtliche WARNUNG")
    assert db.get_item("fehlt") is None

    map_items = db.get_map_items()
    assert {entry["source_id"] for entry in map_items} == {"pegel", "strahlenschutz"}
    assert db.get_map_items(["pegel"])[0]["lat"] == 52.62

    totals = db.get_totals()
    assert totals["items"] == 3
    assert totals["feed_items"] == 2
    assert totals["sources_with_items"] == 3


def test_failure_keeps_last_snapshot_and_increments(tmp_path):
    db = Database(tmp_path / "cockpit.db")
    db.init_schema()
    _store(db, "dwd", [_item("dwd", "w1")])
    first = db.get_status("dwd")

    db.store_failure("dwd", error="HTTP 503 für https://example.test", started_at=iso_now(), duration_ms=42)
    status = db.get_status("dwd")
    assert status["last_success_at"] == first["last_success_at"]
    assert status["last_run_at"] is not None
    assert status["consecutive_failures"] == 1
    assert "HTTP 503" in status["last_error"]
    assert status["item_count"] == 1
    assert db.get_snapshot("dwd") is not None
    assert db.list_items(source="dwd")["total"] == 1

    db.store_failure("dwd", error="HTTP 500", started_at=iso_now(), duration_ms=20)
    assert db.get_status("dwd")["consecutive_failures"] == 2
    runs = db.get_recent_runs("dwd", limit=10)
    assert [run["success"] for run in runs] == [0, 0, 1]


def test_failure_without_prior_success(tmp_path):
    db = Database(tmp_path / "cockpit.db")
    db.init_schema()
    db.store_failure("nina", error="Timeout", started_at=iso_now(), duration_ms=100)
    status = db.get_status("nina")
    assert status["last_success_at"] is None
    assert status["consecutive_failures"] == 1
    assert db.get_snapshot("nina") is None


def test_snapshot_history_is_pruned_to_48(tmp_path):
    db = Database(tmp_path / "cockpit.db")
    db.init_schema()
    now = datetime.now(timezone.utc)
    for index in range(55):
        _store(db, "dwd", [_item("dwd", f"w{index}")], summary={"n": index}, fetched_at=now.isoformat())
    with db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM snapshot_history WHERE source_id = 'dwd'").fetchone()["n"]
        newest = conn.execute(
            "SELECT summary_json FROM snapshot_history WHERE source_id = 'dwd' ORDER BY id DESC LIMIT 1"
        ).fetchone()["summary_json"]
    assert count == 48
    assert '"n": 54' in newest


def test_top_items_sort_by_severity(tmp_path):
    db = Database(tmp_path / "cockpit.db")
    db.init_schema()
    items = [
        _item("dwd", "low", severity="low", title="Leicht"),
        _item("dwd", "extreme", severity="extreme", title="Extrem"),
        _item("dwd", "moderate", severity="moderate", title="Mittel"),
    ]
    _store(db, "dwd", items)
    top = db.get_top_items("dwd", limit=2)
    assert [entry["title"] for entry in top] == ["Extrem", "Mittel"]
