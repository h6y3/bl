"""Project setup and maintenance: init, migrate, doctor, version."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from importlib import resources
from pathlib import Path

from . import SUPPORTED_SCHEMA, __version__
from .commands import Ctx, cmd_rice_backfill, validate_rows
from .config import CONFIG_NAME, DEFAULT_DIR, DEFAULT_PREFIX, PREFIX_RE
from .model import BlError

REPO = "h6y3/bl"


def parse_version(text: str) -> tuple[int, ...]:
    m = re.fullmatch(r"(?:backlog--)?v?(\d+)\.(\d+)\.(\d+)", text.strip())
    if not m:
        raise BlError(f"version {text!r} must look like 1.2.3", 2)
    return tuple(int(g) for g in m.groups())


def satisfies(version: str, spec: str) -> bool:
    """Support `>=X.Y.Z`, `>X.Y.Z`, `==X.Y.Z` and a bare `X.Y.Z` (meaning `>=`)."""
    m = re.fullmatch(r"\s*(>=|>|==)?\s*(v?\d+\.\d+\.\d+)\s*", spec)
    if not m:
        raise BlError(f"bl.toml: require {spec!r} must be like '>=0.1.0'", 2)
    op, want = m.group(1) or ">=", parse_version(m.group(2))
    have = parse_version(version)
    return {">=": have >= want, ">": have > want, "==": have == want}[op]


def template(name: str) -> str:
    return resources.files("bl").joinpath("templates", name).read_text()


def render_config(prefix: str, directory: str) -> str:
    return (f"# bl project configuration. Docs: https://github.com/{REPO}/blob/main/skills/backlog/references/config.md\n"
            f"schema = {SUPPORTED_SCHEMA}\n"
            f"# require = \">={__version__}\"\n\n"
            "[backlog]\n"
            f"prefix = \"{prefix}\"\n"
            f"dir = \"{directory}\"\n")


def ignore_lock(root: Path, directory: str) -> None:
    gi = root / ".gitignore"
    line = f"{directory}/index.jsonl.lock"
    existing = gi.read_text() if gi.exists() else ""
    if line not in existing.splitlines():
        gi.write_text(existing + ("" if existing.endswith("\n") or not existing else "\n") + line + "\n")


def cmd_init(ctx: Ctx, a: argparse.Namespace) -> None:
    root = ctx.cfg.root if ctx.cfg.config_file else Path.cwd()
    prefix = a.prefix or DEFAULT_PREFIX
    if not PREFIX_RE.fullmatch(prefix):
        raise BlError(f"prefix {prefix!r} must match [A-Z][A-Z0-9]*", 2)
    directory = a.dir or DEFAULT_DIR
    cfg_path = root / CONFIG_NAME
    if cfg_path.exists():
        raise BlError(f"{cfg_path} already exists; edit it by hand or run `bl doctor`")
    backlog = root / directory
    backlog.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(render_config(prefix, directory))
    index = backlog / "index.jsonl"
    if not index.exists():
        index.write_text("")
    readme = backlog / "README.md"
    if not readme.exists():
        readme.write_text(template("backlog-README.md").replace("<PREFIX>", prefix))
    ignore_lock(root, directory)
    print(f"initialized {backlog} (prefix {prefix}); wrote {cfg_path.name}")
    print("next: bl add --title ... --area ... --kind ... --severity ... --problem ... --rice 3,3,3,3")


def infer_prefix(ctx: Ctx) -> str:
    for o in ctx.store.load() + ctx.store.load_archive():
        m = re.match(r"([A-Z][A-Z0-9]*)-\d+$", str(o.get("id", "")))
        if m:
            return m.group(1)
    return DEFAULT_PREFIX


def cmd_migrate(ctx: Ctx, a: argparse.Namespace) -> None:
    current = ctx.cfg.schema
    if current > SUPPORTED_SCHEMA:
        raise BlError(f"{ctx.cfg.config_file}: schema {current} is newer than this bl (supports "
                      f"{SUPPORTED_SCHEMA}); upgrade bl", 2)
    if current == SUPPORTED_SCHEMA:
        print(f"schema {current}: already current")
        return
    print(f"schema {current} to {SUPPORTED_SCHEMA}")
    prefix = infer_prefix(ctx)
    cfg_path = ctx.cfg.config_file or (ctx.cfg.root / CONFIG_NAME)
    if ctx.cfg.config_file is None:
        print(f"  would write {cfg_path.name} with prefix {prefix}")
    else:
        print(f"  would set schema = {SUPPORTED_SCHEMA} in {cfg_path.name}")
    print("  legacy RICE update lines:")
    a.apply_rice = bool(a.apply)
    sub = argparse.Namespace(apply=a.apply)
    cmd_rice_backfill(ctx, sub)
    if not a.apply:
        print("dry run: nothing written (use --apply)")
        return
    if ctx.cfg.config_file is None:
        directory = str(ctx.cfg.backlog_dir.relative_to(ctx.cfg.root)) if ctx.cfg.backlog_dir.is_relative_to(ctx.cfg.root) \
            else DEFAULT_DIR
        cfg_path.write_text(render_config(prefix, directory))
    else:
        text = cfg_path.read_text()
        if re.search(r"^schema\s*=", text, re.M):
            text = re.sub(r"^schema\s*=.*$", f"schema = {SUPPORTED_SCHEMA}", text, flags=re.M)
        else:
            text = f"schema = {SUPPORTED_SCHEMA}\n" + text
        cfg_path.write_text(text)
    directory = str(ctx.cfg.backlog_dir.relative_to(ctx.cfg.root)) if ctx.cfg.backlog_dir.is_relative_to(ctx.cfg.root) \
        else DEFAULT_DIR
    ignore_lock(ctx.cfg.root, directory)
    ctx.wrote("migrate")
    print(f"migrated to schema {SUPPORTED_SCHEMA}")
    print("note: the single-file script required --marketing when closing some kinds, and bl does not until you "
          "declare it. If you relied on that, add a [[close.require]] table to bl.toml "
          "(see skills/backlog/references/config.md).")
    print("note: spec paths now resolve against the folder holding bl.toml, not the script's folder.")


def latest_release() -> str | None:
    """Latest published release tag via `gh`, or None when it cannot be read."""
    if not shutil.which("gh"):
        return None
    try:
        proc = subprocess.run(["gh", "api", f"repos/{REPO}/releases/latest", "--jq", ".tag_name"],
                              capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    tag = proc.stdout.strip()
    return tag if proc.returncode == 0 and tag else None


def cmd_doctor(ctx: Ctx, a: argparse.Namespace) -> None:
    problems: list[str] = []
    print(f"bl {__version__} on python {sys.version_info.major}.{sys.version_info.minor}")
    if sys.version_info < (3, 11):
        problems.append("python 3.11 or newer is required")
    cfg = ctx.cfg
    print(f"config: {cfg.config_file or '(none; defaults)'}")
    print(f"index:  {cfg.index} ({'present' if cfg.index.exists() else 'missing'})")
    if cfg.schema > SUPPORTED_SCHEMA:
        problems.append(f"schema {cfg.schema} is newer than this bl supports ({SUPPORTED_SCHEMA}); upgrade bl")
    elif cfg.schema < SUPPORTED_SCHEMA:
        problems.append(f"schema {cfg.schema} is older than {SUPPORTED_SCHEMA}; run `bl migrate --apply`")
    if cfg.require_version and not satisfies(__version__, cfg.require_version):
        problems.append(f"bl.toml requires {cfg.require_version}, installed is {__version__}")
    if cfg.index.exists():
        rows = ctx.store.load()
        found = validate_rows(ctx, rows)
        print(f"tickets: {len(rows)}, {len(found)} validation problem(s)")
        problems.extend(found[:10])
    if a.latest:
        tag = latest_release()
        if tag is None:
            problems.append(f"could not read the latest release of {REPO} (is gh signed in?)")
        elif parse_version(tag) != parse_version(__version__):
            problems.append(f"installed {__version__} but the latest release is {tag}")
        else:
            print(f"latest release: {tag} (installed)")
    if problems:
        raise BlError("\n".join(f"FAIL {p}" for p in problems), 1)
    print("ok")


def cmd_version(ctx: Ctx, a: argparse.Namespace) -> None:
    if a.json:
        print(json.dumps({"version": __version__, "schema": SUPPORTED_SCHEMA}))
    else:
        print(__version__)
