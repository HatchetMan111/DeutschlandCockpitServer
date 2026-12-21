#!/usr/bin/env python3
"""Live-Bestandsaufnahme der im Katalog aktivierten Quellen.

Führt alle Live-Adapter einmal gegen die echten Upstream-APIs aus, ohne zu speichern.
Aufruf:
    python3 tools/probe_sources.py [--only nina,dwd] [--json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "app" / "backend"))

from deutschland_cockpit.adapters import get_adapter  # noqa: E402
from deutschland_cockpit.catalog import Catalog  # noqa: E402
from deutschland_cockpit.config import Settings  # noqa: E402
from deutschland_cockpit.service import make_client_factory  # noqa: E402


async def probe_one(spec, settings, client) -> dict:
    started = time.perf_counter()
    adapter_cls = get_adapter(spec.adapter)
    if adapter_cls is None:
        return {
            "id": spec.id,
            "ok": False,
            "duration_ms": 0,
            "items": 0,
            "summary": {},
            "error": f"Adapter '{spec.adapter}' nicht registriert",
        }
    try:
        result = await adapter_cls(spec, settings).fetch(client)
        return {
            "id": spec.id,
            "name": spec.name,
            "ok": True,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "items": len(result.items),
            "summary": result.summary,
            "data_keys": sorted(result.data.keys()),
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - Diagnosewerkzeug
        return {
            "id": spec.id,
            "name": spec.name,
            "ok": False,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "items": 0,
            "summary": {},
            "error": f"{type(exc).__name__}: {exc}",
        }


async def run(only: set[str] | None, as_json: bool) -> int:
    settings = Settings.from_env()
    catalog = Catalog.load(settings.catalog_path)
    specs = [
        spec
        for spec in catalog.live_sources()
        if not only or spec.id in only
    ]
    if not specs:
        print("Keine passenden Live-Quellen im Katalog.", file=sys.stderr)
        return 2
    factory = make_client_factory(settings)
    results = []
    async with factory() as client:
        for spec in specs:
            result = await probe_one(spec, settings, client)
            results.append(result)
            if not as_json:
                icon = "OK  " if result["ok"] else "FAIL"
                print(
                    f"[{icon}] {spec.id:<22} {result['duration_ms']:>6} ms  "
                    f"{result['items']:>5} Einträge  {result['error'] or ''}".rstrip()
                )
                if result["ok"]:
                    print(f"       summary: {json.dumps(result['summary'], ensure_ascii=False)[:300]}")
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    failed = [result for result in results if not result["ok"]]
    if not as_json:
        print(f"\n{len(results) - len(failed)}/{len(results)} Quellen erfolgreich.")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Live-Probe der Deutschland-Cockpit-Quellen")
    parser.add_argument("--only", default="", help="Kommagetrennte Quellen-IDs")
    parser.add_argument("--json", action="store_true", help="JSON-Ausgabe")
    args = parser.parse_args()
    only = {part.strip() for part in args.only.split(",") if part.strip()} or None
    return asyncio.run(run(only, args.json))


if __name__ == "__main__":
    raise SystemExit(main())
