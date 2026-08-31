# `work set <ID> --status` — move a task line between headings

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, `docs/adr/0002-writable-board-via-the-dashboard.md` §4–5; core spec §7 step 3, §11, §13.

## What to build

A new `work set` subcommand, in this slice only the status half:
`work set <ID> --status Todo|Doing|Blocked|Done`. It edits the task line in
place in its source file — moves the line under the target status heading, and
stamps `done:<today>` when entering Done / strips `done:` when leaving Done.

The write goes through the existing sha-guarded `safe_rewrite`: re-confirm the
file's sha immediately before writing, abort loudly (non-zero exit) on a
concurrent external change. `body`, `needs:`, and `->note` are preserved
verbatim. Behaviour is identical whether a human runs it in the terminal or the
dashboard shells out to it later.

## Acceptance criteria

- [ ] `work set <ID> --status Doing` moves the line under the Doing heading in its source file
- [ ] Entering Done stamps `done:<today>`; leaving Done strips the `done:` field
- [ ] `body`, `needs:`, `->note`, and unrelated fields are preserved unchanged
- [ ] A concurrent external edit → non-zero exit, no partial write (safe_rewrite)
- [ ] `work scan` reflects the new status after the edit
- [ ] `work set API-38 --status Done` is documented as a terminal-usable command (core spec §13 expansion)
- [ ] pytest against `examples/vault/` covers each status transition, the done stamp/strip, and the conflict path

## Blocked by

None - can start immediately.

## Comments

**Implemented (2026-08-31).** New `work set` subcommand (`cli.py:cmd_set`, `mutate.rewrite_task`, `parse.stamp_done`). `--status` moves the line between headings via the sha-guarded `safe_rewrite`; `done:<today>` stamped on entering Done / stripped on leaving; body / `needs:` / `->note` / unknown fields verbatim. Meeting actions rejected with a pointer to `work move`. Tests in `tests/test_set.py`.
133 tests pass, `ruff` clean.
