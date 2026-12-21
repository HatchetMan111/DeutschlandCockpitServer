"""Adapter für den DWD-Warnfeed (warnWetter JSONP)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_text, make_item, stable_id, to_iso

WARNINGS_URL = "https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json"
WARNINGS_PAGE = "https://www.dwd.de/DE/wetter/warnungen/warnungen_node.html"


def _severity_from_level(level: Any) -> str:
    try:
        value = int(level)
    except (TypeError, ValueError):
        return "low"
    if value >= 4:
        return "extreme"
    if value == 3:
        return "severe"
    if value == 2:
        return "moderate"
    return "low"


def _parse_jsonp(text: str) -> dict[str, Any]:
    raw = text.strip()
    match = re.match(r"^[A-Za-z0-9_.]+\((.*)\)\s*;?\s*$", raw, flags=re.S)
    if match:
        raw = match.group(1)
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise RuntimeError(f"DWD-Warnfeed ist kein gültiges JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("DWD-Warnfeed hat unerwartetes Format")
    return data


class DwdAdapter(BaseAdapter):
    source_id = "dwd"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        text = await get_text(client, WARNINGS_URL)
        payload = _parse_jsonp(text)
        warnings_by_ags = payload.get("warnings") or {}
        if not isinstance(warnings_by_ags, dict):
            raise RuntimeError("DWD-Warnungen fehlen oder haben unerwartetes Format")
        updated_at = to_iso(payload.get("time"))
        items: list[dict[str, Any]] = []
        for ags, warnings in warnings_by_ags.items():
            if not isinstance(warnings, list):
                continue
            for warning in warnings:
                if not isinstance(warning, dict):
                    continue
                event = str(warning.get("event") or "Wetterwarnung")
                headline = str(warning.get("headline") or f"Amtliche WARNUNG vor {event}")
                description = str(warning.get("description") or "")
                instruction = str(warning.get("instruction") or "")
                state = str(warning.get("state") or "")
                region_name = str(warning.get("regionName") or "")
                region = f"{region_name} ({state})" if region_name and state else (region_name or state or "Deutschland")
                summary_parts = [description]
                if instruction:
                    summary_parts.append(f"Hinweis: {instruction}")
                external = stable_id(ags, warning.get("start"), event, warning.get("level"), headline, region_name)
                items.append(
                    make_item(
                        self.source_id,
                        external,
                        category=self.spec.category,
                        kind="weather_warning",
                        title=headline,
                        summary=" | ".join(part for part in summary_parts if part),
                        region=region,
                        severity=_severity_from_level(warning.get("level")),
                        starts_at=warning.get("start"),
                        ends_at=warning.get("end"),
                        updated_at=updated_at,
                        url=WARNINGS_PAGE,
                        raw={
                            "ags": str(ags),
                            "state": state,
                            "stateShort": warning.get("stateShort"),
                            "regionName": region_name,
                            "event": event,
                            "type": warning.get("type"),
                            "level": warning.get("level"),
                            "start": warning.get("start"),
                            "end": warning.get("end"),
                        },
                    )
                )
        items = dedupe_items(items)
        by_severity: dict[str, int] = {}
        states: set[str] = set()
        for item in items:
            by_severity[item["severity"]] = by_severity.get(item["severity"], 0) + 1
            raw_state = (item.get("raw") or {}).get("state")
            if raw_state:
                states.add(str(raw_state))
        summary = {
            "active_count": len(items),
            "by_severity": by_severity,
            "states_affected": len(states),
            "updated_at": updated_at,
        }
        return FetchResult(summary=summary, items=items, data={"updated_at": updated_at})
