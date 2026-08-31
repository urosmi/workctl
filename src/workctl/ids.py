"""ID allocation and collision handling (spec §7).

The indexer allocates IDs, never the writer. Counters live in ``counters.toml`` at
the vault root — durable and authoritative, never derived from the disposable index,
so a rebuild cannot reissue a number that belongs to an archived task.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomli_w

from .parse import Task


def counters_path(vault: Path) -> Path:
    return vault / "counters.toml"


def read_counters(vault: Path) -> dict[str, int]:
    p = counters_path(vault)
    if not p.is_file():
        return {}
    return {k: int(v) for k, v in tomllib.loads(p.read_text()).get("counters", {}).items()}


def write_counters(vault: Path, counters: dict[str, int]) -> None:
    payload = {"counters": {k: counters[k] for k in sorted(counters)}}
    counters_path(vault).write_text(tomli_w.dumps(payload))


def allocate(tasks: list[Task], prefix: str, counter_start: int) -> tuple[dict[int, str], int]:
    """Mint IDs for tasks lacking one, in document order. Mutates ``task.id``.

    Returns ``({line_no: new_id}, new_counter_value)``.
    """
    minted: dict[int, str] = {}
    counter = counter_start
    for task in tasks:
        if task.id is None:
            counter += 1
            task.id = f"{prefix}-{counter}"
            minted[task.line_no] = task.id
    return minted, counter


def allocate_mixed(
    tasks: list[Task],
    prefix_of,
    counters: dict[str, int],
    floors: dict[str, int],
) -> tuple[dict[int, str], dict[str, int]]:
    """Like :func:`allocate` but each task's prefix comes from ``prefix_of(task)``.

    Meeting actions can land in different areas, so one file may mint ``API-7`` and
    ``GEN-12`` in the same pass. Returns ``({line_no: new_id}, {prefix: new_counter})``.
    """
    minted: dict[int, str] = {}
    cur: dict[str, int] = {}
    for task in tasks:
        if task.id is not None:
            continue
        prefix = prefix_of(task)
        base = cur.get(prefix, max(counters.get(prefix, 0), floors.get(prefix, 0)))
        cur[prefix] = base + 1
        task.id = f"{prefix}-{base + 1}"
        minted[task.line_no] = task.id
    return minted, cur


@dataclass
class Collision:
    line_no: int
    old_id: str


@dataclass
class IndexedTask:
    first_seen: str
    source_file: str
    line_no: int


def resolve_collisions(tasks: list[Task], known: dict[str, IndexedTask]) -> list[Collision]:
    """Spec §7: on a duplicate ID, the task with the earlier ``first_seen`` keeps it.

    ``tasks`` must be in document order. ``known`` maps an ID already in the index
    to where it lives. The incumbent line (matching the indexed location) wins;
    otherwise the earliest line in document order wins. Losing tasks have
    ``task.id`` cleared so a later :func:`allocate` pass mints a fresh number.
    """
    groups: dict[str, list[Task]] = {}
    for task in tasks:
        if task.id is not None:
            groups.setdefault(task.id, []).append(task)

    collisions: list[Collision] = []
    for task_id, group in groups.items():
        if len(group) < 2:
            continue
        incumbent = known.get(task_id)
        winner = None
        if incumbent is not None:
            for t in group:
                if t.source_file == incumbent.source_file and t.line_no == incumbent.line_no:
                    winner = t
                    break
        if winner is None:
            winner = min(group, key=lambda t: t.line_no)
        for t in group:
            if t is winner:
                continue
            collisions.append(Collision(line_no=t.line_no, old_id=t.id))  # type: ignore[arg-type]
            t.id = None
    return collisions
