"""Adapter für Lebensmittelwarnungen (BVL-RSS-Feed)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from ..models import FetchResult
from .base import BaseAdapter, dedupe_items, get_text, make_item, stable_id, strip_html, to_iso

FEED_URL = (
    "https://www.lebensmittelwarnung.de/___LMW-Redaktion/RSSNewsfeed/Functions/RssFeeds/"
    "rssnewsfeed_Alle_DE.xml?nn=314268"
)
PAGE_URL = "https://www.lebensmittelwarnung.de/"


class LebensmittelwarnungAdapter(BaseAdapter):
    source_id = "lebensmittelwarnung"

    async def fetch(self, client: httpx.AsyncClient) -> FetchResult:
        text = await get_text(client, FEED_URL)
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise RuntimeError(f"Lebensmittelwarnung-RSS nicht parsebar: {exc}") from exc
        channel = root.find("channel")
        if channel is None:
            raise RuntimeError("Lebensmittelwarnung-RSS ohne channel")
        items: list[dict[str, Any]] = []
        latest_pub = None
        for entry in channel.findall("item"):
            title = (entry.findtext("title") or "").strip()
            link = (entry.findtext("link") or entry.findtext("guid") or "").strip()
            guid = (entry.findtext("guid") or link or title).strip()
            pub_date = (entry.findtext("pubDate") or "").strip()
            description = strip_html(entry.findtext("description") or "")
            pub_iso = to_iso(pub_date)
            if pub_iso and (latest_pub is None or pub_iso > latest_pub):
                latest_pub = pub_iso
            items.append(
                make_item(
                    self.source_id,
                    stable_id(guid),
                    category=self.spec.category,
                    kind="product_warning",
                    title=title or "Produktwarnung",
                    summary=description,
                    region="Deutschland",
                    severity="moderate",
                    starts_at=pub_date,
                    updated_at=pub_date,
                    url=link or PAGE_URL,
                    raw={"guid": guid, "pubDate": pub_date},
                )
            )
        items = dedupe_items(items)
        if not items:
            raise RuntimeError("Lebensmittelwarnung-RSS enthielt keine Meldungen")
        summary = {
            "warnings": len(items),
            "latest_at": latest_pub,
            "feed_title": (channel.findtext("title") or "").strip(),
        }
        return FetchResult(summary=summary, items=items, data={"latest_at": latest_pub})
