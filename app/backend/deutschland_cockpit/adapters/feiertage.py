"""Adapter für gesetzliche Feiertage (feiertage-api.de)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from ..models import FetchResult
from .base import BaseAdapter, get_json

API_URL = "https://feiertage-api.de/api/"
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


class FeiertageAdapter(BaseAdapter):
    source_id = "feiertage"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        try:
            today = datetime.now(ZoneInfo("Europe/Berlin")).date()
        except Exception:
            today = (datetime.utcnow() + timedelta(hours=1)).date()
        years = [today.year, today.year + 1]
        payloads = await asyncio.gather(
            *(get_json(client, API_URL, params={"jahr": year}) for year in years),
            return_exceptions=True,
        )
        combined: dict[str, list[dict[str, Any]]] = {}
        successful = 0
        for year, payload in zip(years, payloads):
            if isinstance(payload, Exception):
                if year == today.year:
                    raise RuntimeError(f"feiertage-api.de nicht erreichbar: {payload}")
                continue
            if not isinstance(payload, dict):
                continue
            successful += 1
            for state, holidays in payload.items():
                if not isinstance(holidays, dict):
                    continue
                bucket = combined.setdefault(str(state), [])
                for name, info in holidays.items():
                    if not isinstance(info, dict) or not info.get("datum"):
                        continue
                    bucket.append(
                        {
                            "name": str(name),
                            "date": str(info.get("datum")),
                            "hint": str(info.get("hinweis") or ""),
                            "year": year,
                        }
                    )
        if successful == 0:
            raise RuntimeError("feiertage-api.de lieferte keine Daten")

        # Nach Datum + Namen gruppieren und Bundesländer zusammenführen.
        grouped: dict[tuple[str, str], dict[str, Any]] = {}
        for state, holidays in combined.items():
            for holiday in holidays:
                if holiday["date"] < today.isoformat():
                    continue
                key = (holiday["date"], holiday["name"])
                entry = grouped.setdefault(
                    key,
                    {
                        "date": holiday["date"],
                        "name": holiday["name"],
                        "hint": holiday.get("hint", ""),
                        "states": set(),
                        "national": False,
                    },
                )
                if state == "NATIONAL":
                    entry["national"] = True
                else:
                    entry["states"].add(state)

        all_states = set(STATE_NAMES)
        upcoming = []
        for entry in grouped.values():
            states = sorted(entry["states"])
            if entry["national"] or all_states.issubset(set(states)):
                states_out = ["Bundesweit"]
            else:
                states_out = states
            upcoming.append(
                {
                    "date": entry["date"],
                    "name": entry["name"],
                    "hint": entry.get("hint", ""),
                    "states": states_out,
                }
            )
        upcoming.sort(key=lambda entry: (entry["date"], entry["name"]))

        by_state: dict[str, list[dict[str, Any]]] = {}
        for state in sorted(STATE_NAMES):
            bucket = []
            for entry in upcoming:
                if "Bundesweit" in entry["states"] or state in entry["states"]:
                    bucket.append({"date": entry["date"], "name": entry["name"]})
            by_state[state] = bucket[:30]

        summary = {
            "next": upcoming[:8],
            "next_date": upcoming[0]["date"] if upcoming else None,
            "next_name": upcoming[0]["name"] if upcoming else None,
            "upcoming_count": len(upcoming),
            "reference_date": today.isoformat(),
            "state_names": STATE_NAMES,
        }
        data = {"by_state": by_state, "state_names": STATE_NAMES}
        return FetchResult(summary=summary, items=[], data=data)
