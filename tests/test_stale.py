from __future__ import annotations

from workctl import index
from workctl.assist import stale


def test_stale_reports_doing_and_blocked_only(vault):
    index.scan(vault)
    out = stale(vault, days=0)
    assert "GEN-3" in out  # Doing
    assert "GEN-4" in out  # Blocked
    assert "GEN-1" not in out  # Todo
    assert "GEN-5" not in out  # Done


def test_stale_threshold_hides_fresh_tasks(vault):
    index.scan(vault)
    assert "nothing idle longer than 5 days" in stale(vault, days=5)


def test_stale_annotates_the_blocker(vault):
    index.scan(vault)
    out = stale(vault, days=0)
    line = next(line for line in out.splitlines() if "GEN-4" in line)
    assert "blocked on Tom Rivera since" in line


def test_stale_uses_last_status_transition(vault):
    index.scan(vault)
    md = vault / "areas" / "general" / "tasks.md"
    # move GEN-2 (Todo) into Doing — its clock should start now, not at first_seen
    text = md.read_text().replace("- Book the flight to the offsite `GEN-2`\n", "")
    text = text.replace("## Doing\n", "## Doing\n- Book the flight to the offsite `GEN-2`\n")
    md.write_text(text)
    index.scan(vault)
    assert "GEN-2" in stale(vault, days=0)
    assert "GEN-2" not in stale(vault, days=1)
