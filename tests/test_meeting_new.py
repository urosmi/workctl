from __future__ import annotations

from workctl import index
from workctl.cli import main
from workctl.meetings import parse_meeting


def _run(vault, *argv, stdin=None):
    import io
    import sys

    if stdin is not None:
        old = sys.stdin
        sys.stdin = io.StringIO(stdin)
    try:
        return main(["--vault", str(vault), *argv])
    finally:
        if stdin is not None:
            sys.stdin = old


def _read(vault, stem):
    return (vault / "meetings" / f"{stem}.md").read_text()


# --- issue 03: `work meeting new --area` --------------------------------------


def test_meeting_new_writes_the_area_key(vault):
    assert _run(vault, "meeting", "new", "sync", "--date", "2026-09-01", "--area", "api-gateway") == 0
    m = parse_meeting(_read(vault, "2026-09-01-sync"), "x")
    assert m.area == "api-gateway"


def test_meeting_new_without_area_omits_the_key(vault):
    _run(vault, "meeting", "new", "sync", "--date", "2026-09-01")
    assert "area:" not in _read(vault, "2026-09-01-sync")


def test_meeting_new_rejects_a_non_slug_area(vault, capsys):
    assert _run(vault, "meeting", "new", "sync", "--date", "2026-09-01", "--area", "API Gateway") == 2
    assert "slug" in capsys.readouterr().err


# --- issue 05: `work meeting new --body -` ----------------------------------


BODY = "## Notes\n\nWe talked cutover.\n\n## Actions\n- Draft the plan\n- Ping ops area:general\n"


def test_meeting_new_body_from_stdin(vault):
    assert _run(vault, "meeting", "new", "cut", "--date", "2026-09-02", "--body", "-", stdin=BODY) == 0
    text = _read(vault, "2026-09-02-cut")
    assert text.endswith(BODY)
    assert text.startswith("---\n")


def test_meeting_new_body_composes_with_area_and_person(vault):
    _run(
        vault, "meeting", "new", "cut", "--date", "2026-09-02",
        "--area", "api-gateway", "--person", "sarah-chen", "--body", "-", stdin=BODY,
    )
    index.scan(vault)
    m = parse_meeting(_read(vault, "2026-09-02-cut"), "meetings/2026-09-02-cut.md")
    assert m.area == "api-gateway"
    assert m.people == ["sarah-chen"]
    assert {a.title for a in m.actions} == {"Draft the plan", "Ping ops"}


def test_meeting_new_body_actions_index_with_the_meeting_prefix(vault):
    _run(
        vault, "meeting", "new", "cut", "--date", "2026-09-02",
        "--area", "api-gateway", "--body", "-", stdin=BODY,
    )
    report = index.scan(vault)
    minted = dict((t, i) for i, t in report.minted)
    assert minted["Draft the plan"].startswith("API-")  # inherits meeting area
    assert minted["Ping ops"].startswith("GEN-")  # explicit per-line area:general


def test_meeting_new_without_body_keeps_the_scaffold(vault):
    _run(vault, "meeting", "new", "plain", "--date", "2026-09-03")
    assert _read(vault, "2026-09-03-plain").endswith("---\n\n\n## Actions\n")


def test_meeting_new_body_rejects_a_literal_value(vault, capsys):
    assert _run(vault, "meeting", "new", "x", "--date", "2026-09-03", "--body", "notdash") == 2
    assert "stdin" in capsys.readouterr().err
