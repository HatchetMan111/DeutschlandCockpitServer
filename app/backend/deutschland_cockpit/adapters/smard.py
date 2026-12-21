"""Adapter für SMARD (Stromnetz: Last und Erzeugung nach Energieträgern)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, coerce_float, get_json, to_iso

BASE_URL = "https://www.smard.de/app/chart_data"
LOAD_FILTER = "410"
RENEWABLE_FILTERS = {"1225", "1226", "1227", "1228"}

GENERATION_FILTERS: list[tuple[str, str, str]] = [
    ("1223", "Braunkohle", "#7c5c43"),
    ("1224", "Kernenergie", "#9467bd"),
    ("1225", "Wind Offshore", "#0ea5e9"),
    ("1226", "Wind Onshore", "#22b8a7"),
    ("1227", "Photovoltaik", "#f2b134"),
    ("1228", "Sonstige Erneuerbare", "#65a30d"),
]


async def _load_series(client: httpx.AsyncClient, filter_id: str) -> list[tuple[int, float]]:
    index = await get_json(client, f"{BASE_URL}/{filter_id}/DE/index_hour.json")
    timestamps = index.get("timestamps") or []
    if not timestamps:
        raise RuntimeError(f"SMARD-Index leer für Filter {filter_id}")
    latest = int(timestamps[-1])
    payload = await get_json(
        client, f"{BASE_URL}/{filter_id}/DE/{filter_id}_DE_hour_{latest}.json"
    )
    series: list[tuple[int, float]] = []
    for pair in payload.get("series") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        value = coerce_float(pair[1])
        if value is None:
            continue
        try:
            series.append((int(pair[0]), value))
        except (TypeError, ValueError):
            continue
    if not series:
        raise RuntimeError(f"SMARD-Zeitreihe leer für Filter {filter_id}")
    return series


def _latest(series: list[tuple[int, float]]) -> tuple[int, float]:
    return series[-1]


class SmardAdapter(BaseAdapter):
    source_id = "smard"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        load_result = await _load_series(client, LOAD_FILTER)
        generation_results = await asyncio.gather(
            *(_load_series(client, filter_id) for filter_id, _label, _color in GENERATION_FILTERS),
            return_exceptions=True,
        )
        generation: dict[str, list[tuple[int, float]]] = {}
        failed: list[str] = []
        for (filter_id, label, _color), result in zip(GENERATION_FILTERS, generation_results):
            if isinstance(result, Exception):
                failed.append(f"{label}: {result}")
            else:
                generation[filter_id] = result

        load_by_ts = {ts: value for ts, value in load_result}
        latest_ts, load_mw = _latest(load_result)

        mix: list[dict[str, Any]] = []
        renewable_mw = 0.0
        generation_sum_mw = 0.0
        for filter_id, label, color in GENERATION_FILTERS:
            series = generation.get(filter_id)
            value = None
            if series:
                series_by_ts = {ts: val for ts, val in series}
                value = series_by_ts.get(latest_ts)
                if value is None:
                    value = _latest(series)[1]
            if value is None:
                continue
            generation_sum_mw += value
            if filter_id in RENEWABLE_FILTERS:
                renewable_mw += value
            mix.append({"key": filter_id, "label": label, "mw": round(value, 1), "color": color})

        share = round((renewable_mw / load_mw) * 100.0, 1) if load_mw and load_mw > 0 else None

        # Gemeinsame Zeitachse der letzten 24 Stunden für die Detailansicht.
        recent = load_result[-24:]
        timeline: list[dict[str, Any]] = []
        for ts, load_value in recent:
            gen_values = []
            ren_values = []
            for filter_id, _label, _color in GENERATION_FILTERS:
                series = generation.get(filter_id)
                if not series:
                    continue
                series_by_ts = {point_ts: point_value for point_ts, point_value in series}
                point_value = series_by_ts.get(ts)
                if point_value is None:
                    continue
                gen_values.append(point_value)
                if filter_id in RENEWABLE_FILTERS:
                    ren_values.append(point_value)
            timeline.append(
                {
                    "ts": ts,
                    "timestamp": to_iso(ts),
                    "load_mw": round(load_value, 1),
                    "generation_mw": round(sum(gen_values), 1) if gen_values else None,
                    "renewable_mw": round(sum(ren_values), 1) if ren_values else None,
                }
            )

        timestamp_iso = to_iso(latest_ts)
        summary = {
            "load_mw": round(load_mw, 1),
            "generation_sum_mw": round(generation_sum_mw, 1),
            "renewable_mw": round(renewable_mw, 1),
            "renewable_share_pct": share,
            "mix": mix,
            "timestamp": timestamp_iso,
            "unit": "MW",
            "failed_filters": failed[:3],
        }
        data = {"series": timeline, "mix": mix, "timestamp": timestamp_iso}
        return FetchResult(summary=summary, items=[], data=data)
