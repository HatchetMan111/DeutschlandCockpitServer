"""API-Key-Verwaltung: Validierung, Maskierung und Hinweise für die UI."""

from __future__ import annotations

from typing import Any

from .catalog import SourceSpec

MIN_KEY_LENGTH = 4
MAX_KEY_LENGTH = 2048

_BA_HELP = (
    "Zugang der Bundesagentur für Arbeit (Developer-Portal). "
    "Client-ID und Client-Secret mit ':' trennen oder den fertigen API-Key eintragen."
)

KEY_GUIDANCE: dict[str, dict[str, str]] = {
    "destatis": {
        "label": "GENESIS-Zugang",
        "placeholder": "Benutzername:Passwort oder API-Token",
        "help": "Zugangsdaten für die GENESIS-Online-API des Statistischen Bundesamts. Benutzername und Passwort mit ':' trennen.",
    },
    "dip-bundestag": {
        "label": "DIP-API-Key",
        "placeholder": "API-Key aus dem DIP-Portal",
        "help": "API-Key für search.dip.bundestag.de. Der Key wird als Authorization-Header bzw. apikey-Parameter verwendet.",
    },
    "bundestag": {
        "label": "Bundestag API-Key",
        "placeholder": "API-Key / Client-Zugang",
        "help": "API-Key für die Bundestag-Schnittstelle, falls der gewählte Endpunkt einen Schlüssel verlangt.",
    },
    "jobsuche": {
        "label": "Jobsuche API-Key / OAuth-Client",
        "placeholder": "Client-ID:ClientSecret oder API-Key",
        "help": _BA_HELP,
    },
}

for _source_id, _name in {
    "ausbildungssuche": "Ausbildungssuche",
    "berufssprachkurssuche": "Berufssprachkurssuche",
    "bewerberboerse": "Bewerberbörse",
    "coachingangebote": "Coachingangebote",
    "entgeltatlas": "Entgeltatlas",
    "studiensuche": "Studiensuche",
    "weiterbildungssuche": "Weiterbildungssuche",
}.items():
    KEY_GUIDANCE[_source_id] = {
        "label": f"{_name} API-Key / OAuth-Client",
        "placeholder": "Client-ID:ClientSecret oder API-Key",
        "help": _BA_HELP,
    }

DEFAULT_GUIDANCE = {
    "label": "API-Key / Zugangsdaten",
    "placeholder": "API-Key oder Token",
    "help": "API-Key für diese Quelle hinterlegen.",
}


class KeyValidationError(ValueError):
    """Ungültige Key-Eingabe."""


def is_key_source(spec: SourceSpec) -> bool:
    return spec.auth == "api_key" or spec.kind == "key_required"


def key_guidance(source_id: str) -> dict[str, str]:
    return KEY_GUIDANCE.get(source_id, DEFAULT_GUIDANCE)


def normalize_secret(raw: Any) -> str:
    if not isinstance(raw, str):
        raise KeyValidationError("API-Key muss ein Text sein.")
    secret = raw.strip()
    if not secret:
        raise KeyValidationError("API-Key darf nicht leer sein.")
    if len(secret) < MIN_KEY_LENGTH:
        raise KeyValidationError(f"API-Key ist zu kurz (mindestens {MIN_KEY_LENGTH} Zeichen).")
    if len(secret) > MAX_KEY_LENGTH:
        raise KeyValidationError(f"API-Key ist zu lang (maximal {MAX_KEY_LENGTH} Zeichen).")
    if any(ord(char) < 32 or ord(char) == 127 for char in secret):
        raise KeyValidationError("API-Key enthält ungültige Steuerzeichen.")
    return secret


def mask_secret(secret: str | None) -> str | None:
    if not secret:
        return None
    if len(secret) <= 4:
        return "••••"
    return "••••••••" + secret[-4:]
