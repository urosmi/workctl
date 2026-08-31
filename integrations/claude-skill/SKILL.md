---
name: workctl
description: Capture a task, action item, or follow-up into the user's workctl vault, and answer "what's on my plate / what's stale / prep me for X" from it. Use whenever the user asks to note, track, remember, or be reminded of something to do, or asks about their current tasks, what's stalled, or to be briefed for a person or meeting.
---

# workctl — capture and query the task vault

The user keeps tasks as markdown in a workctl vault, queried through the `work`
CLI. All the logic lives in the CLI; this skill only calls it.

## Capture a task

```
work new [area] "<title>" [--due YYYY-MM-DD] [--person <slug>]... [--tag <tag>]...
```

- One positional after `new` → the title, filed under the default area.
- Two positionals → the first must be a registered area (check `work area list`),
  the second is the title.
- `work new` prints the minted ID, e.g. `GEN-7  book the venue  (general)`.
  Report that ID back to the user.

Only pass `--person`, `--due`, or `--tag` when the user actually gave you that
detail. `--person` takes a person slug; if you're not sure of the slug, leave it
off — the next scan resolves names — or ask.

## If `work` is not on PATH

Append a line under the `## Todo` heading in the current repo's
`.work/tasks.md`:

```
- <title>
```

Create `.work/tasks.md` (with a `## Todo` heading) and `.work/.gitignore`
(containing a single `*`) if they don't exist. Everything after the title is
optional; the user's next `work scan` mints the ID and repairs the line.
**Never invent an ID yourself** — a wrong prefix or a collision just makes work
for the scanner.

## Answer questions about existing tasks

These read the index and print a text summary — read-only, safe to run anytime.
Prefer them over reading vault files directly:

- `work status` — tasks by area and status, plus Doing and Overdue lists.
- `work stale [--days N]` — tasks stuck in Doing/Blocked (default 14 days).
- `work prep --person <slug>` / `work prep --meeting <slug>` — a briefing for a
  person or an upcoming meeting.
- `work who <name>` — resolve a name to a person and show recent context.
