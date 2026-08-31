"""Read models for the dashboard, straight from the index (``dashboard-spec.md`` §6).

Reads only — no scan, no write. Mirrors the queries behind ``work status`` /
``work board`` / ``work stale`` so the dashboard and the terminal agree.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from .. import config as cfg
from .. import index as idx
from ..assist import _days_since, _entered_status_at
from ..parse import CANONICAL_STATUSES
from ..render import id_sort_key

STALE_DAYS = 14  # matches `work stale` default (spec §12)
_STALE_STATUSES = ("Doing", "Blocked")


class UnknownArea(KeyError):
    """Raised for an area name that is not in ``config.toml``."""


def _today() -> str:
    return date.today().isoformat()


def _repo_missing(area: cfg.Area) -> bool:
    return area.type == "repo" and not cfg.repo_root(area).is_dir()


def _meeting_slug(source_file: str) -> str | None:
    if not source_file.startswith("meetings/"):
        return None
    return Path(source_file).stem


def _child_map(conn, table: str, col: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in conn.execute(f"SELECT task_id, {col} FROM {table} ORDER BY {col}"):
        out.setdefault(r["task_id"], []).append(r[col])
    return out


def _stale_age(conn, row, today_unused=None) -> int | None:
    """Days idle for a Doing/Blocked task, or ``None`` when it is not stale."""
    if row["status"] not in _STALE_STATUSES:
        return None
    since = _entered_status_at(conn, row["id"], row["status"], row["first_seen"])
    age = _days_since(since)
    if age is None or age < STALE_DAYS:
        return None
    return age


def _card(conn, row, today: str, people: dict, tags: dict) -> dict:
    due = row["due"]
    slug = _meeting_slug(row["source_file"])
    return {
        "id": row["id"],
        "title": row["title"],
        "status": row["status"],
        "area": row["area"],
        "due": due,
        "overdue": bool(due and row["status"] != "Done" and due < today),
        "people": people.get(row["id"], []),
        "tags": tags.get(row["id"], []),
        "stale": _stale_age(conn, row),
        "from_meeting": slug,
        "source_file": row["source_file"],
        "note_path": row["note_path"],
        "body": row["body"],
    }


def overview(vault: Path) -> dict:
    """Every registered area (including zero-task ones) with its counts."""
    vc = cfg.load_config(vault)
    conn = idx.connect(vault)
    try:
        today = _today()
        counts: dict[str, dict[str, int]] = {
            a: {s: 0 for s in CANONICAL_STATUSES} for a in vc.areas
        }
        for r in conn.execute(
            "SELECT area, status, COUNT(*) c FROM tasks WHERE deleted_at IS NULL GROUP BY area, status"
        ):
            counts.setdefault(r["area"], {s: 0 for s in CANONICAL_STATUSES})
            if r["status"] in counts[r["area"]]:
                counts[r["area"]][r["status"]] = r["c"]

        overdue: dict[str, int] = {}
        for r in conn.execute(
            "SELECT area, COUNT(*) c FROM tasks "
            "WHERE deleted_at IS NULL AND status != 'Done' AND due IS NOT NULL AND due < ? "
            "GROUP BY area",
            (today,),
        ):
            overdue[r["area"]] = r["c"]

        stale_rows = conn.execute(
            "SELECT id, status, area, first_seen FROM tasks "
            "WHERE deleted_at IS NULL AND status IN ('Doing','Blocked')"
        ).fetchall()
        stale: dict[str, int] = {}
        for r in stale_rows:
            if _stale_age(conn, r) is not None:
                stale[r["area"]] = stale.get(r["area"], 0) + 1

        last_scan = conn.execute("SELECT MAX(last_scan) m FROM files").fetchone()["m"]
    finally:
        conn.close()

    areas = []
    for name, area in sorted(vc.areas.items()):
        areas.append(
            {
                "name": name,
                "type": area.type,
                "prefix": area.prefix,
                "repo_missing": _repo_missing(area),
                "counts": counts.get(name, {s: 0 for s in CANONICAL_STATUSES}),
                "overdue": overdue.get(name, 0),
                "stale": stale.get(name, 0),
            }
        )
    return {"areas": areas, "last_scan": last_scan}


def area_detail(vault: Path, name: str) -> dict:
    """The four kanban columns for one area, ID-sorted within each column."""
    vc = cfg.load_config(vault)
    if name not in vc.areas:
        raise UnknownArea(name)
    area = vc.areas[name]

    conn = idx.connect(vault)
    try:
        today = _today()
        rows = conn.execute(
            "SELECT * FROM tasks WHERE area=? AND deleted_at IS NULL", (name,)
        ).fetchall()
        people = _child_map(conn, "task_people", "person_id")
        tags = _child_map(conn, "task_tags", "tag")
        last_scan = conn.execute("SELECT MAX(last_scan) m FROM files").fetchone()["m"]

        columns: dict[str, list[dict]] = {s: [] for s in CANONICAL_STATUSES}
        for r in rows:
            card = _card(conn, r, today, people, tags)
            # Un-promoted meeting actions live in their note; the board shows
            # them in Todo with a `from:` badge until the first drag promotes
            # them (spec §6.2, issue 12).
            col = "Todo" if card["from_meeting"] else r["status"]
            columns.setdefault(col, []).append(card)
    finally:
        conn.close()

    for col in columns.values():
        col.sort(key=lambda c: id_sort_key(c["id"]))

    return {
        "area": name,
        "type": area.type,
        "prefix": area.prefix,
        "repo_missing": _repo_missing(area),
        "read_only": _repo_missing(area),
        "columns": columns,
        "last_scan": last_scan,
    }


def task_row(vault: Path, task_id: str) -> dict | None:
    """The indexed area / status / source for a task, or ``None``."""
    conn = idx.connect(vault)
    try:
        r = conn.execute(
            "SELECT id, area, status, source_file, due, title FROM tasks "
            "WHERE id=? AND deleted_at IS NULL",
            (task_id,),
        ).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def task_people_tags(vault: Path, task_id: str) -> tuple[list[str], list[str]]:
    conn = idx.connect(vault)
    try:
        ppl = [r["person_id"] for r in conn.execute(
            "SELECT person_id FROM task_people WHERE task_id=? ORDER BY person_id", (task_id,)
        )]
        tgs = [r["tag"] for r in conn.execute(
            "SELECT tag FROM task_tags WHERE task_id=? ORDER BY tag", (task_id,)
        )]
        return ppl, tgs
    finally:
        conn.close()
