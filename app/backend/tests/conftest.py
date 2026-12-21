"""Gemeinsame Test-Fixtures für das Deutschland Cockpit."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from deutschland_cockpit.catalog import Catalog  # noqa: E402
from deutschland_cockpit.config import Settings  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def catalog_path() -> Path:
    return BACKEND_ROOT / "catalog" / "sources.yaml"


@pytest.fixture
def catalog(catalog_path: Path) -> Catalog:
    return Catalog.load(catalog_path)


@pytest.fixture
def settings(tmp_path: Path, catalog_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "cockpit.db",
        frontend_dist=tmp_path / "dist",
        catalog_path=catalog_path,
        port=8795,
        http_timeout=5.0,
        scheduler_enabled=False,
        autobahn_roads=("A1", "A2"),
        autobahn_concurrency=2,
        scheduler_max_concurrency=2,
        refresh_cooldown_seconds=30,
        max_items_per_source=6000,
        stale_after_seconds=0,
    )


@pytest.fixture
def fixture_text() -> Callable[[str], str]:
    def load(name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    return load


@pytest.fixture
def fixture_json() -> Callable[[str], Any]:
    def load(name: str) -> Any:
        return json.loads((FIXTURES / name).read_text(encoding="utf-8"))

    return load


def make_factory(handler: Callable[[httpx.Request], Any]) -> Callable[[], httpx.AsyncClient]:
    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    return factory


@pytest.fixture
def client_factory():
    return make_factory
