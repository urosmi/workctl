# Area detail kanban — read-only view

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.2, §7; core spec §13.

## What to build

The area detail kanban as a **read-only** view.

`GET /api/area/{name}` returns four columns (Todo, Doing, Blocked, Done) with
their cards. Card front: ID, title, `due:` (rendered red when overdue), person
chips, `+tag`s, a `stale Nd` badge when applicable, and a `from: <meeting slug>`
badge for un-promoted meeting actions (which appear in the Todo column).
Within-column order is ID-sorted and display-only — matches `work board`.

Clicking a card opens a detail panel: all fields, the body blob, the source file
path. Read-only in this slice (inline edit is slice 10).

A repo area whose repo directory is **absent** renders its columns with a
read-only banner and no interactive affordances.

## Acceptance criteria

- [ ] `GET /api/area/{name}` returns the four columns with cards, ID-sorted within each
- [ ] Card fronts show ID, title, due (red when overdue), person chips, tags, `stale Nd` when applicable, `from:` badge for un-promoted meeting actions
- [ ] Meeting actions appear in the Todo column
- [ ] Clicking a card opens a read-only detail panel with all fields + body + source path
- [ ] An absent repo-area directory renders a read-only banner
- [ ] webui tests against a temp `examples/vault/` copy: column/card payload, overdue + stale flags, absent-repo case

## Blocked by

- `.scratch/dashboard/issues/07-overview-screen.md`

## Comments

**Implemented (2026-09-01).** `GET /api/area/{name}` (`webui/data.py:area_detail`)
returns the four columns, ID-sorted within each via `render.id_sort_key`. Card
payload: id, title, status, area, due, `overdue` bool, people, tags, `stale`
(age in days or null), `from_meeting` (slug or null), plus `body`, `note_path`,
`source_file` for the detail panel. Un-promoted meeting actions (source_file
under `meetings/`) are forced into the Todo column with the `from:` badge. A
repo area whose directory is absent comes back `repo_missing: true` /
`read_only: true`; the SPA renders the banner and disables drag + the panel's
edit controls. Unknown area → 404. Tests: `tests/test_webui.py` issue-08 block.
