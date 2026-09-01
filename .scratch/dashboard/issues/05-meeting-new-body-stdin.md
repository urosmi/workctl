# `work meeting new --body -` — read note body from stdin

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.3; `docs/adr/0002-writable-board-via-the-dashboard.md` §4.

## What to build

`work meeting new` gains `--body -`, reading the full note body from stdin, so a
caller (the dashboard's meeting editor) composes the whole note through the CLI
rather than writing the file itself. Without `--body` the current
seeded-scaffold behaviour is unchanged. `--body -` composes with `--area`,
`--date`, and `--person`; the frontmatter is still generated around the supplied
body.

## Acceptance criteria

- [ ] `work meeting new <slug> --body -` writes the stdin content as the note body
- [ ] `--body -` composes with `--area`, `--date`, `--person`
- [ ] Omitting `--body` keeps the existing scaffold behaviour
- [ ] Frontmatter (date / people / area / tags) is generated correctly around the supplied body
- [ ] pytest against `examples/vault/`: stdin body, combination with other flags, back-compat

## Blocked by

None - can start immediately.

## Comments

**Implemented (2026-08-31).** `work meeting new --body -` reads the note body from stdin (`cmd_meeting_new` + `scaffold.meeting_new(body=...)`); composes with `--area`/`--date`/`--person`; frontmatter generated around the supplied body; omitting `--body` keeps the seeded scaffold. Tests in `tests/test_meeting_new.py`.
133 tests pass, `ruff` clean.
