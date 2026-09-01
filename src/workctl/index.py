"""The SQLite index: schema, scan, rebuild (spec §10, §11).

Every row here is derived from the markdown files plus ``counters.toml``. The
database can be deleted at any time; ``rebuild`` reconstructs it. Because the
indexer only reads files and writes derived rows, a concurrent race resolves to
"one writer wins and both are correct".
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import config as cfg
from .config import Area
from .ids import IndexedTask, allocate, allocate_mixed, read_counters, resolve_collisions, write_counters
from .meetings import meetings_dir, parse_meeting
from .parse import ParseIssue, canonicalise_people, parse_tasks_file, reconstruct
from .people import Resolver, load_people, person_aliases

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()

_MUT_FIELDS = ("status", "title", "due", "done", "note_path")
_CHILD_SPECS = (
    ("task_tags", "tag", "tags", "tag"),
    ("task_people", "person_id", "people", "person"),
    ("deps", "needs_id", "needs", "needs"),
)


def _now() -> str:
    # Microsecond resolution: `work ack` stores the latest event ts and `work diff`
    # filters strictly after it, so two events in the same second must stay distinct.
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def db_path(vault: Path) -> Path:
    return vault / ".state" / "index.db"


def connect(vault: Path) -> sqlite3.Connection:
    db_path(vault).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path(vault))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Additive column adds for an index built by an older workctl.

    The index is disposable (spec §3), so this only spares an existing vault a
    ``work rebuild``; it never carries data.
    """
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(meetings)")}
    if "area" not in cols:
        conn.execute("ALTER TABLE meetings ADD COLUMN area TEXT")


@dataclass
class ScanReport:
    dry_run: bool = False
    scanned: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    minted: list[tuple[str, str]] = field(default_factory=list)
    written: list[str] = field(default_factory=list)
    write_deferred: list[str] = field(default_factory=list)
    tombstoned: list[str] = field(default_factory=list)
    events: int = 0
    issues: list[tuple[str, ParseIssue]] = field(default_factory=list)


def _relpath(vault: Path, path: Path) -> str:
    try:
        return str(path.relative_to(vault))
    except ValueError:
        return str(path)


def scan(vault: Path, area: str | None = None, dry_run: bool = False) -> ScanReport:
    conn = connect(vault)
    vc = cfg.load_config(vault)
    report = ScanReport(dry_run=dry_run)
    counters = read_counters(vault)
    if area is not None and area not in vc.areas:
        raise cfg.ConfigError(f"unknown area {area!r}")
    areas = [vc.areas[area]] if area else list(vc.areas.values())
    try:
        _sync_people(conn, vault, report, dry_run)
        resolver = Resolver(conn)
        for ar in areas:
            _scan_area(conn, vault, ar, counters, resolver, report, dry_run)
        if area is None:
            _scan_meetings(conn, vault, vc, counters, resolver, report, dry_run)
        if not dry_run:
            conn.commit()
    finally:
        conn.close()
    return report


def _slug_of(resolver: Resolver):
    def f(name: str) -> str | None:
        r = resolver.resolve(name)
        return r.person_id if r.status == "ok" else None

    return f


def _sync_people(conn, vault: Path, report, dry_run) -> None:
    """People rows and the alias table are derived: replace them wholesale each scan."""
    people, issues = load_people(vault)
    report.issues.extend(issues)
    if dry_run:
        return

    seen = {p.id for p in people}
    for p in people:
        conn.execute(
            "INSERT INTO people(id, name, org, role, relationship, email, notes_path) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, "
            "org=excluded.org, role=excluded.role, relationship=excluded.relationship, "
            "email=excluded.email, notes_path=excluded.notes_path",
            (p.id, p.name, p.org, p.role, p.relationship, p.email, p.notes_path),
        )
    stale = [(r["id"],) for r in conn.execute("SELECT id FROM people").fetchall() if r["id"] not in seen]
    conn.executemany("DELETE FROM people WHERE id=?", stale)

    conn.execute("DELETE FROM aliases")
    conn.executemany(
        "INSERT OR IGNORE INTO aliases(alias, person_id, weight) VALUES(?,?,?)",
        [(alias, p.id, w) for p in people for alias, w in person_aliases(p)],
    )


