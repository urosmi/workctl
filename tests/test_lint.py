from __future__ import annotations

from workctl.lint import lint


def test_example_vault_is_clean(vault):
    report = lint(vault)
    assert report.exit_code == 0
    assert report.errors == []


def test_task_outside_heading_is_an_error(vault):
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text("- orphan\n" + tasks_md.read_text())
    report = lint(vault)
    assert report.exit_code == 1
    assert any(i.code == "task-outside-heading" for _, i in report.errors)


def test_noncanonical_heading_is_a_warning_not_an_error(vault):
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("## Todo", "## todo"))
    report = lint(vault)
    assert report.exit_code == 0
    assert any(i.code == "noncanonical-heading" for _, i in report.warnings)


def test_fix_canonicalises_headings(vault):
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("## Todo", "## todo"))
    lint(vault, fix=True)
    assert "## Todo" in tasks_md.read_text()
    assert "## todo" not in tasks_md.read_text()


def test_fix_mints_missing_ids(vault):
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("## Todo\n", "## Todo\n- new hire paperwork\n"))
    lint(vault, fix=True)
    assert "`HIR-5`" in tasks_md.read_text()


def test_dangling_dependency_is_an_error(vault):
    tasks_md = vault / "areas" / "hiring" / "tasks.md"
    tasks_md.write_text(tasks_md.read_text().replace("`HIR-1` +jd", "`HIR-1` +jd needs:HIR-99"))
    report = lint(vault)
    assert report.exit_code == 1
    assert any(i.code == "dangling-dep" for _, i in report.errors)
