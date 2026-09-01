# workctl dashboard — Design Spec (M5)

Status: implemented. The core CLI layer (§10 step 1) and all dashboard slices —
skeleton, Overview, kanban, drag-to-move, inline edit, add-task, meeting-action
promotion, the meeting editor, the read-only meetings view, and the "since last
visit" strip (issues 06–15) — are built. Depends on the meeting-area core change
(`docs/adr/0001-meetings-belong-to-an-area.md`), which has landed.

Cross-references `docs/spec.md` (the core spec). Section numbers below are local
to this file; `core spec §N` points at the other document.

---

## 1. What this is

A local web dashboard for the vault: an at-a-glance status board across areas, a
drag-to-move kanban per area, and a meeting-notes editor. It is the first
**writable** view of task state.

Two things in the core spec's non-goals bear on this:

- core spec §2 lists *"a writable kanban UI"* and *"daemons, or file watchers"*
  as non-goals for v0;
- core spec §17.4 deferred board writability as needing "a real design".

Both are resolved in `docs/adr/0002-writable-board-via-the-dashboard.md`. The
short version: the dashboard is an **optional, additive layer** that never
becomes load-bearing, and every write still goes through the `work` CLI. Delete
the dashboard and the vault is byte-for-byte a plain markdown tree.

---

## 2. Packaging

- Optional extra: `pip install workctl[dashboard]` pulls `fastapi` + `uvicorn`.
  A bare `pip install workctl` has no web dependencies.
- `src/workctl/webui/` is a package the core **never imports**. Dependency
  direction is one way: `webui → core`, never `core → webui`.
- Frontend: a React SPA under `src/workctl/webui/frontend/` (source, not
  packaged). The **built bundle is committed** to `src/workctl/webui/static/`
  and shipped in the wheel. `pip install` never needs node; CI stays `pytest` +
  `ruff` on Python 3.11–3.13. A dedicated build target (`just build-webui` or a
  Makefile rule) rebuilds; the result is committed like any other artifact.
- `work dashboard` registers as a subcommand only when the extra is installed;
  the bare CLI prints a clear "install workctl[dashboard]" message.

---

## 3. Launch

```
$ work dashboard
  serving http://127.0.0.1:8787  (vault: /Users/…/workvault)
  opening browser… (Ctrl-C to stop)
```

- Binds `127.0.0.1` only — **never** `0.0.0.0`. `people/` and `meetings/` are
  the vault's most sensitive data (core spec §15) and must not be reachable
  off-box.
- No authentication. Single operator, localhost — matches the core's threat
  model.
- Picks the first free port from 8787 upward; `--port N` forces one.
- Opens the default browser; `--no-open` suppresses.
- One `uvicorn` worker, single process, foreground. Ctrl-C stops it. No PID
  file, no auto-restart, no daemon.

---

## 4. Write model

The dashboard never writes markdown or the index directly. Each mutation shells
out to the `work` CLI as a subprocess:

| Dashboard action | Command |
|---|---|
| Drag card between columns | `work set <ID> --status <Status>` |
| Edit card fields | `work set <ID> --title … --due … --add-person … …` |
| New task in a column | `work new <area> "<title>"` |
| Promote a meeting action (first drag) | `work move <ID> <area>`, then `work set …` |
| Save a meeting note | `work meeting new <slug> --area … --person … --body -` |
| Create a person inline | `work person add <slug> --name "<name>"` |

After any mutation the backend runs `work scan` (scoped to the affected area
where possible) and returns the refreshed state. `work set` / `work move` use
the same sha-guarded `safe_rewrite` as the rest of the CLI (core spec §7 step 3,
§11); on a concurrent external edit they exit non-zero, and the dashboard
surfaces a toast, rescans, and re-renders.

The new CLI surface this needs (`work set`, the `work move` fix for
meeting-sourced tasks, `work meeting new --body -`) is specified in
`docs/adr/0002`. The meeting `area:` model and `--area` flag are in
`docs/adr/0001`.

---

## 5. Freshness

- Full `work scan` + re-render on page load and after every mutation.
- **No polling, no file watcher.** Single operator: you know when you have
  hand-edited a file elsewhere.
- A **Refresh** button in the header runs `work scan` across all areas and
  reloads.

Consequence: opening the dashboard runs a full scan, which (core spec §4.4, §11)
`mkdir`s `.work/` and writes `.work/.gitignore` into every registered repo that
exists on the machine. **Opening the dashboard is therefore a mutation.** It is
the same write `work scan` and the session-end hook already perform.

---

## 6. Screens

### 6.1 Overview

Every registered area from `config.toml`, including ones with zero tasks. Per
area, one card:

- the four state counts — Todo / Doing / Blocked / Done;
- an **overdue** count (non-Done tasks with `due:` in the past);
- a **stale** count (`work stale` logic: Doing/Blocked idle > N days);
- click → area detail.

Done counts are post-archive (whatever `work archive` has not yet moved out).
There is no all-time completion metric.

### 6.2 Area detail — kanban

Four columns: Todo, Doing, Blocked, Done.

- **Drag between columns** → `work set <ID> --status`. Entering Done stamps
  `done:<today>`; leaving Done strips it (ADR 0002).
- **Within-column order** is ID-sorted and display-only. Reordering does not
  write. (`work board` orders the same way — core spec §13.)
- **Card front**: ID, title, `due:` (red when overdue), person chips, `+tag`s, a
  `stale Nd` badge when applicable, a `from: <meeting slug>` badge for
  un-promoted meeting actions.
