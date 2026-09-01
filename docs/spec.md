# workctl — Design Spec

A local-first personal assistant substrate. Markdown files are the source of truth;
a SQLite index makes them queryable; a CLI keeps everything consistent.

Status: draft, pre-implementation.

---

## 1. Goals

- Aggregate tasks scattered across many git repositories into one overview.
- Let any agent session (Claude Code, pi, or none at all) create a task by
  appending a line to a markdown file.
- Keep meeting notes, ad-hoc todos, and repo work in one queryable index.
- Resolve first-name references to people, with enough history to brief on them.
- Detect what changed since you last looked.
- Work identically across harnesses, because all logic lives in a CLI rather
  than in prompts.

## 2. Non-goals (for v0)

- A writable kanban UI **in the core**. The generated board (`BOARD.md`) is
  read-only. The optional `workctl[dashboard]` extra is a writable layer on top
  and the stated exception — see `docs/dashboard-spec.md` and
  `docs/adr/0002-writable-board-via-the-dashboard.md`. It never becomes
  load-bearing: every write still goes through the `work` CLI.
- Real-time sync, daemons, or file watchers. Scanning is explicit. (The
  dashboard is a foreground process with no watcher; same rule.)
- Multi-user or team features. Single operator, single machine.
- Two-way sync with Jira, Linear, GitHub Issues, or a calendar.
- Anything that requires a network.

## 3. Core principles

1. **Markdown is authoritative.** The SQLite index is derived and disposable.
   `work rebuild` must always reproduce it from files alone.
2. **The parser is tolerant.** A task line missing an ID, or with an unknown
   field, is valid. The indexer repairs on write-back rather than rejecting.
   Nothing that can append a line should be locked out.
3. **One-directional contract.** Repo-local sessions write markdown. Only the
   central indexer reads across areas and writes to the index. Repo sessions
   never touch the DB.
4. **Logic in the CLI, not in prompts.** Harness integration is a thin layer
   that says "run `work new`". This is what makes it portable to pi.
5. **Code and data are separate repos.** The tool is public. The vault is private.
6. **Explicit over automatic.** Scans, acks, and moves are commands you run
   (or hooks you install), never background magic.

---

## 4. Layout

### 4.1 Tool repo (public)

```
workctl/
  pyproject.toml
  src/workctl/
    cli.py            # argparse/click entry points
    config.py         # vault discovery, area registry
    parse.py          # task line grammar, frontmatter
    index.py          # sqlite schema, scan, upsert, tombstones
    ids.py            # prefix allocation, counters, collisions
    people.py         # alias resolution
    render.py         # BOARD.md, status, prep
    lint.py
  integrations/
    claude-skill/SKILL.md
    hooks/session-end.sh
    pi/README.md
  examples/vault/     # fully populated fake vault for tests + demo
  docs/
  README.md
```

### 4.2 Vault (private, never public)

```
$WORK_HOME/
  config.toml
  counters.toml          # ID high-water marks — durable, never in .state/
  areas/
    general/tasks.md     # default area for high-level / non-repo work
    hiring/tasks.md
  meetings/
    2026-08-29-acme-sync.md
  people/
    sarah-chen.md
  archive/
    general-2026.md
  .state/
    index.db             # disposable
    ack.json
  .gitignore
```

Repo areas do **not** store their tasks in the vault. They live at
`<repo>/.work/tasks.md`, next to the code, so a repo-local session finds them
without knowing the vault exists.

### 4.3 Vault discovery

In order: `$WORK_HOME`, then `vault = "..."` in `~/.config/workctl/config.toml`,
then `~/work-vault`. Fail loudly if none resolves; never silently create one.

### 4.4 Keeping `.work/` out of shared repos

`<repo>/.work/.gitignore` contains a single line: `*`.

The directory excludes itself, including that file. No change to the repo's
tracked `.gitignore`, nothing for teammates to see, and it works even when a
session creates `.work/` in a repo that was never formally adopted. Both
`work new` and `work scan` ensure this file exists before writing.

---

## 5. Areas

Everything with tasks is an area. A repo is an area that happens to be a git
repo. There is no separate code path for personal work.

```toml
# config.toml
default_area = "general"

[areas.general]
type = "area"
prefix = "GEN"

[areas.hiring]
type = "area"
prefix = "HIR"

[areas.api-gateway]
type = "repo"
path = "~/code/api-gateway"
prefix = "API"
```

- `type = "area"` → tasks at `$WORK_HOME/areas/<name>/tasks.md`
- `type = "repo"` → tasks at `<path>/.work/tasks.md`
- `prefix` must match `^[A-Z]{2,5}$` and be unique. `work area add` enforces both.
- `default_area` receives tasks from `work new` when no area is given. This is
  where "send the email", "prep for Thursday", "book the flight" land.

