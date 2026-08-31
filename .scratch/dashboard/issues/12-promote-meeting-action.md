# Promote a meeting action on first drag

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.2; `docs/adr/0001-meetings-belong-to-an-area.md` §Consequences.

## What to build

The first drag of a meeting action (a Todo card with a `from:` badge)
**promotes** it. The backend runs `work move <ID> <area>` — relocating the line
into the area's task file and leaving a stub in the meeting note (slice 04) —
then applies the drop via `work set --status`. `POST /api/task/{id}/promote {}`
is the promote call. Subsequent interactions with the card are ordinary.

Promotion is disabled / hidden for an absent repo-area. Meeting-derived text now
also lives in `<repo>/.work/tasks.md` — the privacy widening is accepted and
noted in ADR 0001.

## Acceptance criteria

- [ ] First drag of a `from:` card calls promote (`work move`) then applies the target status
- [ ] The line moves into the area task file; a stub remains in the meeting note
- [ ] After promotion the card behaves as an ordinary task
- [ ] Promotion is disabled / hidden for an absent repo-area
- [ ] A concurrent external edit during promote → toast + rescan + re-render
- [ ] webui test: the promote endpoint drives `work move` + `work set`; the stub is verified

## Blocked by

- `.scratch/dashboard/issues/09-drag-status.md`
- `.scratch/dashboard/issues/04-work-move-meeting-source.md`

## Comments

**Implemented (2026-09-01).** `POST /api/task/{id}/promote {status}`
(`webui/server.py:promote_task`): rejects a non-meeting task with 409
`{reload:true}` (board is stale), runs `work move <id> <area>` (area = the
action's resolved area), then `work set --status <status>` when the drop is not
Todo. Disabled/400 for an absent repo area. The SPA makes `from:` cards
draggable and routes their first drop through `api.promote` instead of
`api.setStatus`; the detail panel is read-only until promotion. Tests:
`tests/test_webui.py` issue-12 block.
