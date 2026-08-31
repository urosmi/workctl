"""In-place edits to ``tasks.md`` files, shared by ``new``, ``move`` and ``archive``.

Every write goes through :func:`safe_rewrite`, which re-reads the file and compares
its sha immediately before writing (spec §7 step 3, §11). A human command aborts
loudly on a concurrent change rather than deferring silently the way ``scan`` does.
"""

from __future__ import annotations

from pathlib import Path

from .config import TASKS_SKELETON
from .parse import _HEADING_RE, CANONICAL_STATUSES, parse_tasks_file


class MutateError(Exception):
    """Raised for a missing heading, an unknown task, or a concurrent file change."""


def _split(text: str) -> tuple[list[str], bool]:
    trailing = text.endswith("\n")
    lines = text.split("\n")
    if trailing:
        lines = lines[:-1]
    return lines, trailing


def _join(lines: list[str], trailing: bool) -> str:
    text = "\n".join(lines)
    return text + "\n" if trailing else text


def safe_rewrite(path: Path, new_text: str, original: str) -> None:
    """Write ``new_text`` unless ``path`` changed since ``original`` was read."""
    if path.read_text() != original:
        raise MutateError(f"{path} changed during the edit; re-run the command")
    path.write_text(new_text)


def ensure_file(path: Path, name: str) -> None:
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TASKS_SKELETON.format(name=name))


def _block_bounds(lines: list[str], status: str) -> tuple[int, int]:
    """Return ``(heading_index, block_end)`` for ``## <status>`` (block_end exclusive)."""
    hi = None
    for i, ln in enumerate(lines):
        m = _HEADING_RE.match(ln)
        if m and len(m.group(1)) == 2 and m.group(2).strip().lower() == status.lower():
            hi = i
            break
    if hi is None:
        raise MutateError(f"no '## {status}' heading in the file")
    end = len(lines)
    for j in range(hi + 1, len(lines)):
        if _HEADING_RE.match(lines[j]):
            end = j
            break
    return hi, end


def append_task(path: Path, name: str, status: str, task_lines: list[str]) -> tuple[str, str]:
    """Append ``task_lines`` at the end of the ``status`` block. Returns (old, new) text."""
    if status not in CANONICAL_STATUSES:
        raise MutateError(f"unknown status {status!r}")
    ensure_file(path, name)
    original = path.read_text()
    lines, trailing = _split(original)
    hi, end = _block_bounds(lines, status)
    ip = hi + 1
    for k in range(hi + 1, end):
        if lines[k].strip():
            ip = k + 1
    lines[ip:ip] = task_lines
    return original, _join(lines, trailing)


def extract_task(path: Path, task_id: str) -> tuple[list[str], str, int]:
    """Locate a task by ID and return ``(raw_lines, status, start_index)``.

    ``raw_lines`` is the ``- `` line plus any indented body lines, verbatim.
    Matches by ID because a stored ``line_no`` may be stale.
    """
    if not path.is_file():
        raise MutateError(f"{path} does not exist")
    parsed = parse_tasks_file(path.read_text(), str(path))
    target = next((t for t in parsed.tasks if t.id == task_id), None)
    if target is None:
        raise MutateError(f"{task_id} is not in {path}")
    start = target.line_no - 1
    span = 1
    if target.body is not None:
        span += len(target.body.split("\n"))
    return parsed.lines[start : start + span], target.status, start


def extract_meeting_action(path: Path, task_id: str) -> tuple[list[str], str, int]:
    """Like :func:`extract_task` but for an action line in a meeting note.

    ``## Actions`` lines are not under a Todo/Doing/… heading, so
    :func:`parse_tasks_file` skips them; the meeting parser is needed instead
    (ADR 0001). Returns ``(raw_lines, status, start_index)``.
    """
    from .meetings import parse_meeting

    if not path.is_file():
        raise MutateError(f"{path} does not exist")
    meeting = parse_meeting(path.read_text(), str(path))
    target = next((a for a in meeting.actions if a.id == task_id), None)
    if target is None:
        raise MutateError(f"{task_id} is not an action in {path}")
    start = target.line_no - 1
    span = 1 + (len(target.body.split("\n")) if target.body is not None else 0)
    assert meeting.parsed is not None
    return meeting.parsed.lines[start : start + span], target.status, start


def cut_tasks(path: Path, task_ids: list[str]) -> tuple[str, str, dict[str, list[str]]]:
    """Remove several tasks (line + body) at once. Returns (old, new, {id: raw_lines})."""
    original = path.read_text()
    parsed = parse_tasks_file(original, str(path))
    lines, trailing = _split(original)
    wanted = set(task_ids)
    spans: list[tuple[int, int]] = []
    cut: dict[str, list[str]] = {}
    for t in parsed.tasks:
        if t.id not in wanted:
            continue
        start = t.line_no - 1
        span = 1 + (len(t.body.split("\n")) if t.body is not None else 0)
        spans.append((start, span))
        cut[t.id] = lines[start : start + span]
    for start, span in sorted(spans, reverse=True):
        del lines[start : start + span]
    return original, _join(lines, trailing), cut


def rewrite_task(
    path: Path, task_id: str, first_line: str, new_status: str | None = None
) -> tuple[str, str]:
    """Replace a task's ``- `` line with ``first_line`` (its body kept verbatim),
    optionally relocating the whole block under ``## <new_status>``.

    Returns ``(old, new)`` text for :func:`safe_rewrite`. Shared by ``work set``.
    """
    original = path.read_text()
    parsed = parse_tasks_file(original, str(path))
    target = next((t for t in parsed.tasks if t.id == task_id), None)
    if target is None:
        raise MutateError(f"{task_id} is not in {path}")

    lines, trailing = _split(original)
    start = target.line_no - 1
    span = 1 + (len(target.body.split("\n")) if target.body is not None else 0)
    block = [first_line, *lines[start + 1 : start + span]]

    if new_status is None or new_status == target.status:
        lines[start : start + span] = block
        return original, _join(lines, trailing)

    if new_status not in CANONICAL_STATUSES:
        raise MutateError(f"unknown status {new_status!r}")
    del lines[start : start + span]
    hi, end = _block_bounds(lines, new_status)
    ip = hi + 1
    for k in range(hi + 1, end):
        if lines[k].strip():
            ip = k + 1
    lines[ip:ip] = block
    return original, _join(lines, trailing)


def remove_lines(path: Path, start: int, count: int, stub: str | None = None) -> tuple[str, str]:
    """Delete ``count`` lines from ``start``; optionally leave ``stub`` in their place."""
    original = path.read_text()
    lines, trailing = _split(original)
    replacement = [stub] if stub is not None else []
    lines[start : start + count] = replacement
    return original, _join(lines, trailing)
