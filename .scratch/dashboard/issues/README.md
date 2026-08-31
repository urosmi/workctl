# M5 dashboard — implementation issues

Sliced from `docs/dashboard-spec.md` (+ `docs/adr/0001`, `docs/adr/0002`).
All slices are AFK (`ready-for-agent`). Ship order follows spec §10: the core
CLI slices (01–05) land first and must be usable from a plain terminal before
the dashboard (06–15) is built on top.

## Dependency graph

```
01 work set --status ─────────────┐
02 work set fields  (needs 01) ───┼──────────────┐
03 meeting area: ─────────┬───────┼──────┐       │
04 work move fix (needs 03)│      │      │       │
05 meeting new --body -   │       │      │       │
                          │       │      │       │
06 dashboard skeleton ────┼───────┼──────┼───┬───┼────┐
07 overview      (needs 06)│      │      │   │   │    │
08 area kanban   (needs 07)│      │      │   │   │    │
09 drag status   (needs 08, 01) ──┘      │   │   │    │
10 card edit     (needs 08, 02) ─────────┘   │   │    │
11 add task      (needs 08)                  │   │    │
12 promote       (needs 09, 04)              │   │    │
13 meeting editor(needs 06, 03, 05)          │   │    │
14 meetings view (needs 06, 03)              │   │    │
15 since strip   (needs 07)                  │   │    │
```

## Order to grab

1. 01, 03, 05, 06 — no blockers, parallelisable
2. 02 (after 01), 04 (after 03), 07 (after 06)
3. 08 (after 07)
4. 09, 10, 11 (after 08); 13, 14 (after 06/03/05)
5. 12 (after 09 + 04); 15 (after 07)
