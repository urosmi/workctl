# workctl

A local-first personal-assistant substrate. **Markdown files are the source of
truth**; a derived SQLite index makes them queryable; the `work` CLI keeps the
two consistent. No network, no daemons, single machine.

You edit plain markdown in your editor. `work scan` reads it, mints stable task
IDs, writes them back, resolves people's names, and maintains an index. Every
read command (`status`, `board`, `stale`, `who`, `prep`) answers from that index
in milliseconds. If the tooling disappears, you still have a directory of
readable markdown.

Full design: [`docs/spec.md`](docs/spec.md).

## Status

**M0–M4 complete.** Indexing, the daily-driver commands, meetings + people +
alias resolution, the optional harness glue, and packaging. 133 tests, `ruff`
clean, CI on Python 3.11–3.13.

**M5 complete.** The optional `work dashboard` — overview, per-area kanban with
drag-to-move and inline edit, add-task, meeting-action promotion, a meeting-notes
editor, a read-only meetings view with delete, and a "since last visit" strip —
on top of the CLI layer (`work set`, a meeting `area:` key, `work meeting
new --area/--body`, `work meeting rm`, `work move` for meeting actions). See
`docs/dashboard-spec.md`, ADRs 0001–0002.

## Install

```
pipx install workctl        # or: pip install workctl
```

From a clone:

```
uv venv && uv pip install -e ".[dev]"
```

Nothing here needs an agent harness or a network.

## Concepts

| Thing | What it is |
|---|---|
| **Vault** | A directory with a `config.toml`. Holds `areas/`, `meetings/`, `people/`, and the derived `.state/index.db`. Discovered via `$WORK_HOME`, then `vault=` in `~/.config/workctl/config.toml`, then `~/work-vault`. Never created implicitly. |
| **Area** | A namespace for tasks with an ID prefix (`GEN`, `HIR`, …). A plain area lives at `areas/<name>/tasks.md`; a **repo area** lives at `<repo>/.work/tasks.md` so task IDs travel with the code (and `.work/` is gitignored from that repo). |
| **Task** | A `- ` line under a `## Todo` / `## Doing` / `## Blocked` / `## Done` heading. Everything after the title is optional: `` `ID` `` `due:` `done:` `needs:` `@person` `+tag` `->note` `area:`. |
| **The index** | SQLite, at `.state/index.db`. Derived and disposable — `work rebuild` reconstructs it from the markdown + `counters.toml`. |
| **Events** | Every task mutation the scanner sees (`created`, field added/removed, `moved`, `archived`, tombstoned) is logged, so `work diff` can show you what changed. |

## Quickstart

Create a vault and register a couple of areas:

```
$ work init ~/work-vault
created vault at /Users/you/work-vault
registered in /Users/you/.config/workctl/config.toml

$ export WORK_HOME=~/work-vault
$ work area add hiring --prefix HIR
added area 'hiring' (area, prefix HIR) -> /Users/you/work-vault/areas/hiring/tasks.md
$ work area add api --prefix API --repo ~/code/api-gateway
added area 'api' (repo, prefix API) -> /Users/you/code/api-gateway/.work/tasks.md
```

Add a task by hand — put a line under a heading in `areas/general/tasks.md`:

```markdown
## Todo
- Rotate the signing keys due:2026-09-12 +security
```

…or let the CLI append it and mint the ID:

```
$ work new hiring "Draft the offer letter" --due 2026-09-15 --person sarah-chen
HIR-5  Draft the offer letter  (hiring)
```

`work scan` is the workhorse — it indexes every `tasks.md` and `meetings/*.md`,
mints missing IDs, writes them back, canonicalises `@alias` → `@slug`, and
updates the index. It is sha-guarded and fully non-interactive.

```
$ work scan
scanned 4, skipped 0, minted 0, events 18
```

### Reading

Everything below is real output against the fabricated
[`examples/vault/`](examples/vault) — the same vault CI uses — right after a
first `work scan`.

```
$ work status
  area            Todo    Doing  Blocked     Done
  -----------------------------------------------
  api-gateway        1        0        0        0
  general            3        1        1        1
  hiring             2        1        0        1
  -----------------------------------------------
  total              6        2        1        2

Doing:
  GEN-3      Draft the Q4 planning doc  (general)
  HIR-3      Reference checks for candidate 2  (hiring)

last scan: 2026-08-31T09:56:17.427645+00:00
```

```
$ work board          # regenerates the read-only BOARD.md
wrote /Users/you/work-vault/BOARD.md
```

