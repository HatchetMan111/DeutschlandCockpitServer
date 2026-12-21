"""Adapter für NINA / BBK (Bevölkerungsschutz-Warnungen)."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_json, make_item, to_iso

STATE_NAMES = {
    "BW": "Baden-Württemberg",
    "BY": "Bayern",
    "BE": "Berlin",
    "BB": "Brandenburg",
    "HB": "Bremen",
    "HH": "Hamburg",
    "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern",
    "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen",
    "RP": "Rheinland-Pfalz",
    "SL": "Saarland",
    "SN": "Sachsen",
    "ST": "Sachsen-Anhalt",
    "SH": "Schleswig-Holstein",
    "TH": "Thüringen",
}

_SEVERITY = {
    "minor": "low",
    "moderate": "moderate",
    "severe": "severe",
    "extreme": "extreme",
}

_WARNING_PAGES = (
    ("mowas", "https://warnung.bund.de/api31/mowas/mapData.json"),
    ("katwarn", "https://warnung.bund.de/api31/katwarn/mapData.json"),
    ("biwapp", "https://warnung.bund.de/api31/biwapp/mapData.json"),
)


class NinaAdapter(BaseAdapter):
    source_id = "nina"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        responses = await asyncio.gather(
            *(get_json(client, url) for _, url in _WARNING_PAGES),
            return_exceptions=True,
        )
        items: list[dict[str, Any]] = []
        channels: dict[str, int] = {}
        errors: list[str] = []
        for (channel, _url), payload in zip(_WARNING_PAGES, responses):
            if isinstance(payload, Exception):
                errors.append(f"{channel}: {payload}")
                continue
            if not isinstance(payload, list):
                errors.append(f"{channel}: unerwartetes Format")
                continue
            channels[channel] = len(payload)
            for entry in payload:
                if not isinstance(entry, dict):
                    continue
                title_map = entry.get("i18nTitle") or {}
                title = title_map.get("de") or next(
                    (value for value in title_map.values() if isinstance(value, str)), "Warnmeldung"
                )
                raw_id = str(entry.get("id") or "")
                state_code = ""
                match = re.search(r"DE-([A-Z]{2})-", raw_id)
                if match:
                    state_code = match.group(1)
                region = STATE_NAMES.get(state_code, "Deutschland")
                severity = _SEVERITY.get(str(entry.get("severity", "")).lower(), "low")
                items.append(
                    make_item(
                        self.source_id,
                        raw_id,
                        category=self.spec.category,
                        kind="warning",
                        title=str(title),
                        summary=f"Kanal: {channel.upper()} · Schweregrad: {entry.get('severity', 'unbekannt')} · Dringlichkeit: {entry.get('urgency', 'unbekannt')}",
                        region=region,
                        severity=severity,
                        starts_at=entry.get("startDate"),
                        updated_at=entry.get("startDate"),
                        url="https://warnung.bund.de/",
                        raw={
                            "id": raw_id,
                            "channel": channel,
                            "version": entry.get("version"),
                            "severity": entry.get("severity"),
                            "urgency": entry.get("urgency"),
                            "type": entry.get("type"),
                            "transKeys": entry.get("transKeys"),
                        },
                    )
                )

        if not any(not isinstance(payload, Exception) for payload in responses):
            raise RuntimeError("NINA nicht erreichbar: " + "; ".join(errors))

        items = dedupe_items(items)
        by_severity: dict[str, int] = {}
        for item in items:
            by_severity[item["severity"]] = by_severity.get(item["severity"], 0) + 1
        starts = [item["starts_at"] for item in items if item.get("starts_at")]
        summary = {
            "active_count": len(items),
            "by_severity": by_severity,
            "channels": channels,
            "partial_errors": errors[:3],
            "latest_start": max(starts) if starts else None,
        }
        return FetchResult(summary=summary, items=items, data={"channels": channels})
