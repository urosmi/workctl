# Domain Docs

How the engineering skills should consume this repo's domain documentation.

## Before exploring, read these

- **`docs/spec.md`** — the core spec; the source of ubiquitous language (areas,
  tasks, meetings, the index, `safe_rewrite`, events, scan/rebuild). Section
  references elsewhere as "core spec §N" point here.
- **`docs/adr/`** — architectural decisions. Read the ADRs that touch the area
  you are about to work in.

There is no `CONTEXT.md` yet. If one appears later, read it first.

## Layout

Single-context repo: one spec + `docs/adr/` at the repo root.

```
/
├── docs/
│   ├── spec.md
│   ├── dashboard-spec.md
│   └── adr/
│       ├── 0001-meetings-belong-to-an-area.md
│       └── 0002-writable-board-via-the-dashboard.md
└── src/workctl/
```

## Use the spec's vocabulary

When output names a domain concept (issue title, refactor proposal, test name),
use the term as `docs/spec.md` defines it. Don't drift to synonyms.

## Flag ADR conflicts

If output contradicts an existing ADR, surface it explicitly rather than
silently overriding it.
