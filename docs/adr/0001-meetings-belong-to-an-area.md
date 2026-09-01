# 1. Meetings belong to an area

- Date: 2026-08-31
- Status: Accepted
- Context: designing the M5 dashboard (`docs/dashboard-spec.md`)

## Context

Core spec §8: a meeting note is `meetings/YYYY-MM-DD-slug.md` with `date` /
`people` / `tags` frontmatter and an optional `## Actions` section. Meetings are
organised **only by date** and linked **only to people**. An action line's
`area:` field picks its ID prefix and nothing else.

The dashboard wants to show meetings grouped by the area of work they belong to,
and wants a new meeting's action items to default to that area's prefix without
typing `area:` on every line.

Options considered:

- **`areas: [list]`** — a meeting can belong to several. Faithful to messy real
  meetings, but needs a `meeting_areas` join table and makes "which prefix does
  a bare action line get" ambiguous.
- **single `area:`** — one area per meeting. A multi-topic meeting picks its
  primary; cross-cutting action lines still override per line with `area:`.
- **just a tag** — write the area name into `tags:`. Zero code, but conflates
  two concepts and gives the index nothing to group on.

## Decision

A meeting has a **single, optional `area:`** frontmatter key.

- Absent ⇒ treated as `general` (the vault `default_area`).
- A value not registered in `config.toml` is kept verbatim and reported by
  `work lint` / `work scan` as a **warning** — the same treatment as an
  unresolved `@person` (core spec §9.1). Never a hard error; never blocks
  capture.
- Bare `## Actions` lines (no explicit `area:`) get **that area's ID prefix**. A
  per-line `area:` still overrides, exactly as today.
- The meeting file does not move; `area:` is a pointer and the note stays in
  `meetings/`.

Schema: add a nullable `area` column to the `meetings` table in
`.state/index.db` (core spec §10). Derived like every other row; `work rebuild`
repopulates it from the frontmatter.

CLI: `work meeting new` gains `--area <name>` (single, optional).

`tags:` is unchanged and stays for informal secondary topics.

## Consequences

- **`work move <ID> <area>` must start working for meeting-sourced tasks.** It
  currently calls `extract_task` on the destination area's `tasks.md` and would
  raise "not in `<path>`" because the line lives in the meeting file. The fix:
  locate the line by ID in its `source_file` (the meeting note), relocate it,
  leave the stub there. This is what lets the dashboard "promote" a meeting
  action into a tracked kanban card.
- When the dashboard promotes a meeting action for a **repo** area, the line
  lands in `<repo>/.work/tasks.md` — content that originated in a sensitive
  `meetings/` note (core spec §15) now also sits inside a project working tree.
  It is gitignored (`.work/.gitignore` = `*`) so it is never committed, but it
  is a real widening of where meeting-derived text lives on disk. Accepted: the
  alternative (a vault-local task file for a repo area) breaks the single-home
  invariant for repo-area tasks.
- Existing meeting notes with no `area:` keep working and read as `general`.
- Core spec §8 gains a line documenting the `area:` key; §10 gains the column.