---

## 6. Task format

### 6.1 File shape

```markdown
# api-gateway

## Todo
- Rotate the signing keys `API-42` due:2026-09-12 +security

## Doing
- Fix token refresh race `API-38` +auth ->notes/token-refresh.md
  Only reproduces under concurrent refresh. Trace is in the note.

## Blocked
- Migrate to new auth provider `API-51` needs:API-38
- Get staging credentials `API-52` @sarah-chen

## Done
- Drop the legacy /v1 shim `API-30` done:2026-08-21
```

### 6.2 Rules

- Exactly four headings: `Todo`, `Doing`, `Blocked`, `Done`. Matched
  case-insensitively, rewritten to canonical casing. A task line outside a
  recognised heading is a lint **error**.
- Status is the heading. There is no checkbox and no `status:` field. One
  representation of state, so there is nothing to disagree.
- A leading `# <name>` is decorative and ignored.
- Lines indented two or more spaces under a task are its body. Stored as an
  opaque blob, never interpreted.

### 6.3 Line grammar

```
- <title> [`ID`] [field]...
```

Parse by scanning tokens from the **end** of the line while they match a known
field pattern. Everything remaining is the title. This lets titles contain
colons, `@`, and `+` without escaping.

| Token | Meaning | Repeatable |
|---|---|---|
| `` `ABC-42` `` | Task ID | no |
| `due:YYYY-MM-DD` | Due date | no |
| `done:YYYY-MM-DD` | Completion date | no |
| `needs:ABC-42` | Blocking dependency | yes |
| `@person-slug` | Person reference | yes |
| `+tag` | Tag | yes |
| `->path/to.md` | Linked note, relative to the tasks file | no |
| `key:value` | Unknown — preserved verbatim, lint warning | yes |

`Blocked` accepts either a `needs:` dependency or a bare `@person`. "Waiting on
a human" is most of what blocks non-code work, and this avoids a fifth status.

### 6.4 What a naive writer may omit

Everything except the leading `- ` and a title. This is valid:

```markdown
## Todo
- Rotate the signing keys
```

The next scan mints the ID and writes it back. `work new` is a convenience,
never a requirement.

---

## 7. IDs

Human-speakable, Jira-style: `API-42`. Referenceable in commit messages and out
loud, which `t-7fa2` is not.

**The indexer allocates, not the writer.** Sequential numbers need a single
allocator; two sessions or two worktrees would otherwise both reach for `API-43`.
Requiring writers to consult a counter would also break tolerant parsing.

Allocation, during scan, per file, in document order:

1. Read `counters.toml` (`[counters] API = 42`).
2. For each task line lacking an ID, assign `prefix-(counter+1)`, increment.
3. Re-stat the file and confirm its sha is unchanged since read. Abort the
   write-back if not; the next scan will retry.
4. Write the file, then persist `counters.toml`.

Rules:

- IDs are never reused, including after archiving. This is why counters live in
  `counters.toml` and not in the disposable index — a rebuild must not reissue
  numbers belonging to archived tasks.
- On a duplicate ID (hand-edit, copy-paste), the task with the earlier
  `first_seen` keeps it; the other is reallocated with a lint warning.
- An ID, once written, is never edited. Retitling a task keeps its ID.

---

## 8. Meeting notes

One file per meeting: `$WORK_HOME/meetings/YYYY-MM-DD-slug.md`.

```markdown
---
date: 2026-08-29
people: [sarah-chen, tom-rivera]
tags: [acme]
---

Sarah wants webhook retry changed before their launch.

## Actions
- Send Sarah the revised webhook spec @sarah-chen due:2026-09-02
- Fix retry backoff area:api-gateway
```

- The `## Actions` section uses the **same line grammar**. No new parser.
- A meeting has a single optional `area:` frontmatter key (absent ⇒ `general`);
  it groups the meeting and sets the default ID prefix for its bare action
  lines. See `docs/adr/0001-meetings-belong-to-an-area.md`.
- Actions default to `Todo` status and to the meeting's `area:` (else
  `default_area`), unless a per-line `area:` says otherwise. Only the ID prefix
  follows from the area; the line stays put.
- Tasks remain in the meeting note. The note stays a complete record and there
  is still exactly one writer per line.
- To surface one to a repo-local session, `work move API-51 api-gateway`
  relocates the line and leaves a stub referencing the origin. Deliberate,
  never automatic. (`work move` must locate a meeting action by ID in its
  `source_file`, not the destination area file — ADR 0001.)
- `people:` frontmatter is the only manual link. Interaction history is derived
  from it and never hand-maintained.

---

## 9. People

`$WORK_HOME/people/sarah-chen.md`:

