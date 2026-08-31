from __future__ import annotations

from workctl.parse import parse_tasks_file, reconstruct


def _one(text):
    pf = parse_tasks_file(text, "t.md")
    return pf, (pf.tasks[0] if pf.tasks else None)


def test_fields_parsed_from_end():
    _, t = _one("## Todo\n- Rotate the signing keys `API-42` due:2026-09-12 +security @sarah-chen\n")
    assert t.title == "Rotate the signing keys"
    assert t.id == "API-42"
    assert t.due == "2026-09-12"
    assert t.tags == ["security"]
    assert t.people == ["sarah-chen"]


def test_title_may_contain_colon_at_and_plus():
    _, t = _one("## Todo\n- Email bob@corp about C++: the sequel `GEN-1`\n")
    assert t.title == "Email bob@corp about C++: the sequel"
    assert t.id == "GEN-1"


def test_naive_line_without_id_is_valid():
    _, t = _one("## Todo\n- Rotate the signing keys\n")
    assert t.id is None
    assert t.title == "Rotate the signing keys"


def test_body_is_opaque_blob():
    _, t = _one("## Doing\n- Fix token refresh race `API-38`\n  Only under concurrent refresh.\n  Trace in the note.\n")
    assert t.body == "  Only under concurrent refresh.\n  Trace in the note."


def test_heading_casing_is_a_warning_and_fixable():
    pf, t = _one("## todo\n- do the thing `GEN-1`\n")
    assert t.status == "Todo"
    codes = [i.code for i in pf.issues]
    assert "noncanonical-heading" in codes
    assert reconstruct(pf, {}, fix_headings=True).startswith("## Todo\n")


def test_task_outside_heading_is_an_error():
    pf = parse_tasks_file("- orphan task\n", "t.md")
    assert pf.tasks == []
    assert any(i.code == "task-outside-heading" and i.severity == "error" for i in pf.issues)


def test_unknown_field_is_a_warning_and_preserved():
    pf, t = _one("## Todo\n- ship it `GEN-1` priority:high\n")
    assert ("priority", "high") in t.unknown
    assert any(i.code == "unknown-field" and i.severity == "warning" for i in pf.issues)


def test_leading_h1_is_decorative():
    pf = parse_tasks_file("# my project\n\n- still orphaned\n", "t.md")
    assert any(i.code == "task-outside-heading" for i in pf.issues)


def test_reconstruct_inserts_minted_id_in_canonical_position():
    pf = parse_tasks_file("## Todo\n- ship it due:2026-01-01 +rel\n", "t.md")
    out = reconstruct(pf, {2: "GEN-7"})
    assert out.splitlines()[1] == "- ship it `GEN-7` due:2026-01-01 +rel"
