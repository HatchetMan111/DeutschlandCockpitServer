"""Adapter für die Autobahn-App-API (Verkehr, Baustellen, Sperrungen)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_json, make_item, parse_latlon

BASE_URL = "https://verkehr.autobahn.de/o/autobahn"
SERVICES = ("warning", "roadworks", "closures")


def _description(entry: dict[str, Any]) -> str:
    parts = entry.get("description")
    if isinstance(parts, list):
        return " ".join(str(part).strip() for part in parts if str(part).strip())
    if isinstance(parts, str):
        return parts
    return ""


def _severity(service: str, entry: dict[str, Any]) -> str:
    blocked = str(entry.get("isBlocked", "")).lower() == "true"
    if service == "closures":
        return "severe"
    if service == "roadworks":
        return "low"
    if blocked:
        return "severe"
    traffic_type = str(entry.get("abnormalTrafficType") or "")
    try:
        delay = float(entry.get("delayTimeValue") or 0)
    except (TypeError, ValueError):
        delay = 0.0
    if delay >= 10 or traffic_type in {"STATIONARY_TRAFFIC", "CLOSURE"}:
        return "severe"
    if delay >= 3 or traffic_type in {"QUEUING_TRAFFIC", "SLOW_TRAFFIC"}:
        return "moderate"
    return "low"


class AutobahnAdapter(BaseAdapter):
    source_id = "autobahn"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        if self.settings.autobahn_roads:
            roads = list(self.settings.autobahn_roads)
        else:
            payload = await get_json(client, BASE_URL + "/")
            roads = [str(road) for road in (payload.get("roads") or []) if road]
        if not roads:
            raise RuntimeError("Autobahn-API lieferte keine Straßenliste")

        semaphore = asyncio.Semaphore(self.settings.autobahn_concurrency)

        async def load(road: str, service: str) -> tuple[str, str, Any]:
            async with semaphore:
                try:
                    data = await get_json(client, f"{BASE_URL}/{road}/services/{service}")
                    return road, service, data
                except Exception as exc:  # Teilfehler dürfen den Rest nicht verhindern
                    return road, service, exc

        jobs = [(road, service) for road in roads for service in SERVICES]
        results = await asyncio.gather(*(load(road, service) for road, service in jobs))

        items: list[dict[str, Any]] = []
        counts: dict[str, int] = {"warning": 0, "roadworks": 0, "closures": 0}
        errors: list[str] = []
        successful_requests = 0
        for road, service, payload in results:
            if isinstance(payload, Exception):
                errors.append(f"{road}/{service}: {payload}")
                continue
            if not isinstance(payload, dict):
                errors.append(f"{road}/{service}: unerwartetes Format")
                continue
            successful_requests += 1
            entries = payload.get(service)
            if entries is None:
                # Die API liefert je nach Endpunkt ggf. einen anderen Schlüssel.
                entries = next((value for value in payload.values() if isinstance(value, list)), [])
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                identifier = entry.get("identifier") or f"{road}-{service}-{entry.get('startTimestamp')}"
                title = str(entry.get("title") or f"{road} – {service}")
                subtitle = str(entry.get("subtitle") or "").strip()
                description = _description(entry)
                lat, lon = parse_latlon(entry.get("point"), entry.get("extent"))
                is_roadworks = service == "roadworks"
                items.append(
                    make_item(
                        self.source_id,
                        f"{road}-{service}-{identifier}",
                        category=self.spec.category,
                        kind={"warning": "traffic_warning", "roadworks": "roadworks", "closures": "closure"}[service],
                        title=f"{title}{(' · ' + subtitle) if subtitle else ''}",
                        summary=description,
                        region=road,
                        lat=lat,
                        lon=lon,
                        severity=_severity(service, entry),
                        starts_at=entry.get("startTimestamp"),
                        url="https://www.autobahn.de/",
                        routine=is_roadworks,
                        raw={
                            "road": road,
                            "service": service,
                            "identifier": identifier,
                            "isBlocked": entry.get("isBlocked"),
                            "delayTimeValue": entry.get("delayTimeValue"),
                            "abnormalTrafficType": entry.get("abnormalTrafficType"),
                            "averageSpeed": entry.get("averageSpeed"),
                            "startTimestamp": entry.get("startTimestamp"),
                        },
                    )
                )
                counts[service] += 1

        if successful_requests == 0:
            raise RuntimeError("Autobahn-API nicht erreichbar: " + "; ".join(errors[:3]))

        items = dedupe_items(items)
        summary = {
            "warnings": counts["warning"],
            "roadworks": counts["roadworks"],
            "closures": counts["closures"],
            "roads_checked": len(roads),
            "failed_requests": len(errors),
            "items": len(items),
            "errors_sample": errors[:3],
        }
        return FetchResult(summary=summary, items=items, data={"roads": roads, "failed_requests": len(errors)})
