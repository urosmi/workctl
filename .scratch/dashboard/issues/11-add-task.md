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
