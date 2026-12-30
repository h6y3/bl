"""`bl close --rare-event`: the checks of references/rare-event-close.md that a program can make."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path

from .config import Config
from .model import OPEN_STATUSES, BlError, Ticket, today, work_class

FLAGS = ("landed", "exercised", "signal", "reopen_if")
HASH_RE = re.compile(r"[0-9a-fA-F]{4,64}")
# A hash as a word of its own, or after the "-g" of `git describe` output.
LOG_HASH_RE = re.compile(r"(?:\b|(?<=-g))[0-9a-fA-F]{7,64}\b")


def _git(cfg: Config, *args: str) -> str | None:
    """One git command in the project; None when it fails or git is missing."""
    try:
        proc = subprocess.run(["git", *args], cwd=cfg.root, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def _default_refs(cfg: Config) -> list[str]:
    """The refs that count as the default branch: what origin/HEAD names, else a conventional local branch."""
    head = _git(cfg, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if head:
        names = [head, "refs/heads/" + head.removeprefix("refs/remotes/origin/")]
    else:
        configured = _git(cfg, "config", "init.defaultBranch")
        names = [f"refs/heads/{n}" for n in (configured, "main", "master") if n]
    found = [n for n in names if _git(cfg, "rev-parse", "--verify", "--quiet", f"{n}^{{commit}}")]
    if not found:
        raise BlError("cannot tell which is the default branch (no origin/HEAD, init.defaultBranch, main or master)", 2)
    return found if head else found[:1]


def _landed_commit(cfg: Config, text: str, refs: list[str]) -> tuple[str, int]:
    """The full hash and commit time of one --landed value that passes both checks."""
    if not HASH_RE.fullmatch(text):
        raise BlError(f"--landed {text!r} must be a commit hash", 2)
    sha = _git(cfg, "rev-parse", "--verify", "--quiet", f"{text}^{{commit}}")
    if not sha or not sha.startswith(text.lower()):
        raise BlError(f"--landed {text} is not a commit in this repository", 2)
    if all(_git(cfg, "merge-base", "--is-ancestor", sha, ref) is None for ref in refs):
        raise BlError(f"--landed {text} is not on the default branch", 2)
    # First parent only, so a merge commit counts what it brought in.
    changed = _git(cfg, "show", "--format=", "--name-only", "--no-renames", "--diff-merges=first-parent", "-z", sha)
    prefix = _git(cfg, "rev-parse", "--show-prefix") or ""
    skip = ["docs/", f"{prefix}docs/"]
    backlog = Path(os.path.relpath(cfg.backlog_dir, cfg.root)).as_posix()
    if backlog != "." and not backlog.startswith(".."):
        skip.append(f"{prefix}{backlog}/")
    top = ("", prefix.rstrip("/"))  # the repository root and the project root

    def is_work(name: str) -> bool:
        note_file = name.lower().endswith(".md") and os.path.dirname(name) in top
        return bool(name) and not name.startswith(tuple(skip)) and not note_file

    if not any(is_work(name) for name in (changed or "").split("\0")):
        raise BlError(f"--landed {text} changes no file outside docs/, top-level Markdown and the backlog folder", 2)
    return sha, int(_git(cfg, "show", "--no-patch", "--format=%ct", sha) or 0)


def _names_its_commit(cfg: Config, text: str, refs: list[str], landed: list[str]) -> bool:
    """Whether the log names a default-branch commit holding every landed one, and says something besides."""
    named = {t.lower() for t in LOG_HASH_RE.findall(text)}
    history = (_git(cfg, "rev-list", *refs) or "").split()
    ran_on: set[str] = set()
    for size in {len(t) for t in named}:
        for abbrev in named & {sha[:size] for sha in history}:
            # git resolves no abbreviation that two commits share, so the log cannot mean either of them.
            sha = _git(cfg, "rev-parse", "--verify", "--quiet", f"{abbrev}^{{commit}}")
            if sha and sha in history and sha.startswith(abbrev) and all(
                    _git(cfg, "merge-base", "--is-ancestor", c, sha) is not None for c in landed):
                ran_on.add(abbrev)
    return bool(ran_on) and any(line.strip() and not ran_on & {t.lower() for t in LOG_HASH_RE.findall(line)}
                                for line in text.splitlines())


def rare_event_mark(cfg: Config, o: Ticket, a: argparse.Namespace, everything: list[Ticket]) -> tuple[dict[str, object], str]:
    """Check every mechanical condition; return the `rare_event` field and the close note, or raise."""
    bid = o["id"]
    if a.note:
        raise BlError("--rare-event writes the close note itself; drop --note", 2)
    if o.get("status") not in OPEN_STATUSES:
        raise BlError(f"{bid} is {o.get('status')}; only an open or in-progress ticket can close this way", 2)
    if "rare_event" in o:
        raise BlError(f"{bid} was closed as a rare event before; it needs the real event or a normal close", 2)
    if work_class(o) != "VERIFY":
        raise BlError(f"{bid} is class {work_class(o)}; only a VERIFY ticket can close this way", 2)
    if o.get("blocked_on") or o.get("blocked_checked"):
        raise BlError(f"{bid} has a recorded blocker", 2)
    if o.get("defer_why") or o.get("defer_checked"):
        raise BlError(f"{bid} has a recorded deferral", 2)
    needed = set(o.get("depends_on", []))
    waiting = sorted({str(t["id"]) for t in everything if t.get("id") in needed and t.get("status") in OPEN_STATUSES})
    if waiting:
        raise BlError(f"{bid} depends on open {', '.join(waiting)}", 2)
    signal, reopen_if = (a.signal or "").strip(), (a.reopen_if or "").strip()
    for flag, value in (("--landed", a.landed), ("--exercised", a.exercised),
                        ("--signal", signal), ("--reopen-if", reopen_if)):
        if not value:
            raise BlError(f"--rare-event needs {flag}", 2)
    refs = _default_refs(cfg)
    commits = [_landed_commit(cfg, text, refs) for text in a.landed]
    log = Path(a.exercised).resolve()
    if not log.is_file():
        raise BlError(f"--exercised {a.exercised} does not exist as a file", 2)
    if not log.stat().st_size:
        raise BlError(f"--exercised {a.exercised} is empty", 2)
    if log.stat().st_mtime <= max(when for _, when in commits):
        raise BlError(f"--exercised {a.exercised} is older than the newest landed commit; run the path again", 2)
    shas = list(dict.fromkeys(sha for sha, _ in commits))
    if not _names_its_commit(cfg, log.read_text(encoding="utf-8", errors="replace"), refs, shas):
        raise BlError(f"--exercised {a.exercised} must name the commit it ran on (7 or more characters of a "
                      f"default-branch commit that holds every --landed one) and show output on another line", 2)
    path = log.relative_to(cfg.root).as_posix() if log.is_relative_to(cfg.root) else str(log)
    note = (f"Rare-event close: landed {', '.join(s[:12] for s in shas)}; exercised {path}; "
            f"a failure shows as {signal}; reopen if {reopen_if}")
    mark: dict[str, object] = {"closed": today(), "landed": shas, "exercised": path,
                               "signal": signal, "reopen_if": reopen_if}
    return mark, note
