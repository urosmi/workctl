# Existing meetings — read-only view

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.3, §7, §9.

## What to build

A read-only view of existing meeting notes.

`GET /api/meetings` lists them (with each note's `area` for grouping — slice
03). `GET /api/meeting/{slug}` returns the rendered note plus its extracted
actions with current status.

No edit path — editing a past note is done in the user's editor (M5 non-goal).
The dashboard has no meeting-rewrite path.

## Acceptance criteria

- [ ] `GET /api/meetings` lists meeting notes with date, slug, area
- [ ] `GET /api/meeting/{slug}` returns the rendered body + extracted actions, each with its current status
- [ ] The view is entirely read-only — no rewrite affordance
- [ ] webui tests against a temp `examples/vault/` copy: list + single-note payload

## Blocked by

- `.scratch/dashboard/issues/06-dashboard-skeleton.md`
- `.scratch/dashboard/issues/03-meeting-area.md`

## Comments

**Implemented (2026-09-01).** `GET /api/meetings` (`data.meetings_list`) lists
notes newest-first with date, slug (the file stem), area (absent `area:` →
`default_area`), and people. `GET /api/meeting/{slug}` (`data.meeting_detail`)
returns the raw note body plus its extracted actions (tasks whose `source_file`
is the note) with current status/due. No write endpoint exists — `PATCH`/`PUT`
return 405. `Meetings.jsx` groups the list by area and renders the detail
read-only. Tests: `tests/test_webui.py` issue-14 block.
