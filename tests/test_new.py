from __future__ import annotations

from workctl import index
from workctl.cli import main
from workctl.ids import read_counters


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def _task(vault, tid):
    conn = index.connect(vault)
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def test_new_appends_to_default_area_and_mints_next_id(vault, capsys):
    index.scan(vault)
    assert _run(vault, "new", "book the venue") == 0
    assert "GEN-7" in capsys.readouterr().out  # GEN-6 is the meeting note's action
    md = (vault / "areas" / "general" / "tasks.md").read_text()
    assert "- book the venue `GEN-7`" in md
    assert md.index("`GEN-7`") > md.index("`GEN-2`")  # end of the Todo block
    assert read_counters(vault)["GEN"] == 7
    assert _task(vault, "GEN-7")["status"] == "Todo"


def test_new_with_explicit_area_and_fields_in_canonical_order(vault):
    index.scan(vault)
    _run(vault, "new", "hiring", "email the candidate", "--due", "2026-09-10",
         "--person", "sarah-chen", "--tag", "urgent")
    line = next(
        line for line in (vault / "areas" / "hiring" / "tasks.md").read_text().splitlines()
        if "email the candidate" in line
    )
    assert line == "- email the candidate `HIR-5` due:2026-09-10 @sarah-chen +urgent"


def test_new_rejects_unknown_area(vault, capsys):
    index.scan(vault)
    assert _run(vault, "new", "nope", "a title") == 2
    assert "unknown area" in capsys.readouterr().err


def test_new_rejects_too_many_positionals(vault, capsys):
    assert _run(vault, "new", "a", "b", "c") == 2
    assert "usage" in capsys.readouterr().err


def test_new_on_missing_repo_path_errors(vault, capsys):
    index.scan(vault)
    (vault / "config.toml").write_text(
        (vault / "config.toml").read_text()
        + '\n[areas.svc]\ntype = "repo"\npath = "/no/such/repo"\nprefix = "SVC"\n'
    )
    assert _run(vault, "new", "svc", "do the thing") == 2
    assert "does not exist" in capsys.readouterr().err
