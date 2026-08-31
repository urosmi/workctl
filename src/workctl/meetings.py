"""Meeting notes (spec §8).

One file per meeting: ``meetings/YYYY-MM-DD-slug.md``. A ``## Actions`` section uses
the **same line grammar** as a task file — no new parser — so an action is just a
task whose ``source_file`` is the meeting note. Actions default to ``Todo`` and to
``default_area``; an ``area:`` field only changes which ID prefix they get. The
line stays in the note, which therefore remains a complete record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .frontmatter import parse_frontmatter
from .parse import _BODY_RE, _HEADING_RE, _TASK_RE, ParsedFile, ParseIssue, Task, _build_task

_DATED_SLUG = re.compile(r"^(\d{4}-\d{2}-\d{2})-(.+)$")


def meetings_dir(vault: Path) -> Path:
    return vault / "meetings"


@dataclass
class Meeting:
    path: str  # relative to the vault
    date: str | None
    title: str
    area: str | None = None  # `area:` frontmatter, verbatim; absent ⇒ default_area (ADR 0001)
    people: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    actions: list[Task] = field(default_factory=list)
    issues: list[ParseIssue] = field(default_factory=list)
    parsed: ParsedFile | None = None  # reconstruct()-compatible view of the whole file


def _title_from_name(stem: str) -> str:
    m = _DATED_SLUG.match(stem)
    slug = m.group(2) if m else stem
    return slug.replace("-", " ").strip().capitalize()


def _parse_actions(body: str, offset: int, rel: str) -> tuple[list[Task], list[ParseIssue]]:
    lines = body.split("\n")
    actions: list[Task] = []
    issues: list[ParseIssue] = []
    in_actions = False
    i = 0
    while i < len(lines):
        line = lines[i]
        abs_no = offset + i
        hm = _HEADING_RE.match(line)
        if hm:
            in_actions = hm.group(2).strip().lower() == "actions"
            i += 1
            continue
        tm = _TASK_RE.match(line)
        if tm and in_actions:
            task, tiss = _build_task("Todo", rel, abs_no, tm.group(1))
            issues.extend(tiss)
            body_lines: list[str] = []
            j = i + 1
            while j < len(lines) and _BODY_RE.match(lines[j]):
                body_lines.append(lines[j])
                j += 1
            if body_lines:
                task.body = "\n".join(body_lines)
            actions.append(task)
            i = j
            continue
        i += 1
    return actions, issues


def parse_meeting(text: str, rel: str) -> Meeting:
    fm = parse_frontmatter(text)
    stem = Path(rel).stem
    m = _DATED_SLUG.match(stem)

    trailing = text.endswith("\n")
    all_lines = text.split("\n")
    if trailing:
        all_lines = all_lines[:-1]

    actions, action_issues = _parse_actions(fm.body, fm.body_start_line, rel)
    issues = list(fm.issues) + action_issues

    date = fm.as_str("date") or (m.group(1) if m else None)
    if fm.as_str("date") is None and m is None:
        issues.append(ParseIssue("meeting-no-date", 1, "no date: frontmatter and filename is not dated", "warning"))

    meeting = Meeting(
        path=rel,
        date=date,
        title=fm.as_str("title") or _title_from_name(stem),
        area=fm.as_str("area"),
        people=[p.lower() for p in fm.as_list("people")],
        tags=fm.as_list("tags"),
        actions=actions,
        issues=issues,
        parsed=ParsedFile(rel, all_lines, trailing, actions, []),
    )
    return meeting
