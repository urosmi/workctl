from __future__ import annotations

from workctl import index
from workctl.render import status


def test_status_needs_an_index_first(fresh_vault):
    assert "work scan" in status(fresh_vault)


def test_status_reports_counts_per_area(vault):
    index.scan(vault)
    out = status(vault)
    assert "general" in out and "hiring" in out
    assert "Doing:" in out  # GEN-3 and HIR-3 are in Doing
    assert "Draft the Q4 planning doc" in out


def test_status_flags_overdue_tasks(vault):
    tasks_md = vault / "areas" / "general" / "tasks.md"
    tasks_md.write_text(
        tasks_md.read_text().replace(
            "- Book the flight to the offsite `GEN-2`",
            "- Book the flight to the offsite `GEN-2` due:2000-01-01",
        )
    )
    index.scan(vault)
    out = status(vault)
    assert "Overdue:" in out
    assert "GEN-2" in out.split("Overdue:")[1]
