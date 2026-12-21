"""Normalisierte Datenmodelle für das Deutschland Cockpit."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITIES = ("info", "low", "moderate", "severe", "extreme")
SEVERITY_RANK = {name: index for index, name in enumerate(SEVERITIES)}

_SEVERITY_ALIASES = {
    "minor": "low",
    "moderate": "moderate",
    "severe": "severe",
    "extreme": "extreme",
    "unknown": "info",
    "none": "info",
}


def normalize_severity(value: Any, default: str = "info") -> str:
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in SEVERITY_RANK:
            return cleaned
        if cleaned in _SEVERITY_ALIASES:
            return _SEVERITY_ALIASES[cleaned]
    return default if default in SEVERITY_RANK else "info"


@dataclass
class FetchResult:
    """Ergebnis eines Adapter-Abrufs.

    summary: kompakte Kennzahlen für Karten und Übersicht (JSON-serialisierbar)
    items: normalisierte Meldungen/Messpunkte für Feed und Karte
    data: optionale Detaildaten (z. B. Zeitreihen) für die Quellenansicht
    """

    summary: dict[str, Any] = field(default_factory=dict)
    items: list[dict[str, Any]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