- **Click a card** → detail panel: all fields, the body blob, the source file
  path. Inline **edit** (title, due, people, tags) → `work set`.
- **`+ Add task`** → `work new <area> "<title>"` (lands in Todo).
- **Meeting actions** appear in Todo with the `from:` badge. The first drag
  **promotes**: the backend runs `work move <ID> <area>` — relocating the line
  into the area's task file (`<repo>/.work/tasks.md` for a repo area) and leaving
  a stub in the meeting note — then applies the drop. Subsequent interactions
  are ordinary. See ADR 0001 §Consequences for the privacy note.
- A repo area whose repo directory is **absent** renders its column read-only
  with a banner; drags and promotions are disabled.

### 6.3 Meeting notes editor

Reached from a global **＋ Notes** button in the header.

Header fields:

- **Title** — free text. Slug = slugified title; on filename collision append
  `-2`, `-3`, …
- **Date** — defaults to today, editable.
- **Area** — dropdown of registered areas. Optional; blank ⇒ `general`
  (ADR 0001).
- **People** — type-ahead over the `people/` index (name + aliases). A match
  adds a chip. No match ⇒ inline "Create person «…»" → `work person add`, then
  the chip is added.

Body: a single markdown textarea, pre-seeded with

```
## Notes


## Actions
-
```

You write action lines yourself using the normal task grammar (core spec §6.3).
On save they are indexed as meeting actions (core spec §8) and default to the
meeting's area prefix.

**Save** → `work meeting new <slug> --date … --area … --person … --body -`
(body on stdin), then `work scan`.

**Draft safety**: while the editor is open its contents are mirrored to
`localStorage` ~0.4s after each edit, and flushed synchronously when the drawer
closes or the tab unloads — so clicking the backdrop by accident costs nothing.
A "draft saved locally" hint confirms it. On reopen a meaningful draft (title,
body beyond the seed, or an attendee) is offered for recovery. Cleared on a
successful save.

**Existing meetings** are **read-only** in the dashboard — a rendered view of
the note plus its extracted actions with current status. Editing a past note is
done in your editor; the dashboard has no meeting-rewrite path (§9).

The one write on a past note is **deletion**: a 🗑 on each row in the meetings
list `DELETE /api/meeting/{slug}` → `work meeting rm <slug>`, which **moves** the
file to `archive/meetings/` (not scanned, kept for the record — same idea as
`work archive` for tasks) and rescans, so the note and any un-promoted action
lines leave the index. A browser `confirm()` guards the click. Not a hard delete:
the markdown is still on disk under `archive/`.

### 6.4 "Since last visit" strip

A dismissable strip at the top listing task changes since the dashboard was last
opened. Backed by its **own** cursor at `.state/dashboard-seen.json`, replaying
the `events` table — completely independent of `work ack` / `work diff`, which
stay the terminal's. Opening the dashboard advances only the dashboard cursor.

Consequence: `work rebuild` drops `events` (core spec §17.1), so this strip and
the stale ages reset after a rebuild — the same limitation the terminal `diff`
has.

---

## 7. API shape (informative)

FastAPI, JSON. Roughly:

```
GET   /api/overview                → areas with counts
GET   /api/area/{name}             → columns + cards
POST  /api/task/{id}/status        {status}       → work set --status
POST  /api/task                    {area,title}   → work new
PATCH /api/task/{id}               {title,due,…}  → work set
POST  /api/task/{id}/promote       {}             → work move
GET   /api/people?q=…              → autocomplete
POST  /api/person                  {slug,name}    → work person add
GET   /api/meetings                → list
GET   /api/meeting/{slug}          → rendered + actions
POST  /api/meeting                 {title,date,area,people,body} → work meeting new
POST  /api/scan                    {}             → work scan (Refresh)
GET   /api/since                   → events since dashboard-seen.json
POST  /api/since/ack               {}             → advance dashboard-seen.json
```

The SPA holds no durable state; the vault + index are the source of truth.

---

## 8. Testing

- Core CLI changes (ADR 0001, 0002): `pytest` against `examples/vault/`, same as
  the rest of the suite. New cases for `work set` (every flag, line
  normalization, `done:` stamp/strip), the `work move` meeting-source fix,
  meeting `area:` parsing + the schema column + the default-prefix rule,
  `work meeting new --area/--body`.
- webui: FastAPI `TestClient` against a temp copy of `examples/vault/`,
  asserting each endpoint drives the right file change. No browser/E2E in CI.
- Frontend: the committed build must be current; an optional CI check compares a
  fresh build to `static/`.

---

## 9. Non-goals (M5)

- Editing existing meeting notes in the dashboard.
- Within-column priority / ordering that persists to markdown.
- Polling, websockets, file watching.
- Any remote access, multi-user, or auth.
- Touching `work ack` / `work diff` / `BOARD.md` semantics.
- A `work set` that edits meeting-file action lines in place — promotion via
  `work move` is the path.

---

## 10. Ship order

1. **Core PR** — ADR 0001 + ADR 0002 CLI work: meeting `area:` + schema column,
   `work meeting new --area/--body`, `work set`, the `work move` meeting-source
   fix. Small, fully tested, spec + ADRs updated. Usable from the terminal alone.
2. **M5 PR** — `src/workctl/webui/` + the `[dashboard]` extra + the committed
   React build.

Same rule as core spec §16: the CLI layer must be usable from a plain terminal
before the dashboard is built on top of it.
