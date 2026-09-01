# `work move <ID> <area>` — fix for meeting-sourced tasks

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.2; `docs/adr/0001-meetings-belong-to-an-area.md` §Consequences; core spec §15.

## What to build

`work move <ID> <area>` currently calls `extract_task` on the destination
area's `tasks.md` and raises "not in `<path>`" for a meeting-sourced task,
because the line lives in the meeting note.

Fix it: locate the line by ID in its `source_file` (the meeting note), relocate
it into the area's task file (`<repo>/.work/tasks.md` for a repo area), and
leave a stub line in the meeting note. Same `safe_rewrite` guard on both files.
This is what lets the dashboard "promote" a meeting action into a tracked card.

Privacy note (ADR 0001 §Consequences): promoting a repo-area action moves
`meetings/`-originated text into a project working tree. It is gitignored
(`.work/.gitignore` = `*`) but this widening is accepted and documented.

## Acceptance criteria

- [ ] `work move <meeting-action-ID> <area>` relocates the line from the meeting note into the area's task file
- [ ] A stub line is left in the meeting note
- [ ] Task lines already in an area's `tasks.md` still move as before (no regression)
- [ ] A concurrent external edit on either file → non-zero exit, no partial write
- [ ] `work scan` reflects the relocation and the stub
- [ ] pytest against `examples/vault/`: meeting-source move, existing-area move regression, conflict path

## Blocked by

- `.scratch/dashboard/issues/03-meeting-area.md`

## Comments

**Implemented (2026-08-31).** `cmd_move` now branches on `source_file`: a `meetings/` source uses `mutate.extract_meeting_action` (the `## Actions` grammar), relocates the line into the area file, leaves a `<!-- moved -->` stub in the note, then does a full `work scan`. The "already in that area" guard is skipped for meeting actions so promoting into the indexed area works. Area-file moves unchanged. Tests appended to `tests/test_move.py`.
133 tests pass, `ruff` clean.
