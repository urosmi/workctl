"""Task-file grammar (spec §6).

The parser is deliberately tolerant: a line missing an ID, or carrying an unknown
field, is still a valid task. Problems are recorded as :class:`ParseIssue` for
``work lint`` to report; parsing never raises on malformed content.

Only ``tasks.md`` files are handled in M0. Meeting/people frontmatter arrives in M2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CANONICAL_STATUSES = ["Todo", "Doing", "Blocked", "Done"]
_CANON = {s.lower(): s for s in CANONICAL_STATUSES}

ID_RE = re.compile(r"^[A-Z]{2,5}-\d+$")
PREFIX_RE = re.compile(r"^[A-Z]{2,5}$")

_TASK_RE = re.compile(r"^- (.*)$")
_BODY_RE = re.compile(r"^ {2,}\S")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_BACKTICK_TOKEN = re.compile(r"^`[^`]*`$")

# Ordered: the specific patterns must win over the ``key:value`` catch-all.
_FIELD_MATCHERS: list[tuple[str, re.Pattern[str]]] = [
    ("id", re.compile(r"^`([A-Z]{2,5}-\d+)`$")),
    ("due", re.compile(r"^due:(\d{4}-\d{2}-\d{2})$")),
    ("done", re.compile(r"^done:(\d{4}-\d{2}-\d{2})$")),
    ("needs", re.compile(r"^needs:([A-Z]{2,5}-\d+)$")),
    ("person", re.compile(r"^@([a-z0-9][a-z0-9-]*)$")),
    ("tag", re.compile(r"^\+([A-Za-z0-9][\w-]*)$")),
    ("note", re.compile(r"^->(\S+\.md)$")),
    ("area", re.compile(r"^area:([a-z0-9][a-z0-9-]*)$")),
    ("unknown", re.compile(r"^([A-Za-z][\w-]*):(\S+)$")),
]


@dataclass
class ParseIssue:
    code: str
    line_no: int
    detail: str
    severity: str = "error"  # "error" | "warning"


@dataclass
class Task:
    title: str
    status: str
    source_file: str
    line_no: int  # 1-based line of the "- " line
    id: str | None = None
    due: str | None = None
    done: str | None = None
    note_path: str | None = None
    area: str | None = None  # `area:` field — selects the ID prefix for a meeting action (spec §8)
    needs: list[str] = field(default_factory=list)
    people: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    unknown: list[tuple[str, str]] = field(default_factory=list)
    body: str | None = None
    raw_fields: list[str] = field(default_factory=list)


@dataclass
class ParsedFile:
    path: str
    lines: list[str]
    trailing_newline: bool
    tasks: list[Task]
    issues: list[ParseIssue]


def _classify(token: str) -> tuple[str | None, re.Match[str] | None]:
    for kind, rx in _FIELD_MATCHERS:
        m = rx.match(token)
        if m:
            return kind, m
    return None, None


def _parse_line_body(body_text: str) -> tuple[str, list[tuple[str, re.Match[str], str]]]:
    """Split ``<title> [field]...`` by scanning tokens from the end (spec §6.3)."""
    tokens = body_text.split()
    i = len(tokens)
    picked: list[tuple[str, re.Match[str], str]] = []
    while i > 0:
        kind, m = _classify(tokens[i - 1])
        if kind is None:
            break
        picked.append((kind, m, tokens[i - 1]))
        i -= 1
    picked.reverse()
    title = " ".join(tokens[:i])
    return title, picked


def _build_task(status: str, source_file: str, line_no: int, body_text: str) -> tuple[Task, list[ParseIssue]]:
    title, picked = _parse_line_body(body_text)
    issues: list[ParseIssue] = []
    task = Task(title=title, status=status, source_file=source_file, line_no=line_no)
    task.raw_fields = [raw for _, _, raw in picked]

    for kind, m, raw in picked:
        if kind == "id":
            if task.id is None:
                task.id = m.group(1)
            else:
                issues.append(ParseIssue("bad-id", line_no, f"multiple IDs on one line: {raw}"))
        elif kind == "due":
            task.due = m.group(1)
        elif kind == "done":
            task.done = m.group(1)
        elif kind == "needs":
            task.needs.append(m.group(1))
        elif kind == "person":
            task.people.append(m.group(1))
        elif kind == "tag":
            task.tags.append(m.group(1))
        elif kind == "note":
            task.note_path = m.group(1)
        elif kind == "area":
            task.area = m.group(1)
        elif kind == "unknown":
            task.unknown.append((m.group(1), m.group(2)))
            issues.append(
                ParseIssue("unknown-field", line_no, f"unrecognised field {raw!r}", severity="warning")
            )

    if not title.strip():
        issues.append(ParseIssue("empty-title", line_no, "task has no title", severity="warning"))
    for tok in title.split():
        if _BACKTICK_TOKEN.match(tok) and not _FIELD_MATCHERS[0][1].match(tok):
            issues.append(
                ParseIssue("bad-id", line_no, f"malformed or misplaced ID token {tok!r} in title")
            )
    return task, issues


def parse_tasks_file(text: str, source_file: str) -> ParsedFile:
    trailing_newline = text.endswith("\n")
    lines = text.split("\n")
    if trailing_newline:
        lines = lines[:-1]

    tasks: list[Task] = []
    issues: list[ParseIssue] = []
    current: str | None = None  # canonical status, or None outside a recognised section

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        line_no = idx + 1

        hm = _HEADING_RE.match(line)
        if hm:
            level, htext = len(hm.group(1)), hm.group(2)
            if level == 1:
                pass  # "# <name>" is decorative (spec §6.2)
            elif htext.lower() in _CANON:
                canon = _CANON[htext.lower()]
                if htext != canon:
                    issues.append(
                        ParseIssue(
                            "noncanonical-heading",
                            line_no,
                            f"heading {htext!r} should be {canon!r}",
                            severity="warning",
                        )
                    )
                current = canon
            else:
                current = None  # unrecognised section
            idx += 1
            continue

        tm = _TASK_RE.match(line)
        if tm:
            if current is None:
                issues.append(
                    ParseIssue("task-outside-heading", line_no, "task line under no Todo/Doing/Blocked/Done heading")
                )
                idx += 1
                continue
            task, task_issues = _build_task(current, source_file, line_no, tm.group(1))
            issues.extend(task_issues)
            # Collect indented body lines (spec §6.2): opaque, never interpreted.
            body_lines: list[str] = []
            j = idx + 1
            while j < len(lines) and _BODY_RE.match(lines[j]):
                body_lines.append(lines[j])
                j += 1
            if body_lines:
                task.body = "\n".join(body_lines)
            tasks.append(task)
            idx = j
            continue

        idx += 1

    return ParsedFile(source_file, lines, trailing_newline, tasks, issues)


def render_task_line(task: Task, new_id: str) -> str:
    """Rebuild a task line that had no ID, inserting ``new_id`` in canonical position.

    Used by the scan write-back: the ID goes straight after the title and every
    other field is preserved *verbatim* in its written order, so minting an ID is
    the smallest possible edit to a line someone else wrote.
    """
    head = f"- {task.title}".rstrip()
    parts = [head, f"`{new_id}`", *task.raw_fields]
    return " ".join(p for p in parts if p)


def format_task_line(task: Task) -> str:
    """Render a task from its structured fields in canonical order (spec §6.1).

    Order: ``title `ID` due: done: needs: @person +tag ->note`` — matches every
    example in the spec. Used by ``work new`` to write a fresh line; ``move`` and
    ``archive`` relocate existing lines verbatim and never call this.
    """
    parts = [f"- {task.title}".rstrip()]
    if task.id:
        parts.append(f"`{task.id}`")
    if task.due:
        parts.append(f"due:{task.due}")
    if task.done:
        parts.append(f"done:{task.done}")
    parts += [f"needs:{n}" for n in task.needs]
    parts += [f"@{p}" for p in task.people]
    parts += [f"+{t}" for t in task.tags]
    if task.note_path:
        parts.append(f"->{task.note_path}")
    if task.area:
        parts.append(f"area:{task.area}")
    parts += [f"{k}:{v}" for k, v in task.unknown]
    return " ".join(parts)


_DONE_TOKEN = re.compile(r"^done:\d{4}-\d{2}-\d{2}$")


def stamp_done(line: str, when: str | None) -> str:
    """Add ``done:<when>`` to a task's ``- `` line, or strip it when ``when`` is None.

    Smallest possible edit (spec §7 step 2 style): the ``done:`` token lands in
    canonical position — right after ``ID`` / ``due:`` — and every other token
    stays byte-for-byte where the author put it. Used by ``work set --status``
    when only the status changes.
    """
    m = _TASK_RE.match(line)
    if not m:
        return line
    title, picked = _parse_line_body(m.group(1))
    kept = [(kind, raw) for kind, _, raw in picked if kind != "done"]
    if when is not None:
        at = 0
        for i, (kind, _) in enumerate(kept):
            if kind in ("id", "due"):
                at = i + 1
        kept.insert(at, ("done", f"done:{when}"))
    head = f"- {title}".rstrip()
    tail = " ".join(raw for _, raw in kept)
    return f"{head} {tail}".rstrip() if tail else head


def render_fields_line(task: Task) -> str:
    """Re-emit a task line from ``title`` + ``raw_fields`` verbatim (order preserved).

    Used when write-back changed a token *inside* an existing line — a canonicalised
    ``@alias`` — but not the ID. ``raw_fields`` still holds the original backticked
    ID token, so unlike :func:`render_task_line` no ID is inserted.
    """
    head = f"- {task.title}".rstrip()
    return " ".join([head, *task.raw_fields]).rstrip()


def canonicalise_people(task: Task, slug_of) -> tuple[bool, list[ParseIssue]]:
    """Rewrite ``@alias`` → ``@canonical-slug`` when unambiguous (spec §9.1).

    ``slug_of(name)`` returns the canonical slug or ``None``. Mutates ``task.people``
    and the matching ``@`` tokens in ``task.raw_fields`` in place. An unresolved
    reference is left alone with a lint warning.
    """
    issues: list[ParseIssue] = []
    resolved: list[str] = []
    changed = False
    for name in task.people:
        slug = slug_of(name)
        if slug is None:
            resolved.append(name)
            issues.append(
                ParseIssue("unresolved-person", task.line_no, f"@{name} is not an unambiguous person", "warning")
            )
        else:
            resolved.append(slug)
            changed = changed or slug != name
    task.people = resolved
    if changed:
        it = iter(resolved)
        task.raw_fields = [f"@{next(it)}" if tok.startswith("@") else tok for tok in task.raw_fields]
    return changed, issues


def reconstruct(
    parsed: ParsedFile,
    minted: dict[int, str],
    fix_headings: bool = False,
    rewrite: set[int] | None = None,
) -> str:
    """Produce updated file text. ``minted`` maps a task's line_no to its new ID;
    ``rewrite`` is line numbers whose in-line tokens changed (canonicalised aliases).

    Every other line (and, unless ``fix_headings``, headings) is left byte-for-byte
    unchanged.
    """
    out = list(parsed.lines)
    by_line = {t.line_no: t for t in parsed.tasks}
    for line_no, new_id in minted.items():
        out[line_no - 1] = render_task_line(by_line[line_no], new_id)
    for line_no in rewrite or ():
        if line_no not in minted:
            out[line_no - 1] = render_fields_line(by_line[line_no])
    if fix_headings:
        for i, line in enumerate(out):
            hm = _HEADING_RE.match(line)
            if hm and len(hm.group(1)) == 2 and hm.group(2).lower() in _CANON:
                out[i] = f"## {_CANON[hm.group(2).lower()]}"
    text = "\n".join(out)
    if parsed.trailing_newline:
        text += "\n"
    return text
