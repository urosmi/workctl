# Meeting `area:` frontmatter key

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §4, §6.3; `docs/adr/0001-meetings-belong-to-an-area.md`; core spec §8, §9.1, §10.

## What to build

Give a meeting note a single, optional `area:` frontmatter key.

- Absent ⇒ treated as `general` (the vault `default_area`).
- A value not registered in `config.toml` is kept verbatim and reported by
  `work lint` / `work scan` as a **warning** — same treatment as an unresolved
  `@person`. Never a hard error; never blocks capture.
- Bare `## Actions` lines (no explicit `area:`) mint IDs with **that area's
  prefix**. A per-line `area:` still overrides, exactly as today.
- The meeting file does not move; `area:` is a pointer and the note stays in
  `meetings/`.

Schema: add a nullable `area` column to the `meetings` table in
`.state/index.db`, derived on scan and repopulated by `work rebuild`.

CLI: `work meeting new` gains `--area <name>` (single, optional).

## Acceptance criteria

- [ ] `meetings` table has a nullable `area` column, populated from frontmatter on scan and on `work rebuild`
- [ ] Absent `area:` indexes as `general`
- [ ] Unregistered `area:` value → `work lint` / `work scan` warning, kept verbatim, no error
- [ ] Bare `## Actions` lines mint IDs with the meeting area's prefix; per-line `area:` overrides
- [ ] `work meeting new --area <name>` writes the key into the scaffold
- [ ] Existing meeting notes with no `area:` still scan clean and read as `general`
- [ ] core spec §8 gains the `area:` line; §10 gains the column
- [ ] pytest against `examples/vault/`: parsing, the schema column, the default-prefix rule, the warning path

## Blocked by

None - can start immediately.

## Comments

**Implemented (2026-08-31).** Meeting `area:` frontmatter: `Meeting.area` in `meetings.py`, nullable `meetings.area` column (`schema.sql` + additive `_migrate` in `index.py`), resolution in `_scan_meeting_file` (absent ⇒ default_area, unregistered ⇒ verbatim + `unknown-meeting-area` warning in scan and lint), bare `## Actions` lines mint with the meeting-area prefix. `work meeting new --area`. core spec §8/§10 already carried the text. Tests in `tests/test_meetings.py` + `tests/test_meeting_new.py`.
133 tests pass, `ruff` clean.
