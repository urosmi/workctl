# "Since last visit" strip

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §6.4, §7; core spec §17.1.

## What to build

A dismissable strip at the top of the dashboard listing task changes since the
dashboard was last opened.

Backed by its **own** cursor at `.state/dashboard-seen.json`, replaying the
`events` table — completely independent of `work ack` / `work diff`, which stay
the terminal's. On open: compute the change list since the dashboard cursor,
render the strip, then advance the dashboard cursor (and only that one).

- `GET /api/since` → events since `.state/dashboard-seen.json`.
- `POST /api/since/ack` → advance the dashboard cursor.

Known limitation: `work rebuild` drops `events`, so the strip and the stale ages
reset after a rebuild — the same limitation the terminal `diff` has. Must not
crash on a missing / empty `events` table.

## Acceptance criteria

- [ ] The strip shows task changes since the previous dashboard open, replayed from `events`
- [ ] Opening the dashboard advances only the dashboard cursor, never `work ack`'s
- [ ] `work ack` / `work diff` output is unaffected by dashboard use, and vice versa
- [ ] The strip is dismissable
- [ ] After `work rebuild` the strip resets cleanly with no crash
- [ ] webui tests: cursor independence from `work ack`; `POST /api/since/ack` advances the dashboard cursor

## Blocked by

- `.scratch/dashboard/issues/07-overview-screen.md`

## Comments

**Implemented (2026-09-01).** New `webui/since.py`: its own cursor at
`.state/dashboard-seen.json`, replaying `events` exactly like `work diff` but
filtered by that cursor. `GET /api/since` returns changes grouped by task;
`POST /api/since/ack` advances only the dashboard cursor (never touches
`.state/ack.json`). Missing/empty `events` table → `{cursor:null,count:0,
changes:[]}`, no crash (survives `work rebuild`). `SinceStrip.jsx` fetches on
load, advances the cursor, and is dismissable for the session. Tests:
`tests/test_webui.py` issue-15 block.