def rebuild(vault: Path) -> ScanReport:
    p = db_path(vault)
    for q in (p, p.with_name(p.name + "-wal"), p.with_name(p.name + "-shm")):
        if q.exists():
            q.unlink()
    return scan(vault)


def record_event(vault: Path, task_id: str, field_: str, old: str | None, new: str | None, src: str) -> None:
    """Append a single ``events`` row outside a scan (used by ``move`` and ``archive``)."""
    conn = connect(vault)
    try:
        conn.execute(
            "INSERT INTO events(ts, task_id, field, old, new, source_file) VALUES(?,?,?,?,?,?)",
            (_now(), task_id, field_, old, new, src),
        )
        conn.commit()
    finally:
        conn.close()


def mark_archived(vault: Path, task_ids: list[str]) -> None:
    """Tombstone rows with an ``archived`` marker and log an event each (spec §12, decision 1a).

    Distinct from a scan tombstone so ``work diff`` can tell "archived" from
    "disappeared from the file".
    """
    if not task_ids:
        return
    conn = connect(vault)
    now = _now()
    try:
        for tid in task_ids:
            row = conn.execute("SELECT area, deleted_at FROM tasks WHERE id=?", (tid,)).fetchone()
            if row is None or row["deleted_at"] is not None:
                continue
            conn.execute(
                "INSERT INTO events(ts, task_id, field, old, new, source_file) VALUES(?,?,?,?,?,?)",
                (now, tid, "archived", row["area"], None, None),
            )
            conn.execute("UPDATE tasks SET deleted_at=?, last_seen=? WHERE id=?", (now, now, tid))
        conn.commit()
    finally:
        conn.close()


def _scan_area(conn, vault, area: Area, counters, resolver, report, dry_run) -> None:
    path = cfg.tasks_path(vault, area)
    if area.type == "repo":
        root = cfg.repo_root(area)
        if not root.is_dir():
            report.issues.append(
                (area.name, ParseIssue("missing-repo", 0, f"repo {root} does not exist", "warning"))
            )
            return
        if not dry_run:
            cfg.ensure_work_gitignore(root)  # spec §11: before writing a repo tasks.md
    _scan_file(conn, vault, area, path, counters, resolver, report, dry_run)


def _known_ids(conn, prefix: str) -> dict[str, IndexedTask]:
    rows = conn.execute(
        "SELECT id, first_seen, source_file, line_no FROM tasks "
        "WHERE id LIKE ? AND deleted_at IS NULL",
        (prefix + "-%",),
    )
    return {r["id"]: IndexedTask(r["first_seen"], r["source_file"], r["line_no"]) for r in rows}


def _prefix_floor(conn, prefix: str) -> int:
    row = conn.execute(
        "SELECT MAX(CAST(substr(id, ?) AS INTEGER)) AS m FROM tasks WHERE id LIKE ?",
        (len(prefix) + 2, prefix + "-%"),
    ).fetchone()
    return row["m"] or 0


