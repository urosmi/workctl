from __future__ import annotations

from workctl import index
from workctl.meetings import parse_meeting


def _task(vault, tid):
    conn = index.connect(vault)
    try:
        r = conn.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def test_parse_meeting_reads_frontmatter_and_actions():
    m = parse_meeting(
        "---\ndate: 2026-08-29\npeople: [sarah-chen]\n---\n\nnotes\n\n"
        "## Actions\n- do a thing @sarah-chen due:2026-09-02\n- other thing area:hiring\n",
        "meetings/2026-08-29-acme-sync.md",
    )
    assert m.date == "2026-08-29"
    assert m.people == ["sarah-chen"]
    assert m.title == "Acme sync"
    assert [a.title for a in m.actions] == ["do a thing", "other thing"]
    assert m.actions[1].area == "hiring"


def test_scan_indexes_actions_as_tasks_in_the_meeting_note(vault):
    index.scan(vault)
    row = _task(vault, "GEN-6")
    assert row["source_file"] == "meetings/2026-08-29-acme-sync.md"
    assert row["status"] == "Todo"
    assert row["area"] == "general"  # no area: field → default


def test_action_area_field_selects_the_prefix(vault):
    index.scan(vault)
    row = _task(vault, "API-1")
    assert row["area"] == "api-gateway"
    assert row["title"] == "Fix retry backoff"


def test_meeting_rows_and_attendees_are_recorded(vault):
    index.scan(vault)
    conn = index.connect(vault)
    try:
        mtg = conn.execute("SELECT date, title FROM meetings").fetchone()
        assert mtg["date"] == "2026-08-29"
        people = {r["person_id"] for r in conn.execute("SELECT person_id FROM meeting_people")}
        assert people == {"sarah-chen", "tom-rivera"}
    finally:
        conn.close()


def test_action_without_id_is_minted_and_written_into_the_note(vault):
    mpath = vault / "meetings" / "2026-08-29-acme-sync.md"
    mpath.write_text(mpath.read_text().replace("## Actions\n", "## Actions\n- chase the contract\n"))
    report = index.scan(vault)
    assert any(t == "chase the contract" for _, t in report.minted)
    new_id = next(i for i, t in report.minted if t == "chase the contract")
    assert new_id.startswith("GEN-")
    assert f"`{new_id}`" in mpath.read_text()  # written back into the note (spec §8)


def test_removing_an_action_tombstones_it(vault):
    index.scan(vault)
    mpath = vault / "meetings" / "2026-08-29-acme-sync.md"
    mpath.write_text(mpath.read_text().replace("- Fix retry backoff `API-1` area:api-gateway\n", ""))
    report = index.scan(vault)
    assert "API-1" in report.tombstoned
    assert _task(vault, "API-1")["deleted_at"] is not None
