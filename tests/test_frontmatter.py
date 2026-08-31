from __future__ import annotations

from workctl.frontmatter import parse_frontmatter


def test_scalars_and_lists():
    fm = parse_frontmatter(
        "---\n"
        "date: 2026-08-29\n"
        "people: [sarah-chen, tom-rivera]\n"
        "tags: [acme]\n"
        "title: Acme sync\n"
        "---\n"
        "\nBody text here.\n"
    )
    assert fm.issues == []
    assert fm.as_str("date") == "2026-08-29"
    assert fm.as_list("people") == ["sarah-chen", "tom-rivera"]
    assert fm.as_list("tags") == ["acme"]
    assert fm.as_str("title") == "Acme sync"
    assert fm.body.strip() == "Body text here."
    assert fm.body_start_line == 7


def test_quotes_stripped_and_empty_list():
    fm = parse_frontmatter('---\nname: "Sarah Chen"\naliases: []\n---\nx\n')
    assert fm.as_str("name") == "Sarah Chen"
    assert fm.as_list("aliases") == []


def test_no_frontmatter_returns_whole_text():
    fm = parse_frontmatter("# just a heading\n- a task\n")
    assert fm.fields == {}
    assert fm.body == "# just a heading\n- a task\n"
    assert fm.body_start_line == 1


def test_unterminated_fence_is_not_frontmatter():
    fm = parse_frontmatter("---\ndate: 2026-08-29\nno closing fence\n")
    assert fm.fields == {}


def test_nested_yaml_is_an_issue_and_frontmatter_is_dropped():
    fm = parse_frontmatter("---\nperson:\n  name: Sarah\n---\nbody\n")
    assert fm.fields == {}
    assert any(i.code == "bad-frontmatter" for i in fm.issues)
    assert fm.issues[0].line_no == 3


def test_as_list_promotes_a_scalar():
    fm = parse_frontmatter("---\npeople: sarah-chen\n---\n")
    assert fm.as_list("people") == ["sarah-chen"]


def test_lint_surfaces_a_malformed_meeting_frontmatter(vault):
    from workctl.lint import lint

    (vault / "meetings" / "2026-09-02-bad.md").write_text("---\nperson:\n  name: X\n---\n## Actions\n")
    report = lint(vault)
    assert any(i.code == "bad-frontmatter" for _, i in report.issues)
