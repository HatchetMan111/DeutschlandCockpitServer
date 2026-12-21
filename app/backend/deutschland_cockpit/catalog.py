"""Lädt und validiert den Quellenkatalog (sources.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ALLOWED_KINDS = {"live", "lookup", "dataset", "key_required", "unavailable"}
ALLOWED_AUTH = {"none", "api_key", "registration", "unknown", "n/a"}


@dataclass(frozen=True)
class SourceSpec:
    id: str
    name: str
    category: str
    kind: str
    auth: str
    description: str
    publisher: str = ""
    docs_url: str = ""
    upstream_url: str = ""
    license: str = ""
    adapter: str = ""
    poll_seconds: int = 0
    enabled: bool = False
    notes: str = ""

    @property
    def is_live(self) -> bool:
        return self.kind == "live"

    def to_public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "kind": self.kind,
            "auth": self.auth,
            "description": self.description,
            "publisher": self.publisher,
            "docs_url": self.docs_url,
            "upstream_url": self.upstream_url,
            "license": self.license,
            "adapter": self.adapter,
            "poll_seconds": self.poll_seconds,
            "enabled": self.enabled,
            "notes": self.notes,
            "is_live": self.is_live,
        }


class Catalog:
    def __init__(self, specs: list[SourceSpec], source_path: Path | None = None) -> None:
        self._specs = specs
        self._by_id = {spec.id: spec for spec in specs}
        if len(self._by_id) != len(specs):
            raise ValueError("Doppelte Quellen-ID im Katalog")
        self.source_path = source_path

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("sources"), list):
            raise ValueError("sources.yaml: Liste 'sources' fehlt")
        specs: list[SourceSpec] = []
        for entry in raw["sources"]:
            if not isinstance(entry, dict):
                raise ValueError("sources.yaml: Eintrag ist kein Objekt")
            missing = [key for key in ("id", "name", "category", "kind", "description") if not entry.get(key)]
            if missing:
                raise ValueError(f"sources.yaml: Pflichtfelder fehlen: {', '.join(missing)}")
            kind = str(entry["kind"])
            if kind not in ALLOWED_KINDS:
                raise ValueError(f"sources.yaml: Ungültiger kind '{kind}' bei {entry['id']}")
            auth = str(entry.get("auth", "none"))
            if auth not in ALLOWED_AUTH:
                raise ValueError(f"sources.yaml: Ungültige auth '{auth}' bei {entry['id']}")
            adapter = str(entry.get("adapter", "") or "")
            enabled = bool(entry.get("enabled", False))
            if kind == "live" and enabled and not adapter:
                raise ValueError(f"sources.yaml: Live-Quelle {entry['id']} braucht einen Adapter")
            specs.append(
                SourceSpec(
                    id=str(entry["id"]),
                    name=str(entry["name"]),
                    category=str(entry["category"]),
                    kind=kind,
                    auth=auth,
                    description=str(entry["description"]),
                    publisher=str(entry.get("publisher", "") or ""),
                    docs_url=str(entry.get("docs_url", "") or ""),
                    upstream_url=str(entry.get("upstream_url", "") or ""),
                    license=str(entry.get("license", "") or ""),
                    adapter=adapter,
                    poll_seconds=int(entry.get("poll_seconds", 0) or 0),
                    enabled=enabled,
                    notes=str(entry.get("notes", "") or ""),
                )
            )
        return cls(specs, source_path=Path(path))

    def all(self) -> list[SourceSpec]:
        return list(self._specs)

    def get(self, source_id: str) -> SourceSpec | None:
        return self._by_id.get(source_id)

    def live_sources(self) -> list[SourceSpec]:
        return [spec for spec in self._specs if spec.is_live and spec.enabled and spec.adapter]

    def counts(self) -> dict[str, int]:
        result = {kind: 0 for kind in sorted(ALLOWED_KINDS)}
        for spec in self._specs:
            result[spec.kind] += 1
        result["total"] = len(self._specs)
        result["live_enabled"] = len(self.live_sources())
        return result
