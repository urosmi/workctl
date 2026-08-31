from __future__ import annotations

from workctl import index
from workctl.cli import main
from workctl.ids import read_counters


def _run(vault, *argv):
    return main(["--vault", str(vault), *argv])


def _row(vault, tid):
    conn = index.connect(vault)
    try:
        r = conn.execute("SELECT deleted_at FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def test_archive_moves_done_tasks_to_year_file(vault, capsys):
    index.scan(vault)
    assert _run(vault, "archive", "general") == 0
    general = (vault / "areas" / "general" / "tasks.md").read_text()
    assert "GEN-5" not in general
    archived = (vault / "archive" / "general-2026.md").read_text()
    assert "- Renew the TLS cert `GEN-5` done:2026-08-20" in archived


def test_archive_before_filters_by_done_date(vault):
    index.scan(vault)
    # add a recently-done task
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("## Done\n", "## Done\n- Recent thing `GEN-9` done:2026-08-30\n"))
    index.scan(vault)
    _run(vault, "archive", "general", "--before", "2026-08-25")
    remaining = md.read_text()
    assert "GEN-5" not in remaining  # done 2026-08-20, before cutoff
    assert "GEN-9" in remaining  # done 2026-08-30, kept


def test_archive_sets_deleted_at_and_leaves_counters_untouched(vault):
    index.scan(vault)
    counters_before = read_counters(vault)
    _run(vault, "archive", "general")
    assert _row(vault, "GEN-5")["deleted_at"] is not None
    assert read_counters(vault) == counters_before  # IDs never reused (spec §7)


def test_archive_emits_archived_event(vault):
    index.scan(vault)
    _run(vault, "archive", "general")
    conn = index.connect(vault)
    try:
        ev = conn.execute("SELECT field FROM events WHERE task_id='GEN-5' AND field='archived'").fetchone()
    finally:
        conn.close()
    assert ev is not None


def test_archive_rescan_is_a_noop(vault, capsys):
    index.scan(vault)
    _run(vault, "archive", "general")
    capsys.readouterr()
    report = index.scan(vault)
    assert report.tombstoned == []
    assert report.events == 0


def test_archive_nothing_to_do(vault, capsys):
    index.scan(vault)
    _run(vault, "archive", "general")
    capsys.readouterr()
    _run(vault, "archive", "general")
    assert "nothing to archive" in capsys.readouterr().out
