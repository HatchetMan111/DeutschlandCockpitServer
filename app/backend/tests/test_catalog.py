"""Tests für den Quellenkatalog."""

from __future__ import annotations

from deutschland_cockpit.adapters import ADAPTERS


def test_catalog_has_expected_live_sources(catalog):
    live = catalog.live_sources()
    assert [spec.id for spec in live] == [
        "nina",
        "dwd",
        "autobahn",
        "smard",
        "pegel",
        "lebensmittelwarnung",
        "strahlenschutz",
        "travelwarning",
        "tagesschau",
        "feiertage",
    ]
    for spec in live:
        assert spec.adapter in ADAPTERS
        assert spec.enabled is True
        assert spec.poll_seconds >= 60
        assert spec.auth == "none"
        assert spec.description
        assert spec.publisher
        assert spec.license


def test_catalog_covers_bundesapi_sources(catalog):
    counts = catalog.counts()
    assert counts["total"] == 51
    assert counts["live"] == 10
    assert counts["live_enabled"] == 10
    assert counts["key_required"] >= 9
    assert counts["unavailable"] == 2
    ids = {spec.id for spec in catalog.all()}
    for expected in {
        "nina",
        "dwd",
        "autobahn",
        "smard",
        "pegel",
        "lebensmittelwarnung",
        "strahlenschutz",
        "travelwarning",
        "tagesschau",
        "feiertage",
        "destatis",
        "bundestag",
        "jobsuche",
        "bundesanzeiger",
        "handelsregister",
        "marktstammdaten",
        "geo",
        "presseportal",
        "luftqualitaet",
    }:
        assert expected in ids
    assert catalog.get("presseportal").kind == "unavailable"
    assert catalog.get("handelsregister").kind == "lookup"
    assert "nicht verfügbar" in catalog.get("presseportal").description.lower()
    assert "nicht auf pypi" in catalog.get("luftqualitaet").description.lower()


def test_catalog_entries_are_complete(catalog):
    for spec in catalog.all():
        public = spec.to_public()
        assert public["id"] == spec.id
        assert public["name"]
        assert public["category"]
        assert public["kind"] in {"live", "lookup", "dataset", "key_required", "unavailable"}
        assert public["auth"] in {"none", "api_key", "registration", "unknown", "n/a"}
        assert public["description"]
        assert public["docs_url"].startswith("https://")
        if spec.kind != "unavailable":
            assert public["upstream_url"].startswith("https://")
        if spec.kind == "live":
            assert public["poll_seconds"] > 0
