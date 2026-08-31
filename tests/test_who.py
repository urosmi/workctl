from __future__ import annotations

from workctl import index
from workctl.assist import who


def test_who_resolves_and_shows_context(vault, capsys):
    index.scan(vault)
    assert who(vault, "sarah", interactive=False) == 0
    out = capsys.readouterr().out
    assert "Sarah Chen  (sarah-chen)" in out
    assert "Platform lead" in out
    assert "my plate, involves them:" in out
    assert "HIR-3" in out


def test_who_unknown_prints_hint_and_exits_nonzero(vault, capsys):
    index.scan(vault)
    assert who(vault, "nobody", interactive=False) == 1
    assert "work person add nobody" in capsys.readouterr().out


def test_who_ambiguous_lists_candidates_nonzero(vault, capsys):
    (vault / "people" / "chris-lee.md").write_text("---\nname: Chris Lee\naliases: [chris]\n---\n")
    (vault / "people" / "chris-noor.md").write_text("---\nname: Chris Noor\naliases: [chris]\n---\n")
    index.scan(vault)
    assert who(vault, "chris", interactive=False) == 1
    out = capsys.readouterr().out
    assert "ambiguous" in out
    assert "chris-lee" in out and "chris-noor" in out
