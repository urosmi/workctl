# workctl integrations

Three optional glue layers between workctl and an agent harness. **All optional.**
The system works from a plain terminal with none of them installed — that is the
point of the abstraction. Install only what you want.

| Layer | File | What it does |
|---|---|---|
| Claude Code skill | `claude-skill/SKILL.md` | Lets Claude Code capture a task (`work new`) and answer "what's on my plate / what's stale / prep me for X". Loaded on demand; triggering is a model judgement, so it's a convenience, not a guarantee. |
| Session-end hook | `hooks/session-end.sh` | Runs `work scan` when a Claude Code session ends, so the index closes the loop even if the session never touched workctl. |
| pi notes | `pi/README.md` | No install. The CLI + tolerant format contract for the pi harness (or any non-Claude harness). |

---

## Claude Code skill

### Install

Copy (or symlink) it into your user skills directory:

```
mkdir -p ~/.claude/skills/workctl
cp integrations/claude-skill/SKILL.md ~/.claude/skills/workctl/SKILL.md
# or, to track the repo copy:
ln -s "$PWD/integrations/claude-skill/SKILL.md" ~/.claude/skills/workctl/SKILL.md
```

`work` must be on PATH for the skill's primary path (`pip install -e .` or
`pipx install workctl`). Without it the skill falls back to appending a raw
`- <title>` line, which the next `work scan` repairs.

### Verify

Start a Claude Code session and ask it to "note a task to X". It should run
`work new` and report a minted ID (e.g. `GEN-7`).

### Remove

```
rm -r ~/.claude/skills/workctl
```

---

## Session-end hook

`hooks/session-end.sh` is **opt-in**: it does nothing unless `$WORK_HOME` points
at a vault, and it never prints or returns non-zero. Wire it into the
`SessionEnd` event — **not** `Stop`, which fires every turn.

### Install

This is a **user-level** hook (`~/.claude/settings.json`), because the vault
spans every project. Add:

```json
{
  "hooks": {
    "SessionEnd": [
      {
        "hooks": [
          { "type": "command", "command": "/ABSOLUTE/PATH/TO/workctl/integrations/hooks/session-end.sh" }
        ]
      }
    ]
  }
}
```

Use an absolute path. You can apply this with the `/hooks` command, the
`update-config` skill, or by editing `~/.claude/settings.json` directly.

Then make sure `$WORK_HOME` is exported in your shell profile so the hook has a
vault to scan:

```
export WORK_HOME="$HOME/work-vault"
```

### Verify

```
WORK_HOME=/path/to/vault integrations/hooks/session-end.sh; echo "exit $?"
```

Exit 0, no output, and the vault's `.state/index.db` is created or refreshed.
With `WORK_HOME` unset it should still exit 0 and print nothing.

### Remove

Delete the `SessionEnd` block from `~/.claude/settings.json`.

---

## pi

Nothing to install. See `pi/README.md` for the capture command, the
zero-dependency fallback format, and how to call `session-end.sh` on exit.
