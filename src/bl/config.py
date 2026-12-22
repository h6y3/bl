"""Project configuration: bl.toml discovery and environment overrides."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .model import KEY_ORDER, BlError

CONFIG_NAME = "bl.toml"
DEFAULT_PREFIX = "BL"
DEFAULT_DIR = "docs/backlog"
PREFIX_RE = re.compile(r"[A-Z][A-Z0-9]*")


@dataclass(frozen=True)
class CloseRule:
    """A field that `bl close` must receive for tickets of the listed kinds."""

    field: str
    kinds: tuple[str, ...]
    help: str


@dataclass
class Config:
    root: Path
    prefix: str = DEFAULT_PREFIX
    backlog_dir: Path = field(default_factory=Path)
    index: Path = field(default_factory=Path)
    archive: Path = field(default_factory=Path)
    schema: int = 0
    config_file: Path | None = None
    exempt_kinds: tuple[str, ...] = ()
    epic_kinds: tuple[str, ...] = ("epic",)
    extra_fields: tuple[str, ...] = ()
    close_rules: tuple[CloseRule, ...] = ()
    after_write: str | None = None
    require_version: str | None = None
    stale_days: int = 30
    landed_commits: int = 500
    next_fresh_hours: int = 2

    @property
    def id_re(self) -> re.Pattern[str]:
        return re.compile(re.escape(self.prefix) + r"-(\d+)")


RESERVED_FIELDS = frozenset(KEY_ORDER) | {"note", "marketing_note"}


def find_root(start: Path) -> tuple[Path, Path | None]:
    """BL_CONFIG, then bl.toml walking up from `start`, then from the BL_INDEX location, then a git root."""
    explicit = os.environ.get("BL_CONFIG")
    if explicit:
        p = Path(explicit).resolve()
        if not p.is_file():
            raise BlError(f"BL_CONFIG {explicit} does not exist", 2)
        return p.parent, p
    starts = [start]
    if os.environ.get("BL_INDEX"):
        starts.append(Path(os.path.realpath(os.environ["BL_INDEX"])).parent)
    for s in starts:
        for d in (s, *s.parents):
            if (d / CONFIG_NAME).is_file():
                return d, d / CONFIG_NAME
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d, None
    return start, None


def _close_rules(raw: object) -> tuple[CloseRule, ...]:
    rules: list[CloseRule] = []
    if not raw:
        return ()
    if not isinstance(raw, list):
        raise BlError("bl.toml: [[close.require]] must be a list of tables", 2)
    for item in raw:
        if not isinstance(item, dict) or "field" not in item:
            raise BlError("bl.toml: each [[close.require]] needs a `field`", 2)
        name = str(item["field"])
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            raise BlError(f"bl.toml: close.require field {name!r} must be lower snake case", 2)
        if name in RESERVED_FIELDS or name in ("landed", "exercised", "signal"):
            raise BlError(f"bl.toml: close.require field {name!r} is reserved (a ticket field or a close option)", 2)
        rules.append(CloseRule(name, tuple(str(k) for k in item.get("kinds", [])), str(item.get("help", ""))))
    return tuple(rules)


def _extra_fields(raw: object) -> tuple[str, ...]:
    if not raw:
        return ()
    if not isinstance(raw, list):
        raise BlError("bl.toml: [fields] extra must be a list of names", 2)
    names = tuple(str(n) for n in raw)
    for n in names:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", n) or n in RESERVED_FIELDS:
            raise BlError(f"bl.toml: [fields] extra name {n!r} must be lower snake case and not a built in field", 2)
    return names


def load_config(start: Path | None = None) -> Config:
    root, cfg_file = find_root((start or Path.cwd()).resolve())
    data: dict[str, Any] = {}
    if cfg_file and cfg_file.is_file():
        try:
            data = tomllib.loads(cfg_file.read_text())
        except tomllib.TOMLDecodeError as e:
            raise BlError(f"{cfg_file}: invalid TOML: {e}", 2) from None
    section: dict[str, Any] = data.get("backlog", {})
    prefix = os.environ.get("BL_PREFIX") or str(section.get("prefix", DEFAULT_PREFIX))
    if not PREFIX_RE.fullmatch(prefix):
        source = "BL_PREFIX" if os.environ.get("BL_PREFIX") else "bl.toml prefix"
        raise BlError(f"{source} {prefix!r} must match [A-Z][A-Z0-9]*", 1)
    backlog_dir = (root / str(section.get("dir", DEFAULT_DIR))).resolve() if not Path(str(section.get("dir", DEFAULT_DIR))).is_absolute() \
        else Path(str(section["dir"]))
    index = Path(os.environ["BL_INDEX"]).resolve() if os.environ.get("BL_INDEX") else backlog_dir / "index.jsonl"
    archive = Path(os.environ["BL_ARCHIVE"]).resolve() if os.environ.get("BL_ARCHIVE") \
        else index.parent / "index.archive.jsonl"
    check: dict[str, Any] = data.get("check", {})
    hooks: dict[str, Any] = data.get("hooks", {})
    nxt: dict[str, Any] = data.get("next", {})
    return Config(
        root=root,
        prefix=prefix,
        backlog_dir=backlog_dir,
        index=index,
        archive=archive,
        schema=int(data.get("schema", 0)),
        config_file=cfg_file,
        exempt_kinds=tuple(str(k) for k in check.get("exempt_kinds", [])),
        epic_kinds=tuple(str(k) for k in data.get("groom", {}).get("epic_kinds", ["epic"])),
        extra_fields=_extra_fields(data.get("fields", {}).get("extra")),
        close_rules=_close_rules(data.get("close", {}).get("require")),
        after_write=str(hooks["after_write"]) if hooks.get("after_write") else None,
        require_version=str(data["require"]) if data.get("require") else None,
        stale_days=int(data.get("groom", {}).get("stale_days", 30)),
        landed_commits=max(0, int(data.get("groom", {}).get("landed_commits", 500))),
        next_fresh_hours=max(0, int(nxt.get("fresh_hours", 2))),
    )