def _scan_file(conn, vault, area: Area, path: Path, counters, resolver, report, dry_run) -> None:
    rel = _relpath(vault, path)
    frow = conn.execute("SELECT mtime, size, sha FROM files WHERE path=?", (rel,)).fetchone()

    if not path.is_file():
        _tombstone_missing(conn, rel, set(), report, dry_run)
        if frow and not dry_run:
            conn.execute("DELETE FROM files WHERE path=?", (rel,))
        return

    st = path.stat()
    text = path.read_text()
    sha = _sha(text)

    if frow and frow["size"] == st.st_size and abs(frow["mtime"] - st.st_mtime) < 1e-6:
        report.skipped.append(rel)
        return
    if frow and frow["sha"] == sha:
        if not dry_run:
            conn.execute("UPDATE files SET mtime=?, last_scan=? WHERE path=?", (st.st_mtime, _now(), rel))
        report.skipped.append(rel)
        return

    parsed = parse_tasks_file(text, rel)
    report.scanned.append(rel)
    report.issues.extend((rel, i) for i in parsed.issues)

    collisions = resolve_collisions(parsed.tasks, _known_ids(conn, area.prefix))
    for c in collisions:
        report.issues.append(
            (rel, ParseIssue("duplicate-id", c.line_no, f"{c.old_id} is duplicated; reallocating", "warning"))
        )

    slug_of = _slug_of(resolver)
    canon_lines: set[int] = set()
    for t in parsed.tasks:
        changed, issues = canonicalise_people(t, slug_of)
        report.issues.extend((rel, i) for i in issues)
        if changed:
            canon_lines.add(t.line_no)

    start = max(counters.get(area.prefix, 0), _prefix_floor(conn, area.prefix))
    minted, new_counter = allocate(parsed.tasks, area.prefix, start)
    for t in parsed.tasks:
        if t.line_no in minted:
            report.minted.append((minted[t.line_no], t.title))

    if (minted or canon_lines) and not dry_run:
        if _sha(path.read_text()) != sha:
            # File changed under us since we read it (spec §7 step 3). Skip the
            # write-back and the counter bump; the next scan retries.
            report.write_deferred.append(rel)
            report.minted = [m for m in report.minted if m[0] not in minted.values()]
            return
        new_text = reconstruct(parsed, minted, rewrite=canon_lines)
        path.write_text(new_text)
        if minted:
            counters[area.prefix] = new_counter
            write_counters(vault, counters)
        report.written.append(rel)
        st = path.stat()
        sha = _sha(new_text)
    elif minted and dry_run:
        counters[area.prefix] = new_counter

    seen_ids: set[str] = set()
    for t in parsed.tasks:
        if t.id is None:
            continue
        seen_ids.add(t.id)
        _upsert_task(conn, area, t, rel, report, dry_run)

    _tombstone_missing(conn, rel, seen_ids, report, dry_run)

    if not dry_run:
        conn.execute(
            "INSERT INTO files(path, area, mtime, size, sha, last_scan) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET area=excluded.area, mtime=excluded.mtime, "
            "size=excluded.size, sha=excluded.sha, last_scan=excluded.last_scan",
            (rel, area.name, path.stat().st_mtime, path.stat().st_size, sha, _now()),
        )


def _scan_meetings(conn, vault, vc, counters, resolver, report, dry_run) -> None:
    mdir = meetings_dir(vault)
    on_disk = sorted(mdir.glob("*.md")) if mdir.is_dir() else []
    seen_paths = {_relpath(vault, p) for p in on_disk}

    for row in conn.execute("SELECT path FROM meetings").fetchall():
        if row["path"] not in seen_paths and not dry_run:
            _tombstone_missing(conn, row["path"], set(), report, dry_run)
            conn.execute("DELETE FROM meeting_people WHERE path=?", (row["path"],))
            conn.execute("DELETE FROM meetings WHERE path=?", (row["path"],))
            conn.execute("DELETE FROM files WHERE path=?", (row["path"],))

    for path in on_disk:
        _scan_meeting_file(conn, vault, vc, path, counters, resolver, report, dry_run)


