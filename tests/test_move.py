from __future__ import annotations

from workctl import index
from workctl.cli import main


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def _area_of(vault, tid):
    conn = index.connect(vault)
    try:
        return conn.execute("SELECT area FROM tasks WHERE id=?", (tid,)).fetchone()["area"]
    finally:
        conn.close()


def test_move_relocates_line_and_body_keeping_id(vault, capsys):
    index.scan(vault)
    assert _run(vault, "move", "GEN-3", "hiring") == 0

    general = (vault / "areas" / "general" / "tasks.md").read_text()
    hiring = (vault / "areas" / "hiring" / "tasks.md").read_text()
    assert "GEN-3" not in general.replace("<!-- GEN-3 moved to hiring", "")
    assert "- Draft the Q4 planning doc `GEN-3` +planning" in hiring
    assert "Outline is in the shared drive" in hiring  # body moved too
    assert "<!-- GEN-3 moved to hiring" in general  # stub left at origin
    assert _area_of(vault, "GEN-3") == "hiring"  # id kept its prefix, area changed


def test_move_places_task_under_its_original_status(vault):
    index.scan(vault)
    _run(vault, "move", "GEN-3", "hiring")  # GEN-3 was in Doing
    hiring = (vault / "areas" / "hiring" / "tasks.md").read_text()
    doing = hiring.split("## Doing")[1].split("## Blocked")[0]
    assert "`GEN-3`" in doing


def test_move_emits_a_moved_event(vault):
    index.scan(vault)
    _run(vault, "move", "GEN-3", "hiring")
    conn = index.connect(vault)
    try:
        ev = conn.execute("SELECT old, new FROM events WHERE task_id='GEN-3' AND field='moved'").fetchone()
    finally:
        conn.close()
    assert (ev["old"], ev["new"]) == ("general", "hiring")


def test_move_rejects_unknown_task_and_same_area(vault, capsys):
    index.scan(vault)
    assert _run(vault, "move", "ZZZ-1", "hiring") == 2
    assert "not a known task" in capsys.readouterr().err
    assert _run(vault, "move", "GEN-3", "general") == 2
    assert "already in" in capsys.readouterr().err


# --- issue 04: meeting-sourced tasks (ADR 0001) --------------------------------


def test_move_promotes_a_meeting_action_into_an_area_file(vault):
    index.scan(vault)
    # GEN-6 lives in the acme-sync meeting note, indexed under `general`
    assert _run(vault, "move", "GEN-6", "hiring") == 0

    meeting = (vault / "meetings" / "2026-08-29-acme-sync.md").read_text()
    hiring = (vault / "areas" / "hiring" / "tasks.md").read_text()
    assert "- Send Sarah the revised webhook spec `GEN-6`" in hiring
    assert "`GEN-6`" not in meeting.replace("<!-- GEN-6 moved to hiring", "")
    assert "<!-- GEN-6 moved to hiring" in meeting  # stub left in the note
    assert _area_of(vault, "GEN-6") == "hiring"


def test_move_promotes_a_meeting_action_into_its_own_indexed_area(vault):
    index.scan(vault)
    # API-1 is a meeting action already indexed under api-gateway (area: field)
    assert _run(vault, "move", "API-1", "api-gateway") == 0
    api = (vault / "areas" / "api-gateway" / "tasks.md").read_text()
    assert "- Fix retry backoff `API-1`" in api
    assert "<!-- API-1 moved to api-gateway" in (
        vault / "meetings" / "2026-08-29-acme-sync.md"
    ).read_text()
    # a second move now hits the ordinary "already there" guard
    assert _run(vault, "move", "API-1", "api-gateway") == 2


def test_move_meeting_action_keeps_id_and_lands_under_todo(vault):
    index.scan(vault)
    _run(vault, "move", "GEN-6", "hiring")
    hiring = (vault / "areas" / "hiring" / "tasks.md").read_text()
    todo = hiring.split("## Todo")[1].split("## Doing")[0]
    assert "`GEN-6`" in todo  # meeting actions are Todo


def test_move_area_file_tasks_still_move_after_the_fix(vault):
    index.scan(vault)
    assert _run(vault, "move", "GEN-3", "hiring") == 0
    assert "`GEN-3`" in (vault / "areas" / "hiring" / "tasks.md").read_text()
    assert _area_of(vault, "GEN-3") == "hiring"


def test_move_meeting_action_aborts_on_concurrent_edit(vault, monkeypatch, capsys):
    from workctl import mutate

    index.scan(vault)
    meeting = vault / "meetings" / "2026-08-29-acme-sync.md"
    real = mutate.safe_rewrite

    def racing(p, new_text, orig):
        if p == meeting:
            p.write_text(orig + "\n<!-- raced -->\n")  # external edit to the note
        return real(p, new_text, orig)

    monkeypatch.setattr(mutate, "safe_rewrite", racing)
    assert _run(vault, "move", "GEN-6", "hiring") == 2
    assert "changed during the edit" in capsys.readouterr().err
    assert "`GEN-6`" in meeting.read_text()  # the action line was not removed
