"""Adapter für die Reise- und Sicherheitshinweise des Auswärtigen Amtes."""

from __future__ import annotations

from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_json, make_item

API_URL = "https://www.auswaertiges-amt.de/opendata/travelwarning"
PAGE_URL = "https://www.auswaertiges-amt.de/de/ReiseUndSicherheit/reise-und-sicherheitshinweise"


class TravelwarningAdapter(BaseAdapter):
    source_id = "travelwarning"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        payload = await get_json(client, API_URL)
        response = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(response, dict):
            raise RuntimeError("Auswärtiges Amt lieferte unerwartetes Format")
        countries = {
            key: value
            for key, value in response.items()
            if key.isdigit() and isinstance(value, dict) and value.get("countryName")
        }
        items: list[dict[str, Any]] = []
        counts = {"warning": 0, "partialWarning": 0, "situationWarning": 0, "situationPartWarning": 0}
        for key, entry in countries.items():
            flags = {name: bool(entry.get(name)) for name in counts}
            if not any(flags.values()):
                continue
            for name, active in flags.items():
                if active:
                    counts[name] += 1
            if flags["warning"]:
                severity = "severe"
            elif flags["partialWarning"] or flags["situationWarning"]:
                severity = "moderate"
            else:
                severity = "low"
            labels = {
                "warning": "Reisewarnung",
                "partialWarning": "Teilreisewarnung",
                "situationWarning": "Sicherheitshinweis mit besonderer Lage",
                "situationPartWarning": "Teilweise besondere Sicherheitslage",
            }
            active_labels = [labels[name] for name, active in flags.items() if active]
            items.append(
                make_item(
                    self.source_id,
                    key,
                    category=self.spec.category,
                    kind="travel_warning",
                    title=str(entry.get("title") or f"{entry.get('countryName')}: Reise- und Sicherheitshinweise"),
                    summary=" · ".join(active_labels),
                    region=str(entry.get("countryName") or "Ausland"),
                    severity=severity,
                    starts_at=entry.get("effective"),
                    updated_at=entry.get("lastModified"),
                    url=PAGE_URL,
                    raw={
                        "id": key,
                        "countryCode": entry.get("countryCode"),
                        "countryName": entry.get("countryName"),
                        **flags,
                        "lastModified": entry.get("lastModified"),
                        "effective": entry.get("effective"),
                    },
                )
            )
        items = dedupe_items(items)
        summary = {
            "countries_total": len(countries),
            "warnings": counts["warning"],
            "partial_warnings": counts["partialWarning"],
            "situation_warnings": counts["situationWarning"],
            "flagged_total": len(items),
            "last_modified": response.get("lastModified"),
        }
        return FetchResult(summary=summary, items=items, data={"countries_total": len(countries)})