def _scan_meeting_file(conn, vault, vc, path: Path, counters, resolver, report, dry_run) -> None:
    rel = _relpath(vault, path)
    frow = conn.execute("SELECT mtime, size, sha FROM files WHERE path=?", (rel,)).fetchone()
    st = path.stat()
    text = path.read_text()
    sha = _sha(text)

    if frow and frow["size"] == st.st_size and abs(frow["mtime"] - st.st_mtime) < 1e-6:
        report.skipped.append(rel)
        return
    if frow and frow["sha"] == sha:
        if not dry_run:
            conn.execute("UPDATE files SET mtime=?, last_scan=? WHERE path=?", (st.st_mtime, _now(), rel))
        report.skipped.append(rel)
        return

    meeting = parse_meeting(text, rel)
    report.scanned.append(rel)
    report.issues.extend((rel, i) for i in meeting.issues)
    for slug in meeting.people:
        if resolver.resolve(slug).status != "ok":
            report.issues.append(
                (rel, ParseIssue("unknown-meeting-person", 1, f"people: {slug!r} has no person file", "warning"))
            )

    # The meeting's own area (ADR 0001): absent ⇒ default_area; an unregistered
    # value is kept verbatim and warned on, never a hard error.
    meeting_area = meeting.area if meeting.area is not None else vc.default_area
    if meeting.area is not None and meeting.area not in vc.areas:
        report.issues.append(
            (rel, ParseIssue("unknown-meeting-area", 1, f"area: {meeting.area!r} is not a registered area", "warning"))
        )

    # Area name per action: an explicit per-line ``area:`` wins, else the meeting's
    # area, else the default; an unknown name falls back to default with a warning.
    inherited = meeting_area if meeting_area in vc.areas else vc.default_area
    resolved_area: dict[int, str] = {}
    for a in meeting.actions:
        if not a.area:
            resolved_area[a.line_no] = inherited
        elif a.area in vc.areas:
            resolved_area[a.line_no] = a.area
        else:
            report.issues.append((
                rel,
                ParseIssue("unknown-area", a.line_no, f"area:{a.area} not registered; using default", "warning"),
            ))
            resolved_area[a.line_no] = vc.default_area

    def prefix_of(action) -> str:
        return vc.areas[resolved_area[action.line_no]].prefix

    def area_of(action) -> Area:
        return vc.areas[resolved_area[action.line_no]]

    collisions = resolve_collisions(meeting.actions, _known_ids_any(conn))
    for c in collisions:
        report.issues.append(
            (rel, ParseIssue("duplicate-id", c.line_no, f"{c.old_id} is duplicated; reallocating", "warning"))
        )

    slug_of = _slug_of(resolver)
    canon_lines: set[int] = set()
    for a in meeting.actions:
        changed, issues = canonicalise_people(a, slug_of)
        report.issues.extend((rel, i) for i in issues)
        if changed:
            canon_lines.add(a.line_no)

    prefixes = {prefix_of(a) for a in meeting.actions if a.id is None}
    floors = {p: _prefix_floor(conn, p) for p in prefixes}
    minted, new_counters = allocate_mixed(meeting.actions, prefix_of, counters, floors)
    for a in meeting.actions:
        if a.line_no in minted:
            report.minted.append((minted[a.line_no], a.title))

    if (minted or canon_lines) and not dry_run:
        if _sha(path.read_text()) != sha:
            report.write_deferred.append(rel)
            report.minted = [m for m in report.minted if m[0] not in minted.values()]
            return
        new_text = reconstruct(meeting.parsed, minted, rewrite=canon_lines)
        path.write_text(new_text)
        if minted:
            counters.update(new_counters)
            write_counters(vault, counters)
        report.written.append(rel)
        st = path.stat()
        sha = _sha(new_text)
    elif minted and dry_run:
        counters.update(new_counters)

    seen_ids: set[str] = set()
    for a in meeting.actions:
        if a.id is None:
            continue
        seen_ids.add(a.id)
        _upsert_task(conn, area_of(a), a, rel, report, dry_run)
    _tombstone_missing(conn, rel, seen_ids, report, dry_run)

    if not dry_run:
        conn.execute(
            "INSERT INTO meetings(path, date, title, area) VALUES(?,?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET date=excluded.date, title=excluded.title, area=excluded.area",
            (rel, meeting.date, meeting.title, meeting_area),
        )
        conn.execute("DELETE FROM meeting_people WHERE path=?", (rel,))
        conn.executemany(
            "INSERT OR IGNORE INTO meeting_people(path, person_id) VALUES(?,?)",
            [(rel, p) for p in meeting.people],
        )
        conn.execute(
            "INSERT INTO files(path, area, mtime, size, sha, last_scan) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET area=excluded.area, mtime=excluded.mtime, "
            "size=excluded.size, sha=excluded.sha, last_scan=excluded.last_scan",
            (rel, "meetings", path.stat().st_mtime, path.stat().st_size, sha, _now()),
        )


