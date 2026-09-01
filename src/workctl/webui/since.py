"""The dashboard's "since last visit" cursor (``dashboard-spec.md`` §6.4, issue 15).

Its own cursor at ``.state/dashboard-seen.json``, completely independent of
``work ack`` / ``work diff`` — those stay the terminal's. Replays the ``events``
table exactly as ``work diff`` does, but filtered by this cursor. ``work rebuild``
drops ``events`` (core spec §17.1), so the strip resets cleanly after one; a
missing or empty table is not an error.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from .. import index as idx
from ..changes import _render_event
from ..render import id_sort_key


def seen_path(vault: Path) -> Path:
    return vault / ".state" / "dashboard-seen.json"


def read_cursor(vault: Path) -> str | None:
    p = seen_path(vault)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text()).get("seen")
    except (ValueError, OSError):
        return None


def write_cursor(vault: Path, ts: str) -> None:
    p = seen_path(vault)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"seen": ts}, indent=2) + "\n")


def _latest_event_ts(conn) -> str | None:
    try:
        row = conn.execute("SELECT MAX(ts) m FROM events").fetchone()
    except Exception:
        return None
    return row["m"] if row else None


def changes_since(vault: Path) -> dict:
    """Task changes since the dashboard cursor, grouped by task (spec §6.4)."""
    if not idx.db_path(vault).is_file():
        return {"cursor": None, "count": 0, "changes": []}

    cursor = read_cursor(vault)
    conn = idx.connect(vault)
    try:
        if cursor:
            rows = conn.execute(
                "SELECT ts, task_id, field, old, new FROM events WHERE ts > ? ORDER BY ts",
                (cursor,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT ts, task_id, field, old, new FROM events ORDER BY ts"
            ).fetchall()
        titles = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM tasks")}
        latest = _latest_event_ts(conn)
    finally:
        conn.close()

    by_task: dict[str, list[str]] = {}
    for r in rows:
        by_task.setdefault(r["task_id"], []).append(_render_event(r))

    changes = [
        {"task_id": tid, "title": titles.get(tid, "?"), "events": by_task[tid]}
        for tid in sorted(by_task, key=id_sort_key)
    ]
    return {"cursor": latest, "count": len(rows), "changes": changes}


def ack(vault: Path) -> str:
    """Advance the dashboard cursor to the latest event — and only that cursor."""
    ts = None
    if idx.db_path(vault).is_file():
        conn = idx.connect(vault)
        try:
            ts = _latest_event_ts(conn)
        finally:
            conn.close()
    ts = ts or datetime.now(UTC).isoformat(timespec="microseconds")
    write_cursor(vault, ts)
    return ts
