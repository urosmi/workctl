"""Dashboard web layer (dashboard-spec.md §7, §8; issues 06–10).

FastAPI ``TestClient`` against a temp copy of ``examples/vault/``. Every mutation
endpoint drives a real ``work`` subprocess and we assert the file change.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from workctl import index
from workctl.webui import server
from workctl.webui.work import WorkError

fastapi_testclient = pytest.importorskip("fastapi.testclient")
TestClient = fastapi_testclient.TestClient

SRC = Path(__file__).parent.parent / "src" / "workctl"


@pytest.fixture
def client(vault):
    index.scan(vault)
    with TestClient(server.create_app(vault)) as c:
        yield c


def _tasks(vault, area):
    return (vault / "areas" / area / "tasks.md").read_text()


def _block(vault, area, status):
    return _tasks(vault, area).split(f"## {status}", 1)[1].split("\n## ", 1)[0]


# --- issue 06: skeleton, gating, packaging ----------------------------------


def test_core_never_imports_webui_at_module_level():
    offenders = []
    for py in SRC.glob("*.py"):  # core modules only, not webui/
        tree = ast.parse(py.read_text(), str(py))
        for node in tree.body:  # module-level statements only
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith(("workctl.webui", ".webui")):
                offenders.append(py.name)
            if isinstance(node, ast.Import) and any(a.name.startswith("workctl.webui") for a in node.names):
                offenders.append(py.name)
    assert offenders == [], f"core imports webui at import time: {offenders}"


def test_dashboard_subcommand_prints_hint_without_the_extra(monkeypatch, capsys):
    from workctl import cli

    monkeypatch.setattr(cli, "_dashboard_available", lambda: False)
    rc = cli.main(["dashboard"])
    assert rc == 1
    assert "workctl[dashboard]" in capsys.readouterr().err


def test_free_port_starts_at_8787_and_climbs():
    import socket

    assert server._free_port() >= server.DEFAULT_PORT
    with socket.socket() as s:
        s.bind(("127.0.0.1", server.DEFAULT_PORT))
        assert server._free_port() > server.DEFAULT_PORT


def test_committed_bundle_is_served_and_spa_routes_fall_back(client):
    root = client.get("/")
    assert root.status_code == 200 and "<div id=\"root\">" in root.text
    deep = client.get("/area/general")  # a client-side route
    assert deep.status_code == 200 and "<div id=\"root\">" in deep.text
    assert "text/html" in deep.headers["content-type"]


def test_static_bundle_present_in_tree():
    assert (SRC / "webui" / "static" / "index.html").is_file()
    assert list((SRC / "webui" / "static" / "assets").glob("*.js"))


# --- issue 07: overview ----------------------------------------------------


def test_overview_lists_every_area_including_zero_task_ones(client, vault):
    cfg = vault / "config.toml"
    cfg.write_text(cfg.read_text() + '\n[areas.empty]\ntype = "area"\nprefix = "EMP"\n')
    body = client.post("/api/scan").json()
    names = {a["name"] for a in body["areas"]}
    assert names == {"general", "hiring", "api-gateway", "empty"}
    empty = next(a for a in body["areas"] if a["name"] == "empty")
    assert empty["counts"] == {"Todo": 0, "Doing": 0, "Blocked": 0, "Done": 0}
    assert empty["overdue"] == 0 and empty["stale"] == 0


def test_overview_counts_overdue_and_done_post_archive(client, vault):
    # Push GEN-2 into the past so it is overdue (nothing in the example vault is,
    # as of the fixture's clock).
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("`GEN-2`", "`GEN-2` due:2000-01-01"))
    body = client.post("/api/scan").json()
    general = next(a for a in body["areas"] if a["name"] == "general")
    assert general["overdue"] == 1
    assert general["counts"]["Done"] == 1  # GEN-5

    from workctl.webui.work import run_work

    run_work(vault, "archive", "general")
    after = client.get("/api/overview").json()
    assert next(a for a in after["areas"] if a["name"] == "general")["counts"]["Done"] == 0


def test_scan_endpoint_refreshes(client, vault):
    (vault / "areas" / "hiring" / "tasks.md").write_text(
        (vault / "areas" / "hiring" / "tasks.md").read_text().replace(
            "## Todo\n", "## Todo\n- A brand new task\n"
        )
    )
    body = client.post("/api/scan").json()
    hiring = next(a for a in body["areas"] if a["name"] == "hiring")
    assert hiring["counts"]["Todo"] == 3  # was 2 + the new line, now minted


# --- issue 08: area kanban (read-only) ------------------------------------


def test_area_detail_has_four_sorted_columns(client):
    area = client.get("/api/area/general").json()
    assert set(area["columns"]) == {"Todo", "Doing", "Blocked", "Done"}
    todo_ids = [c["id"] for c in area["columns"]["Todo"]]
    assert todo_ids == sorted(todo_ids, key=lambda i: (i.split("-")[0], int(i.split("-")[1])))


def test_area_card_fronts_carry_due_people_tags_and_from_badge(client):
    area = client.get("/api/area/general").json()
    cards = {c["id"]: c for col in area["columns"].values() for c in col}
    assert cards["GEN-1"]["due"] == "2026-09-02"
    assert cards["GEN-1"]["overdue"] is False  # future date, on the fixture clock
    assert cards["GEN-1"]["people"] == ["sarah-chen"]
    assert cards["GEN-1"]["tags"] == ["acme"]
    # GEN-6 is an un-promoted meeting action → Todo column, `from:` badge.
    assert cards["GEN-6"]["from_meeting"] == "2026-08-29-acme-sync"
    assert any(c["id"] == "GEN-6" for c in area["columns"]["Todo"])


def test_area_card_marks_overdue(client, vault):
    md = vault / "areas" / "general" / "tasks.md"
    md.write_text(md.read_text().replace("`GEN-2`", "`GEN-2` due:2000-01-01"))
    client.post("/api/scan")
    area = client.get("/api/area/general").json()
    gen2 = next(c for col in area["columns"].values() for c in col if c["id"] == "GEN-2")
    assert gen2["due"] == "2000-01-01" and gen2["overdue"] is True


def test_area_detail_panel_fields_are_present(client):
    area = client.get("/api/area/general").json()
    gen3 = next(c for col in area["columns"].values() for c in col if c["id"] == "GEN-3")
    assert gen3["status"] == "Doing"
    assert "revenue numbers" in gen3["body"]
    assert gen3["source_file"] == "areas/general/tasks.md"


def test_absent_repo_area_is_read_only(client, vault):
    cfg = vault / "config.toml"
    cfg.write_text(
        cfg.read_text() + '\n[areas.ghost]\ntype = "repo"\npath = "/no/such/repo/here"\nprefix = "GHO"\n'
    )
    area = client.get("/api/area/ghost").json()
    assert area["repo_missing"] is True
    assert area["read_only"] is True


def test_unknown_area_is_404(client):
    assert client.get("/api/area/nope").status_code == 404


# --- issue 09: drag card between columns ---------------------------------


def test_status_endpoint_moves_the_line(client, vault):
    r = client.post("/api/task/GEN-1/status", json={"status": "Doing"})
    assert r.status_code == 200
    assert "`GEN-1`" in _block(vault, "general", "Doing")
    assert "`GEN-1`" not in _block(vault, "general", "Todo")
    returned = r.json()["area"]
    assert any(c["id"] == "GEN-1" for c in returned["columns"]["Doing"])


def test_status_endpoint_stamps_and_strips_done(client, vault):
    client.post("/api/task/GEN-3/status", json={"status": "Done"})
    assert "done:" in _block(vault, "general", "Done")
    client.post("/api/task/GEN-3/status", json={"status": "Doing"})
    line = next(ln for ln in _tasks(vault, "general").splitlines() if "`GEN-3`" in ln)
    assert "done:" not in line


def test_status_endpoint_rejects_bad_status(client):
    assert client.post("/api/task/GEN-1/status", json={"status": "Later"}).status_code == 422


def test_status_endpoint_reports_conflict_as_reload_signal(client, monkeypatch):
    def boom(vault, *args):
        raise WorkError(list(args), 2, "", "error: tasks.md changed during the edit; re-run the command\n")

    monkeypatch.setattr(server, "run_work", boom)
    r = client.post("/api/task/GEN-1/status", json={"status": "Doing"})
    assert r.status_code == 409
    assert r.json()["detail"]["reload"] is True


def test_status_endpoint_meeting_action_is_rejected_not_500(client):
    # Promotion (issue 12) is the path for meeting actions; `work set` refuses them.
    r = client.post("/api/task/GEN-6/status", json={"status": "Doing"})
    assert r.status_code == 400
    assert "promote" in r.json()["detail"]["message"]


# --- issue 10: card inline edit ----------------------------------------


def test_patch_edits_title(client, vault):
    r = client.patch("/api/task/GEN-2", json={"title": "Book the offsite flight (final)"})
    assert r.status_code == 200
    assert "Book the offsite flight (final)" in _tasks(vault, "general")


def test_patch_clears_due(client, vault):
    client.patch("/api/task/GEN-1", json={"clear_due": True})
    line = next(ln for ln in _tasks(vault, "general").splitlines() if "`GEN-1`" in ln)
    assert "due:" not in line


def test_patch_sets_due(client, vault):
    client.patch("/api/task/GEN-2", json={"due": "2026-10-01"})
    assert "due:2026-10-01" in _tasks(vault, "general")


def test_patch_diffs_people_and_tags_to_add_rm_flags(client, vault):
    # GEN-1 currently @sarah-chen +acme → drop sarah, add tom, keep acme, add +urgent
    r = client.patch("/api/task/GEN-1", json={"people": ["tom-rivera"], "tags": ["acme", "urgent"]})
    assert r.status_code == 200
    line = next(ln for ln in _tasks(vault, "general").splitlines() if "`GEN-1`" in ln)
    assert "@sarah-chen" not in line
    assert "@tom-rivera" in line
    assert "+acme" in line and "+urgent" in line


def test_patch_rm_absent_value_is_noop(client, vault):
    before = _tasks(vault, "general")
    r = client.patch("/api/task/GEN-2", json={"people": []})  # GEN-2 has no people
    assert r.status_code == 200
    assert _tasks(vault, "general") == before


def test_patch_returns_body_and_source_read_only(client):
    payload = client.patch("/api/task/GEN-3", json={}).json()["area"]
    gen3 = next(c for col in payload["columns"].values() for c in col if c["id"] == "GEN-3")
    assert "revenue numbers" in gen3["body"]
    assert gen3["source_file"] == "areas/general/tasks.md"
