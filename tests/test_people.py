from __future__ import annotations

from datetime import date

from workctl import index
from workctl.people import Resolver, load_people, person_aliases


def _write_person(vault, slug, body):
    (vault / "people" / f"{slug}.md").write_text(body)


def test_load_people_reads_frontmatter(vault):
    people, issues = load_people(vault)
    assert issues == []
    sarah = next(p for p in people if p.id == "sarah-chen")
    assert sarah.name == "Sarah Chen"
    assert sarah.aliases == ["sarah", "schen"]
    assert sarah.org == "Acme"
    assert sarah.notes_path == "people/sarah-chen.md"
    assert "Prefers written specs" in sarah.body


def test_person_aliases_include_id_and_name(vault):
    people, _ = load_people(vault)
    sarah = next(p for p in people if p.id == "sarah-chen")
    aliases = {a for a, _ in person_aliases(sarah)}
    assert {"sarah-chen", "sarah chen", "sarah", "schen"} <= aliases


def test_scan_populates_people_and_aliases(vault):
    index.scan(vault)
    conn = index.connect(vault)
    try:
        ids = {r["id"] for r in conn.execute("SELECT id FROM people")}
        assert ids == {"sarah-chen", "tom-rivera"}
        tom = {r["person_id"] for r in conn.execute("SELECT person_id FROM aliases WHERE alias='tom'")}
        assert tom == {"tom-rivera"}
    finally:
        conn.close()


def test_removing_a_person_file_drops_the_rows(vault):
    index.scan(vault)
    (vault / "people" / "tom-rivera.md").unlink()
    index.scan(vault)
    conn = index.connect(vault)
    try:
        assert {r["id"] for r in conn.execute("SELECT id FROM people")} == {"sarah-chen"}
        assert conn.execute("SELECT COUNT(*) c FROM aliases WHERE person_id='tom-rivera'").fetchone()["c"] == 0
    finally:
        conn.close()


def test_resolve_exact_and_unknown(vault):
    index.scan(vault)
    conn = index.connect(vault)
    try:
        r = Resolver(conn)
        assert r.resolve("schen").status == "ok"
        assert r.resolve("schen").person_id == "sarah-chen"
        assert r.resolve("nobody").status == "unknown"
    finally:
        conn.close()


def test_ambiguous_alias_uses_recency_rule(vault):
    # two people share the alias "chris"
    _write_person(vault, "chris-lee", "---\nname: Chris Lee\naliases: [chris]\n---\n")
    _write_person(vault, "chris-noor", "---\nname: Chris Noor\naliases: [chris]\n---\n")
    # a recent task mentions chris-lee only
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("## Todo\n", "## Todo\n- ping them `GEN-9` @chris-lee\n"))
    index.scan(vault)

    conn = index.connect(vault)
    try:
        today = date.fromisoformat(
            conn.execute("SELECT MAX(ts) m FROM events").fetchone()["m"][:10]
        )
        near = Resolver(conn, asof=today)
        assert near.resolve("chris").status == "ok"  # chris-lee seen today, chris-noor never
        assert near.resolve("chris").person_id == "chris-lee"

        far = Resolver(conn, asof=today.replace(year=today.year + 1))
        assert far.resolve("chris").status == "ambiguous"  # top candidate now >30d stale
    finally:
        conn.close()