```
$ work stale --days 0
Stale (idle > 0 days):

  GEN-3  Draft the Q4 planning doc  — Doing 0d (general)
  GEN-4  Publish the postmortem  — Blocked 0d (general)  (blocked on Tom Rivera since 2026-08-31)
  HIR-3  Reference checks for candidate 2  — Doing 0d (hiring)
```

`stale` reports only `Doing` and `Blocked` tasks. The idle clock starts when the
index first recorded the task in that status — so a freshly built index shows
everything at `0d`, and ages grow as the vault accrues history. (`work rebuild`
resets this; it reconstructs the index from files and drops the event log.)

```
$ work prep --person sarah-chen
Sarah Chen  (sarah-chen)
  org: Acme  role: Platform lead  relationship: client  email: sarah@acme.example
  last contact: 2026-08-31
  notes: people/sarah-chen.md
  recent:
    2026-08-31  task person+: Send Sarah the revised webhook spec
    2026-08-31  task created: Send Sarah the revised webhook spec
    2026-08-31  task person+: Reference checks for candidate 2
  my plate, involves them:
    GEN-1  Send the revised webhook spec [Todo] (general)
    GEN-6  Send Sarah the revised webhook spec [Todo] (general)
    HIR-3  Reference checks for candidate 2 [Doing] (hiring)

unresolved actions from Acme sync (2026-08-29):
  API-1  Fix retry backoff [Todo]
  GEN-6  Send Sarah the revised webhook spec [Todo]
```

`prep` splits tasks both ways: `Blocked` + `@person` is "waiting on them",
`Todo`/`Doing` + `@person` is "my plate, involves them". `work prep --meeting
<slug>` does the same for every attendee of a meeting note.

```
$ work who tom
Tom Rivera  (tom-rivera)
  org: Acme  role: Engineering manager  relationship: client  email: tom@acme.example
  last contact: 2026-08-31
  ...
  waiting on them:
    GEN-4  Publish the postmortem (general)
```

`work who` resolves a bare name to a person file (exact alias, then a 30/90-day
recency rule); it prompts to disambiguate only on a TTY.

### Changing things

```
$ work set GEN-3 --status Done    # move the line to Done, stamp done:<today>
set GEN-3: Doing -> Done (general)
$ work set GEN-2 --title "Book the offsite flight" --due 2026-10-01 --add-person tom-rivera
set GEN-2: updated (general)

$ work move GEN-2 hiring          # relocate a task, keep its ID, leave a stub
moved GEN-2: general -> hiring (kept ID, now under Todo)

$ work diff                        # events since the last `work ack`
$ work ack                         # mark the current state as seen
$ work archive general --before 2026-01-01   # move old Done tasks to archive/
$ work lint                        # non-zero exit on a format error; --fix repairs what it can
```

## Command reference

| Command | What it does |
|---|---|
| `work init [path] [--no-register]` | Create a vault skeleton. |
| `work area add <name> --prefix ABC [--repo PATH]` | Register an area (repo area if `--repo`). |
| `work area list` | Areas with task counts and file locations. |
| `work new [area] "title" [--due] [--person]... [--tag]...` | Append a task and mint its ID. |
| `work scan [--area X] [--dry-run]` | Reindex markdown; mint IDs; canonicalise aliases. |
| `work rebuild` | Drop and reconstruct the index from files + `counters.toml`. |
| `work set <ID> [--status] [--title] [--due\|--clear-due] [--add-person\|--rm-person]... [--add-tag\|--rm-tag]...` | In-place edit of a task line. `--status` moves it between headings (stamps/strips `done:`); a field edit re-emits the line in canonical order. |
| `work move <ID> <area>` | Relocate a task to another area, keeping its ID, leaving a stub. Works on meeting actions too. |
| `work board` | Regenerate the read-only `BOARD.md`. |
| `work status` | Terminal summary across areas, plus Doing and Overdue. |
| `work diff` / `work ack` | Show events since the last ack / set the baseline. |
| `work archive <area> [--before DATE]` | Move `Done` tasks to `archive/<area>-<year>.md`. |
| `work stale [--days N]` | Tasks stuck in Doing/Blocked (default 14). |
| `work who <name> [--no-input]` | Resolve a name and show recent context. |
| `work prep (--person X \| --meeting Y)` | Briefing for a person or a meeting. |
| `work person add <slug> [--name] [--alias]... …` | Scaffold a `people/<slug>.md`. |
| `work person list` | Indexed people. |
| `work meeting new <slug> [--date] [--person]... [--tag]... [--area] [--body -]` | Scaffold a meeting note. `--area` sets the meeting's area; `--body -` reads the whole note body from stdin. |
| `work meeting rm <slug>` | Move a meeting note to `archive/meetings/` (not scanned) and rescan. Not a hard delete. |
| `work lint [--fix]` | Validate task format; non-zero exit on error. |
| `work dashboard [--port N] [--no-open]` | Serve the local web dashboard (needs `workctl[dashboard]`). |

