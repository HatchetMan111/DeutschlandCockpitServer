"""Tests für API-Key-Verwaltung, Maskierung und Schreibschutz."""

from __future__ import annotations

import stat

import pytest
from fastapi.testclient import TestClient

from deutschland_cockpit.db import Database
from deutschland_cockpit.keys import (
    KeyValidationError,
    is_key_source,
    mask_secret,
    normalize_secret,
)
from deutschland_cockpit.main import create_app


def test_key_validation_and_mask():
    assert normalize_secret("  abcdef1234  ") == "abcdef1234"
    assert mask_secret("abcdef1234") == "••••••••1234"
    assert mask_secret("abcd") == "••••"
    assert mask_secret(None) is None
    assert mask_secret("") is None
    for bad in ("", "   ", "abc", "a\nb", "x" * 3000):
        with pytest.raises(KeyValidationError):
            normalize_secret(bad)
    with pytest.raises(KeyValidationError):
        normalize_secret(None)  # type: ignore[arg-type]


def test_api_keys_crud_catalog_and_permissions(settings, catalog):
    expected = [spec for spec in catalog.all() if is_key_source(spec)]
    secret = "GAST:super-geheim-1234"

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/keys")
        assert response.status_code == 200
        assert response.headers.get("cache-control") == "no-store"
        data = response.json()
        assert data["counts"] == {"total": len(expected), "configured": 0}
        assert {entry["id"] for entry in data["keys"]} == {spec.id for spec in expected}
        assert all(entry["configured"] is False for entry in data["keys"])

        # Schreiben mit fremder Origin wird blockiert, gleiche Origin funktioniert.
        blocked = client.put(
            "/api/keys/destatis",
            json={"value": secret},
            headers={"Origin": "https://evil.example"},
        )
        assert blocked.status_code == 403
        assert secret not in blocked.text

        blocked_fetch = client.put(
            "/api/keys/destatis",
            json={"value": secret},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert blocked_fetch.status_code == 403
        assert secret not in blocked_fetch.text

        saved = client.put(
            "/api/keys/destatis",
            json={"value": f"  {secret}  "},
            headers={"Origin": "http://testserver"},
        )
        assert saved.status_code == 200
        assert saved.headers.get("cache-control") == "no-store"
        payload = saved.json()
        assert payload["configured"] is True
        assert payload["masked"] == mask_secret(secret)
        assert secret not in saved.text

        listing = client.get("/api/keys").json()
        assert listing["counts"] == {"total": len(expected), "configured": 1}
        destatis_key = next(entry for entry in listing["keys"] if entry["id"] == "destatis")
        assert destatis_key["configured"] is True
        assert destatis_key["masked"] == "••••••••1234"
        assert secret not in str(listing)

        catalog_data = client.get("/api/catalog").json()
        destatis_catalog = next(entry for entry in catalog_data["sources"] if entry["id"] == "destatis")
        assert destatis_catalog["key_required"] is True
        assert destatis_catalog["key_configured"] is True
        assert destatis_catalog["key_masked"] == "••••••••1234"
        live_entry = next(entry for entry in catalog_data["sources"] if entry["id"] == "dwd")
        assert live_entry["key_required"] is False
        assert live_entry["key_configured"] is False

        detail = client.get("/api/sources/destatis").json()
        assert detail["key"]["configured"] is True
        assert detail["key"]["masked"] == "••••••••1234"
        assert secret not in str(detail)

        # DB-Datei ist nur für den Service-User lesbar.
        db_path = settings.db_path
        assert stat.S_IMODE(db_path.stat().st_mode) == 0o600

        deleted = client.delete("/api/keys/destatis")
        assert deleted.status_code == 200
        assert deleted.json() == {"source_id": "destatis", "configured": False, "deleted": True}
        assert client.delete("/api/keys/destatis").json()["deleted"] is False
        assert client.get("/api/keys").json()["counts"]["configured"] == 0
        after_delete = client.get("/api/catalog").json()["sources"]
        assert next(entry for entry in after_delete if entry["id"] == "destatis")["key_configured"] is False


def test_api_keys_validation_and_errors(settings):
    with TestClient(create_app(settings)) as client:
        assert client.put("/api/keys/gibt-es-nicht", json={"value": "abcdef"}).status_code == 404
        assert client.put("/api/keys/dwd", json={"value": "abcdef"}).status_code == 400
        assert client.delete("/api/keys/dwd").status_code == 400

        for bad in ("", "   ", "abc", "abc\ndef", "x" * 3000):
            response = client.put("/api/keys/destatis", json={"value": bad})
            assert response.status_code == 400
            if bad.strip():
                assert bad not in response.text

        # Fehlender Body / falscher Typ ergibt 422, kein Key wird gespeichert.
        assert client.put("/api/keys/destatis", json={}).status_code == 422
        assert client.get("/api/keys").json()["counts"]["configured"] == 0


def test_db_api_key_roundtrip(settings):
    db = Database(settings.db_path)
    db.init_schema()
    assert db.get_api_key("dip-bundestag") is None
    updated_at = db.set_api_key("dip-bundestag", "dip-secret-9876")
    assert updated_at
    assert db.get_api_key("dip-bundestag") == "dip-secret-9876"
    entries = db.list_api_keys()
    assert entries["dip-bundestag"]["secret"] == "dip-secret-9876"
    assert db.delete_api_key("dip-bundestag") is True
    assert db.get_api_key("dip-bundestag") is None
    assert db.delete_api_key("dip-bundestag") is False
