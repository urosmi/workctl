# Changelog

All notable changes to workctl. The format loosely follows
[Keep a Changelog](https://keepachangelog.com/); versions follow
[SemVer](https://semver.org/).

## [Unreleased]

### M5 — the dashboard (CLI layer)

The terminal-usable half of the M5 dashboard work (`docs/dashboard-spec.md` §10,
ADRs 0001–0002). The web layer ships separately.

- `work set <ID>` — in-place edit of a task line: `--status` moves it between
  headings (stamping `done:<today>` on entering `Done`, stripping it on leaving);
  `--title`, `--due` / `--clear-due`, `--add-person` / `--rm-person`,
  `--add-tag` / `--rm-tag` compose in one call. A field edit re-emits the line in
  canonical order; `body`, `needs:`, `->note` are preserved verbatim. `--rm-*`
  for a value the line lacks is a no-op. sha-guarded like the rest of the CLI.
- Meeting notes gain a single optional `area:` frontmatter key (ADR 0001):
  absent ⇒ `default_area`; an unregistered value is kept verbatim with a
  `work lint` / `work scan` warning; bare `## Actions` lines mint IDs with that
  area's prefix. New nullable `meetings.area` index column.
- `work meeting new` gains `--area <name>` and `--body -` (read the whole note
  body from stdin).
- `work meeting rm <slug>` — move a meeting note to `archive/meetings/` (not
  scanned, kept for the record, à la `work archive`) and rescan, so the note and
  its un-promoted action lines leave the index. Not a hard delete.
- `work move <ID> <area>` now relocates meeting-sourced actions: it finds the
  line by ID in the meeting note, moves it into the area's task file, and leaves
  a stub in the note.

### M5 — the dashboard (web layer)

The optional local board (`docs/dashboard-spec.md`, ADR 0002), issues 06–15. An
additive layer: `src/workctl/webui/` is never imported by core, every write
shells out to a `work` subprocess, and a bare `pip install workctl` has no web
dependencies.

- `pip install 'workctl[dashboard]'` adds FastAPI + uvicorn; `work dashboard`
  then serves a board on `127.0.0.1` (first free port from 8787, `--port` to
  force, `--no-open` to skip the browser). One foreground process, Ctrl-C stops
  it — no daemon, no watcher.
- **Overview** (`GET /api/overview`) — every registered area including zero-task
  ones, with the four state counts, an overdue count, and a stale count.
  **Refresh** / page load run `POST /api/scan` (a full `work scan`). The tile
  grid is centred and capped at four columns.
- **Area kanban** (`GET /api/area/{name}`) — four ID-sorted columns; cards carry
  due (red when overdue), person chips, tags, a `stale Nd` badge, and a `from:`
  badge for un-promoted meeting actions (shown in Todo). A repo area with a
  missing directory renders read-only. A "← Overview" link returns to the tile
  grid.
- **Drag** (`POST /api/task/{id}/status`) and **inline edit** of title / due /
  people / tags (`PATCH /api/task/{id}`) go through `work set`. A concurrent
  external edit makes `work` exit non-zero → the API returns 409 and the board
  rescans and reverts the card.
- **`＋ Add task`** (`POST /api/task` → `work new`) drops a task into an area's
  Todo column.
- **Meeting-action promotion** (`POST /api/task/{id}/promote`) — the first drag
  of a `from:` card runs `work move <id> <area>` (relocating the line into the
  area file, leaving a stub in the note) then applies the drop with
  `work set --status`. Disabled for an absent repo area.
- **Meeting-notes editor** (`POST /api/meeting` → `work meeting new --body -`,
  `GET`/`POST /api/people`, `POST /api/person` → `work person add`) — title →
  slug (with `-2`/`-3` on collision), date, area dropdown, a people type-ahead
  over name + aliases with inline person creation, and a markdown body. Drafts
  mirror to `localStorage` ~0.4s after each edit and are flushed synchronously on
  close / tab-unload (a "draft saved locally" hint confirms it); a meaningful
  draft is offered for recovery on reopen and cleared on a successful save.
- **Read-only meetings view** (`GET /api/meetings`, `GET /api/meeting/{slug}`) —
  existing notes grouped by area, each with its extracted actions and their
  current status. No rewrite path (spec §9); a 🗑 per row
  (`DELETE /api/meeting/{slug}` → `work meeting rm`, `confirm()`-guarded) moves
  the note to `archive/meetings/` and refreshes the list.
- **"Since last visit" strip** (`GET /api/since`, `POST /api/since/ack`) — task
  changes replayed from `events` since the dashboard's own cursor at
  `.state/dashboard-seen.json`, fully independent of `work diff` / `work ack`.
  Resets cleanly after `work rebuild`.
- React SPA under `src/workctl/webui/frontend/`; the built bundle is committed to
  `src/workctl/webui/static/` and shipped in the wheel. CI stays `pytest` +
  `ruff` on 3.11–3.13, no node. `make build-webui` rebuilds.

## [0.1.0] — 2026-08-31

First public release. Milestones M0–M4.

### M0 — indexing

- Vault discovery (`$WORK_HOME` → `~/.config/workctl/config.toml` → `~/work-vault`);
  never creates a vault implicitly.
- Area registry with ID prefixes; plain areas and repo areas (`<repo>/.work/tasks.md`,
  self-gitignored).
- Tolerant markdown parser: four status headings, end-anchored task-line grammar,
  opaque body blocks.
- `work scan` — mint IDs in document order, write them back, maintain the SQLite
  index at `.state/index.db`; sha-guarded, non-interactive. `work rebuild`,
  tombstones, an `events` log.
- `work init`, `work area add`/`list`, `work status`, `work lint [--fix]`.

### M1 — daily driver

- `work new [area] "title" [--due] [--person]... [--tag]...` — append and mint.
- `work move <ID> <area>` — relocate a task, keep its ID, leave a stub.
- `work board` — regenerate the read-only `BOARD.md`.
- `work diff` / `work ack` — replay events since a baseline.
- `work archive <area> [--before DATE]` — move `Done` tasks to `archive/`.

### M2 — meetings and people

- Minimal hand-rolled frontmatter reader (no new dependency).
- `meetings/*.md` scanned: `## Actions` reuse the task grammar; `area:` sets the
  ID prefix; IDs written back into the note.
- `people/*.md` + alias resolution (exact alias, then a 30/90-day recency rule).
  `@alias` → `@slug` canonicalised on write-back.
- `work who`, `work prep (--person | --meeting)`, `work stale [--days N]`.
- `work person add`/`list`, `work meeting new`.

### M3 — harness integration (all optional)

- `integrations/claude-skill/SKILL.md` — Claude Code skill for capture + reads.
- `integrations/hooks/session-end.sh` — `SessionEnd` hook running `work scan`.
  Opt-in: a silent no-op unless `$WORK_HOME` is set.
- `integrations/pi/README.md` — CLI + tolerant-format contract for other harnesses.

### M4 — public

- `docs/spec.md` in the repo; §16/§17 updated with post-build decisions.
- Packaging metadata (classifiers, keywords, URLs), `LICENSE`, this changelog.
- README with real captured output from `examples/vault/`.
- CI runs `shellcheck` on the hook alongside `ruff` and `pytest` (3.11–3.13).
