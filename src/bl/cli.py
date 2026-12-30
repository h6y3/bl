"""Argument parsing and dispatch."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Callable, Sequence

from . import SUPPORTED_SCHEMA, __version__
from .admin import cmd_doctor, cmd_init, cmd_migrate, cmd_version
from .commands import (Ctx, cmd_add, cmd_archive, cmd_block, cmd_defer, cmd_deprecate, cmd_undefer, cmd_check, cmd_class, cmd_close, cmd_edit, cmd_ls,
                       cmd_next, cmd_next_id, cmd_recheck, cmd_reopen, cmd_rice, cmd_rice_backfill, cmd_show,
                       cmd_stats, cmd_unblock, cmd_validate)
from .config import Config, load_config
from .groom import cmd_groom
from .model import BlError
from .store import Store

Handler = Callable[[Ctx, argparse.Namespace], None]

WRITERS = {cmd_add, cmd_deprecate, cmd_edit, cmd_close, cmd_reopen, cmd_archive, cmd_rice, cmd_class, cmd_block, cmd_recheck,
           cmd_unblock, cmd_defer, cmd_undefer}
# Commands that run before or without a usable, current-schema index.
UNGATED = {cmd_init, cmd_migrate, cmd_doctor, cmd_version}
READERS = {cmd_ls, cmd_next, cmd_stats, cmd_check, cmd_validate, cmd_groom}


def build_parser(cfg: Config) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bl", description=f"backlog CLI over {cfg.index.name} (bl {__version__})")
    p.add_argument("--version", action="version", version=f"bl {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ls", help="list and filter tickets (default: open)")
    s.add_argument("--status", help="default: open (all with --rare-event)")
    s.add_argument("--rare-event", action="store_true", dest="rare_event",
                   help="tickets ever closed as a rare event, the archive included")
    for k in ("area", "kind", "severity", "target", "phase"):
        s.add_argument(f"--{k}")
    s.add_argument("--by-severity", action="store_true", help="order by severity instead of RICE")
    s.add_argument("--rank", action="store_true",
                   help="sort by RICE score, high first (ties: flow, lower effort, lower id; unscored last); "
                        "lists WORK tickets only unless --class or --all-classes is given")
    s.add_argument("--class", dest="cls", metavar="CLASS", help="only tickets of this class")
    s.add_argument("--all-classes", action="store_true", dest="all_classes", help="every class, with a class column")
    s.add_argument("--by-phase", action="store_true", dest="by_phase", help="group and sort by phase")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_ls)

    s = sub.add_parser("next", help="the next ticket to work, and every blocker that needs a check")
    s.add_argument("--fresh-hours", type=int, dest="fresh_hours",
                   help="a blocker verified within this many hours is current (default: [next] fresh_hours)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_next)

    s = sub.add_parser("show", help="print one ticket")
    s.add_argument("id")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("next-id", help="print the next free id")
    s.set_defaults(fn=cmd_next_id)

    s = sub.add_parser("add", help="append a new ticket")
    s.add_argument("--id", help=f"explicit {cfg.prefix}-NNN (default: next free)")
    for req in ("title", "area", "kind", "severity", "problem"):
        s.add_argument(f"--{req}", required=True)
    s.add_argument("--rice", metavar="R,I,C,E", help="required unless --rice-later: four integers, each 1, 3 or 9")
    s.add_argument("--rice-later", action="store_true", dest="rice_later",
                   help="escape hatch: store rice=null and a 'RICE pending' update; `check` flags it")
    s.add_argument("--class", dest="cls", metavar="CLASS", help="WORK (default), VERIFY, HELD, DUPLICATE or STALE")
    s.add_argument("--flow", action="store_true", help="mark as touching the owner's daily flow (rank tie-break)")
    s.add_argument("--source", default="session")
    for k in ("fix", "verify", "target", "spec", "depends", "files"):
        s.add_argument(f"--{k}")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("close", help="mark done and set the closed date")
    s.add_argument("id")
    s.add_argument("--note")
    s.add_argument("--rare-event", action="store_true", dest="rare_event",
                   help="close a VERIFY ticket whose live check waits on a rare event "
                        "(rubric: references/rare-event-close.md)")
    s.add_argument("--landed", action="append", metavar="SHA", help="with --rare-event: a landed commit; repeatable")
    s.add_argument("--exercised", metavar="PATH", help="with --rare-event: log of the path run after the landing; names the commit it ran on")
    s.add_argument("--signal", help="with --rare-event: what shows a failure")
    s.add_argument("--reopen-if", dest="reopen_if", help="with --rare-event: the observation that reopens it")
    for rule in cfg.close_rules:
        s.add_argument(f"--{rule.field}", dest=f"req_{rule.field}", help=rule.help or f"required for {', '.join(rule.kinds)}")
    s.set_defaults(fn=cmd_close)

    s = sub.add_parser("deprecate", help="drop a ticket that will not be done, with the reason")
    s.add_argument("id")
    s.add_argument("--why", required=True)
    s.set_defaults(fn=cmd_deprecate)

    s = sub.add_parser("reopen", help="flip back to open")
    s.add_argument("id")
    s.set_defaults(fn=cmd_reopen)

    s = sub.add_parser("block", help="record who or what holds an open ticket")
    s.add_argument("id")
    s.add_argument("--on", required=True, help="the owner or thing that holds it")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_block)

    s = sub.add_parser("recheck", help="confirm recorded blockers still hold")
    s.add_argument("id", nargs="+", metavar="ID")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_recheck)

    s = sub.add_parser("defer", help="leave a ticket on purpose, with the reason")
    s.add_argument("id")
    s.add_argument("--why", required=True)
    s.set_defaults(fn=cmd_defer)

    s = sub.add_parser("undefer", help="put a deferred ticket back in the queue")
    s.add_argument("id")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_undefer)

    s = sub.add_parser("unblock", help="clear a recorded blocker")
    s.add_argument("id")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_unblock)

    s = sub.add_parser("edit", help="edit content fields (not id, status or lifecycle)")
    s.add_argument("id")
    s.add_argument("--set", action="append", metavar="FIELD=VALUE", help="replace a field; repeatable")
    s.add_argument("--append-update", dest="append_update", metavar="TEXT", help="append a date-stamped line to `update`")
    s.add_argument("--add-depends")
    s.add_argument("--rm-depends")
    s.add_argument("--add-files")
    s.add_argument("--rm-files")
    s.add_argument("--clear", action="append", metavar="FIELD", help="remove an optional field; repeatable")
    s.set_defaults(fn=cmd_edit)

    s = sub.add_parser("rice", help="set or replace a ticket's RICE score")
    s.add_argument("id")
    for f in ("r", "i", "c", "e"):
        s.add_argument(f, type=int, metavar=f.upper())
    s.add_argument("--class", dest="cls", metavar="CLASS", help="set the class too; omitted keeps the existing class")
    s.set_defaults(fn=cmd_rice)

    s = sub.add_parser("class", help="change only a ticket's work class and log a dated update")
    s.add_argument("id")
    s.add_argument("cls", metavar="CLASS")
    s.set_defaults(fn=cmd_class)

    s = sub.add_parser("rice-backfill", help="parse legacy RICE update lines into the field (dry run by default)")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(fn=cmd_rice_backfill)

    s = sub.add_parser("check", help="exit 1 on an open ticket without a RICE score or class")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("validate", help="schema, duplicate id and status drift check")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("stats", help="counts by status, area and severity")
    s.set_defaults(fn=cmd_stats)

    s = sub.add_parser("archive", help="move done and deprecated tickets to the archive file")
    s.add_argument("--threshold-bytes", type=int, default=0)
    s.set_defaults(fn=cmd_archive)

    s = sub.add_parser("groom", help="hygiene findings and a draft rubric label per open ticket (never edits)")
    s.add_argument("--rubric", action="store_true", help="one draft label per open ticket")
    s.add_argument("--check-prs", action="store_true", dest="check_prs",
                   help="look up referenced pull requests with `gh` and flag ones closed without a merge")
    s.add_argument("--stale-days", type=int, dest="stale_days")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_groom)

    s = sub.add_parser("init", help="create bl.toml, an empty index and a README in this project")
    s.add_argument("--prefix", help="ticket id prefix, e.g. ACME (default BL)")
    s.add_argument("--dir", help="backlog directory (default docs/backlog)")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("migrate", help="upgrade a project to the current schema (dry run by default)")
    s.add_argument("--apply", action="store_true")
    s.set_defaults(fn=cmd_migrate)

    s = sub.add_parser("doctor", help="check install, config, schema and index health")
    s.add_argument("--latest", action="store_true", help="also compare with the latest published release (needs gh)")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("version", help="print the version")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_version)
    return p


def run_hook(cfg: Config, events: list[tuple[str, str]]) -> int:
    """Run the after_write hook for the configured index only; return 3 when it fails (the write stands)."""
    if not cfg.after_write or not events or os.environ.get("BL_INDEX"):
        return 0
    failed = 0
    for event, bid in events:
        env = {"BL_EVENT": event, "BL_ID": bid, "BL_INDEX": str(cfg.index), "BL_PREFIX": cfg.prefix}
        proc = subprocess.run(cfg.after_write, shell=True, cwd=cfg.root, env={**os.environ, **env}, check=False)
        if proc.returncode != 0:
            print(f"bl: after_write hook exited {proc.returncode} for {event} {bid}".rstrip()
                  + " (the index was written)", file=sys.stderr)
            failed = 3
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    try:
        cfg = load_config()
        args = build_parser(cfg).parse_args(argv)
        fn: Handler = args.fn
        if fn not in UNGATED and cfg.schema > SUPPORTED_SCHEMA:
            raise BlError(f"{cfg.config_file}: schema {cfg.schema} is newer than this bl supports "
                          f"({SUPPORTED_SCHEMA}); upgrade bl", 2)
        ctx = Ctx(cfg, Store(cfg))
        if fn in READERS:
            ctx.store.require_index()
        if fn in WRITERS or (fn is cmd_rice_backfill and args.apply) or (fn is cmd_migrate and args.apply):
            with ctx.store.lock():
                fn(ctx, args)
        else:
            fn(ctx, args)
        return run_hook(cfg, ctx.events)
    except (KeyError, TypeError, AttributeError) as e:
        print(f"bl: malformed ticket row ({type(e).__name__}: {e}); run `bl validate`", file=sys.stderr)
        return 1
    except BlError as e:
        msg = str(e)
        print(msg if msg.startswith("FAIL ") else f"bl: {msg}", file=sys.stderr)
        return e.code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
