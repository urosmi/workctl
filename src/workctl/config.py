"""Vault discovery and the area registry (spec §4.3, §5)."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

import tomli_w

from .parse import PREFIX_RE

USER_CONFIG = Path.home() / ".config" / "workctl" / "config.toml"
FALLBACK_VAULT = Path.home() / "work-vault"
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

TASKS_SKELETON = "# {name}\n\n## Todo\n\n## Doing\n\n## Blocked\n\n## Done\n"


class ConfigError(Exception):
    """Raised for an unresolved vault or an invalid area registration."""


@dataclass(frozen=True)
class Area:
    name: str
    type: str  # "area" | "repo"
    prefix: str
    path: str | None = None  # repo path, exactly as written in config.toml


@dataclass
class VaultConfig:
    default_area: str
    areas: dict[str, Area]


def _looks_like_vault(p: Path) -> bool:
    return (p / "config.toml").is_file()


def discover_vault(explicit: str | None = None) -> Path:
    """Resolve the vault. Fail loudly; never silently create one (spec §4.3)."""
    if explicit:
        p = Path(explicit).expanduser()
        if not _looks_like_vault(p):
            raise ConfigError(f"{p} is not a workctl vault (no config.toml)")
        return p

    env = os.environ.get("WORK_HOME")
    if env:
        p = Path(env).expanduser()
        if not _looks_like_vault(p):
            raise ConfigError(
                f"$WORK_HOME={env!r} has no config.toml. Run `work init {env}` to create the vault."
            )
        return p

    if USER_CONFIG.is_file():
        v = tomllib.loads(USER_CONFIG.read_text()).get("vault")
        if v:
            p = Path(v).expanduser()
            if not _looks_like_vault(p):
                raise ConfigError(f"~/.config/workctl/config.toml points at {v!r}, which has no config.toml")
            return p

    if _looks_like_vault(FALLBACK_VAULT):
        return FALLBACK_VAULT

    raise ConfigError(
        "no vault found. Set $WORK_HOME, add `vault = \"...\"` to ~/.config/workctl/config.toml, "
        "or run `work init <path>`."
    )


def load_config(vault: Path) -> VaultConfig:
    raw = tomllib.loads((vault / "config.toml").read_text())
    default_area = raw.get("default_area", "general")
    areas: dict[str, Area] = {}
    seen_prefixes: dict[str, str] = {}
    for name, spec in raw.get("areas", {}).items():
        atype = spec.get("type", "area")
        prefix = spec.get("prefix", "")
        if not PREFIX_RE.match(prefix):
            raise ConfigError(f"area {name!r}: prefix {prefix!r} must match ^[A-Z]{{2,5}}$")
        if prefix in seen_prefixes:
            raise ConfigError(f"prefix {prefix!r} used by both {seen_prefixes[prefix]!r} and {name!r}")
        seen_prefixes[prefix] = name
        if atype not in ("area", "repo"):
            raise ConfigError(f"area {name!r}: type must be 'area' or 'repo', got {atype!r}")
        if atype == "repo" and not spec.get("path"):
            raise ConfigError(f"area {name!r}: repo areas need a path")
        areas[name] = Area(name=name, type=atype, prefix=prefix, path=spec.get("path"))
    return VaultConfig(default_area=default_area, areas=areas)


def repo_root(area: Area) -> Path:
    assert area.type == "repo" and area.path
    return Path(area.path).expanduser()


def tasks_path(vault: Path, area: Area) -> Path:
    if area.type == "repo":
        return repo_root(area) / ".work" / "tasks.md"
    return vault / "areas" / area.name / "tasks.md"


def ensure_work_gitignore(repo: Path) -> None:
    """`<repo>/.work/.gitignore` is a single ``*`` — the dir excludes itself (spec §4.4)."""
    work = repo / ".work"
    work.mkdir(parents=True, exist_ok=True)
    gi = work / ".gitignore"
    if not gi.is_file():
        gi.write_text("*\n")


def add_area(vault: Path, name: str, prefix: str, repo: str | None = None) -> Area:
    if not _NAME_RE.match(name):
        raise ConfigError(f"area name {name!r} must be a lowercase slug")
    if not PREFIX_RE.match(prefix):
        raise ConfigError(f"prefix {prefix!r} must match ^[A-Z]{{2,5}}$")

    cfg_path = vault / "config.toml"
    raw = tomllib.loads(cfg_path.read_text())
    raw.setdefault("areas", {})
    if name in raw["areas"]:
        raise ConfigError(f"area {name!r} already exists")
    for other, spec in raw["areas"].items():
        if spec.get("prefix") == prefix:
            raise ConfigError(f"prefix {prefix!r} already used by area {other!r}")

    if repo:
        atype = "repo"
        entry = {"type": "repo", "path": repo, "prefix": prefix}
    else:
        atype = "area"
        entry = {"type": "area", "prefix": prefix}
    raw["areas"][name] = entry
    cfg_path.write_text(tomli_w.dumps(raw))

    area = Area(name=name, type=atype, prefix=prefix, path=repo)
    if repo:
        ensure_work_gitignore(repo_root(area))
    else:
        d = vault / "areas" / name
        d.mkdir(parents=True, exist_ok=True)
    tp = tasks_path(vault, area)
    if not tp.is_file():
        tp.parent.mkdir(parents=True, exist_ok=True)
        tp.write_text(TASKS_SKELETON.format(name=name))
    return area
