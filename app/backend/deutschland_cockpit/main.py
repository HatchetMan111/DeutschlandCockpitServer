"""FastAPI-Anwendung des Deutschland Cockpit."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from .catalog import Catalog, SourceSpec
from .config import VERSION, Settings
from .db import Database
from .models import SEVERITIES, SEVERITY_RANK
from .scheduler import (
    EventBus,
    RefreshBusy,
    RefreshCooldown,
    Scheduler,
    SourceNotFound,
    SourceNotLive,
)
from .service import ClientFactory, make_client_factory

logger = logging.getLogger("deutschland_cockpit")

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https://*.tile.openstreetmap.org https://tile.openstreetmap.org; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        raw = str(value).strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _live_view(
    spec: SourceSpec,
    db: Database,
    status: dict[str, Any] | None,
    settings: Settings,
    now: datetime,
    *,
    include_top: bool = False,
) -> dict[str, Any]:
    snapshot = db.get_snapshot(spec.id)
    summary = snapshot["summary"] if snapshot else {}
    interval = max(30, int(spec.poll_seconds or 300))
    stale_after = settings.stale_after_seconds or max(3 * interval, interval + 120)
    view: dict[str, Any] = {
        "id": spec.id,
        "name": spec.name,
        "category": spec.category,
        "kind": spec.kind,
        "description": spec.description,
        "publisher": spec.publisher,
        "license": spec.license,
        "docs_url": spec.docs_url,
        "upstream_url": spec.upstream_url,
        "poll_seconds": spec.poll_seconds,
        "status": "pending",
        "last_run_at": None,
        "last_success_at": None,
        "last_error": None,
        "last_duration_ms": None,
        "consecutive_failures": 0,
        "item_count": 0,
        "feed_item_count": 0,
        "next_run_at": None,
        "fetched_at": snapshot["fetched_at"] if snapshot else None,
        "age_seconds": None,
        "stale_after_seconds": stale_after,
        "summary": summary,
        "top_items": [],
    }
    if status is None:
        return view

    last_success = _parse_dt(status.get("last_success_at"))
    age = max(0, int((now - last_success).total_seconds())) if last_success else None
    has_error = bool(status.get("last_error"))
    if status.get("last_run_at") is None:
        state = "pending"
    elif has_error and last_success is None:
        state = "failing"
    elif has_error:
        state = "stale"
    elif age is not None and age > stale_after:
        state = "stale"
    elif last_success is None:
        state = "pending"
    else:
        state = "ok"

    view.update(
        {
            "status": state,
            "last_run_at": status.get("last_run_at"),
            "last_success_at": status.get("last_success_at"),
            "last_error": status.get("last_error"),
            "last_duration_ms": status.get("last_duration_ms"),
            "consecutive_failures": int(status.get("consecutive_failures") or 0),
            "item_count": int(status.get("item_count") or 0),
            "feed_item_count": db.get_feed_item_count(spec.id),
            "next_run_at": status.get("next_run_at"),
            "age_seconds": age,
        }
    )
    if include_top and int(status.get("item_count") or 0) > 0:
        view["top_items"] = db.get_top_items(spec.id, limit=3, routine=0)
    return view


def _catalog_entry(
    spec: SourceSpec,
    db: Database,
    statuses: dict[str, dict[str, Any]],
    settings: Settings,
    now: datetime,
) -> dict[str, Any]:
    entry = spec.to_public()
    if spec.is_live:
        view = _live_view(spec, db, statuses.get(spec.id), settings, now, include_top=False)
        for key in (
            "status",
            "last_run_at",
            "last_success_at",
            "last_error",
            "last_duration_ms",
            "consecutive_failures",
            "item_count",
            "feed_item_count",
            "next_run_at",
            "fetched_at",
            "age_seconds",
            "stale_after_seconds",
            "summary",
        ):
            entry[key] = view[key]
    else:
        entry.update(
            {
                "status": "catalog_only",
                "last_run_at": None,
                "last_success_at": None,
                "last_error": None,
                "last_duration_ms": None,
                "consecutive_failures": 0,
                "item_count": 0,
                "feed_item_count": 0,
                "next_run_at": None,
                "fetched_at": None,
                "age_seconds": None,
                "stale_after_seconds": None,
                "summary": {},
            }
        )
    return entry


def create_app(
    settings: Settings | None = None,
    client_factory: ClientFactory | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    catalog = Catalog.load(settings.catalog_path)
    db = Database(settings.db_path)
    bus = EventBus()
    factory = client_factory or make_client_factory(settings)
    scheduler = Scheduler(catalog, settings, db, factory, bus)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_schema()
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    app = FastAPI(
        title="Deutschland Cockpit",
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.catalog = catalog
    app.state.db = db
    app.state.bus = bus
    app.state.scheduler = scheduler

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        response.headers.setdefault("Content-Security-Policy", CSP)
        return response

    # ── Health ───────────────────────────────────────────────────────────────
    def health_payload() -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        statuses = db.get_all_statuses()
        live_specs = catalog.live_sources()
        states = {"ok": 0, "stale": 0, "failing": 0, "pending": 0}
        for spec in live_specs:
            view = _live_view(spec, db, statuses.get(spec.id), settings, now)
            states[view["status"]] = states.get(view["status"], 0) + 1
        return {
            "status": "ok",
            "version": VERSION,
            "time": now.isoformat(timespec="seconds"),
            "sources": {
                "live": len(live_specs),
                "ok": states["ok"],
                "stale": states["stale"],
                "failing": states["failing"],
                "pending": states["pending"],
                "catalog_total": len(catalog.all()),
            },
        }

    @app.get("/health")
    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        try:
            return health_payload()
        except Exception as exc:  # Health soll immer eine Diagnose liefern
            logger.exception("Healthcheck fehlgeschlagen")
            return {"status": "degraded", "version": VERSION, "error": f"{type(exc).__name__}: {exc}"}

    # ── Overview ─────────────────────────────────────────────────────────────
    @app.get("/api/overview")
    async def overview(request: Request) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        statuses = db.get_all_statuses()
        live_specs = catalog.live_sources()
        sources: list[dict[str, Any]] = []
        states = {"ok": 0, "stale": 0, "failing": 0, "pending": 0}
        for spec in live_specs:
            view = _live_view(spec, db, statuses.get(spec.id), settings, now, include_top=True)
            states[view["status"]] = states.get(view["status"], 0) + 1
            sources.append(view)
        return {
            "generated_at": now.isoformat(timespec="seconds"),
            "version": VERSION,
            "catalog": catalog.counts(),
            "live": {
                "total": len(live_specs),
                "ok": states["ok"],
                "stale": states["stale"],
                "failing": states["failing"],
                "pending": states["pending"],
            },
            "totals": db.get_totals(),
            "sources": sources,
        }

    # ── Catalog ──────────────────────────────────────────────────────────────
    @app.get("/api/catalog")
    async def api_catalog(
        request: Request,
        kind: str | None = Query(default=None),
        category: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        statuses = db.get_all_statuses()
        entries = []
        query = (q or "").strip().lower()
        for spec in catalog.all():
            if kind and spec.kind != kind:
                continue
            if category and spec.category != category:
                continue
            if query:
                haystack = f"{spec.id} {spec.name} {spec.description} {spec.publisher} {spec.notes}".lower()
                if query not in haystack:
                    continue
            entries.append(_catalog_entry(spec, db, statuses, settings, now))
        categories = sorted({spec.category for spec in catalog.all()})
        return {
            "generated_at": now.isoformat(timespec="seconds"),
            "version": VERSION,
            "counts": catalog.counts(),
            "categories": categories,
            "sources": entries,
        }

    # ── Source details ───────────────────────────────────────────────────────
    @app.get("/api/sources/{source_id}")
    async def source_detail(source_id: str, request: Request) -> dict[str, Any]:
        spec = catalog.get(source_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Quelle '{source_id}' nicht gefunden")
        now = datetime.now(timezone.utc)
        snapshot = db.get_snapshot(source_id)
        status = db.get_status(source_id)
        runs = db.get_recent_runs(source_id, limit=20)
        view = _live_view(spec, db, status, settings, now, include_top=False) if spec.is_live else None
        return {
            "generated_at": now.isoformat(timespec="seconds"),
            "source": spec.to_public(),
            "status": view,
            "fetched_at": snapshot["fetched_at"] if snapshot else None,
            "summary": snapshot["summary"] if snapshot else {},
            "data": snapshot["data"] if snapshot else {},
            "runs": runs,
        }

    # ── Items ────────────────────────────────────────────────────────────────
    @app.get("/api/items")
    async def api_items(
        source: str | None = Query(default=None),
        category: str | None = Query(default=None),
        state: str | None = Query(default=None),
        severity: str | None = Query(default=None),
        kind: str | None = Query(default=None),
        q: str | None = Query(default=None),
        include_routine: bool = Query(default=False),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        sort: str = Query(default="severity"),
    ) -> dict[str, Any]:
        if severity and severity not in SEVERITY_RANK:
            raise HTTPException(status_code=400, detail=f"Ungültiger Schweregrad '{severity}'")
        if sort not in {"severity", "recent"}:
            sort = "severity"
        result = db.list_items(
            source=source,
            category=category,
            state=state,
            severity=severity,
            kind=kind,
            q=q,
            routine=None if include_routine else 0,
            limit=limit,
            offset=offset,
            sort=sort,
        )
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **result,
        }

    @app.get("/api/items/{item_id:path}")
    async def api_item(item_id: str) -> dict[str, Any]:
        item = db.get_item(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Meldung nicht gefunden")
        spec = catalog.get(item["source_id"])
        return {
            "item": item,
            "source": spec.to_public() if spec else None,
        }

    # ── Map ──────────────────────────────────────────────────────────────────
    @app.get("/api/map")
    async def api_map(
        sources: str | None = Query(default=None, description="Kommagetrennte Quellen-IDs"),
        limit: int = Query(default=6000, ge=1, le=10000),
    ) -> dict[str, Any]:
        source_ids: list[str] | None = None
        if sources:
            source_ids = [part.strip() for part in sources.split(",") if part.strip()]
            source_ids = [sid for sid in source_ids if catalog.get(sid) is not None]
            if not source_ids:
                source_ids = None
        items = db.get_map_items(source_ids=source_ids, limit=limit)
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "count": len(items),
            "items": items,
        }

    # ── Manual refresh ───────────────────────────────────────────────────────
    @app.post("/api/refresh/{source_id}")
    async def api_refresh(source_id: str) -> dict[str, Any]:
        try:
            outcome = await scheduler.refresh_now(source_id)
        except SourceNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SourceNotLive as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RefreshCooldown as exc:
            raise HTTPException(
                status_code=429,
                detail=str(exc),
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc
        except RefreshBusy as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:  # pragma: no cover - defensiver API-Rand
            logger.exception("Manueller Refresh fehlgeschlagen")
            raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
        return outcome.to_dict()

    # ── SSE ──────────────────────────────────────────────────────────────────
    @app.get("/api/stream")
    async def stream(request: Request) -> StreamingResponse:
        async def event_stream():
            queue = bus.subscribe()
            try:
                hello = {
                    "type": "hello",
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "version": VERSION,
                }
                yield f"event: hello\ndata: {json.dumps(hello, ensure_ascii=False)}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    event_type = str(event.get("type") or "update")
                    yield f"event: {event_type}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            except asyncio.CancelledError:
                raise
            finally:
                bus.unsubscribe(queue)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # ── SPA-Fallback ─────────────────────────────────────────────────────────
    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API-Route nicht gefunden")
        dist = settings.frontend_dist.resolve()
        if dist.is_dir():
            if full_path:
                candidate = (dist / full_path).resolve()
                try:
                    candidate.relative_to(dist)
                except ValueError:
                    raise HTTPException(status_code=404, detail="Nicht gefunden")
                if candidate.is_file():
                    return FileResponse(candidate)
            index = dist / "index.html"
            if index.is_file():
                return FileResponse(index)
        return JSONResponse(
            {
                "name": "Deutschland Cockpit",
                "version": VERSION,
                "message": "Frontend nicht gebaut. API ist unter /api/overview erreichbar.",
                "health": "/health",
            }
        )

    return app


logging.basicConfig(
    level=getattr(logging, os.environ.get("DC_LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = create_app()