## Meetings and people

`meetings/YYYY-MM-DD-<slug>.md` has YAML frontmatter (`date:`, `people:`,
`tags:`) and an optional `## Actions` section whose lines use the same task
grammar. On scan, each action's `area:` decides its ID prefix, the ID is written
back into the note, and the task is indexed with the meeting as its source.

`people/<slug>.md` frontmatter (`id:`, `name:`, `aliases:`, `org:`, `role:`,
`relationship:`, `email:`) feeds alias resolution. "Last contact" with a person
is derived — the latest of any meeting they're listed in and any event on a task
that `@`-mentions them.

## Harness integration

Three **optional** glue layers under [`integrations/`](integrations) — the
system works from a plain terminal with none of them:

- **Claude Code skill** (`integrations/claude-skill/SKILL.md`) — capture a task,
  or answer "what's on my plate / what's stale / prep me for X".
- **Session-end hook** (`integrations/hooks/session-end.sh`) — runs `work scan`
  when a Claude Code session ends. Opt-in: a silent no-op unless `$WORK_HOME` is
  set.
- **pi notes** (`integrations/pi/README.md`) — the CLI + tolerant-format
  contract for any non-Claude harness.

See [`integrations/README.md`](integrations/README.md) for install / verify /
remove.

## Dashboard (optional)

```
pip install 'workctl[dashboard]'
work dashboard
```

A local web board — bound to `127.0.0.1` only, no auth, one foreground process,
Ctrl-C to stop. It is an **additive layer** (ADR 0002): every write shells out to
the `work` CLI, so the markdown stays authoritative and the vault is byte-for-byte
a plain tree without it. Opening it runs a full `work scan`.

- **Overview** — one card per registered area with the four state counts plus
  overdue and stale counts; click through to the area.
- **Area kanban** — four columns; drag a card between them (`work set --status`,
  which stamps/strips `done:`); click a card for a detail panel with inline edit
  of title, due, people, and tags (`work set`). Body and source path are
  read-only — edit the body in your editor. A concurrent hand-edit makes the
  write lose cleanly: a toast, a rescan, the card snaps back.
- **`＋ Add task`** in the Todo column (`work new`). A repo area whose directory
  is missing renders read-only.
- **Meeting actions** show in Todo with a `from:` badge; the first drag
  **promotes** them — `work move` relocates the line into the area's task file
  and leaves a stub in the meeting note, then the drop is applied.
- **`＋ Notes`** — a meeting-notes editor: title (→ slug), date, area, a
  people type-ahead over `people/` (with inline "create person" → `work person
  add`), and a markdown body. Save composes the whole note through
  `work meeting new --body -`. Drafts mirror to `localStorage`.
- **Meetings** — a read-only view of existing notes grouped by area, each with
  its extracted actions and their current status. Editing a past note stays a
  job for your own editor; a 🗑 per row deletes one (`work meeting rm` — the file
  moves to `archive/meetings/`).
- **"Since last visit"** — a dismissable strip of task changes since you last
  opened the dashboard, on its own cursor (`.state/dashboard-seen.json`),
  independent of `work diff` / `work ack`.

The React source is under `src/workctl/webui/frontend/`; the built bundle is
committed to `src/workctl/webui/static/` and shipped in the wheel, so
`pip install` and CI never need node. Rebuild with `make build-webui`.

## Privacy

`people/` and `meetings/` describe real third parties and are the most sensitive
data here. The vault is never public and never shares a repo with this tool.
Treat `people/`, `meetings/`, and `areas/` as one privacy unit; whatever you
keep out of git belongs in an encrypted backup instead. The `examples/vault/` in
this repo is entirely fabricated. See [`docs/spec.md`](docs/spec.md) §15.

## Development

```
uv venv && uv pip install -e ".[dev]"
pytest -q          # 158 tests
ruff check .
```

Tests and CI run against `examples/vault/`, never a real vault. CI also runs
`shellcheck` on the hook. `[dev]` includes the dashboard deps so the web-layer
tests (`tests/test_webui.py`) run too; CI stays Python-only (no node). To work on
the SPA: `cd src/workctl/webui/frontend && npm install && npm run dev`, then
`make build-webui` and commit the refreshed `static/` bundle. See
[`CHANGELOG.md`](CHANGELOG.md) for the milestone history.

## License

MIT — see [`LICENSE`](LICENSE).
