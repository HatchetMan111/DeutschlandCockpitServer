"""Adapter für PegelOnline (Wasserstände der WSV)."""

from __future__ import annotations

from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, coerce_float, dedupe_items, get_json, make_item, to_iso

STATIONS_URL = (
    "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations.json"
    "?includeTimeseries=true&includeCurrentMeasurement=true"
)
PAGE_URL = "https://www.pegelonline.wsv.de/"


class PegelAdapter(BaseAdapter):
    source_id = "pegel"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        payload = await get_json(client, STATIONS_URL)
        if not isinstance(payload, list):
            raise RuntimeError("PegelOnline lieferte unerwartetes Format")
        items: list[dict[str, Any]] = []
        counts = {"normal": 0, "low": 0, "high": 0, "unknown": 0, "commented": 0}
        latest_measurement = None
        for station in payload:
            if not isinstance(station, dict):
                continue
            series = station.get("timeseries") or []
            chosen = None
            for entry in series:
                if isinstance(entry, dict) and entry.get("shortname") == "W" and entry.get("currentMeasurement"):
                    chosen = entry
                    break
            if not chosen:
                continue
            measurement = chosen.get("currentMeasurement") or {}
            value = coerce_float(measurement.get("value"))
            if value is None:
                continue
            state = str(measurement.get("stateMnwMhw") or "unknown").lower()
            if state not in counts:
                counts[state] = 0
            counts[state] += 1
            measured_at = measurement.get("timestamp")
            if measured_at and (latest_measurement is None or str(measured_at) > latest_measurement):
                latest_measurement = str(measured_at)
            unit = str(chosen.get("unit") or "cm")
            water = station.get("water") or {}
            water_name = str(water.get("longname") or water.get("shortname") or "Gewässer unbekannt")
            name = str(station.get("longname") or station.get("shortname") or "Pegel")
            is_high = state == "high"
            state_label = {
                "normal": "normal",
                "low": "niedrig",
                "high": "hoch",
                "unknown": "unbekannt",
                "commented": "kommentiert",
            }.get(state, state)
            lat = coerce_float(station.get("latitude"))
            lon = coerce_float(station.get("longitude"))
            items.append(
                make_item(
                    self.source_id,
                    station.get("uuid") or station.get("number") or name,
                    category=self.spec.category,
                    kind="water_level",
                    title=name,
                    summary=f"{value:g} {unit} · {water_name} · Einordnung: {state_label}",
                    region=water_name,
                    lat=lat,
                    lon=lon,
                    severity="moderate" if is_high else "info",
                    starts_at=measured_at,
                    updated_at=measured_at,
                    url=PAGE_URL,
                    routine=not is_high,
                    raw={
                        "number": station.get("number"),
                        "water": water_name,
                        "value": value,
                        "unit": unit,
                        "stateMnwMhw": state,
                        "stateNswHsw": measurement.get("stateNswHsw"),
                        "agency": station.get("agency"),
                    },
                )
            )
        items = dedupe_items(items)
        if not items:
            raise RuntimeError("PegelOnline lieferte keine aktuellen Wasserstandsmessungen")
        summary = {
            "stations": len(items),
            "high": counts.get("high", 0),
            "low": counts.get("low", 0),
            "normal": counts.get("normal", 0),
            "unknown": counts.get("unknown", 0) + counts.get("commented", 0),
            "latest_measurement": to_iso(latest_measurement),
        }
        return FetchResult(summary=summary, items=items, data={"states": counts})