```markdown
---
id: sarah-chen
name: Sarah Chen
aliases: [sarah, schen]
org: Acme
role: Platform lead
relationship: client
email: sarah@acme.example
---

Prefers written specs over calls. Owns the webhook integration on their side.
Escalates through Tom.
```

The file holds only durable, slow-changing context. Everything else is derived
from the index: meetings attended, open tasks tagged `@sarah-chen`, last contact.

### 9.1 Resolution

Coded rules, not judgement:

| Situation | Behaviour |
|---|---|
| One exact alias match | Resolve silently |
| Several matches | Resolve only if top candidate seen ≤30 days ago and no other ≤90 days. Otherwise **ask** |
| No match | Offer to create the person file |

An unknown name should grow the system, not fail quietly.

Per §6.4, writing `@sarah` is fine. The indexer canonicalises it to
`@sarah-chen` on write-back when unambiguous, and leaves it with a lint warning
when not.

### 9.2 `work prep`

Takes a person or a meeting slug and assembles: durable context, last three
interactions, open tasks in both directions, and unresolved actions from the
previous meeting with them. This is the command that makes "prep for Monday"
a real feature rather than a todo line.

---

## 10. Index schema

Derived. Delete at any time; `work rebuild` reconstructs it.

```sql
files(path PK, area, mtime, size, sha, last_scan)

tasks(id PK, area, status, title, body, due, done,
      note_path, source_file, line_no,
      first_seen, last_seen, deleted_at)

task_tags(task_id, tag)
task_people(task_id, person_id)
deps(task_id, needs_id)

events(ts, task_id, field, old, new, source_file)

people(id PK, name, org, role, relationship, email, notes_path)
aliases(alias, person_id, weight)

meetings(path PK, date, title, area)   -- area nullable; ADR 0001
meeting_people(path, person_id)
```

WAL mode, short transactions. Because the indexer only reads files and writes
derived rows, a concurrent race means one wins and both are correct.

---

## 11. Scan algorithm

```
for each area:
    for each candidate file (tasks.md, meetings/*.md, people/*.md):
        stat: if mtime+size unchanged → skip
        read + sha256: if sha unchanged → update mtime, skip
        parse
        allocate missing IDs                    (§7)
        canonicalise person aliases             (§9.1)
        if write-back needed:
            re-stat, confirm sha, write
        upsert rows, set last_seen
    tasks in DB for this file not seen this pass → set deleted_at
    append events for every changed field
```

**Tombstones, not deletes.** A vanished task cannot be distinguished from a
completed one. Setting `deleted_at` lets `work diff` report "API-38 disappeared"
instead of silently dropping it.

The scan mutates repo files (ID write-back). The sha re-check before writing is
what keeps that safe when an editor or another session holds the file.

---

## 12. Change detection

The DB being derived means there is no reconciliation problem. "What changed
while I wasn't looking" is a separate, easier feature:

- `.state/ack.json` holds the last acknowledged timestamp.
- `work diff` replays `events` since that timestamp.
- `work ack` advances it.

Ack is explicit and never implied by `diff`, or you will lose a change you
glanced at and forgot.

`work stale` falls out of the same table for free: time-in-status from the last
transition event. "In Doing for 12 days", "blocked on Sarah since the 3rd."

---

## 13. CLI surface

| Command | Purpose |
|---|---|
| `work init` | Create vault skeleton, config, `.gitignore` |
| `work area add <name> --prefix ABC [--repo PATH]` | Register area, validate prefix, install `.work/.gitignore` |
| `work area list` | Areas, paths, prefixes, task counts |
| `work scan [--area X] [--dry-run]` | Reindex; the workhorse |
| `work rebuild` | Drop and reconstruct the index from files |
| `work new [area] "title" [--due] [--person] [--tag]` | Append a task, mint ID |
| `work set <ID> [--status] [--title] [--due\|--clear-due] [--add-person\|--rm-person] [--add-tag\|--rm-tag]` | In-place edit of a task line; re-emits in canonical field order (ADR 0002) |
| `work move <ID> <area>` | Relocate a line, leave a stub |
| `work board` | Regenerate `BOARD.md` |
| `work status` | Terminal summary across areas |
| `work diff` / `work ack` | Changes since last ack |
| `work stale [--days N]` | Aging tasks and blocks |
| `work who <name>` | Resolve a name, show context |
| `work prep <person\|meeting>` | Briefing (§9.2) |
| `work lint [--fix]` | Validate format; non-zero exit on error |
| `work archive <area> [--before DATE]` | Move old Done rows to `archive/` |

`lint` returning a meaningful exit code is what lets a hook enforce format
without a human in the loop.

---

## 14. Harness integration

Thin by design. All three layers are optional; the system degrades to "append a
line to a markdown file."

