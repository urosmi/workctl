# Card detail panel — inline edit

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.2, §7.

## What to build

Make the card detail panel editable. Inline edit of title, due, people, and tags
calls `PATCH /api/task/{id} {title,due,…}` → `work set` with the matching flags.
Same scan-after-write and sha-conflict toast behaviour as the drag path (slice
09). The panel still shows the body blob and source file path read-only —
editing the body is done in the user's editor.

## Acceptance criteria

- [ ] Editing title / due / people / tags in the panel persists via `work set` and survives refresh
- [ ] Clearing due uses `--clear-due`; removing a person / tag uses the `--rm-*` flags
- [ ] Body and source path stay read-only in the panel
- [ ] A concurrent external edit → toast + rescan + re-render
- [ ] webui test: PATCH drives the expected file change per field

## Blocked by

- `.scratch/dashboard/issues/08-area-kanban-readonly.md`
- `.scratch/dashboard/issues/02-work-set-fields.md`
