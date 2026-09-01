"""`work meeting rm` — archive a meeting note (dashboard-spec.md §6.3).

The note moves to ``archive/meetings/`` (not scanned, kept for the record); the
scan that follows drops the ``meetings`` row and tombstones its action lines.
"""

from __future__ import annotations

from workctl import index
from workctl.cli import main

SYNC = "2026-08-29-acme-sync"


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def test_meeting_rm_moves_the_note_into_archive(vault):
    src = vault / "meetings" / f"{SYNC}.md"
    original = src.read_text()

    assert _run(vault, "meeting", "rm", SYNC) == 0

    assert not src.exists()
    moved = vault / "archive" / "meetings" / f"{SYNC}.md"
    assert moved.read_text() == original


def test_meeting_rm_drops_the_index_rows_and_tombstones_actions(vault):
    index.scan(vault)
    _run(vault, "meeting", "rm", SYNC)

    conn = index.connect(vault)
    try:
        assert conn.execute("SELECT COUNT(*) FROM meetings").fetchone()[0] == 0
        # GEN-6 lived only in the note → gone; API-1 was promoted to an area file.
        gen6 = conn.execute("SELECT deleted_at FROM tasks WHERE id='GEN-6'").fetchone()
        assert gen6 is not None and gen6["deleted_at"] is not None
    finally:
        conn.close()


def test_meeting_rm_accepts_a_filename_or_path(vault):
    assert _run(vault, "meeting", "rm", f"meetings/{SYNC}.md") == 0
    assert (vault / "archive" / "meetings" / f"{SYNC}.md").exists()


def test_meeting_rm_unknown_slug_exits_2(vault, capsys):
    assert _run(vault, "meeting", "rm", "2020-01-01-nope") == 2
    assert "no meeting note" in capsys.readouterr().err


def test_meeting_rm_suffixes_on_an_archive_collision(vault):
    dest_dir = vault / "archive" / "meetings"
    dest_dir.mkdir(parents=True)
    (dest_dir / f"{SYNC}.md").write_text("an older archived copy\n")

    assert _run(vault, "meeting", "rm", SYNC) == 0
    assert (dest_dir / f"{SYNC}-2.md").exists()
    assert (dest_dir / f"{SYNC}.md").read_text() == "an older archived copy\n"
