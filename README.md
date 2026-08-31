# workctl

A local-first personal-assistant substrate. Markdown files are the source of
truth; a SQLite index makes them queryable; the `work` CLI keeps everything
consistent. See [`../spec.md`](../spec.md) for the full design.

**Status: M0** — indexing works. Config, area registry, tolerant parser, lint,
index schema, `scan` (with ID allocation and tombstones), and `work status`.
Nothing here needs an agent harness or a network.

## Install

```
uv venv && uv pip install -e ".[dev]"
```

## Quickstart

```
work init ~/work-vault              # create the vault skeleton
work area add hiring --prefix HIR   # register an area
work area add api --prefix API --repo ~/code/api-gateway

# add a task by hand: put a line under a heading in areas/general/tasks.md
#   ## Todo
#   - Rotate the signing keys due:2026-09-12 +security
work scan                           # mint IDs, write them back, index
work status                         # summary across areas
work lint                           # non-zero exit on a format error
work rebuild                        # drop and reconstruct the index from files
```

## Layout

| Module | Responsibility |
|---|---|
| `cli.py` | argparse entry points, dispatch |
| `config.py` | vault discovery, area registry (spec §4.3, §5) |
| `parse.py` | heading + task-line grammar, body blobs (spec §6) |
| `ids.py` | `counters.toml`, allocation, collisions (spec §7) |
| `index.py` | schema, scan, rebuild, tombstones, events (spec §10, §11) |
| `lint.py` | format validation, exit codes (spec §13) |
| `render.py` | `work init`, `work status` |
| `people.py` | alias resolution — M0 stub |

## Not yet (M1+)

`new`, `move`, `board`, `diff`/`ack`, `stale`, `archive`, meetings, people
resolution, `who`, `prep`, and the harness skill/hook/pi glue.

## Tests

```
pytest
```

Tests and CI run against the fabricated `examples/vault/`, never a real vault.
