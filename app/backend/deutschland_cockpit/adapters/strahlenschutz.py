"""Adapter für das BfS-ODL-Messnetz (WFS GeoJSON)."""

from __future__ import annotations

from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, coerce_float, dedupe_items, get_json, make_item, to_iso

WFS_URL = (
    "https://www.imis.bfs.de/ogc/opendata/ows?service=WFS&version=1.1.0"
    "&request=GetFeature&typeName=opendata:odlinfo_odl_1h_latest&outputFormat=application/json"
)
PAGE_URL = "https://odlinfo.bfs.de/"


class StrahlenschutzAdapter(BaseAdapter):
    source_id = "strahlenschutz"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        payload = await get_json(client, WFS_URL)
        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            raise RuntimeError("BfS-WFS lieferte keine FeatureCollection")
        items: list[dict[str, Any]] = []
        values: list[float] = []
        latest_measure = None
        for feature in features:
            if not isinstance(feature, dict):
                continue
            props = feature.get("properties") or {}
            geometry = feature.get("geometry") or {}
            coords = geometry.get("coordinates") or []
            if not isinstance(coords, list) or len(coords) < 2:
                continue
            lon = coerce_float(coords[0])
            lat = coerce_float(coords[1])
            value = coerce_float(props.get("value"))
            if value is None or lat is None or lon is None:
                continue
            name = str(props.get("name") or props.get("id") or "Messstelle")
            unit = str(props.get("unit") or "µSv/h")
            station_id = str(props.get("id") or props.get("kenn") or f"{lat}:{lon}")
            measured_at = props.get("end_measure") or props.get("start_measure")
            measured_iso = to_iso(measured_at)
            if measured_iso and (latest_measure is None or measured_iso > latest_measure):
                latest_measure = measured_iso
            values.append(value)
            items.append(
                make_item(
                    self.source_id,
                    station_id,
                    category=self.spec.category,
                    kind="radiation",
                    title=name,
                    summary=f"{value:.3f} {unit} · {props.get('nuclide', 'Gamma-ODL')} · Status: {props.get('site_status_text', 'unbekannt')}",
                    region="Deutschland",
                    lat=lat,
                    lon=lon,
                    severity="info",
                    starts_at=measured_at,
                    updated_at=payload.get("timeStamp") or measured_at,
                    url=PAGE_URL,
                    routine=True,
                    raw={
                        "station_id": station_id,
                        "kenn": props.get("kenn"),
                        "plz": props.get("plz"),
                        "value": value,
                        "unit": unit,
                        "start_measure": props.get("start_measure"),
                        "end_measure": props.get("end_measure"),
                        "site_status": props.get("site_status_text"),
                    },
                )
            )
        items = dedupe_items(items)
        if not items:
            raise RuntimeError("BfS-WFS lieferte keine gültigen Messwerte")

        edges = [0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 1.0, 5.0]
        histogram = []
        for low, high in zip(edges, edges[1:]):
            count = sum(1 for value in values if low <= value < high)
            histogram.append({"label": f"{low:.2f}–{high:.2f}", "min": low, "max": high, "count": count})
        average = sum(values) / len(values)
        max_feature = max(
            (item for item in items if item.get("raw", {}).get("value") is not None),
            key=lambda item: float(item["raw"]["value"]),
            default=None,
        )
        summary = {
            "stations": len(items),
            "average": round(average, 3),
            "min": round(min(values), 3),
            "max": round(max(values), 3),
            "max_station": max_feature["title"] if max_feature else None,
            "unit": "µSv/h",
            "measured_at": latest_measure,
            "wfs_timestamp": to_iso(payload.get("timeStamp")),
        }
        data = {"histogram": histogram, "measured_at": latest_measure}
        return FetchResult(summary=summary, items=items, data=data)
