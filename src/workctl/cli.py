"""``work`` command-line entry point (spec §13).

All logic lives in the modules below; this file is only argument parsing and
dispatch, so the behaviour is identical from any harness or none.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__, assist, changes, meetings, mutate, render, scaffold
from . import config as cfg
from . import index as idx
from . import lint as lintmod
from .parse import CANONICAL_STATUSES, Task, format_task_line, parse_tasks_file, stamp_done


def _resolve(args) -> Path:
    return cfg.discover_vault(getattr(args, "vault", None))


def cmd_init(args) -> int:
    target = args.path or str(Path.home() / "work-vault")
    vault = render.init_vault(target, register=not args.no_register)
    print(f"created vault at {vault}")
    if not args.no_register:
        print(f"registered in {cfg.USER_CONFIG}")
    return 0


def cmd_area_add(args) -> int:
    vault = _resolve(args)
    area = cfg.add_area(vault, args.name, args.prefix, repo=args.repo)
    where = cfg.tasks_path(vault, area)
    print(f"added area {area.name!r} ({area.type}, prefix {area.prefix}) -> {where}")
    return 0


def cmd_area_list(args) -> int:
    vault = _resolve(args)
    vc = cfg.load_config(vault)
    conn = idx.connect(vault)
    try:
        counts = {
            r["area"]: r["c"]
            for r in conn.execute(
                "SELECT area, COUNT(*) c FROM tasks WHERE deleted_at IS NULL GROUP BY area"
            )
        }
    finally:
        conn.close()
    if not vc.areas:
        print("no areas registered")
        return 0
    width = max(len(a) for a in vc.areas)
    for name, area in sorted(vc.areas.items()):
        loc = cfg.tasks_path(vault, area)
        print(f"{name:<{width}}  {area.prefix:<6} {area.type:<5} {counts.get(name, 0):>4}  {loc}")
    return 0


def _print_issues(pairs) -> None:
    for label, issue in pairs:
        print(f"  {issue.severity:<7} {label}:{issue.line_no}  [{issue.code}] {issue.detail}")


def cmd_scan(args) -> int:
    vault = _resolve(args)
    report = idx.scan(vault, area=args.area, dry_run=args.dry_run)
    tag = "[dry-run] " if report.dry_run else ""
    for mid, title in report.minted:
        print(f"{tag}mint {mid}  {title}")
    for f in report.written:
        print(f"{tag}wrote {f}")
    for f in report.write_deferred:
        print(f"{tag}deferred {f} (changed during scan; will retry)")
    for tid in report.tombstoned:
        print(f"{tag}tombstone {tid}")
    _print_issues(report.issues)
    print(
        f"{tag}scanned {len(report.scanned)}, skipped {len(report.skipped)}, "
        f"minted {len(report.minted)}, events {report.events}"
    )
    return 0


def cmd_rebuild(args) -> int:
    vault = _resolve(args)
    report = idx.rebuild(vault)
    print(f"rebuilt index: {len(report.scanned)} files, {report.events} events")
    return 0


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def cmd_set(args) -> int:
    vault = _resolve(args)
    vc = cfg.load_config(vault)

    field_flags = [
        args.title is not None, args.due is not None, args.clear_due,
        bool(args.add_person), bool(args.rm_person), bool(args.add_tag), bool(args.rm_tag),
    ]
    if not any(field_flags) and args.status is None:
        print("error: work set needs --status or at least one field flag", file=sys.stderr)
        return 2
    if args.due is not None and not _DATE_RE.match(args.due):
        print("error: --due wants YYYY-MM-DD", file=sys.stderr)
        return 2

    conn = idx.connect(vault)
    try:
        row = conn.execute(
            "SELECT area, status, source_file FROM tasks WHERE id=? AND deleted_at IS NULL", (args.id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        print(f"error: {args.id} is not a known task (run `work scan`?)", file=sys.stderr)
        return 2
    if row["source_file"].startswith("meetings/"):
        print(
            f"error: {args.id} is a meeting action; promote it first with `work move {args.id} <area>`",
            file=sys.stderr,
        )
        return 2
    if row["area"] not in vc.areas:
        print(f"error: area {row['area']!r} is no longer registered", file=sys.stderr)
        return 2

    area = vc.areas[row["area"]]
    if area.type == "repo":
        _repo_ready(area)
    path = cfg.tasks_path(vault, area)

    parsed = parse_tasks_file(path.read_text(), str(path))
    task = next((t for t in parsed.tasks if t.id == args.id), None)
    if task is None:
        print(f"error: {args.id} is indexed but not in {path} (run `work scan`?)", file=sys.stderr)
        return 2

    new_status = args.status
    entering_done = new_status == "Done" and task.status != "Done"
    leaving_done = new_status is not None and new_status != "Done" and task.status == "Done"

    if not any(field_flags) and new_status in (None, task.status):
        print(f"{args.id} is already {task.status} — nothing to change")
        return 0

    if any(field_flags):
        if args.title is not None:
            task.title = args.title
        if args.clear_due:
            task.due = None
        elif args.due is not None:
            task.due = args.due
        for p in args.add_person or []:
            if p not in task.people:
                task.people.append(p)
        for p in args.rm_person or []:
            if p in task.people:  # a no-op when absent, by design (ADR 0002)
                task.people.remove(p)
        for tg in args.add_tag or []:
            if tg not in task.tags:
                task.tags.append(tg)
        for tg in args.rm_tag or []:
            if tg in task.tags:  # likewise a no-op when absent
                task.tags.remove(tg)
        if entering_done and not task.done:
            task.done = render._today()
        if leaving_done:
            task.done = None
        first_line = format_task_line(task)
    else:
        raw = parsed.lines[task.line_no - 1]
        first_line = stamp_done(raw, render._today()) if entering_done else (
            stamp_done(raw, None) if leaving_done else raw
        )

    original, new_text = mutate.rewrite_task(path, args.id, first_line, new_status)
    mutate.safe_rewrite(path, new_text, original)
    idx.scan(vault, area=area.name)

    if new_status and new_status != task.status:
        print(f"set {args.id}: {task.status} -> {new_status} ({area.name})")
    else:
        print(f"set {args.id}: updated ({area.name})")
    return 0


def cmd_move(args) -> int:
    vault = _resolve(args)
    vc = cfg.load_config(vault)
    if args.area not in vc.areas:
        print(f"error: unknown area {args.area!r}", file=sys.stderr)
        return 2
    dest = vc.areas[args.area]

    conn = idx.connect(vault)
    try:
        row = conn.execute(
            "SELECT area, status, source_file FROM tasks WHERE id=? AND deleted_at IS NULL", (args.id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        print(f"error: {args.id} is not a known task (run `work scan`?)", file=sys.stderr)
        return 2
    src_area_name = row["area"]
    # A meeting action lives in its note, not an area file (ADR 0001). Promoting
    # it into its own indexed area is the normal first step, so the "already
    # there" guard only applies to tasks that already live in an area file.
    from_meeting = row["source_file"].startswith("meetings/")
    if not from_meeting and src_area_name == dest.name:
        print(f"error: {args.id} is already in {dest.name!r}", file=sys.stderr)
        return 2
    if src_area_name not in vc.areas:
        print(f"error: source area {src_area_name!r} is no longer registered", file=sys.stderr)
        return 2

    dst_path = cfg.tasks_path(vault, dest)
    if dest.type == "repo":
        _repo_ready(dest)

    if from_meeting:
        src_path = vault / row["source_file"]
        raw_lines, status, start = mutate.extract_meeting_action(src_path, args.id)
    else:
        src_path = cfg.tasks_path(vault, vc.areas[src_area_name])
        raw_lines, status, start = mutate.extract_task(src_path, args.id)

    dst_orig, dst_new = mutate.append_task(dst_path, dest.name, status, raw_lines)
    mutate.safe_rewrite(dst_path, dst_new, dst_orig)

    stub = f"<!-- {args.id} moved to {dest.name} {render._today()} -->"
    src_orig, src_new = mutate.remove_lines(src_path, start, len(raw_lines), stub=stub)
    mutate.safe_rewrite(src_path, src_new, src_orig)

    idx.record_event(vault, args.id, "moved", src_area_name, dest.name, str(dst_path))
    if from_meeting:
        idx.scan(vault)  # re-index the meeting note too — the action is now a stub
    else:
        idx.scan(vault, area=dest.name)
        idx.scan(vault, area=src_area_name)

    print(f"moved {args.id}: {src_area_name} -> {dest.name} (kept ID, now under {status})")
    return 0


def cmd_archive(args) -> int:
    vault = _resolve(args)
    vc = cfg.load_config(vault)
    if args.area not in vc.areas:
        print(f"error: unknown area {args.area!r}", file=sys.stderr)
        return 2
    area = vc.areas[args.area]
    if args.before and not re.match(r"^\d{4}-\d{2}-\d{2}$", args.before):
        print("error: --before wants YYYY-MM-DD", file=sys.stderr)
        return 2

    src = cfg.tasks_path(vault, area)
    if not src.is_file():
        print(f"error: {src} does not exist", file=sys.stderr)
        return 2

    parsed = parse_tasks_file(src.read_text(), area.name)
    this_year = render._today()[:4]
    selected: list = []
    for t in parsed.tasks:
        if t.status != "Done":
            continue
        if args.before and not (t.done and t.done < args.before):
            continue
        selected.append(t)
    if not selected:
        print("nothing to archive")
        return 0

    year_of = {t.id: (t.done[:4] if t.done else this_year) for t in selected}
    src_orig, src_new, cut = mutate.cut_tasks(src, [t.id for t in selected])

    (vault / "archive").mkdir(parents=True, exist_ok=True)
    buckets: dict[str, list[str]] = {}
    for tid, raw in cut.items():
        buckets.setdefault(year_of[tid], []).extend(raw)
    for year, raw_lines in sorted(buckets.items()):
        af = vault / "archive" / f"{area.name}-{year}.md"
        if not af.is_file():
            af.write_text(
                f"<!-- workctl archive: {area.name}, {year}. Not scanned; kept for the record. -->\n\n"
            )
        with af.open("a") as fh:
            fh.write("\n".join(raw_lines) + "\n")

    mutate.safe_rewrite(src, src_new, src_orig)
    idx.mark_archived(vault, [t.id for t in selected])
    idx.scan(vault, area=area.name)  # refresh the files row so the next scan is a no-op
    print(f"archived {len(selected)} task(s) from {area.name} -> archive/{area.name}-*.md")
    return 0


def cmd_board(args) -> int:
    vault = _resolve(args)
    text = render.board(vault)
    render.board_path(vault).write_text(text if text.endswith("\n") else text + "\n")
    print(f"wrote {render.board_path(vault)}")
    return 0


def cmd_status(args) -> int:
    vault = _resolve(args)
    print(render.status(vault))
    return 0


def cmd_diff(args) -> int:
    print(changes.diff(_resolve(args)))
    return 0


def cmd_ack(args) -> int:
    print(changes.ack(_resolve(args)))
    return 0


def cmd_stale(args) -> int:
    print(assist.stale(_resolve(args), days=args.days))
    return 0


def cmd_who(args) -> int:
    return assist.who(_resolve(args), args.name, interactive=not args.no_input)


def cmd_prep(args) -> int:
    return assist.prep(_resolve(args), person=args.person, meeting=args.meeting)


def cmd_person_add(args) -> int:
    vault = _resolve(args)
    path = scaffold.person_add(
        vault, args.slug, name=args.name, aliases=args.alias or [],
        org=args.org, role=args.role, relationship=args.relationship, email=args.email,
    )
    print(f"created {path.relative_to(vault)} — fill in the frontmatter, then `work scan`")
    return 0


def cmd_person_list(args) -> int:
    vault = _resolve(args)
    conn = idx.connect(vault)
    try:
        rows = conn.execute(
            "SELECT id, name, org, role FROM people ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        print("no people indexed (run `work scan`)")
        return 0
    w = max(len(r["id"]) for r in rows)
    for r in rows:
        meta = " / ".join(x for x in (r["name"], r["org"], r["role"]) if x)
        print(f"  {r['id']:<{w}}  {meta}")
    return 0


def cmd_meeting_new(args) -> int:
    vault = _resolve(args)
    body = None
    if args.body is not None:
        if args.body != "-":
            print("error: --body only accepts '-' (read the note body from stdin)", file=sys.stderr)
            return 2
        body = sys.stdin.read()
    path = scaffold.meeting_new(
        vault, args.slug, on=args.date, people=args.person or [], tags=args.tag or [],
        area=args.area, body=body,
    )
    print(f"created {path.relative_to(vault)}")
    return 0


def cmd_meeting_rm(args) -> int:
    vault = _resolve(args)
    stem = args.slug.removesuffix(".md").removeprefix("meetings/")
    src = meetings.meetings_dir(vault) / f"{stem}.md"
    if not src.is_file():
        print(f"error: no meeting note {stem!r}", file=sys.stderr)
        return 2

    original = src.read_text()
    n_actions = len(meetings.parse_meeting(original, f"meetings/{stem}.md").actions)

    # Not a hard delete: the note moves to archive/meetings/ (not scanned, kept
    # for the record), mirroring `work archive` for tasks. The index drops the
    # meeting + its action rows on the scan below.
    dest_dir = vault / "archive" / "meetings"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{stem}.md"
    n = 2
    while dest.exists():
        dest = dest_dir / f"{stem}-{n}.md"
        n += 1

    if src.read_text() != original:
        print(f"error: {src} changed during the edit; re-run the command", file=sys.stderr)
        return 1
    src.replace(dest)

    idx.scan(vault)
    tail = f" ({n_actions} action line(s) went with it)" if n_actions else ""
    print(f"archived meetings/{stem}.md -> {dest.relative_to(vault)}{tail}")
    return 0


def _dashboard_available() -> bool:
    """True when the ``dashboard`` extra (FastAPI + uvicorn) is importable."""
    import importlib.util

    return all(importlib.util.find_spec(m) is not None for m in ("fastapi", "uvicorn"))


def cmd_dashboard(args) -> int:
    if not _dashboard_available():
        print(
            "work dashboard needs the optional web dependencies.\n"
            "  pip install 'workctl[dashboard]'",
            file=sys.stderr,
        )
        return 1
    vault = _resolve(args)
    # The only place core reaches into webui, and only once the extra is present
    # (ADR 0002: webui is never imported by core at module load).
    from .webui.server import launch

    return launch(vault, port=args.port, open_browser=not args.no_open)


def cmd_lint(args) -> int:
    vault = _resolve(args)
    report = lintmod.lint(vault, fix=args.fix)
    for f in report.fixed:
        print(f"fixed headings in {f}")
    _print_issues(report.issues)
    print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return report.exit_code


def _repo_ready(area) -> Path | None:
    """Return the repo root for a repo area, ensuring ``.work/.gitignore`` exists."""
    root = cfg.repo_root(area)
    if not root.is_dir():
        raise cfg.ConfigError(f"repo {root} for area {area.name!r} does not exist")
    cfg.ensure_work_gitignore(root)
    return root


def cmd_new(args) -> int:
    vault = _resolve(args)
    vc = cfg.load_config(vault)

    if len(args.words) == 1:
        area_name, title = vc.default_area, args.words[0]
    elif len(args.words) == 2:
        area_name, title = args.words
    else:
        print("error: usage: work new [area] \"<title>\"", file=sys.stderr)
        return 2
    if area_name not in vc.areas:
        print(f"error: unknown area {area_name!r}", file=sys.stderr)
        return 2

    area = vc.areas[area_name]
    if area.type == "repo":
        _repo_ready(area)

    task = Task(
        title=title,
        status="Todo",
        source_file="",
        line_no=0,
        due=args.due,
        people=list(args.person or []),
        tags=list(args.tag or []),
    )
    path = cfg.tasks_path(vault, area)
    original, new_text = mutate.append_task(path, area.name, "Todo", [format_task_line(task)])
    mutate.safe_rewrite(path, new_text, original)

    report = idx.scan(vault, area=area.name)
    minted = [mid for mid, t in report.minted if t == title]
    tid = minted[-1] if minted else "(no ID)"
    print(f"{tid}  {title}  ({area.name})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="work", description="local-first task + assistant substrate")
    p.add_argument("--version", action="version", version=f"workctl {__version__}")
    p.add_argument("--vault", help="path to the vault (overrides discovery)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="create a vault skeleton")
    sp.add_argument("path", nargs="?", help="vault path (default ~/work-vault)")
    sp.add_argument("--no-register", action="store_true", help="do not write ~/.config/workctl/config.toml")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("area", help="area registry")
    asub = sp.add_subparsers(dest="area_cmd", required=True)
    aa = asub.add_parser("add", help="register an area")
    aa.add_argument("name")
    aa.add_argument("--prefix", required=True, help="ID prefix, ^[A-Z]{2,5}$")
    aa.add_argument("--repo", help="path to a git repo (makes this a repo area)")
    aa.set_defaults(func=cmd_area_add)
    al = asub.add_parser("list", help="list areas with task counts")
    al.set_defaults(func=cmd_area_list)

    sp = sub.add_parser("new", help="append a task to an area and mint its ID")
    sp.add_argument("words", nargs="+", metavar="[area] title")
    sp.add_argument("--due", metavar="YYYY-MM-DD")
    sp.add_argument("--person", action="append", metavar="SLUG", help="repeatable")
    sp.add_argument("--tag", action="append", metavar="TAG", help="repeatable")
    sp.set_defaults(func=cmd_new)

    sp = sub.add_parser("scan", help="reindex markdown into the SQLite index")
    sp.add_argument("--area", help="limit to one area")
    sp.add_argument("--dry-run", action="store_true", help="report intended changes only")
    sp.set_defaults(func=cmd_scan)

    sp = sub.add_parser("rebuild", help="drop and reconstruct the index from files")
    sp.set_defaults(func=cmd_rebuild)

    sp = sub.add_parser("archive", help="move Done tasks to archive/<area>-<year>.md")
    sp.add_argument("area")
    sp.add_argument("--before", metavar="YYYY-MM-DD", help="only tasks with an earlier done: date")
    sp.set_defaults(func=cmd_archive)

    sp = sub.add_parser("set", help="in-place edit of a task line (status / fields)")
    sp.add_argument("id", metavar="ID")
    sp.add_argument("--status", choices=CANONICAL_STATUSES, help="move the line between headings")
    sp.add_argument("--title", help="replace the title")
    due = sp.add_mutually_exclusive_group()
    due.add_argument("--due", metavar="YYYY-MM-DD")
    due.add_argument("--clear-due", action="store_true", help="remove the due: field")
    sp.add_argument("--add-person", action="append", metavar="SLUG", help="repeatable")
    sp.add_argument("--rm-person", action="append", metavar="SLUG", help="repeatable")
    sp.add_argument("--add-tag", action="append", metavar="TAG", help="repeatable")
    sp.add_argument("--rm-tag", action="append", metavar="TAG", help="repeatable")
    sp.set_defaults(func=cmd_set)

    sp = sub.add_parser("move", help="relocate a task to another area, leaving a stub")
    sp.add_argument("id", metavar="ID")
    sp.add_argument("area")
    sp.set_defaults(func=cmd_move)

    sp = sub.add_parser("board", help="regenerate the read-only BOARD.md")
    sp.set_defaults(func=cmd_board)

    sp = sub.add_parser("status", help="terminal summary across areas")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("diff", help="events since the last ack")
    sp.set_defaults(func=cmd_diff)

    sp = sub.add_parser("ack", help="mark current changes as seen")
    sp.set_defaults(func=cmd_ack)

    sp = sub.add_parser("stale", help="tasks stuck in Doing/Blocked")
    sp.add_argument("--days", type=int, default=14)
    sp.set_defaults(func=cmd_stale)

    sp = sub.add_parser("who", help="resolve a name and show its context")
    sp.add_argument("name")
    sp.add_argument("--no-input", action="store_true", help="never prompt, even on a TTY")
    sp.set_defaults(func=cmd_who)

    sp = sub.add_parser("prep", help="briefing for a person or a meeting")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--person")
    g.add_argument("--meeting")
    sp.set_defaults(func=cmd_prep)

    sp = sub.add_parser("person", help="people registry")
    psub = sp.add_subparsers(dest="person_cmd", required=True)
    pa = psub.add_parser("add", help="scaffold a people/<slug>.md file")
    pa.add_argument("slug")
    pa.add_argument("--name")
    pa.add_argument("--alias", action="append", metavar="ALIAS", help="repeatable")
    pa.add_argument("--org")
    pa.add_argument("--role")
    pa.add_argument("--relationship")
    pa.add_argument("--email")
    pa.set_defaults(func=cmd_person_add)
    pl = psub.add_parser("list", help="indexed people")
    pl.set_defaults(func=cmd_person_list)

    sp = sub.add_parser("meeting", help="meeting notes")
    msub = sp.add_subparsers(dest="meeting_cmd", required=True)
    mn = msub.add_parser("new", help="scaffold a meetings/YYYY-MM-DD-<slug>.md file")
    mn.add_argument("slug")
    mn.add_argument("--date", metavar="YYYY-MM-DD")
    mn.add_argument("--person", action="append", metavar="SLUG", help="repeatable")
    mn.add_argument("--tag", action="append", metavar="TAG", help="repeatable")
    mn.add_argument("--area", metavar="NAME", help="the meeting's area (ADR 0001); blank ⇒ default area")
    mn.add_argument("--body", metavar="-", help="read the whole note body from stdin ('-')")
    mn.set_defaults(func=cmd_meeting_new)
    mr = msub.add_parser("rm", help="remove a meeting note (moves the file to archive/meetings/)")
    mr.add_argument("slug", help="the note's dated stem, e.g. 2026-09-01-standup")
    mr.set_defaults(func=cmd_meeting_rm)

    sp = sub.add_parser("dashboard", help="serve the local web dashboard (needs workctl[dashboard])")
    sp.add_argument("--port", type=int, help="force a port (default: first free from 8787)")
    sp.add_argument("--no-open", action="store_true", help="do not open a browser")
    sp.set_defaults(func=cmd_dashboard)

    sp = sub.add_parser("lint", help="validate task format; non-zero exit on error")
    sp.add_argument("--fix", action="store_true", help="canonicalise headings and mint missing IDs")
    sp.set_defaults(func=cmd_lint)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (cfg.ConfigError, mutate.MutateError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
