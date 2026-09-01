# Overview screen — per-area status cards

Status: ready-for-agent

Source: `docs/dashboard-spec.md` §5, §6.1, §7, §8; core spec §4.4, §11.

## What to build

The Overview screen and its endpoint.

`GET /api/overview` returns every registered area from `config.toml` (including
zero-task areas) with, per area: the four state counts (Todo / Doing / Blocked /
Done — Done post-archive, no all-time metric), an **overdue** count (non-Done
tasks with `due:` in the past), and a **stale** count (`work stale` logic:
Doing/Blocked idle > N days).

The SPA renders one card per area; clicking a card routes to
`/area/<name>` (the route can exist before slice 08 fills it). A **Refresh**
button in the header calls `POST /api/scan` (all areas) and reloads. On page
load the SPA triggers a full `work scan` + render — opening the dashboard is a
mutation (writes `.work/.gitignore` into registered repos), the same write the
session-end hook already performs.

## Acceptance criteria

- [ ] `GET /api/overview` lists all registered areas including zero-task ones, each with the four counts + overdue + stale
- [ ] Done counts are post-archive
- [ ] Overview renders one card per area; clicking routes to `/area/<name>`
- [ ] Refresh button runs `work scan` across all areas and re-renders
- [ ] Page load runs a full scan then renders
- [ ] webui tests: FastAPI `TestClient` against a temp copy of `examples/vault/` asserting payload shape and counts

## Blocked by

- `.scratch/dashboard/issues/06-dashboard-skeleton.md`

## Comments

**Implemented (2026-09-01).** `GET /api/overview` (`webui/data.py:overview`) lists
every registered area from `config.toml` including zero-task ones, each with the
four state counts (Done post-archive — archived rows are tombstoned), an overdue
count (non-Done, `due` in the past), and a stale count (reuses
`assist._entered_status_at` / `_days_since`, Doing+Blocked idle > 14d). `POST
/api/scan` shells out to `work scan` (all areas) and returns the fresh overview;
the SPA calls it on page load and from the header **Refresh** button. Overview
cards route to `/area/<name>`. Tests: `tests/test_webui.py` issue-07 block.
