# 2. A writable board, via the dashboard only

- Date: 2026-08-31
- Status: Accepted
- Context: designing the M5 dashboard (`docs/dashboard-spec.md`)
- Resolves: core spec §17.4 (board writability); amends core spec §2

## Context

Core spec §2 lists *"a writable kanban UI"* and *"daemons, or file watchers"* as
non-goals for v0. §17.4 explicitly deferred board writability: *"Making
`BOARD.md` writable reintroduces the two-writer problem and needs a real
design."*

We now want a local dashboard where dragging a card between columns, and editing
a card's fields, changes the underlying markdown.

The concern behind the non-goal is the **two-writer problem**: if a rendered
view and a human editor can both write a task line, they can clobber each other,
and core principle 1 (markdown authoritative, index derived) gets muddy.

## Decision

Build the writable board, constrained so the core invariants still hold.

1. **The dashboard is an optional, additive layer.** It ships in
   `pip install workctl[dashboard]`, lives in `src/workctl/webui/`, and is never
   imported by core. Removing it leaves the vault a plain markdown tree. Core
   spec §2 is amended: the *core* has no writable UI; the optional dashboard is
   the stated exception. §17.4 is resolved by this ADR.

2. **The `work` CLI stays the only writer.** The dashboard shells out to `work`
   subprocesses; it never writes markdown or the index itself. Every write
   therefore goes through the existing sha-guarded `safe_rewrite` (core spec §7
   step 3): read the file, re-confirm its sha immediately before writing, abort
   loudly on a concurrent change. The dashboard catches the non-zero exit,
   rescans, and re-renders — the human sees the card snap back with a "changed
   on disk, reloaded" toast. Two writers stay safe because one always loses
   cleanly.

3. **No daemon, no watcher.** `work dashboard` is a foreground process bound to
   `127.0.0.1`, stopped with Ctrl-C. Freshness is scan-on-load,
   scan-after-write, and a manual Refresh button — no polling, no file watching.
   Core principle 6 ("explicit over automatic") holds.

4. **New CLI surface.**
   - **`work set <ID> [flags]`** — in-place edit of a task line:
     `--status Todo|Doing|Blocked|Done` (moves the line between headings; stamps
     `done:<today>` on entering Done, strips it on leaving), `--title`,
     `--due` / `--clear-due`, `--add-person` / `--rm-person`,
     `--add-tag` / `--rm-tag`. A `--rm-person` / `--rm-tag` for a value the line
     does not carry is a **no-op**, not an error — the flags are declarative
     ("this person should not be on the line"), so re-running is safe. It
     re-emits the line in **canonical field order** (core spec §6.1); `body`,
     `needs:`, and `->note` are preserved verbatim.
     The status half folds the "move between columns" write and the `done:`
     bookkeeping into one command, so a hand-CLI user gets identical behaviour.
   - **`work meeting new --body -`** — read the note body from stdin, so the
     dashboard's editor composes the whole note through the CLI rather than
     writing the file itself.
   - **`work meeting rm <slug>`** — move a meeting note to `archive/meetings/`
     (not a hard delete; `archive/` is not scanned) and rescan. Mirrors
     `work archive` for tasks. The dashboard's 🗑 on the meetings list calls it.
   - The `work move` meeting-source fix from ADR 0001.

5. **Line normalization is accepted.** `work new` and `work move` today make the
   smallest possible edit to a line "someone else wrote" and keep field order
   verbatim. `work set` cannot — changing the title means re-rendering the line,
   so a line edited through the dashboard comes back in canonical field order.
   For a solo vault this is fine, arguably an improvement. It is documented, not
   hidden.

## Consequences

- `BOARD.md` itself **stays read-only and generated**. The dashboard is a
  separate surface; the markdown board file was not made writable. §17.4's
  specific worry (two writers on `BOARD.md`) is sidestepped, not solved.
- `work set` is a genuine expansion of core spec §13. It earns its place — it is
  also useful from the terminal (`work set API-38 --status Done` beats
  hand-editing).
- Opening the dashboard runs `work scan`, which writes `.work/.gitignore` into
  every registered repo present on the machine (core spec §4.4). Opening a read
  view now has a write side effect — the same write the session-end hook already
  makes. Noted so it is not a surprise.
- A React build step enters the repo. Mitigated by committing the built bundle
  so `pip install` and CI never need node.
- If the dashboard ever needed to write **without** the CLI (latency, batch
  moves), this ADR would have to be revisited — "the CLI is the only writer" is
  load-bearing for the two-writer argument.
