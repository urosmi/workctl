from __future__ import annotations

from workctl import index, mutate, render
from workctl.cli import main


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def _task(vault, tid):
    conn = index.connect(vault)
    try:
        r = conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def _line(vault, area, tid):
    for ln in (vault / "areas" / area / "tasks.md").read_text().splitlines():
        if f"`{tid}`" in ln:
            return ln
    return None


def _block(vault, area, status):
    text = (vault / "areas" / area / "tasks.md").read_text()
    after = text.split(f"## {status}", 1)[1]
    return after.split("\n## ", 1)[0]


# --- issue 01: work set --status ------------------------------------------------


def test_set_status_moves_the_line_between_headings(vault):
    index.scan(vault)
    assert _run(vault, "set", "GEN-1", "--status", "Doing") == 0
    assert "`GEN-1`" in _block(vault, "general", "Doing")
    assert "`GEN-1`" not in _block(vault, "general", "Todo")
    assert _task(vault, "GEN-1")["status"] == "Doing"


def test_set_status_stamps_done_on_entering_and_strips_on_leaving(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-3", "--status", "Done")
    line = _line(vault, "general", "GEN-3")
    assert f"done:{render._today()}" in line
    assert _task(vault, "GEN-3")["done"] == render._today()

    _run(vault, "set", "GEN-3", "--status", "Doing")
    assert "done:" not in _line(vault, "general", "GEN-3")
    assert _task(vault, "GEN-3")["done"] is None


def test_set_status_preserves_body_and_other_fields_verbatim(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-3", "--status", "Blocked")
    text = (vault / "areas" / "general" / "tasks.md").read_text()
    assert "  Outline is in the shared drive; needs the revenue numbers before it can go out." in text
    assert "- Draft the Q4 planning doc `GEN-3` +planning" in text  # title/id/tag untouched


def test_set_status_noop_when_already_there(vault, capsys):
    index.scan(vault)
    assert _run(vault, "set", "GEN-1", "--status", "Todo") == 0
    assert "nothing to change" in capsys.readouterr().out


def test_set_aborts_on_concurrent_external_edit(vault, monkeypatch, capsys):
    index.scan(vault)
    path = vault / "areas" / "general" / "tasks.md"
    real = mutate.safe_rewrite

    def racing(p, new_text, orig):
        p.write_text(orig + "\n<!-- sneaked in -->\n")  # someone else writes first
        return real(p, new_text, orig)

    monkeypatch.setattr(mutate, "safe_rewrite", racing)
    assert _run(vault, "set", "GEN-1", "--status", "Doing") == 2
    assert "changed during the edit" in capsys.readouterr().err
    assert "sneaked in" in path.read_text()
    assert "`GEN-1`" in _block(vault, "general", "Todo")  # no partial move


def test_set_rejects_meeting_action(vault, capsys):
    index.scan(vault)
    assert _run(vault, "set", "GEN-6", "--status", "Doing") == 2
    assert "meeting action" in capsys.readouterr().err


def test_set_requires_a_change_flag(vault, capsys):
    index.scan(vault)
    assert _run(vault, "set", "GEN-1") == 2
    assert "--status" in capsys.readouterr().err


def test_set_scan_reflects_the_new_status(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-4", "--status", "Doing")
    assert _task(vault, "GEN-4")["status"] == "Doing"


# --- issue 02: work set field edits ------------------------------------------


def test_set_fields_compose_and_reemit_in_canonical_order(vault):
    index.scan(vault)
    _run(
        vault, "set", "GEN-2",
        "--title", "Book the offsite flight",
        "--due", "2026-10-01",
        "--add-person", "tom-rivera",
        "--add-tag", "travel",
    )
    assert _line(vault, "general", "GEN-2") == (
        "- Book the offsite flight `GEN-2` due:2026-10-01 @tom-rivera +travel"
    )


def test_set_clear_due_and_rm_person(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-1", "--clear-due", "--rm-person", "sarah-chen")
    line = _line(vault, "general", "GEN-1")
    assert "due:" not in line
    assert "@sarah-chen" not in line


def test_set_rm_absent_value_is_a_noop_not_an_error(vault):
    index.scan(vault)
    # removing a value the line never had is defined as a no-op, not an error
    assert _run(vault, "set", "GEN-4", "--rm-tag", "nope", "--rm-person", "nobody") == 0
    assert _line(vault, "general", "GEN-4") == "- Publish the postmortem `GEN-4` @tom-rivera"
    assert _task(vault, "GEN-4")["status"] == "Blocked"


def test_set_rm_absent_with_a_real_change_still_applies_the_change(vault):
    index.scan(vault)
    assert _run(vault, "set", "GEN-4", "--rm-tag", "nope", "--add-tag", "ops") == 0
    assert "+ops" in _line(vault, "general", "GEN-4")


def test_set_preserves_body_needs_note_on_field_edit(vault):
    index.scan(vault)
    path = vault / "areas" / "general" / "tasks.md"
    path.write_text(
        path.read_text().replace(
            "- Draft the Q4 planning doc `GEN-3` +planning",
            "- Draft the Q4 planning doc `GEN-3` +planning needs:GEN-1 ->notes/q4.md",
        )
    )
    index.scan(vault)
    _run(vault, "set", "GEN-3", "--title", "Draft the Q4 plan")
    line = _line(vault, "general", "GEN-3")
    assert "needs:GEN-1" in line and "->notes/q4.md" in line
    assert "  Outline is in the shared drive" in path.read_text()


def test_set_field_edit_reflected_in_index(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-2", "--due", "2026-12-31", "--add-tag", "urgent")
    row = _task(vault, "GEN-2")
    assert row["due"] == "2026-12-31"
    conn = index.connect(vault)
    try:
        tags = {r["tag"] for r in conn.execute("SELECT tag FROM task_tags WHERE task_id='GEN-2'")}
    finally:
        conn.close()
    assert "urgent" in tags


def test_set_status_and_fields_together(vault):
    index.scan(vault)
    _run(vault, "set", "GEN-1", "--status", "Done", "--add-tag", "shipped")
    line = _line(vault, "general", "GEN-1")
    assert "+shipped" in line and "done:" in line
    assert "`GEN-1`" in _block(vault, "general", "Done")


def test_set_rejects_bad_due(vault, capsys):
    index.scan(vault)
    assert _run(vault, "set", "GEN-1", "--due", "not-a-date") == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err
