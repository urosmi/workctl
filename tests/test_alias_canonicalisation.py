from __future__ import annotations

from workctl import index


def _people(vault, tid):
    conn = index.connect(vault)
    try:
        return {r["person_id"] for r in conn.execute("SELECT person_id FROM task_people WHERE task_id=?", (tid,))}
    finally:
        conn.close()


def test_unambiguous_alias_is_rewritten_in_place(vault):
    index.scan(vault)
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("## Todo\n", "## Todo\n- ping the client `GEN-9` @sarah +acme\n"))
    report = index.scan(vault)

    assert str(md.relative_to(vault)) in report.written
    line = next(line for line in md.read_text().splitlines() if "ping the client" in line)
    assert line == "- ping the client `GEN-9` @sarah-chen +acme"  # order preserved, alias canonicalised
    assert _people(vault, "GEN-9") == {"sarah-chen"}


def test_alias_in_the_title_is_left_alone(vault):
    index.scan(vault)
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("## Todo\n", "## Todo\n- ask @sarah about the spec `GEN-9`\n"))
    index.scan(vault)
    line = next(line for line in md.read_text().splitlines() if "about the spec" in line)
    assert line == "- ask @sarah about the spec `GEN-9`"  # @sarah is title text, not a field


def test_unknown_mention_is_left_with_a_warning(vault):
    index.scan(vault)
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("## Todo\n", "## Todo\n- loop them in `GEN-9` @mystery\n"))
    report = index.scan(vault)
    assert "`GEN-9` @mystery" in md.read_text()
    assert any(i.code == "unresolved-person" for _, i in report.issues)


def test_canonicalisation_alone_does_not_bump_counters(vault):
    index.scan(vault)
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("`GEN-1` due:2026-09-02 @sarah-chen", "`GEN-1` due:2026-09-02 @schen"))
    from workctl.ids import read_counters

    before = read_counters(vault)
    index.scan(vault)
    assert "@sarah-chen" in md.read_text()
    assert read_counters(vault) == before
