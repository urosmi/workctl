# Drag card between columns — the first write path

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.2, §7; `docs/adr/0002-writable-board-via-the-dashboard.md` §2.

## What to build

The first write. Dragging a card to another column calls
`POST /api/task/{id}/status {status}`, which shells out to
`work set <ID> --status <Status>`. After the mutation the backend runs
`work scan` scoped to the affected area where possible and returns the refreshed
state. Entering Done stamps `done:` / leaving strips it, via `work set`.

On a sha-guarded conflict (`work set` exits non-zero because the file changed on
disk) the dashboard shows a "changed on disk, reloaded" toast, rescans, and
re-renders — the card snaps back. Optimistic UI with rollback on error.

## Acceptance criteria

- [ ] Dragging a card to a new column persists via `work set --status`; the card stays after refresh
- [ ] Entering / leaving Done stamps / strips `done:` (through `work set`)
- [ ] Backend rescans (area-scoped where possible) and returns refreshed state
- [ ] A concurrent external edit → non-zero `work set` → toast + rescan + re-render, card reverts
- [ ] webui test: the endpoint drives the expected file change; the conflict path returns the reload signal

## Blocked by

- `.scratch/dashboard/issues/08-area-kanban-readonly.md`
- `.scratch/dashboard/issues/01-work-set-status.md`
