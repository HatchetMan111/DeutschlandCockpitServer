"""Adapter-Registry des Deutschland Cockpit."""

from __future__ import annotations

from .autobahn import AutobahnAdapter
from .base import BaseAdapter
from .dwd import DwdAdapter
from .feiertage import FeiertageAdapter
from .lebensmittelwarnung import LebensmittelwarnungAdapter
from .nina import NinaAdapter
from .pegel import PegelAdapter
from .smard import SmardAdapter
from .strahlenschutz import StrahlenschutzAdapter
from .tagesschau import TagesschauAdapter
from .travelwarning import TravelwarningAdapter

ADAPTERS: dict[str, type[BaseAdapter]] = {
    "nina": NinaAdapter,
    "dwd": DwdAdapter,
    "autobahn": AutobahnAdapter,
    "smard": SmardAdapter,
    "pegel": PegelAdapter,
    "lebensmittelwarnung": LebensmittelwarnungAdapter,
    "strahlenschutz": StrahlenschutzAdapter,
    "travelwarning": TravelwarningAdapter,
    "tagesschau": TagesschauAdapter,
    "feiertage": FeiertageAdapter,
}


def get_adapter(name: str) -> type[BaseAdapter] | None:
    return ADAPTERS.get(name)
