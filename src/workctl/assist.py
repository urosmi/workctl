"""The assistant surface: ``work stale``, ``work who``, ``work prep`` (spec §9.2, §12).

All three read the index only. They never scan and never write.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from . import index
from .people import Resolver
from .render import id_sort_key

_STALE_STATUSES = ("Doing", "Blocked")


def _today() -> date:
    return date.today()


def _days_since(ts: str | None) -> int | None:
    if not ts:
        return None
    try:
        return (_today() - date.fromisoformat(ts[:10])).days
    except ValueError:
        return None


def _entered_status_at(conn, task_id: str, status: str, first_seen: str) -> str:
    r = conn.execute(
        "SELECT MAX(ts) t FROM events WHERE task_id=? AND field='status' AND new=?",
        (task_id, status),
    ).fetchone()
    if r and r["t"]:
        return r["t"]
    r = conn.execute(
        "SELECT MIN(ts) t FROM events WHERE task_id=? AND field='created'", (task_id,)
    ).fetchone()
    return (r["t"] if r and r["t"] else None) or first_seen


def stale(vault: Path, days: int = 14) -> str:
    if not index.db_path(vault).is_file():
        return "No index yet. Run `work scan` first."
    conn = index.connect(vault)
    try:
        rows = conn.execute(
            "SELECT id, title, status, area, first_seen FROM tasks "
            "WHERE deleted_at IS NULL AND status IN ('Doing','Blocked')"
        ).fetchall()
        names = {r["id"]: r["name"] or r["id"] for r in conn.execute("SELECT id, name FROM people")}
        blockers: dict[str, list[str]] = {}
        for r in conn.execute("SELECT task_id, person_id FROM task_people"):
            blockers.setdefault(r["task_id"], []).append(r["person_id"])

        hits = []
        for r in rows:
            since = _entered_status_at(conn, r["id"], r["status"], r["first_seen"])
            age = _days_since(since)
            if age is None or age < days:
                continue
            note = ""
            if r["status"] == "Blocked" and blockers.get(r["id"]):
                who = ", ".join(names.get(p, p) for p in blockers[r["id"]])
                note = f"  (blocked on {who} since {since[:10]})"
            hits.append((r, r["status"], age, note))
    finally:
        conn.close()

    if not hits:
        return f"nothing idle longer than {days} days."

    hits.sort(key=lambda h: -h[2])
    w = max(len(h[0]["id"]) for h in hits)
    lines = [f"Stale (idle > {days} days):", ""]
    for r, status, age, note in hits:
        lines.append(f"  {r['id']:<{w}}  {r['title']}  — {status} {age}d ({r['area']}){note}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# work who / work prep
# ---------------------------------------------------------------------------


def _interactions(conn, person_id: str, limit: int = 3) -> list[tuple[str, str]]:
    """Most recent (date, description) contacts: meetings + task events."""
    out: list[tuple[str, str]] = []
    for r in conn.execute(
        "SELECT m.date d, m.title t FROM meetings m JOIN meeting_people mp ON mp.path=m.path "
        "WHERE mp.person_id=? ORDER BY m.date DESC LIMIT ?",
        (person_id, limit),
    ):
        out.append((r["d"] or "?", f"meeting: {r['t']}"))
    for r in conn.execute(
        "SELECT e.ts ts, e.field f, e.new n, t.title ti FROM events e "
        "JOIN task_people tp ON tp.task_id=e.task_id JOIN tasks t ON t.id=e.task_id "
        "WHERE tp.person_id=? ORDER BY e.ts DESC LIMIT ?",
        (person_id, limit),
    ):
        out.append((r["ts"][:10], f"task {r['f']}: {r['ti']}"))
    out.sort(key=lambda x: x[0], reverse=True)
    return out[:limit]


def _person_tasks(conn, person_id: str) -> tuple[list, list]:
    rows = conn.execute(
        "SELECT t.id, t.title, t.status, t.area FROM tasks t "
        "JOIN task_people tp ON tp.task_id=t.id "
        "WHERE tp.person_id=? AND t.deleted_at IS NULL AND t.status != 'Done'",
        (person_id,),
    ).fetchall()
    waiting = sorted((r for r in rows if r["status"] == "Blocked"), key=lambda r: id_sort_key(r["id"]))
    mine = sorted((r for r in rows if r["status"] != "Blocked"), key=lambda r: id_sort_key(r["id"]))
    return waiting, mine


def _person_block(conn, person, resolver) -> list[str]:
    lines = [f"{person['name'] or person['id']}  ({person['id']})"]
    meta = "  ".join(
        f"{k}: {person[k]}" for k in ("org", "role", "relationship", "email") if person[k]
    )
    if meta:
        lines.append(f"  {meta}")
    last = resolver.last_contact(person["id"])
    lines.append(f"  last contact: {last.isoformat() if last else 'never'}")

    notes_path = person["notes_path"]
    if notes_path:
        lines.append(f"  notes: {notes_path}")

    interactions = _interactions(conn, person["id"])
    if interactions:
        lines.append("  recent:")
        lines += [f"    {d}  {desc}" for d, desc in interactions]

    waiting, mine = _person_tasks(conn, person["id"])
    if waiting:
        lines.append("  waiting on them:")
        lines += [f"    {r['id']}  {r['title']} ({r['area']})" for r in waiting]
    if mine:
        lines.append("  my plate, involves them:")
        lines += [f"    {r['id']}  {r['title']} [{r['status']}] ({r['area']})" for r in mine]
    return lines


def _resolve_or_none(conn, vault, name: str, *, interactive: bool):
    """Return a person row, or None after printing guidance."""
    resolver = Resolver(conn)
    res = resolver.resolve(name)
    if res.status == "ok":
        return conn.execute("SELECT * FROM people WHERE id=?", (res.person_id,)).fetchone()

    if res.status == "ambiguous":
        print(f"'{name}' is ambiguous:")
        for pid, days in res.candidates:
            seen = f"seen {days}d ago" if days is not None else "never seen"
            print(f"  {pid}  ({seen})")
        if interactive and sys.stdin.isatty():
            pick = input("which slug? (blank to abort) ").strip()
            if pick:
                row = conn.execute("SELECT * FROM people WHERE id=?", (pick,)).fetchone()
                if row:
                    return row
        else:
            print(f"→ work who {res.candidates[0][0]}")
        return None

    # unknown
    print(f"no person matches '{name}'.")
    if interactive and sys.stdin.isatty():
        if input(f"create people/{name}.md? [y/N] ").strip().lower() == "y":
            from .scaffold import person_add

            person_add(vault, name)
            print(f"created people/{name}.md — fill in the frontmatter, then `work scan`")
    else:
        print(f"→ work person add {name}")
    return None


def who(vault: Path, name: str, *, interactive: bool = True) -> int:
    if not index.db_path(vault).is_file():
        print("No index yet. Run `work scan` first.")
        return 1
    conn = index.connect(vault)
    try:
        person = _resolve_or_none(conn, vault, name, interactive=interactive)
        if person is None:
            return 1
        print("\n".join(_person_block(conn, person, Resolver(conn))))
    finally:
        conn.close()
    return 0


def prep(vault: Path, *, person: str | None = None, meeting: str | None = None) -> int:
    if not index.db_path(vault).is_file():
        print("No index yet. Run `work scan` first.")
        return 1
    conn = index.connect(vault)
    try:
        resolver = Resolver(conn)
        if person is not None:
            res = resolver.resolve(person)
            if res.status != "ok":
                print(f"could not resolve '{person}' ({res.status}); try `work who {person}`")
                return 1
            row = conn.execute("SELECT * FROM people WHERE id=?", (res.person_id,)).fetchone()
            print("\n".join(_person_block(conn, row, resolver)))
            print()
            _print_prior_meeting_actions(conn, res.person_id)
            return 0

        # meeting
        mrow = conn.execute(
            "SELECT path, date, title FROM meetings WHERE path LIKE ? OR path LIKE ?",
            (f"%{meeting}.md", f"%{meeting}%"),
        ).fetchone()
        if mrow is None:
            print(f"no meeting matches '{meeting}'")
            return 1
        print(f"{mrow['title']}  ({mrow['date']})  {mrow['path']}")
        att = [r["person_id"] for r in conn.execute(
            "SELECT person_id FROM meeting_people WHERE path=?", (mrow["path"],)
        )]
        for pid in att:
            prow = conn.execute("SELECT * FROM people WHERE id=?", (pid,)).fetchone()
            print()
            if prow:
                print("\n".join(f"  {line}" for line in _person_block(conn, prow, resolver)))
            else:
                print(f"  {pid}  (no person file)")
        open_actions = conn.execute(
            "SELECT id, title, status FROM tasks WHERE source_file=? AND deleted_at IS NULL AND status!='Done' "
            "ORDER BY id",
            (mrow["path"],),
        ).fetchall()
        if open_actions:
            print("\n  open actions from this note:")
            for r in open_actions:
                print(f"    {r['id']}  {r['title']} [{r['status']}]")
        return 0
    finally:
        conn.close()


def _print_prior_meeting_actions(conn, person_id: str) -> None:
    m = conn.execute(
        "SELECT m.path, m.date, m.title FROM meetings m JOIN meeting_people mp ON mp.path=m.path "
        "WHERE mp.person_id=? ORDER BY m.date DESC LIMIT 1",
        (person_id,),
    ).fetchone()
    if m is None:
        return
    rows = conn.execute(
        "SELECT id, title, status FROM tasks WHERE source_file=? AND deleted_at IS NULL AND status!='Done' "
        "ORDER BY id",
        (m["path"],),
    ).fetchall()
    print(f"unresolved actions from {m['title']} ({m['date']}):")
    if not rows:
        print("  (none)")
    for r in rows:
        print(f"  {r['id']}  {r['title']} [{r['status']}]")
