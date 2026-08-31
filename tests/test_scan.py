from __future__ import annotations

from workctl import index
from workctl.ids import read_counters


def _rows(vault):
    conn = index.connect(vault)
    try:
        return {
            r["id"]: dict(r)
            for r in conn.execute("SELECT id, status, title, due, done, deleted_at FROM tasks")
        }
    finally:
        conn.close()


def test_first_scan_indexes_every_task_without_rewriting(vault):
    before = (vault / "areas" / "general" / "tasks.md").read_text()
    report = index.scan(vault)
    assert report.written == []  # example files already carry IDs
    assert (vault / "areas" / "general" / "tasks.md").read_text() == before
    rows = _rows(vault)
    # GEN-6 / API-1 are the meeting note's ## Actions (spec §8)
    assert set(rows) == {
        "GEN-1", "GEN-2", "GEN-3", "GEN-4", "GEN-5", "GEN-6",
        "HIR-1", "HIR-2", "HIR-3", "HIR-4", "API-1",
    }
    assert rows["GEN-4"]["status"] == "Blocked"


def test_second_scan_is_a_noop(vault):
    index.scan(vault)
    report = index.scan(vault)
    assert report.scanned == []
    assert report.events == 0
    assert len(report.skipped) == 4  # general, hiring, api-gateway, the meeting note


def test_missing_id_is_minted_and_written_back(vault):
    index.scan(vault)
    tasks_md = vault / "areas" / "general" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("## Todo\n", "## Todo\n- Call the vendor\n"))
    report = index.scan(vault)
    assert ("GEN-7", "Call the vendor") in report.minted
    assert "`GEN-7`" in tasks_md.read_text()
    assert read_counters(vault)["GEN"] == 7


def test_removing_a_line_tombstones_the_task(vault):
    index.scan(vault)
    tasks_md = vault / "areas" / "general" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("- Book the flight to the offsite `GEN-2`\n", ""))
    report = index.scan(vault)
    assert "GEN-2" in report.tombstoned
    assert _rows(vault)["GEN-2"]["deleted_at"] is not None


def test_status_change_emits_an_event(vault):
    index.scan(vault)
    tasks_md = vault / "areas" / "general" / "tasks.md"
    text = tasks_md.read_text()
    text = text.replace("- Book the flight to the offsite `GEN-2`\n", "")
    text = text.replace("## Doing\n", "## Doing\n- Book the flight to the offsite `GEN-2`\n")
    tasks_md.write_text(text)
    index.scan(vault)
    conn = index.connect(vault)
    try:
        evs = conn.execute(
            "SELECT field, old, new FROM events WHERE task_id='GEN-2' AND field='status'"
        ).fetchall()
    finally:
        conn.close()
    assert (evs[0]["old"], evs[0]["new"]) == ("Todo", "Doing")


def test_rebuild_reproduces_the_index(vault):
    index.scan(vault)
    before = _rows(vault)
    index.rebuild(vault)
    after = _rows(vault)
    assert {k: (v["status"], v["title"], v["due"]) for k, v in before.items()} == {
        k: (v["status"], v["title"], v["due"]) for k, v in after.items()
    }


def test_writeback_deferred_when_file_changes_mid_scan(vault, monkeypatch):
    index.scan(vault)
    tasks_md = vault / "areas" / "general" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("## Todo\n", "## Todo\n- late addition\n"))

    real = index.resolve_collisions

    def racing(tasks, known):
        # simulate a concurrent editor touching the file after it was read
        tasks_md.write_text(tasks_md.read_text() + "\n<!-- external edit -->\n")
        return real(tasks, known)

    monkeypatch.setattr(index, "resolve_collisions", racing)
    report = index.scan(vault)
    assert str(tasks_md.relative_to(vault)) in report.write_deferred
    assert "`GEN-7`" not in tasks_md.read_text()
    assert read_counters(vault)["GEN"] == 6  # unchanged: the deferred write never bumped it
