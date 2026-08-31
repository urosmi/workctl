"""``work diff`` / ``work ack`` — what changed since you last looked (spec §12).

The index is derived, so this is the easy half: replay the ``events`` table since
the last acknowledged timestamp. ``ack`` is always explicit and never implied by
``diff`` — glance at a change, forget it, and you must not lose it.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from . import index
from .render import id_sort_key


def ack_path(vault: Path) -> Path:
    return vault / ".state" / "ack.json"


def read_ack(vault: Path) -> str | None:
    p = ack_path(vault)
    if not p.is_file():
        return None
    return json.loads(p.read_text()).get("acked")


def write_ack(vault: Path, ts: str) -> None:
    p = ack_path(vault)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"acked": ts}, indent=2) + "\n")


_PLAIN = {
    "created": "created",
    "deleted": "disappeared from file",
    "undeleted": "reappeared",
    "archived": "archived",
}
_SIGIL = {"person": "@", "tag": "+", "needs": "needs:"}


def _render_event(row) -> str:
    field, old, new = row["field"], row["old"], row["new"]
    if field in _PLAIN:
        return _PLAIN[field]
    if field == "moved":
        return f"moved: {old} → {new}"
    if field[-1] in "+-":
        kind, sign = field[:-1], field[-1]
        verb = "added" if sign == "+" else "removed"
        val = new if sign == "+" else old
        return f"{verb} {_SIGIL.get(kind, kind + ':')}{val}"
    return f"{field}: {old or '∅'} → {new or '∅'}"


def diff(vault: Path) -> str:
    if not index.db_path(vault).is_file():
        return "No index yet. Run `work scan` first."
    acked = read_ack(vault)

    conn = index.connect(vault)
    try:
        if acked:
            rows = conn.execute(
                "SELECT ts, task_id, field, old, new FROM events WHERE ts > ? ORDER BY ts", (acked,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT ts, task_id, field, old, new FROM events ORDER BY ts"
            ).fetchall()
        titles = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM tasks")}
    finally:
        conn.close()

    if not rows:
        base = f"since {acked}" if acked else "ever"
        return f"no changes {base}."

    by_task: dict[str, list] = {}
    latest = acked or ""
    for r in rows:
        by_task.setdefault(r["task_id"], []).append(r)
        latest = max(latest, r["ts"])

    out: list[str] = []
    if not acked:
        out.append("(no ack yet — showing all history; `work ack` sets the baseline)")
        out.append("")
    for tid in sorted(by_task, key=id_sort_key):
        title = titles.get(tid, "?")
        out.append(f"{tid}  {title}")
        for r in by_task[tid]:
            out.append(f"    {_render_event(r)}")
    out.append("")
    out.append(f"{len(rows)} event(s) across {len(by_task)} task(s); latest {latest}")
    out.append("run `work ack` to mark these seen")
    return "\n".join(out)


def ack(vault: Path) -> str:
    if not index.db_path(vault).is_file():
        return "No index yet. Run `work scan` first."
    conn = index.connect(vault)
    try:
        row = conn.execute("SELECT MAX(ts) m FROM events").fetchone()
    finally:
        conn.close()
    ts = row["m"] or datetime.now(UTC).isoformat(timespec="microseconds")
    write_ack(vault, ts)
    return f"acked through {ts}"
