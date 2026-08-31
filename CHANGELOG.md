# Changelog

All notable changes to workctl. The format loosely follows
[Keep a Changelog](https://keepachangelog.com/); versions follow
[SemVer](https://semver.org/).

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
