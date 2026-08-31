"""Shell out to the ``work`` CLI (ADR 0002 decision 2).

The dashboard never writes markdown or the index. Every mutation runs a ``work``
subprocess, so it goes through the same sha-guarded ``safe_rewrite`` as any
terminal command. A concurrent external edit makes ``work`` exit non-zero; the
caller turns that into a "changed on disk, reloaded" response.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


class WorkError(Exception):
    """A ``work`` subprocess exited non-zero."""

    def __init__(self, argv: list[str], returncode: int, stdout: str, stderr: str) -> None:
        self.argv = argv
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        super().__init__(f"`work {' '.join(argv)}` exited {returncode}: {stderr.strip() or stdout.strip()}")

    @property
    def message(self) -> str:
        return (self.stderr.strip() or self.stdout.strip() or f"work exited {self.returncode}").removeprefix(
            "error: "
        )

    @property
    def is_conflict(self) -> bool:
        """True when the file changed on disk mid-edit (``safe_rewrite`` aborted)."""
        return "changed during the edit" in self.stderr


def run_work(vault: Path, *args: str, stdin: str | None = None) -> str:
    """Run ``work --vault <vault> <args...>`` and return stdout. Raise :class:`WorkError`.

    ``stdin`` feeds the subprocess's standard input — the meeting editor pipes a
    whole note body through ``work meeting new --body -`` (ADR 0002 decision 4).
    """
    argv = ["--vault", str(vault), *args]
    proc = subprocess.run(
        [sys.executable, "-m", "workctl.cli", *argv],
        capture_output=True,
        text=True,
        input=stdin,
    )
    if proc.returncode != 0:
        raise WorkError(list(args), proc.returncode, proc.stdout, proc.stderr)
    return proc.stdout
