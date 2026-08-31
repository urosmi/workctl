from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).parent.parent / "integrations" / "hooks" / "session-end.sh"


def _run(**env_overrides) -> subprocess.CompletedProcess[str]:
    """Run the hook with `work` on PATH (it lives next to this interpreter)."""
    env = {
        **os.environ,
        "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"],
    }
    env.pop("WORK_HOME", None)
    env.update(env_overrides)
    return subprocess.run(
        ["sh", str(HOOK)], capture_output=True, text=True, env=env, timeout=60
    )


def test_hook_scans_when_work_home_points_at_a_vault(vault: Path):
    assert not (vault / ".state" / "index.db").exists()
    proc = _run(WORK_HOME=str(vault))
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""
    assert (vault / ".state" / "index.db").is_file()


def test_hook_is_a_silent_noop_without_work_home():
    proc = _run()
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_hook_is_a_silent_noop_when_work_home_is_bogus(tmp_path: Path):
    proc = _run(WORK_HOME=str(tmp_path / "nope"))
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_skill_frontmatter_has_name_and_description():
    text = (
        HOOK.parent.parent / "claude-skill" / "SKILL.md"
    ).read_text()
    assert text.startswith("---\n")
    fm = text.split("---\n", 2)[1]
    keys = {line.split(":", 1)[0] for line in fm.splitlines() if ":" in line}
    assert "name" in keys and "description" in keys
