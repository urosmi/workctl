# Meeting notes editor — new note

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.3, §7; `docs/adr/0001-meetings-belong-to-an-area.md`; core spec §6.3, §8.

## What to build

The new-meeting-note editor, reached from a global **＋ Notes** button in the
header.

Header fields:

- **Title** — free text. Slug = slugified title; on filename collision append
  `-2`, `-3`, …
- **Date** — defaults to today, editable.
- **Area** — dropdown of registered areas. Optional; blank ⇒ `general`.
- **People** — type-ahead over the `people/` index via `GET /api/people?q=…`
  (matches name + aliases). A match adds a chip. No match ⇒ inline
  "Create person «…»" → `POST /api/person {slug,name}` → `work person add`, then
  the chip is added.

Body: a single markdown textarea, pre-seeded with the `## Notes` / `## Actions`
skeleton. The user writes action lines in the normal task grammar (core spec
§6.3); they default to the meeting area's prefix (relies on slice 03).

**Save** → `POST /api/meeting {title,date,area,people,body}` →
`work meeting new <slug> --date … --area … --person … --body -` (body on stdin,
slice 05), then `work scan`.

**Draft safety**: while the editor is open its contents mirror to `localStorage`
every few seconds and are offered for recovery on reopen; cleared on a
successful save.

Existing meetings are out of scope here (slice 14).

## Acceptance criteria

- [ ] `＋ Notes` opens the editor with the seeded body and today's date
- [ ] Title → slug; filename collision appends `-2`, `-3`, …
- [ ] Area dropdown lists registered areas; blank saves as `general`
- [ ] People type-ahead matches name + aliases via `GET /api/people`; a hit adds a chip
- [ ] No match → inline create → `work person add` → chip added
- [ ] Save composes the note through `work meeting new --area --person --body -` then scans; the note and its actions appear in the index
- [ ] Action lines default to the meeting area's prefix
- [ ] Editor contents mirror to `localStorage`; recovery offered on reopen; cleared after a successful save
- [ ] webui tests: `/api/people`, `/api/person`, `/api/meeting` each drive the expected file change

## Blocked by

- `.scratch/dashboard/issues/06-dashboard-skeleton.md`
- `.scratch/dashboard/issues/03-meeting-area.md`
- `.scratch/dashboard/issues/05-meeting-new-body-stdin.md`

## Comments

**Implemented (2026-09-01).** `POST /api/meeting {title,date,area,people,body}`
(`webui/server.py:new_meeting`) slugifies the title, appends `-2`/`-3` on a
filename collision, then `work meeting new <slug> --date --area --person --body -`
(body piped via `run_work(..., stdin=)`), then `work scan`. Blank area omits
`--area` (scan resolves it to `default_area`). People type-ahead:
`GET /api/people?q=` (`data.people_search`, matches slug/name/alias);
`POST /api/person {slug,name}` → `work person add` + scan. `MeetingEditor.jsx`
mirrors the draft to `localStorage` every 3s and offers recovery on reopen,
cleared after a successful save. Tests: `tests/test_webui.py` issue-13 block.
