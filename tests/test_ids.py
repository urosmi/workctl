from __future__ import annotations

from workctl.ids import IndexedTask, allocate, read_counters, resolve_collisions, write_counters
from workctl.parse import parse_tasks_file


def _tasks(text):
    return parse_tasks_file(text, "t.md").tasks


def test_allocate_in_document_order_and_bumps_counter():
    tasks = _tasks("## Todo\n- a\n- b `GEN-9`\n- c\n")
    minted, counter = allocate(tasks, "GEN", 4)
    assert minted == {2: "GEN-5", 4: "GEN-6"}
    assert counter == 6
    assert [t.id for t in tasks] == ["GEN-5", "GEN-9", "GEN-6"]


def test_counters_roundtrip(tmp_path):
    write_counters(tmp_path, {"GEN": 5, "API": 12})
    assert read_counters(tmp_path) == {"API": 12, "GEN": 5}


def test_missing_counters_file_is_empty(tmp_path):
    assert read_counters(tmp_path) == {}


def test_collision_incumbent_keeps_id():
    tasks = _tasks("## Todo\n- original `GEN-1`\n- pasted copy `GEN-1`\n")
    known = {"GEN-1": IndexedTask(first_seen="2026-01-01T00:00:00+00:00", source_file="t.md", line_no=2)}
    collisions = resolve_collisions(tasks, known)
    assert [c.line_no for c in collisions] == [3]
    assert tasks[0].id == "GEN-1"
    assert tasks[1].id is None


def test_collision_without_index_keeps_earliest_line():
    tasks = _tasks("## Todo\n- one `GEN-1`\n- two `GEN-1`\n")
    collisions = resolve_collisions(tasks, {})
    assert [c.line_no for c in collisions] == [3]
    assert tasks[0].id == "GEN-1" and tasks[1].id is None
