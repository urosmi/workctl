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

## Comments

**Implemented (2026-09-01).** `POST /api/task/{id}/status {status}`
(`webui/server.py:set_status`) → `work set <ID> --status <Status>` via
`webui/work.py:run_work` (a `python -m workctl.cli` subprocess). `done:` is
stamped/stripped by `work set` itself. On success the endpoint rescans (the
subprocess already area-scopes its own `work scan`) and returns the refreshed
`area_detail` for the card's area. A non-zero exit whose stderr says "changed
during the edit" (`WorkError.is_conflict`) → HTTP 409 `{"reload": true}`; the SPA
shows a toast, refetches, and the optimistic move reverts. Other non-zero exits
(e.g. a meeting action, which must be promoted first) → 400 with the CLI message.
Bad status → 422. Tests: `tests/test_webui.py` issue-09 block, including the
conflict path via a stubbed `run_work`.