def _known_ids_any(conn) -> dict[str, IndexedTask]:
    rows = conn.execute(
        "SELECT id, first_seen, source_file, line_no FROM tasks WHERE deleted_at IS NULL"
    )
    return {r["id"]: IndexedTask(r["first_seen"], r["source_file"], r["line_no"]) for r in rows}


def _event(conn, task_id, field_, old, new, src, dry_run, report) -> None:
    report.events += 1
    if not dry_run:
        conn.execute(
            "INSERT INTO events(ts, task_id, field, old, new, source_file) VALUES(?,?,?,?,?,?)",
            (_now(), task_id, field_, old, new, src),
        )


def _upsert_task(conn, area: Area, t, rel: str, report, dry_run) -> None:
    now = _now()
    existing = conn.execute("SELECT * FROM tasks WHERE id=?", (t.id,)).fetchone()
    vals = {
        "id": t.id,
        "area": area.name,
        "status": t.status,
        "title": t.title,
        "body": t.body,
        "due": t.due,
        "done": t.done,
        "note_path": t.note_path,
        "source_file": rel,
        "line_no": t.line_no,
    }

    if existing is None:
        _event(conn, t.id, "created", None, t.title, rel, dry_run, report)
        if not dry_run:
            conn.execute(
                "INSERT INTO tasks(id, area, status, title, body, due, done, note_path, "
                "source_file, line_no, first_seen, last_seen) "
                "VALUES(:id,:area,:status,:title,:body,:due,:done,:note_path,:source_file,:line_no,:fs,:ls)",
                {**vals, "fs": now, "ls": now},
            )
    else:
        if existing["deleted_at"] is not None:
            _event(conn, t.id, "undeleted", None, None, rel, dry_run, report)
        for f_ in _MUT_FIELDS:
            old = existing[f_] or None
            new = vals[f_] or None
            if old != new:
                _event(conn, t.id, f_, existing[f_], vals[f_], rel, dry_run, report)
        if not dry_run:
            conn.execute(
                "UPDATE tasks SET area=:area, status=:status, title=:title, body=:body, due=:due, "
                "done=:done, note_path=:note_path, source_file=:source_file, line_no=:line_no, "
                "last_seen=:ls, deleted_at=NULL WHERE id=:id",
                {**vals, "ls": now},
            )

    _sync_children(conn, t, existing is not None, rel, dry_run, report)


def _sync_children(conn, t, existed: bool, rel: str, dry_run, report) -> None:
    for table, col, attr, label in _CHILD_SPECS:
        old: set[str] = set()
        if existed:
            old = {r[col] for r in conn.execute(f"SELECT {col} FROM {table} WHERE task_id=?", (t.id,))}
        new = set(getattr(t, attr))
        for added in sorted(new - old):
            _event(conn, t.id, f"{label}+", None, added, rel, dry_run, report)
        for removed in sorted(old - new):
            _event(conn, t.id, f"{label}-", removed, None, rel, dry_run, report)
        if not dry_run:
            conn.execute(f"DELETE FROM {table} WHERE task_id=?", (t.id,))
            conn.executemany(
                f"INSERT INTO {table}(task_id, {col}) VALUES(?,?)", [(t.id, v) for v in sorted(new)]
            )


def _tombstone_missing(conn, rel: str, seen_ids: set[str], report, dry_run) -> None:
    rows = conn.execute(
        "SELECT id FROM tasks WHERE source_file=? AND deleted_at IS NULL", (rel,)
    ).fetchall()
    for r in rows:
        if r["id"] in seen_ids:
            continue
        report.tombstoned.append(r["id"])
        _event(conn, r["id"], "deleted", None, None, rel, dry_run, report)
        if not dry_run:
            conn.execute("UPDATE tasks SET deleted_at=? WHERE id=?", (_now(), r["id"]))