- **Skill** (`integrations/claude-skill/`). Registered globally. Skills load on
  demand rather than every session, which suits an occasional procedure like
  filing a todo. Keep it short: run `work new`, and here is the line format if
  the CLI is unavailable. Triggering is a model judgement, so it is a
  convenience, not a guarantee.
- **Hook** (`integrations/hooks/`). Runs `work scan` at session end. Hooks
  execute as shell commands at fixed lifecycle events regardless of what the
  model decides, so this closes the loop even when the session never knew the
  system existed.
- **pi**. Loads none of the above. It gets the CLI and the tolerant format,
  which is precisely why neither of the other two may be load-bearing.

---

## 15. Privacy

`people/` and `meetings/` hold notes about real third parties and are the most
sensitive data here by a wide margin.

- The vault is never public and never shares a repo with the tool.
- Excluding `people/` from git while committing `meetings/` protects the less
  sensitive half; the notes contain what was actually said. Treat `people/`,
  `meetings/`, and `areas/` as one privacy unit.
- "Not in version control" must not mean "not backed up." Whatever is excluded
  from git needs to be inside an encrypted backup instead.
- Keep entries work-relevant and factual.
- `examples/vault/` in the public repo is entirely fabricated and is what CI
  and the README screenshots run against.

---

## 16. Milestones

All five shipped (2026-08-31). The order held: M0–M2 were usable from a plain
terminal before M3 added any harness glue.

**M0 — indexing works.** ✅ Config, area registry, parser, lint, schema, scan with
ID allocation and tombstones, `work status`. Useful alone.

**M1 — daily driver.** ✅ `new`, `move`, `board`, `diff`/`ack`, `archive`.

**M2 — the assistant part.** ✅ Meetings, people, alias resolution, `who`, `prep`,
`stale`.

**M3 — harness glue.** ✅ Skill, session-end hook, pi notes. All optional; the
system degrades to "append a line to a markdown file."

**M4 — public.** ✅ Docs (this file lives in the repo at `docs/spec.md`),
fabricated example vault, packaging metadata, README with captured output.

Do not start M3 until M0–M1 are usable from a plain terminal. If it only works
inside an agent session, the abstraction is wrong.

**M5 — the dashboard.** ⏳ Designed, not built. An optional
`workctl[dashboard]` extra: a `127.0.0.1` web app with a status overview, a
drag-to-move kanban that writes back through `work set`, and a meeting-notes
editor. Full spec: `docs/dashboard-spec.md`. Decisions:
`docs/adr/0001-meetings-belong-to-an-area.md`,
`docs/adr/0002-writable-board-via-the-dashboard.md`. Ships in two PRs — the CLI
changes (`work set`, meeting `area:`, `work meeting new --area/--body`, the
`work move` meeting-source fix) first and usable from a plain terminal, then the
web layer.

---

## 17. Open questions

Leanings as of the M4 release. None of these are settled designs; they record
where the thinking landed after building M0–M3.

1. **History for repo task data.** *Leaning: (a), the `events` table alone, for
   now.* Every task mutation the scanner sees is already recorded there
   (`created`, `added`/`removed` a field, `moved`, `archived`, tombstoned), and
   that covers what history actually gets consulted for. The symlink option (b)
   — `<repo>/.work` → `$WORK_HOME/taskdata/<area>/` for real version control —
   stays on the table if a concrete need for file-level blame on task data shows
   up. **Known wrinkle:** `work rebuild` reconstructs the index from files +
   `counters.toml` and therefore drops `events`; `diff`/`ack` and the recency
   inputs to `prep`/`stale` reset after one. Acceptable while `rebuild` is a
   rare repair, but it's the main cost of choosing (a).
2. **Are `meetings/` committed at all?** *Leaning: no — vault-local plus an
   encrypted backup, not git.* `people/`, `meetings/`, and `areas/` are one
   privacy unit (§15); the notes contain what was actually said. The only vault
   content in the public repo is the fabricated `examples/vault/`. Final call
   deferred to when a real vault first goes under git.
3. **Multi-machine.** Still out of scope. Single machine assumed throughout;
   syncing the vault makes `counters.toml` a contended write and needs its own
   design. Not v1.
4. **Board writability.** *Resolved (2026-08-31) —
   `docs/adr/0002-writable-board-via-the-dashboard.md`.* `BOARD.md` itself stays
   read-only and generated. Writability is provided by the optional
   `workctl[dashboard]` extra, a foreground local process whose every write goes
   through the sha-guarded `work` CLI; the two-writer problem is handled by
   "one writer loses cleanly on the sha re-check", not by locking. Full design
   in `docs/dashboard-spec.md`.
5. **Source `TODO(work):` comments.** Optionally surface as untracked candidates
   in `work lint`. Still v1+.
