from __future__ import annotations

from workctl import changes, index
from workctl.cli import main


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def test_diff_shows_all_history_before_first_ack(vault, capsys):
    index.scan(vault)
    _run(vault, "diff")
    out = capsys.readouterr().out
    assert "no ack yet" in out
    assert "GEN-1" in out and "created" in out


def test_ack_then_diff_is_empty_until_next_change(vault, capsys):
    index.scan(vault)
    _run(vault, "ack")
    _run(vault, "diff")
    assert "no changes since" in capsys.readouterr().out

    _run(vault, "new", "a fresh task")
    _run(vault, "diff")
    out = capsys.readouterr().out
    assert "a fresh task" in out and "created" in out
    assert "GEN-1" not in out  # earlier history stays acked


def test_diff_never_advances_the_pointer(vault):
    index.scan(vault)
    _run(vault, "ack")
    before = changes.read_ack(vault)
    _run(vault, "new", "another task")
    _run(vault, "diff")
    assert changes.read_ack(vault) == before


def test_diff_labels_archived_distinctly_from_disappeared(vault, capsys):
    index.scan(vault)
    _run(vault, "ack")
    _run(vault, "archive", "general")  # GEN-5 is Done
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("- Reference checks for candidate 2 `HIR-3` @sarah-chen\n", ""))
    index.scan(vault)
    _run(vault, "diff")
    out = capsys.readouterr().out
    assert "GEN-5" in out and "archived" in out
    assert "HIR-3" in out and "disappeared from file" in out
