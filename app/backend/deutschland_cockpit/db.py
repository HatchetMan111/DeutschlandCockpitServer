"""SQLite-Speicher für Quellenstatus, Snapshots und normalisierte Meldungen."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .adapters.base import iso_now
from .models import SEVERITY_RANK

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_status (
    source_id TEXT PRIMARY KEY,
    last_run_at TEXT,
    last_success_at TEXT,
    last_error TEXT,
    last_duration_ms INTEGER,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    item_count INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT,
    next_run_at TEXT
);

CREATE TABLE IF NOT EXISTS source_snapshots (
    source_id TEXT PRIMARY KEY,
    fetched_at TEXT NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}',
    data_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS snapshot_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    summary_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_snapshot_history_source ON snapshot_history(source_id, id DESC);

CREATE TABLE IF NOT EXISTS source_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    success INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    item_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_source_runs_source ON source_runs(source_id, id DESC);

CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    external_id TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT 'Deutschland',
    lat REAL,
    lon REAL,
    severity TEXT NOT NULL DEFAULT 'info',
    starts_at TEXT,
    ends_at TEXT,
    updated_at TEXT,
    url TEXT,
    routine INTEGER NOT NULL DEFAULT 0,
    raw_json TEXT NOT NULL DEFAULT '{}',
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_source ON items(source_id);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_severity ON items(severity);
CREATE INDEX IF NOT EXISTS idx_items_starts ON items(starts_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_routine ON items(routine);

CREATE TABLE IF NOT EXISTS api_keys (
    source_id TEXT PRIMARY KEY,
    secret TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

_SORT_SEVERITY_SQL = """CASE severity
    WHEN 'extreme' THEN 4 WHEN 'severe' THEN 3 WHEN 'moderate' THEN 2
    WHEN 'low' THEN 1 ELSE 0 END"""

_ITEM_COLUMNS = (
    "id, source_id, external_id, category, kind, title, summary, region, lat, lon, "
    "severity, starts_at, ends_at, updated_at, url, routine, fetched_at"
)


def _json(value: Any) -> str:
    return json.dumps(value if value is not None else {}, ensure_ascii=False, default=str)


def _loads(value: Any, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _escape_like(value: str) -> str:
    """Maskiert LIKE-Wildcards, damit Suchbegriffe wörtlich gesucht werden."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=20000")
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn
        finally:
            conn.close()

    def _secure_files(self) -> None:
        # Die DB enthält ggf. API-Keys → nur für den Service-User lesbar.
        for candidate in (self.path, Path(f"{self.path}-wal"), Path(f"{self.path}-shm")):
            if candidate.exists():
                try:
                    candidate.chmod(0o600)
                except OSError:
                    pass

    def init_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            conn.commit()
        self._secure_files()

    # ── API-Keys ─────────────────────────────────────────────────────────────
    def set_api_key(self, source_id: str, secret: str) -> str:
        updated_at = iso_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO api_keys (source_id, secret, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    secret = excluded.secret,
                    updated_at = excluded.updated_at
                """,
                (source_id, secret, updated_at),
            )
            conn.commit()
            self._secure_files()
        return updated_at

    def delete_api_key(self, source_id: str) -> bool:
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM api_keys WHERE source_id = ?", (source_id,))
            conn.commit()
            self._secure_files()
            return cursor.rowcount > 0

    def get_api_key(self, source_id: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT secret FROM api_keys WHERE source_id = ?", (source_id,)
            ).fetchone()
        return row["secret"] if row else None

    def list_api_keys(self) -> dict[str, dict[str, str]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT source_id, secret, updated_at FROM api_keys"
            ).fetchall()
        return {
            row["source_id"]: {"secret": row["secret"], "updated_at": row["updated_at"]}
            for row in rows
        }

    # ── Status / Runs ────────────────────────────────────────────────────────
    def get_status(self, source_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM source_status WHERE source_id = ?", (source_id,)).fetchone()
        return dict(row) if row else None

    def get_all_statuses(self) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM source_status").fetchall()
        return {row["source_id"]: dict(row) for row in rows}

    def set_next_run(self, source_id: str, next_run_at: str | None) -> None:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT source_id FROM source_status WHERE source_id = ?", (source_id,)
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE source_status SET next_run_at = ? WHERE source_id = ?",
                    (next_run_at, source_id),
                )
            else:
                conn.execute(
                    "INSERT INTO source_status (source_id, next_run_at) VALUES (?, ?)",
                    (source_id, next_run_at),
                )
            conn.commit()

    def store_success(
        self,
        source_id: str,
        *,
        fetched_at: str,
        summary: dict[str, Any],
        data: dict[str, Any],
        items: list[dict[str, Any]],
        started_at: str,
        duration_ms: int,
    ) -> None:
        finished_at = iso_now()
        summary_json = _json(summary)
        data_json = _json(data)
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO source_status (
                    source_id, last_run_at, last_success_at, last_error, last_duration_ms,
                    consecutive_failures, item_count, fetched_at
                ) VALUES (?, ?, ?, NULL, ?, 0, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    last_run_at = excluded.last_run_at,
                    last_success_at = excluded.last_success_at,
                    last_error = NULL,
                    last_duration_ms = excluded.last_duration_ms,
                    consecutive_failures = 0,
                    item_count = excluded.item_count,
                    fetched_at = excluded.fetched_at
                """,
                (source_id, finished_at, fetched_at, duration_ms, len(items), fetched_at),
            )
            conn.execute(
                """
                INSERT INTO source_snapshots (source_id, fetched_at, summary_json, data_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    fetched_at = excluded.fetched_at,
                    summary_json = excluded.summary_json,
                    data_json = excluded.data_json
                """,
                (source_id, fetched_at, summary_json, data_json),
            )
            conn.execute(
                "INSERT INTO snapshot_history (source_id, fetched_at, summary_json) VALUES (?, ?, ?)",
                (source_id, fetched_at, summary_json),
            )
            conn.execute(
                """
                DELETE FROM snapshot_history
                WHERE source_id = ? AND id NOT IN (
                    SELECT id FROM snapshot_history WHERE source_id = ? ORDER BY id DESC LIMIT 48
                )
                """,
                (source_id, source_id),
            )
            conn.execute("DELETE FROM items WHERE source_id = ?", (source_id,))
            conn.executemany(
                """
                INSERT OR REPLACE INTO items (
                    id, source_id, external_id, category, kind, title, summary, region,
                    lat, lon, severity, starts_at, ends_at, updated_at, url, routine, raw_json, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        item["id"],
                        source_id,
                        item.get("external_id", ""),
                        item.get("category", ""),
                        item.get("kind", ""),
                        item.get("title", ""),
                        item.get("summary", ""),
                        item.get("region", "Deutschland"),
                        item.get("lat"),
                        item.get("lon"),
                        item.get("severity", "info"),
                        item.get("starts_at"),
                        item.get("ends_at"),
                        item.get("updated_at") or fetched_at,
                        item.get("url"),
                        1 if item.get("routine") else 0,
                        _json(item.get("raw") or {}),
                        fetched_at,
                    )
                    for item in items
                ],
            )
            conn.execute(
                """
                INSERT INTO source_runs (source_id, started_at, finished_at, success, duration_ms, error, item_count)
                VALUES (?, ?, ?, 1, ?, NULL, ?)
                """,
                (source_id, started_at, finished_at, duration_ms, len(items)),
            )
            conn.execute(
                """
                DELETE FROM source_runs
                WHERE source_id = ? AND id NOT IN (
                    SELECT id FROM source_runs WHERE source_id = ? ORDER BY id DESC LIMIT 50
                )
                """,
                (source_id, source_id),
            )
            conn.commit()

    def store_failure(
        self,
        source_id: str,
        *,
        error: str,
        started_at: str,
        duration_ms: int,
    ) -> None:
        finished_at = iso_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                INSERT INTO source_status (
                    source_id, last_run_at, last_error, last_duration_ms, consecutive_failures
                ) VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(source_id) DO UPDATE SET
                    last_run_at = excluded.last_run_at,
                    last_error = excluded.last_error,
                    last_duration_ms = excluded.last_duration_ms,
                    consecutive_failures = source_status.consecutive_failures + 1
                """,
                (source_id, finished_at, error[:1000], duration_ms),
            )
            conn.execute(
                """
                INSERT INTO source_runs (source_id, started_at, finished_at, success, duration_ms, error, item_count)
                VALUES (?, ?, ?, 0, ?, ?, 0)
                """,
                (source_id, started_at, finished_at, duration_ms, error[:1000]),
            )
            conn.execute(
                """
                DELETE FROM source_runs
                WHERE source_id = ? AND id NOT IN (
                    SELECT id FROM source_runs WHERE source_id = ? ORDER BY id DESC LIMIT 50
                )
                """,
                (source_id, source_id),
            )
            conn.commit()

    def get_recent_runs(self, source_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM source_runs WHERE source_id = ? ORDER BY id DESC LIMIT ?",
                (source_id, max(1, min(limit, 100))),
            ).fetchall()
        return [dict(row) for row in rows]

    # ── Snapshots ────────────────────────────────────────────────────────────
    def get_snapshot(self, source_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT source_id, fetched_at, summary_json, data_json FROM source_snapshots WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "source_id": row["source_id"],
            "fetched_at": row["fetched_at"],
            "summary": _loads(row["summary_json"], {}),
            "data": _loads(row["data_json"], {}),
        }

    # ── Items ────────────────────────────────────────────────────────────────
    def _where_items(
        self,
        *,
        source: str | None = None,
        category: str | None = None,
        state: str | None = None,
        severity: str | None = None,
        kind: str | None = None,
        q: str | None = None,
        routine: int | None = None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if source:
            clauses.append("source_id = ?")
            params.append(source)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if state:
            escaped_state = _escape_like(state)
            clauses.append("(region = ? OR region LIKE ? ESCAPE '\\')")
            params.extend([state, f"%{escaped_state}%"])
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if routine is not None:
            clauses.append("routine = ?")
            params.append(1 if routine else 0)
        if q:
            clauses.append(
                "(title COLLATE NOCASE LIKE ? ESCAPE '\\' "
                "OR summary COLLATE NOCASE LIKE ? ESCAPE '\\' "
                "OR region COLLATE NOCASE LIKE ? ESCAPE '\\' "
                "OR source_id COLLATE NOCASE LIKE ? ESCAPE '\\')"
            )
            like = f"%{_escape_like(q)}%"
            params.extend([like, like, like, like])
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return where, params

    def list_items(
        self,
        *,
        source: str | None = None,
        category: str | None = None,
        state: str | None = None,
        severity: str | None = None,
        kind: str | None = None,
        q: str | None = None,
        routine: int | None = 0,
        limit: int = 100,
        offset: int = 0,
        sort: str = "severity",
    ) -> dict[str, Any]:
        where, params = self._where_items(
            source=source, category=category, state=state, severity=severity, kind=kind, q=q, routine=routine
        )
        if sort == "recent":
            order = "COALESCE(starts_at, updated_at, fetched_at) DESC, title COLLATE NOCASE ASC"
        else:
            order = f"{_SORT_SEVERITY_SQL} DESC, COALESCE(starts_at, updated_at, fetched_at) DESC, title COLLATE NOCASE ASC"
        with self.connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) AS n FROM items {where}", params).fetchone()["n"]
            rows = conn.execute(
                f"SELECT {_ITEM_COLUMNS} FROM items {where} ORDER BY {order} LIMIT ? OFFSET ?",
                [*params, max(1, min(limit, 500)), max(0, offset)],
            ).fetchall()
        return {"items": [dict(row) for row in rows], "total": total, "limit": limit, "offset": offset}

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["raw"] = _loads(item.pop("raw_json", "{}"), {})
        return item

    def get_top_items(self, source_id: str, limit: int = 3, routine: int = 0) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT {_ITEM_COLUMNS} FROM items
                WHERE source_id = ? AND routine = ?
                ORDER BY {_SORT_SEVERITY_SQL} DESC, COALESCE(starts_at, updated_at, fetched_at) DESC
                LIMIT ?
                """,
                (source_id, routine, max(1, min(limit, 20))),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_map_items(self, source_ids: list[str] | None = None, limit: int = 6000) -> list[dict[str, Any]]:
        clauses = ["lat IS NOT NULL", "lon IS NOT NULL"]
        params: list[Any] = []
        if source_ids:
            placeholders = ",".join("?" for _ in source_ids)
            clauses.append(f"source_id IN ({placeholders})")
            params.extend(source_ids)
        where = " AND ".join(clauses)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT id, source_id, category, kind, title, summary, region, lat, lon,
                       severity, starts_at, ends_at, url, routine
                FROM items WHERE {where}
                ORDER BY {_SORT_SEVERITY_SQL} DESC, COALESCE(starts_at, updated_at, fetched_at) DESC
                LIMIT ?
                """,
                [*params, max(1, min(limit, 10000))],
            ).fetchall()
        return [dict(row) for row in rows]

    def get_item_counts(self) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute("SELECT source_id, COUNT(*) AS n FROM items GROUP BY source_id").fetchall()
        return {row["source_id"]: row["n"] for row in rows}

    def get_feed_item_count(self, source_id: str) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM items WHERE source_id = ? AND routine = 0", (source_id,)
            ).fetchone()
        return int(row["n"] or 0)

    def get_totals(self) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS items,
                       SUM(CASE WHEN routine = 0 THEN 1 ELSE 0 END) AS feed_items,
                       COUNT(DISTINCT source_id) AS sources_with_items
                FROM items
                """
            ).fetchone()
            last_row = conn.execute("SELECT MAX(fetched_at) AS last_fetch FROM source_snapshots").fetchone()
        return {
            "items": row["items"] or 0,
            "feed_items": row["feed_items"] or 0,
            "sources_with_items": row["sources_with_items"] or 0,
            "last_fetch_at": last_row["last_fetch"] if last_row else None,
        }


def severity_rank(value: str) -> int:
    return SEVERITY_RANK.get(value, 0)
