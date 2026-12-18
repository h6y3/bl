"""`bl groom`: mechanical hygiene findings and a draft rubric row per open ticket.

The command never edits the index. It reads the tickets and reports what a person or an
agent should confirm: dependency state, staleness, pull request references and a suggested
label from the rubric in skills/backlog/references/grooming.md.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .commands import Ctx
from .model import OPEN_STATUSES, Ticket, rice_ok, work_class

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
PR_RE = re.compile(r"(?:\b(?:pr|pull request|pull|merged in|merged via|waits? on|waiting on|blocked on|via)\s*|\()#(\d{1,6})\b",
                   re.IGNORECASE)


def last_touched(o: Ticket) -> datetime.date | None:
    text = " ".join(str(o.get(k, "")) for k in ("update", "created"))
    dates = DATE_RE.findall(text)
    if not dates:
        return None
    try:
        return max(datetime.date.fromisoformat(d) for d in dates)
    except ValueError:
        return None


def pr_state(num: str) -> str:
    """Ask `gh` for a pull request's state; return `unknown` when gh is missing or fails."""
    if not shutil.which("gh"):
        return "unknown"
    try:
        proc = subprocess.run(["gh", "pr", "view", num, "--json", "state,mergedAt"],
                              capture_output=True, text=True, timeout=15, check=False)
        if proc.returncode != 0:
            return "unknown"
        data = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return "unknown"
    if data.get("mergedAt"):
        return "merged"
    return str(data.get("state", "unknown")).lower()


def groom_rows(ctx: Ctx, stale_days: int, check_prs: bool) -> list[dict[str, Any]]:
    rows = ctx.store.load()
    everything = rows + ctx.store.load_archive()
    by_id = {o["id"]: o for o in everything}
    referenced: set[str] = set()  # ids cited by some other ticket
    for o in rows:
        cited = set(o.get("depends_on", []))
        cited.update(re.findall(re.escape(ctx.cfg.prefix) + r"-\d+", str(o.get("update", "")) + str(o.get("problem", ""))))
        referenced.update(cited - {o.get("id")})
    now = datetime.date.today()
    out: list[dict[str, Any]] = []
    for o in rows:
        if o.get("status") not in OPEN_STATUSES:
            continue
        flags: list[str] = []
        open_deps: list[str] = []
        for dep in o.get("depends_on", []):
            d = by_id.get(dep)
            if d is None:
                flags.append(f"dependency {dep} does not exist")
            elif d.get("status") in OPEN_STATUSES:
                open_deps.append(dep)
            elif d.get("status") == "done" and d.get("kind") in ("spike", "experiment"):
                flags.append(f"dependency {dep} is a closed {d['kind']}: read its close note before building on it")
        if open_deps:
            flags.append("waits on open: " + ", ".join(open_deps))
        if o.get("depends_on") and not open_deps and not any("does not exist" in f for f in flags):
            flags.append("every dependency is closed: may be startable")
        touched = last_touched(o)
        if touched and (now - touched).days >= stale_days:
            flags.append(f"untouched for {(now - touched).days} days")
        if not rice_ok(o.get("rice")) and o.get("kind") not in ctx.cfg.exempt_kinds:
            flags.append("no valid RICE score")
        text = " ".join(str(o.get(k, "")) for k in ("update", "problem", "fix"))
        prs = sorted(set(PR_RE.findall(text)), key=int)
        if prs and check_prs:
            with ThreadPoolExecutor(max_workers=8) as pool:
                states = dict(zip(prs, pool.map(pr_state, prs)))
            for n, s in states.items():
                if s == "closed":
                    flags.append(f"waits on PR #{n} closed without a merge: look for an orphan branch")
        elif prs:
            flags.append("mentions PR " + ", ".join(f"#{n}" for n in prs) + " (rerun with --check-prs)")
        if o.get("kind") in ctx.cfg.epic_kinds and o["id"] not in referenced:
            flags.append("epic with no ticket citing it: needs decomposing")
        cls = work_class(o)
        if o.get("kind") in ctx.cfg.epic_kinds and o["id"] not in referenced:
            label = "NEEDS_DECOMPOSE"
        elif cls == "HELD":
            label = "BLOCKED_ON_GATE"
        elif cls in ("DUPLICATE", "STALE"):
            label = "STALE_OR_DONE" if cls == "STALE" else "DUPLICATE"
        elif cls == "VERIFY":
            label = "VERIFY"
        elif open_deps:
            label = "BLOCKED_BY_DEPENDENCY"
        else:
            label = "STARTABLE_NOW"
        out.append({"id": o["id"], "title": o.get("title", ""), "class": cls, "suggested": label, "flags": flags})
    return out


def cmd_groom(ctx: Ctx, a: argparse.Namespace) -> None:
    stale = a.stale_days if a.stale_days is not None else ctx.cfg.stale_days
    rows = groom_rows(ctx, stale, a.check_prs)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    if a.rubric:
        for r in rows:
            print(f"{r['id']:<8} {r['suggested']:<22} {r['title'][:60]}")
        print(f"\n{len(rows)} open ticket(s). The labels are drafts: confirm each against the code and the pull requests.")
        return
    flagged = [r for r in rows if r["flags"]]
    for r in flagged:
        print(f"{r['id']:<8} {r['title'][:60]}")
        for f in r["flags"]:
            print(f"         - {f}")
    print(f"\n{len(flagged)} of {len(rows)} open ticket(s) have findings.")
