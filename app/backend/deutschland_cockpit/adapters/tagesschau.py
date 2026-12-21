"""Adapter für den Tagesschau-Nachrichtenfeed."""

from __future__ import annotations

from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_json, make_item

# Der News-Feed liefert deutlich mehr Meldungen als die Homepage (dort nur ~13).
API_URL = "https://www.tagesschau.de/api2u/news/"
MAX_ITEMS = 400


class TagesschauAdapter(BaseAdapter):
    source_id = "tagesschau"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        payload = await get_json(client, API_URL)
        news = payload.get("news") if isinstance(payload, dict) else None
        if not isinstance(news, list):
            raise RuntimeError("Tagesschau-API lieferte kein news-Array")
        items: list[dict[str, Any]] = []
        ressorts: dict[str, int] = {}
        latest = None
        breaking = 0
        for entry in news[:MAX_ITEMS]:
            if not isinstance(entry, dict):
                continue
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            url = entry.get("shareURL") or entry.get("detailsweb")
            # Reine Videoeinträge haben keine Artikel-URL und würden ins Leere verlinken.
            if not url and entry.get("type") == "video":
                continue
            if not url and entry.get("sophoraId"):
                url = f"https://www.tagesschau.de/{entry.get('sophoraId')}.html"
            external = str(entry.get("externalId") or entry.get("sophoraId") or title)
            date = entry.get("date")
            date_iso = entry.get("date")
            topline = str(entry.get("topline") or "").strip()
            first_sentence = str(entry.get("firstSentence") or "").strip()
            summary = " – ".join(part for part in (topline, first_sentence) if part)
            ressort = str(entry.get("ressort") or "").strip()
            if ressort:
                ressorts[ressort] = ressorts.get(ressort, 0) + 1
            if entry.get("breakingNews"):
                breaking += 1
            if date and (latest is None or str(date) > latest):
                latest = str(date)
            items.append(
                make_item(
                    self.source_id,
                    external,
                    category=self.spec.category,
                    kind="news",
                    title=title,
                    summary=summary,
                    region=ressort.title() if ressort else "Deutschland",
                    severity="low" if entry.get("breakingNews") else "info",
                    starts_at=date_iso,
                    updated_at=date_iso,
                    url=url or None,
                    raw={
                        "externalId": entry.get("externalId"),
                        "sophoraId": entry.get("sophoraId"),
                        "ressort": ressort,
                        "topline": topline,
                        "breakingNews": bool(entry.get("breakingNews")),
                        "type": entry.get("type"),
                    },
                )
            )
        items = dedupe_items(items)
        if not items:
            raise RuntimeError("Tagesschau-API lieferte keine Meldungen")
        summary = {
            "news": len(items),
            "breaking": breaking,
            "ressorts": ressorts,
            "latest_at": latest,
        }
        return FetchResult(summary=summary, items=items, data={"ressorts": ressorts})
