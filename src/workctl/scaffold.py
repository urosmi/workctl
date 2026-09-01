"""``work person add`` and ``work meeting new`` — grow the vault (spec §8, §9.1).

Both write a skeleton file with the frontmatter the scanner expects and nothing
more; the operator fills in the prose. Neither touches the index — the next
``work scan`` picks the file up.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .config import ConfigError

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_DATED = re.compile(r"^\d{4}-\d{2}-\d{2}-")


def _yaml_list(items: list[str]) -> str:
    return "[" + ", ".join(items) + "]"


def person_add(
    vault: Path,
    slug: str,
    *,
    name: str | None = None,
    aliases: list[str] | None = None,
    org: str | None = None,
    role: str | None = None,
    relationship: str | None = None,
    email: str | None = None,
) -> Path:
    if not _SLUG.match(slug):
        raise ConfigError(f"person slug {slug!r} must be a lowercase slug")
    path = vault / "people" / f"{slug}.md"
    if path.is_file():
        raise ConfigError(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)

    fm = [f"id: {slug}", f"name: {name or slug}"]
    fm.append(f"aliases: {_yaml_list([a.lower() for a in (aliases or [])])}")
    for key, val in (("org", org), ("role", role), ("relationship", relationship), ("email", email)):
        if val:
            fm.append(f"{key}: {val}")
    path.write_text("---\n" + "\n".join(fm) + "\n---\n\n")
    return path


def meeting_new(
    vault: Path,
    slug: str,
    *,
    on: str | None = None,
    people: list[str] | None = None,
    tags: list[str] | None = None,
    area: str | None = None,
    body: str | None = None,
) -> Path:
    when = on or date.today().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", when):
        raise ConfigError(f"--date {when!r} must be YYYY-MM-DD")
    stem = slug if _DATED.match(slug) else f"{when}-{slug}"
    if not re.match(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*$", stem):
        raise ConfigError(f"meeting slug {slug!r} must be a lowercase slug")
    if area is not None and not _SLUG.match(area):
        raise ConfigError(f"--area {area!r} must be a lowercase slug")

    path = vault / "meetings" / f"{stem}.md"
    if path.is_file():
        raise ConfigError(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)

    fm = [
        f"date: {stem[:10]}",
        f"people: {_yaml_list([p.lower() for p in (people or [])])}",
        f"tags: {_yaml_list(tags or [])}",
    ]
    if area is not None:
        fm.append(f"area: {area}")
    # Without --body: the seeded scaffold. With --body: the caller (the dashboard
    # editor) supplies the whole note body, ``## Actions`` section included.
    if body is None:
        rest = "\n\n\n## Actions\n"
    else:
        rest = "\n\n" + (body if body.endswith("\n") else body + "\n")
    path.write_text("---\n" + "\n".join(fm) + "\n---" + rest)
    return path
