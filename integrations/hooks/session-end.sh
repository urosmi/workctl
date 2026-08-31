#!/bin/sh
# workctl SessionEnd hook — reindex the vault when a Claude Code session ends.
#
# Opt-in: does nothing unless $WORK_HOME points at a vault. That keeps the hook
# silent and side-effect-free on machines that don't use workctl, and means a
# real `work scan` (which can mint IDs and canonicalise aliases in the vault's
# own working tree) runs only when you've explicitly asked for it.
#
# Wire it into ~/.claude/settings.json at the USER level — the vault spans every
# project, so a per-repo .claude/settings.json is the wrong place. See
# integrations/README.md.
#
# Contract: never fails the session, never prints. Always exits 0.

[ -n "$WORK_HOME" ] || exit 0
command -v work >/dev/null 2>&1 || exit 0

work scan >/dev/null 2>&1 || true
exit 0
