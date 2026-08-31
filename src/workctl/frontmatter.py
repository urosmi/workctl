"""A deliberately small YAML-frontmatter reader (spec §8, §9).

Handles exactly what meeting and people files use: a leading ``---`` fence around
``key: scalar`` and ``key: [a, b, c]`` lines. Anything richer — nested maps, ``- ``
block lists, ``|`` multiline — is reported as a :class:`~workctl.parse.ParseIssue`
and the frontmatter is then treated as empty rather than half-read. Keeps the
dependency set at stdlib + ``tomli-w``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .parse import ParseIssue

_FENCE = "---"


@dataclass
class Frontmatter:
    fields: dict[str, str | list[str]] = field(default_factory=dict)
    body: str = ""
    body_start_line: int = 1  # 1-based line of the first body line
    issues: list[ParseIssue] = field(default_factory=list)

    def as_list(self, key: str) -> list[str]:
        v = self.fields.get(key)
        if v is None:
            return []
        return v if isinstance(v, list) else [v]

    def as_str(self, key: str) -> str | None:
        v = self.fields.get(key)
        return v if isinstance(v, str) else None


def _scalar(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


def _value(raw: str) -> str | list[str]:
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_scalar(p) for p in inner.split(",")] if inner else []
    return _scalar(raw)


def parse_frontmatter(text: str) -> Frontmatter:
    lines = text.split("\n")
    if not lines or lines[0].strip() != _FENCE:
        return Frontmatter(body=text, body_start_line=1)

    end = next((i for i in range(1, len(lines)) if lines[i].strip() == _FENCE), None)
    if end is None:
        return Frontmatter(body=text, body_start_line=1)  # unterminated: not frontmatter

    fields: dict[str, str | list[str]] = {}
    issues: list[ParseIssue] = []
    for n in range(1, end):
        line = lines[n]
        if not line.strip():
            continue
        if line[:1] in (" ", "\t") or line.lstrip().startswith("- "):
            issues.append(ParseIssue("bad-frontmatter", n + 1, "nested / block-list YAML is not supported"))
            continue
        key, sep, rest = line.partition(":")
        if not sep:
            issues.append(ParseIssue("bad-frontmatter", n + 1, f"expected 'key: value', got {line!r}"))
            continue
        fields[key.strip()] = _value(rest)

    body = "\n".join(lines[end + 1 :])
    if issues:
        return Frontmatter(body=body, body_start_line=end + 2, issues=issues)
    return Frontmatter(fields=fields, body=body, body_start_line=end + 2)
