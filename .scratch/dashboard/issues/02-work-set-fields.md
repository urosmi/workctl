# `work set <ID>` — field edits with canonical re-emit

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.2; `docs/adr/0002-writable-board-via-the-dashboard.md` §4–5; core spec §6.1.

## What to build

Extend `work set` with field-editing flags: `--title`, `--due` / `--clear-due`,
`--add-person` / `--rm-person`, `--add-tag` / `--rm-tag`. Multiple flags in one
invocation apply together.

Editing any field re-emits the whole line in canonical field order (core spec
§6.1). This line normalization is accepted and documented, not hidden (ADR 0002
§5): a line edited through `work set` comes back canonicalised, `body`, `needs:`,
and `->note` preserved verbatim. Same `safe_rewrite` guard as the status half.

## Acceptance criteria

- [ ] Each flag edits its field; multiple flags in one call compose
- [ ] `--clear-due` removes the `due:` field; `--rm-person` / `--rm-tag` behaviour when the value is absent is defined and documented
- [ ] The edited line is re-emitted in canonical field order
- [ ] `body`, `needs:`, `->note` preserved verbatim
- [ ] A concurrent external edit → non-zero exit, no partial write
- [ ] ADR 0002 §5 / core spec §13 note the normalization behaviour
- [ ] pytest against `examples/vault/`: every flag, canonical re-ordering, verbatim preservation, conflict path

## Blocked by

- `.scratch/dashboard/issues/01-work-set-status.md` — introduces the `work set` subcommand scaffold this extends

## Comments

**Implemented (2026-08-31).** `work set` field flags — `--title`, `--due`/`--clear-due`, `--add-person`/`--rm-person`, `--add-tag`/`--rm-tag`, composable. A field edit re-emits the line via `format_task_line` (canonical order; `format_task_line` extended to keep unknown fields). `--rm-*` on an absent value is a no-op (documented in ADR 0002 §4). Tests in `tests/test_set.py`.
133 tests pass, `ruff` clean.
