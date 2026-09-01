# `+ Add task` — new task in a column

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.2, §7.

## What to build

A `+ Add task` affordance on the area kanban. It calls
`POST /api/task {area,title}` → `work new <area> "<title>"`; the new task lands
in Todo. Scan-after-write, then re-render with the new card visible.

## Acceptance criteria

- [ ] `+ Add task` with a title creates a task via `work new` that appears in the Todo column
- [ ] Backend rescans and returns state including the new card
- [ ] Empty / whitespace-only title is rejected client- and server-side
- [ ] webui test: POST drives a `work new` and the card appears

## Blocked by

- `.scratch/dashboard/issues/08-area-kanban-readonly.md`

## Comments

**Implemented (2026-09-01).** `POST /api/task {area,title}`
(`webui/server.py:new_task`) → `work new <area> "<title>"`; blank/whitespace
title is 422 client- and server-side, unknown area 404. Returns the rescanned
area payload with the new Todo card. The SPA shows a `＋ Add task` affordance in
the Todo column (hidden when the area is read-only). Also added `GET /api/areas`
for the editor dropdown. Tests: `tests/test_webui.py` issue-11 block.
