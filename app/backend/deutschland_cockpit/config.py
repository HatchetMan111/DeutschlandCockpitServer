"""Zentrale Konfiguration für das Deutschland Cockpit."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

VERSION = "1.1.1"


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _float_env(name: str, default: float, minimum: float | None = None) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    return value


def _roads_env() -> tuple[str, ...] | None:
    raw = os.environ.get("DC_AUTOBAHN_ROADS", "").strip()
    if not raw or raw.lower() == "all":
        return None
    roads = tuple(item.strip().upper() for item in raw.split(",") if item.strip())
    return roads or None


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_path: Path
    frontend_dist: Path
    catalog_path: Path
    port: int = 8795
    http_timeout: float = 25.0
    user_agent: str = f"DeutschlandCockpit/{VERSION} (+https://github.com/HatchetMan111/DeutschlandCockpitServer)"
    scheduler_enabled: bool = True
    autobahn_roads: tuple[str, ...] | None = None
    autobahn_concurrency: int = 6
    scheduler_max_concurrency: int = 4
    refresh_cooldown_seconds: int = 30
    max_items_per_source: int = 6000
    stale_after_seconds: int = 0  # 0 = 3 × Poll-Intervall

    @classmethod
    def from_env(cls) -> "Settings":
        backend_dir = Path(__file__).resolve().parent.parent
        data_dir = Path(os.environ.get("DC_DATA_DIR", "/var/lib/deutschland-cockpit"))
        db_path = Path(os.environ.get("DC_DB_PATH", str(data_dir / "cockpit.db")))
        frontend_dist = Path(
            os.environ.get("DC_FRONTEND_DIST", str(backend_dir.parent / "frontend" / "dist"))
        )
        catalog_path = Path(
            os.environ.get("DC_CATALOG_PATH", str(backend_dir / "catalog" / "sources.yaml"))
        )
        return cls(
            data_dir=data_dir,
            db_path=db_path,
            frontend_dist=frontend_dist,
            catalog_path=catalog_path,
            port=_int_env("DC_PORT", 8795, 1, 65535),
            http_timeout=_float_env("DC_HTTP_TIMEOUT", 25.0, 3.0),
            user_agent=os.environ.get(
                "DC_USER_AGENT",
                f"DeutschlandCockpit/{VERSION} (+https://github.com/HatchetMan111/DeutschlandCockpitServer)",
            ),
            scheduler_enabled=_bool_env("DC_SCHEDULER_ENABLED", True),
            autobahn_roads=_roads_env(),
            autobahn_concurrency=_int_env("DC_AUTOBAHN_CONCURRENCY", 6, 1, 16),
            scheduler_max_concurrency=_int_env("DC_SCHEDULER_MAX_CONCURRENCY", 4, 1, 16),
            refresh_cooldown_seconds=_int_env("DC_REFRESH_COOLDOWN_SECONDS", 30, 0, 3600),
            max_items_per_source=_int_env("DC_MAX_ITEMS_PER_SOURCE", 6000, 100, 50000),
            stale_after_seconds=_int_env("DC_STALE_AFTER_SECONDS", 0, 0, 7 * 86400),
        )
