"""Format validation (spec §6.2, §13).

``work lint`` exits non-zero when it finds an **error**, which is what lets a hook
enforce format with no human in the loop. Warnings never affect the exit code.
``--fix`` canonicalises heading casing and runs the scan write-back (mint missing
IDs); it never edits an existing ID or a title.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import config as cfg
from . import index
from .parse import ParseIssue, parse_tasks_file, reconstruct


@dataclass
class LintReport:
    issues: list[tuple[str, ParseIssue]] = field(default_factory=list)  # (file, issue)
    fixed: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[tuple[str, ParseIssue]]:
        return [(f, i) for f, i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[tuple[str, ParseIssue]]:
        return [(f, i) for f, i in self.issues if i.severity == "warning"]

    @property
    def exit_code(self) -> int:
        return 1 if self.errors else 0


def lint(vault: Path, fix: bool = False) -> LintReport:
    vc = cfg.load_config(vault)
    report = LintReport()

    if fix:
        _fix_headings(vault, vc, report)
        index.scan(vault)  # mint missing IDs via the guarded write-back path

    parsed_files = []
    all_ids: set[str] = set()
    for area in vc.areas.values():
        path = cfg.tasks_path(vault, area)
        if not path.is_file():
            continue
        parsed = parse_tasks_file(path.read_text(), _label(vault, path))
        parsed_files.append(parsed)
        for t in parsed.tasks:
            if t.id:
                all_ids.add(t.id)

    id_locations: dict[str, list[tuple[str, int]]] = {}
    for parsed in parsed_files:
        for issue in parsed.issues:
            report.issues.append((parsed.path, issue))
        for t in parsed.tasks:
            if t.id:
                id_locations.setdefault(t.id, []).append((parsed.path, t.line_no))
            for need in t.needs:
                if need not in all_ids:
                    report.issues.append(
                        (parsed.path, ParseIssue("dangling-dep", t.line_no, f"needs:{need} references no known task"))
                    )

    for task_id, locs in id_locations.items():
        if len(locs) > 1:
            where = ", ".join(f"{p}:{n}" for p, n in locs)
            report.issues.append(
                (locs[0][0], ParseIssue("duplicate-id", locs[0][1], f"{task_id} appears at {where}", "warning"))
            )

    _lint_frontmatter_files(vault, vc, report)
    return report


def _lint_frontmatter_files(vault: Path, vc, report: LintReport) -> None:
    """Meeting and people notes: surface frontmatter and action-grammar issues (spec §8, §9)."""
    from .meetings import meetings_dir, parse_meeting
    from .people import load_people

    _, people_issues = load_people(vault)
    report.issues.extend(people_issues)

    mdir = meetings_dir(vault)
    if mdir.is_dir():
        for p in sorted(mdir.glob("*.md")):
            rel = _label(vault, p)
            meeting = parse_meeting(p.read_text(), rel)
            for i in meeting.issues:
                report.issues.append((rel, i))
            if meeting.area is not None and meeting.area not in vc.areas:
                detail = f"area: {meeting.area!r} is not a registered area"
                report.issues.append((rel, ParseIssue("unknown-meeting-area", 1, detail, "warning")))


def _label(vault: Path, path: Path) -> str:
    try:
        return str(path.relative_to(vault))
    except ValueError:
        return str(path)


def _fix_headings(vault: Path, vc, report: LintReport) -> None:
    for area in vc.areas.values():
        path = cfg.tasks_path(vault, area)
        if not path.is_file():
            continue
        text = path.read_text()
        parsed = parse_tasks_file(text, _label(vault, path))
        if any(i.code == "noncanonical-heading" for i in parsed.issues):
            new_text = reconstruct(parsed, {}, fix_headings=True)
            if new_text != text:
                path.write_text(new_text)
                report.fixed.append(_label(vault, path))
