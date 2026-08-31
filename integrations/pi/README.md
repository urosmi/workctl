# workctl + pi

pi loads no skill and no hook. It gets the `work` CLI and the tolerant markdown
format — and that is deliberately all it needs. Nothing in workctl is allowed to
depend on the skill or the hook, precisely so this stays true for any non-Claude
harness.

## Capture

`work new` is the capture command:

```
work new [area] "<title>" [--due YYYY-MM-DD] [--person <slug>]... [--tag <tag>]...
```

It appends the task to the right `tasks.md`, mints the ID, and prints it:

```
GEN-7  book the venue  (general)
```

One positional after `new` = the default area; two = the first must be a
registered area (`work area list`).

## Zero-dependency fallback

If the `work` CLI isn't reachable, append a line under a `## Todo` heading in a
file the vault scans — `areas/<area>/tasks.md` in the vault, or
`<repo>/.work/tasks.md` in a project (create `.work/.gitignore` containing a
single `*` alongside it):

```
- <title>
```

The full line grammar (spec §6.3), every token after the title optional and in
this order:

```
- <title> `ID` due:YYYY-MM-DD done:YYYY-MM-DD needs:ID @person +tag ->note area:<slug>
```

Leave the ID out — the next `work scan` mints it. Do **not** hand-mint IDs; a
wrong prefix or a collision just makes work for the scanner. Anything malformed
is repaired (or warned about) on the next scan.

## Reading

All read-only, all print a text summary:

- `work status` — tasks by area and status, plus Doing and Overdue.
- `work stale [--days N]` — tasks stuck in Doing/Blocked.
- `work prep --person <slug>` / `work prep --meeting <slug>` — briefing.
- `work who <name>` — resolve a name and show recent context.

## Scanning on exit

To close the loop the way the Claude Code `SessionEnd` hook does, call the same
script when a pi session ends:

```
WORK_HOME=/path/to/vault /path/to/workctl/integrations/hooks/session-end.sh
```

It is a no-op unless `$WORK_HOME` is set and `work` is on PATH, it prints
nothing, and it never returns non-zero.
