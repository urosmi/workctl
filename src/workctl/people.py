"""People files and alias resolution (spec §9).

A ``people/<slug>.md`` file holds only durable context in its frontmatter; the body
is opaque prose. Everything else about a person — meetings attended, open tasks,
last contact — is derived from the index.

Resolution is coded rules, never judgement (spec §9.1):

* one exact alias match  → resolve silently
* several matches        → resolve only if the top candidate was seen ≤30 days ago
                           and no other ≤90 days; otherwise the caller must ask
* no match               → unknown; the caller offers to create the file
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .frontmatter import parse_frontmatter
from .parse import ParseIssue


def people_dir(vault: Path) -> Path:
    return vault / "people"


def known_person_slugs(vault: Path) -> set[str]:
    d = people_dir(vault)
    return {p.stem for p in d.glob("*.md")} if d.is_dir() else set()


@dataclass
class Person:
    id: str
    name: str | None = None
    aliases: list[str] = field(default_factory=list)
    org: str | None = None
    role: str | None = None
    relationship: str | None = None
    email: str | None = None
    notes_path: str | None = None
    body: str = ""


def load_people(vault: Path) -> tuple[list[Person], list[tuple[str, ParseIssue]]]:
    d = people_dir(vault)
    if not d.is_dir():
        return [], []
    people: list[Person] = []
    issues: list[tuple[str, ParseIssue]] = []
    for p in sorted(d.glob("*.md")):
        rel = f"people/{p.name}"
        fm = parse_frontmatter(p.read_text())
        issues.extend((rel, i) for i in fm.issues)
        declared = fm.as_str("id")
        if declared and declared != p.stem:
            issues.append((
                rel,
                ParseIssue(
                    "person-id-mismatch", 1,
                    f"frontmatter id {declared!r} != filename {p.stem!r}; filename wins", "warning",
                ),
            ))
        people.append(
            Person(
                id=p.stem,
                name=fm.as_str("name"),
                aliases=[a.lower() for a in fm.as_list("aliases")],
                org=fm.as_str("org"),
                role=fm.as_str("role"),
                relationship=fm.as_str("relationship"),
                email=fm.as_str("email"),
                notes_path=rel,
                body=fm.body.strip(),
            )
        )
    return people, issues


def person_aliases(person: Person) -> list[tuple[str, float]]:
    """Every string that resolves to this person. All weight 1.0 in M2 (spec §9)."""
    out: dict[str, float] = {person.id.lower(): 1.0}
    if person.name:
        out.setdefault(person.name.lower(), 1.0)
    for a in person.aliases:
        out.setdefault(a, 1.0)
    return list(out.items())


def _as_date(s: str) -> date | None:
    try:
        return date.fromisoformat(s[:10])
    except (ValueError, TypeError):
        return None


@dataclass
class Resolution:
    status: str  # "ok" | "ambiguous" | "unknown"
    query: str = ""
    person_id: str | None = None
    candidates: list[tuple[str, int | None]] = field(default_factory=list)  # (id, days_since_contact)


class Resolver:
    """Alias resolution against the ``aliases`` table, as of a given date."""

    def __init__(self, conn, asof: date | None = None):
        self.conn = conn
        self.asof = asof or date.today()
        self._by_alias: dict[str, list[str]] = {}
        for r in conn.execute("SELECT alias, person_id FROM aliases"):
            self._by_alias.setdefault(r["alias"], []).append(r["person_id"])
        self._contact: dict[str, date | None] = {}

    def last_contact(self, person_id: str) -> date | None:
        if person_id in self._contact:
            return self._contact[person_id]
        dates: list[date] = []
        r = self.conn.execute(
            "SELECT MAX(m.date) d FROM meetings m "
            "JOIN meeting_people mp ON mp.path = m.path WHERE mp.person_id = ?",
            (person_id,),
        ).fetchone()
        if r and r["d"] and (d := _as_date(r["d"])):
            dates.append(d)
        r = self.conn.execute(
            "SELECT MAX(e.ts) t FROM events e "
            "JOIN task_people tp ON tp.task_id = e.task_id WHERE tp.person_id = ?",
            (person_id,),
        ).fetchone()
        if r and r["t"] and (d := _as_date(r["t"])):
            dates.append(d)
        self._contact[person_id] = max(dates) if dates else None
        return self._contact[person_id]

    def _days_since(self, person_id: str) -> int | None:
        lc = self.last_contact(person_id)
        return (self.asof - lc).days if lc else None

    def resolve(self, name: str) -> Resolution:
        cands = self._by_alias.get(name.lower(), [])
        if not cands:
            return Resolution("unknown", query=name)
        if len(cands) == 1:
            return Resolution("ok", query=name, person_id=cands[0])

        ranked = sorted(cands, key=lambda pid: (self._days_since(pid) is None, self._days_since(pid) or 1 << 30))
        d_top = self._days_since(ranked[0])
        d_next = self._days_since(ranked[1])
        if d_top is not None and d_top <= 30 and (d_next is None or d_next > 90):
            return Resolution("ok", query=name, person_id=ranked[0])
        return Resolution(
            "ambiguous", query=name, candidates=[(pid, self._days_since(pid)) for pid in ranked]
        )
