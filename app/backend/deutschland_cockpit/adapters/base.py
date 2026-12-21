"""Gemeinsame Helfer und Basisklasse für alle Quellen-Adapter."""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import date, datetime, timezone
from typing import Any

import httpx

from ..config import Settings
from ..models import FetchResult, normalize_severity


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utcnow().isoformat(timespec="seconds")


def to_iso(value: Any) -> str | None:
    """Wandelt Zeitstempel (datetime, Unix-Sekunden/-Millisekunden, ISO-String) in ISO-UTC um."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    if isinstance(value, (int, float)):
        number = float(value)
        # SMARD und DWD liefern Millisekunden; AA/ältere Quellen Sekunden.
        if number > 10_000_000_000:
            number /= 1000.0
        try:
            return datetime.fromtimestamp(number, tz=timezone.utc).isoformat(timespec="seconds")
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        try:
            if raw.endswith("Z"):
                raw = raw[:-1] + "+00:00"
            dt = datetime.fromisoformat(raw)
        except ValueError:
            try:
                import email.utils

                dt = email.utils.parsedate_to_datetime(value)
            except (TypeError, ValueError, IndexError):
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    return None


def stable_id(*parts: Any) -> str:
    raw = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def strip_html(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def truncate(value: Any, length: int = 500) -> str:
    text = str(value or "").strip()
    if len(text) <= length:
        return text
    return text[: max(0, length - 1)].rstrip() + "…"


def coerce_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def parse_latlon(point: Any, extent: Any = None) -> tuple[float | None, float | None]:
    """Parst Autobahn-Koordinaten: 'lat,lon' (Punkt) bzw. 'lat1,lon1,lat2,lon2' (Extent)."""
    candidates = [point, extent]
    for raw in candidates:
        if not raw:
            continue
        if isinstance(raw, (tuple, list)):
            parts = list(raw)
        else:
            parts = [part.strip() for part in str(raw).split(",")]
        if len(parts) == 4:
            values = [coerce_float(part) for part in parts]
            if all(value is not None for value in values):
                lat1, lon1, lat2, lon2 = values  # type: ignore[misc]
                return (lat1 + lat2) / 2.0, (lon1 + lon2) / 2.0
        if len(parts) >= 2:
            lat = coerce_float(parts[0])
            lon = coerce_float(parts[1])
            if lat is not None and lon is not None and 47.0 <= lat <= 56.0 and 5.0 <= lon <= 16.0:
                return lat, lon
    return None, None


def make_item(
    source_id: str,
    external_id: Any,
    *,
    category: str,
    kind: str,
    title: str,
    summary: str = "",
    region: str = "Deutschland",
    lat: float | None = None,
    lon: float | None = None,
    severity: str = "info",
    starts_at: Any = None,
    ends_at: Any = None,
    updated_at: Any = None,
    url: str | None = None,
    routine: bool = False,
    raw: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_title = truncate(strip_html(title), 240) or "(ohne Titel)"
    clean_summary = truncate(strip_html(summary), 800)
    clean_region = truncate(region or "Deutschland", 120)
    external = str(external_id) if external_id not in (None, "") else stable_id(clean_title, starts_at)
    item_id = f"{source_id}:{external}"[:240]
    return {
        "id": item_id,
        "source_id": source_id,
        "external_id": external[:200],
        "category": category,
        "kind": kind,
        "title": clean_title,
        "summary": clean_summary,
        "region": clean_region,
        "lat": lat,
        "lon": lon,
        "severity": normalize_severity(severity),
        "starts_at": to_iso(starts_at),
        "ends_at": to_iso(ends_at),
        "updated_at": to_iso(updated_at) or iso_now(),
        "url": url or None,
        "routine": 1 if routine else 0,
        "raw": raw or {},
    }


def dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        item_id = item.get("id")
        if not item_id or item_id in seen:
            continue
        seen.add(item_id)
        result.append(item)
    return result


def json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


async def get_text(client: httpx.AsyncClient, url: str, **kwargs: Any) -> str:
    response = await client.get(url, **kwargs)
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code} für {url}")
    return response.text


async def get_json(client: httpx.AsyncClient, url: str, **kwargs: Any) -> Any:
    response = await client.get(url, **kwargs)
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code} für {url}")
    try:
        return response.json()
    except ValueError as exc:
        raise RuntimeError(f"Ungültiges JSON von {url}: {exc}") from exc


class BaseAdapter:
    source_id: str = ""

    def __init__(self, spec: Any, settings: Settings) -> None:
        self.spec = spec
        self.settings = settings

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:  # pragma: no cover - Interface
        raise NotImplementedError
