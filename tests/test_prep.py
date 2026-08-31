from __future__ import annotations

from workctl import index
from workctl.assist import prep


def test_prep_person_splits_tasks_by_direction(vault, capsys):
    index.scan(vault)
    # make GEN-1 (has @sarah-chen) Blocked so it shows as "waiting on them"
    md = vault / "areas" / "general" / "tasks.md"
    text = md.read_text().replace(
        "- Send the revised webhook spec `GEN-1` due:2026-09-02 @sarah-chen +acme\n", ""
    )
    text = text.replace(
        "## Blocked\n",
        "## Blocked\n- Send the revised webhook spec `GEN-1` due:2026-09-02 @sarah-chen +acme\n",
    )
    md.write_text(text)
    index.scan(vault)

    assert prep(vault, person="sarah") == 0
    out = capsys.readouterr().out
    assert "waiting on them:" in out
    assert "GEN-1" in out.split("waiting on them:")[1].split("my plate")[0]


def test_prep_person_lists_unresolved_prior_meeting_actions(vault, capsys):
    index.scan(vault)
    assert prep(vault, person="tom") == 0
    out = capsys.readouterr().out
    assert "unresolved actions from Acme sync" in out
    assert "API-1" in out


def test_prep_meeting_shows_every_attendee(vault, capsys):
    index.scan(vault)
    assert prep(vault, meeting="acme-sync") == 0
    out = capsys.readouterr().out
    assert "Sarah Chen" in out and "Tom Rivera" in out
    assert "open actions from this note:" in out


def test_prep_unresolvable_person_exits_nonzero(vault, capsys):
    index.scan(vault)
    assert prep(vault, person="nobody") == 1
    assert "could not resolve" in capsys.readouterr().out
