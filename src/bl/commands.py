"""Core ticket commands: list, show, add, edit, close, reopen, rice, class, check, validate, stats, archive."""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
from dataclasses import dataclass, field
from typing import Any

from .config import Config
from .model import (CLASSES, KEY_ORDER, LIST_FIELDS, OPEN_STATUSES, PROTECTED, REQUIRED, RICE_LEVELS,
                    RICE_RULE, SEV_RANK, SEVERITIES, STATUSES, BlError, Ticket, append_update,
                    backfillable, blocked_text, defer_text, blocker_state, current_rice, legacy_matches, make_rice,
                    norm_class, now_stamp, ordered, parse_rice, parse_stamp, rice_line, rice_ok, stamp_in_future,
                    today, work_class)
from .rare import FLAGS, rare_event_mark
from .store import Store


@dataclass
class Ctx:
    cfg: Config
    store: Store
    events: list[tuple[str, str]] = field(default_factory=list)

    def wrote(self, event: str, bid: str = "") -> None:
        self.events.append((event, bid))


def rank_key(ctx: Ctx, o: Ticket) -> tuple[int, ...]:
    rc = o.get("rice")
    if not rice_ok(rc):
        return (1, 0, 0, 0, ctx.store.id_num(o["id"]))
    return (0, -rc["score"], 0 if o.get("flow") is True else 1, rc["e"], ctx.store.id_num(o["id"]))


def ticket_line(o: Ticket, ranked: bool = False, show_class: bool = False) -> str:
    """One ticket as a row; `ranked` shows the score column, as `ls --rank` does."""
    tag = f"{o.get('area', '?')}/{o.get('kind', '?')}"
    title = o.get("title", "")
    if len(title) > 46:
        title = title[:45] + "..."
    ph = o.get("phase", "")
    if ranked:
        rc = o.get("rice")
        ph = f"score {rc['score']}" if rice_ok(rc) else "RICE pending"
        if o.get("flow") is True:
            ph += " flow"
    col = f"{work_class(o):<10} " if show_class else ""
    return f"{o['id']:<7} {o.get('status', '?'):<8} {col}{ph:<17} {tag:<16} {o.get('severity', '?'):<3} {title}"


def cmd_ls(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    if a.rare_event:
        seen = {o.get("id") for o in rows}
        rows += [o for o in ctx.store.load_archive() if o.get("id") not in seen]
        rows = [o for o in rows if "rare_event" in o]
    status = a.status or ("all" if a.rare_event else "open")
    if status != "all":
        rows = [o for o in rows if o.get("status") == status]
    for key in ("area", "kind", "severity", "target", "phase"):
        v = getattr(a, key)
        if v:
            rows = [o for o in rows if o.get(key) == v]
    if a.cls:
        want = norm_class(a.cls)
        rows = [o for o in rows if work_class(o) == want]
    elif a.rank and not a.all_classes:
        rows = [o for o in rows if work_class(o) == "WORK"]
    idn = ctx.store.id_num
    if a.rank:
        rows.sort(key=lambda o: rank_key(ctx, o))
    elif a.by_severity:
        rows.sort(key=lambda o: (SEV_RANK.get(o.get("severity", ""), 9), idn(o["id"])))
    elif a.by_phase:
        rows.sort(key=lambda o: (o.get("phase", "~"), SEV_RANK.get(o.get("severity", ""), 9), idn(o["id"])))
    else:
        rows.sort(key=lambda o: rank_key(ctx, o))
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    if not rows:
        print("(no matching tickets)")
        return
    for o in rows:
        line = ticket_line(o, not (a.by_severity or a.by_phase), a.all_classes)
        if blocked_text(o):
            line += f"  [blocked: {blocked_text(o)}]"
        elif defer_text(o):
            line += f"  [deferred: {defer_text(o)}]"
        print(line)
    print(f"\n{len(rows)} ticket(s).")


def _age_text(stamp: datetime.datetime, now: datetime.datetime) -> str:
    minutes = max(0, int((now - stamp).total_seconds() // 60))
    days, rest = divmod(minutes, 1440)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _blocker_line(o: Ticket, now: datetime.datetime) -> str:
    blocked = bool(blocked_text(o))
    what = f"blocked on: {blocked_text(o)}" if blocked else f"deferred: {defer_text(o)}"
    checked = o.get("blocked_checked" if blocked else "defer_checked")
    stamp = parse_stamp(checked)
    if stamp is None:
        state = "checked stamp unreadable" if checked else "never checked"
        return f"    {what} ({state})"
    if stamp_in_future(stamp, now):
        return f"    {what} (stamp in the future)"
    return f"    {what} (checked {_age_text(stamp, now)} ago)"


def cmd_next(ctx: Ctx, a: argparse.Namespace) -> None:
    fresh = a.fresh_hours if a.fresh_hours is not None else ctx.cfg.next_fresh_hours
    now = datetime.datetime.now()
    rows = [o for o in ctx.store.load() if o.get("status") in OPEN_STATUSES and work_class(o) == "WORK"]
    groups: dict[str, list[Ticket]] = {"actionable": [], "recheck": [], "blocked": [], "deferred": []}
    for o in rows:
        groups[blocker_state(o, fresh, now)].append(o)
    for items in groups.values():
        items.sort(key=lambda o: rank_key(ctx, o))
    held = groups["blocked"] + groups["deferred"]
    nothing = not groups["actionable"] and not groups["recheck"] and bool(held)
    if a.json:
        ids = {k: [o["id"] for o in v] for k, v in groups.items()}
        print(json.dumps({"next": ids["actionable"][0] if ids["actionable"] else None, **ids,
                          "fresh_hours": fresh, "nothing_to_do": nothing}))
        return
    if not rows:
        print("(no open work tickets)")
        return
    blocks: list[list[str]] = []
    if nothing:
        kinds = "blocked or deferred" if groups["deferred"] else "blocked"
        each = "one" if groups["deferred"] else "blocker"
        blocks.append([f"NOTHING TO DO: all {len(held)} open work tickets are {kinds} and each "
                       f"{each} was verified within {fresh} hours."])
    if groups["actionable"]:
        lines = [f"ACTIONABLE ({len(groups['actionable'])}, ranked; work the first one):"]
        for i, o in enumerate(groups["actionable"]):
            line = ticket_line(o, ranked=True)
            lines.append("-> " + line if i == 0 else line)
        blocks.append(lines)
    for name in ("recheck", "blocked", "deferred"):
        if not groups[name]:
            continue
        if name == "recheck":
            deferred = any(not blocked_text(o) for o in groups[name])
            head = (f"RECHECK ({len(groups[name])}; verify each blocker{' or deferral' if deferred else ''} still holds, "
                    f"then `bl recheck ID`{', `bl undefer ID`' if deferred else ''} or `bl unblock ID`):")
        else:
            head = f"{name.upper()} ({len(groups[name])}):"
        lines = [head]
        for o in groups[name]:
            lines += [ticket_line(o, ranked=True), _blocker_line(o, now)]
        blocks.append(lines)
    print("\n\n".join("\n".join(b) for b in blocks))


def cmd_show(ctx: Ctx, a: argparse.Namespace) -> None:
    o = ctx.store.find(ctx.store.load() + ctx.store.load_archive(), a.id)
    print(json.dumps(ordered(o), indent=2, ensure_ascii=False))
    if o.get("spec"):
        spec = ctx.store.spec_path(o["spec"])
        print(f"\nspec: {spec}  {'(exists)' if spec.exists() else '(MISSING)'}")


def cmd_next_id(ctx: Ctx, a: argparse.Namespace) -> None:
    print(ctx.store.next_id(ctx.store.load() + ctx.store.load_archive()))


def _csv(text: str) -> list[str]:
    return [s.strip() for s in text.split(",") if s.strip()]


def cmd_add(ctx: Ctx, a: argparse.Namespace) -> None:
    if a.rice and a.rice_later:
        raise BlError("give --rice R,I,C,E or --rice-later, not both", 2)
    if not a.rice and not a.rice_later:
        raise BlError(f"bl add needs --rice R,I,C,E. {RICE_RULE}. "
                      "Use --rice-later only if the score truly cannot be set yet (check flags it).", 2)
    if a.cls and not a.rice:
        raise BlError("--class needs --rice R,I,C,E (the class lives in the rice field)", 2)
    rice = parse_rice(a.rice, a.cls or "WORK") if a.rice else None
    if a.severity not in SEVERITIES:
        raise BlError(f"severity must be one of {sorted(SEVERITIES)}")
    rows = ctx.store.load()
    used = rows + ctx.store.load_archive()
    if a.id:
        bid = a.id
        if ctx.store.id_num(bid) < 0:
            raise BlError(f"--id must be {ctx.cfg.prefix}-NNN, got {bid}")
        if any(o["id"] == bid for o in used):
            raise BlError(f"{bid} already exists")
    else:
        bid = ctx.store.next_id(used)
    o: Ticket = {"id": bid, "title": a.title, "area": a.area, "kind": a.kind, "severity": a.severity,
                 "status": "open", "created": today(), "source": a.source, "problem": a.problem, "rice": rice}
    if a.rice_later:
        append_update(o, "RICE pending")
    if a.flow:
        o["flow"] = True
    for key in ("target", "spec", "fix", "verify"):
        if getattr(a, key):
            o[key] = getattr(a, key)
    if a.files:
        o["files"] = _csv(a.files)
    if a.depends:
        o["depends_on"] = _csv(a.depends)
    rows.append(ordered(o))
    ctx.store.dump(rows)
    ctx.wrote("add", bid)
    print(f"added {bid}: {a.title}")
    if not a.spec:
        print(f"(index-only, add a {ctx.cfg.prefix}-NNN-*.md spec if a cold session couldn't act from this line)")


def cmd_close(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    note = a.note
    if a.rare_event:
        mark, note = rare_event_mark(ctx.cfg, o, a, rows + ctx.store.load_archive())
    elif any(getattr(a, name) for name in FLAGS):
        raise BlError("--landed, --exercised, --signal and --reopen-if belong to --rare-event", 2)
    for rule in ctx.cfg.close_rules:
        value = getattr(a, f"req_{rule.field}", None)
        if o.get("kind") in rule.kinds and not value:
            raise BlError(f"bl close {a.id}: a {o['kind']} ticket needs --{rule.field}"
                          + (f": {rule.help}" if rule.help else ""))
    for rule in ctx.cfg.close_rules:
        value = getattr(a, f"req_{rule.field}", None)
        if value:
            o[rule.field] = value
    if a.rare_event:
        o["rare_event"] = mark
    o["status"] = "done"
    o["closed"] = today()
    for field in ("blocked_on", "blocked_checked", "defer_why", "defer_checked"):
        o.pop(field, None)
    if note:
        append_update(o, note)
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("close", a.id)
    print(f"closed {a.id}")


def cmd_deprecate(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    if o.get("status") not in OPEN_STATUSES:
        raise BlError(f"{a.id} is {o.get('status')}; only an open or in-progress ticket can be deprecated", 2)
    why = (a.why or "").strip()
    if not why:
        raise BlError("--why needs the reason this will not be done", 2)
    o["status"] = "deprecated"
    o["closed"] = today()
    for field in ("blocked_on", "blocked_checked", "defer_why", "defer_checked"):
        o.pop(field, None)
    append_update(o, f"deprecated: {why}")
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("deprecate", a.id)
    print(f"deprecated {a.id}: {why}")


def cmd_reopen(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    archive = ctx.store.load_archive()
    restored = not any(t.get("id") == a.id for t in rows)
    if restored:
        rows.append(ctx.store.find(archive, a.id))
    o = ctx.store.find(rows, a.id)
    # Another archived row may share the id: drop only the one restored, or an exact copy of the index row.
    keep = [t for t in archive if (t is not o if restored else t != o)]
    o["status"] = "open"
    o.pop("closed", None)
    # A failure after a rare-event close means there is work again, so it goes back in the queue.
    if "rare_event" in o and rice_ok(o.get("rice")) and o["rice"].get("class") == "VERIFY":
        o["rice"]["class"] = "WORK"
        append_update(o, "reopened after a rare-event close; class WORK (was VERIFY)")
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    # Index first: a run that dies here leaves a duplicate that `validate` reports, never a lost ticket.
    if len(keep) != len(archive):
        ctx.store.dump(keep, ctx.cfg.archive)
    ctx.wrote("reopen", a.id)
    print(f"reopened {a.id}")


def _list_edit(o: Ticket, name: str, add_csv: str | None, rm_csv: str | None, changes: list[str]) -> None:
    cur = list(o.get(name, []))
    for item in _csv(add_csv or ""):
        if item not in cur:
            cur.append(item)
            changes.append(f"{name} += {item}")
    for item in _csv(rm_csv or ""):
        if item in cur:
            cur.remove(item)
            changes.append(f"{name} -= {item}")
    if cur:
        o[name] = cur
    else:
        o.pop(name, None)


def cmd_edit(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    changes: list[str] = []
    clears = set(a.clear or [])
    for pair in a.set or []:
        if "=" not in pair:
            raise BlError(f"--set expects FIELD=VALUE, got {pair!r}")
        name, value = pair.split("=", 1)
        name = name.strip()
        if name in PROTECTED:
            hint = "close/reopen" if name in ("status", "closed") else "add"
            raise BlError(f"'{name}' is managed by `bl {hint}`, not editable here")
        if name not in KEY_ORDER and name not in ctx.cfg.extra_fields:
            editable = [k for k in KEY_ORDER if k not in PROTECTED] + list(ctx.cfg.extra_fields)
            raise BlError(f"unknown field '{name}'. editable: {', '.join(editable)}")
        if name in clears:
            raise BlError(f"'{name}' given to both --set and --clear")
        if value == "":
            raise BlError(f"empty value for '{name}', use --clear {name} to remove it")
        if name == "severity" and value not in SEVERITIES:
            raise BlError(f"severity must be one of {sorted(SEVERITIES)}")
        if name == "rice":
            old = current_rice(o)
            o[name] = parse_rice(value, old.get("class", "WORK"))
            append_update(o, rice_line(o[name]))
            changes.append("set rice")
            continue
        if name == "flow":
            if value.lower() not in ("true", "false"):
                raise BlError("flow must be true or false")
            o[name] = value.lower() == "true"
            changes.append("set flow")
            continue
        o[name] = _csv(value) if name in LIST_FIELDS else value
        changes.append(f"set {name}")
    _list_edit(o, "depends_on", a.add_depends, a.rm_depends, changes)
    _list_edit(o, "files", a.add_files, a.rm_files, changes)
    if a.append_update:
        append_update(o, a.append_update)
        changes.append("append update")
    for name in clears:
        if name in PROTECTED:
            raise BlError(f"'{name}' is managed by lifecycle commands, not clearable")
        if name in REQUIRED:
            raise BlError(f"'{name}' is required and cannot be cleared")
        if name in o:
            o.pop(name)
            changes.append(f"clear {name}")
    if not changes:
        raise BlError("no edits specified (try --set / --append-update / --add-depends / --clear)")
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("edit", a.id)
    print(f"edited {a.id}: " + "; ".join(changes))


def cmd_block(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    if o.get("status") not in OPEN_STATUSES:
        raise BlError(f"{a.id} is {o.get('status')}; only an open or in-progress ticket can be blocked", 2)
    text = (a.on or "").strip()
    if not text:
        raise BlError("--on needs the owner or thing that holds this ticket", 2)
    o["blocked_on"] = text
    o["blocked_checked"] = now_stamp()
    append_update(o, f"blocked on: {text}" + (f": {a.note}" if a.note else ""))
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("block", a.id)
    print(f"blocked {a.id} on: {text}")


def cmd_recheck(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    ids = list(dict.fromkeys(a.id))
    tickets = [ctx.store.find(rows, bid) for bid in ids]
    for bid, o in zip(ids, tickets):
        if not blocked_text(o) and not defer_text(o):
            raise BlError(f"{bid} has no blocked_on; set it first with `bl block {bid} --on TEXT`", 2)
    for bid, o in zip(ids, tickets):
        kind = "blocker" if blocked_text(o) else "deferral"
        o["blocked_checked" if blocked_text(o) else "defer_checked"] = now_stamp()
        if a.note:
            append_update(o, f"{kind} rechecked: {a.note}")
        rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    for bid in ids:
        ctx.wrote("recheck", bid)
        print(f"{bid}: blocker rechecked" if blocked_text(tickets[ids.index(bid)]) else f"{bid}: deferral rechecked")


def cmd_unblock(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    if not blocked_text(o) and not o.get("blocked_checked"):
        raise BlError(f"{a.id} has no blocker to clear; use `bl block {a.id} --on TEXT` to set one", 2)
    o.pop("blocked_on", None)
    o.pop("blocked_checked", None)
    append_update(o, "unblocked" + (f": {a.note}" if a.note else ""))
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("unblock", a.id)
    print(f"unblocked {a.id}")


def cmd_defer(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    if o.get("status") not in OPEN_STATUSES:
        raise BlError(f"{a.id} is {o.get('status')}; only an open or in-progress ticket can be deferred", 2)
    why = (a.why or "").strip()
    if not why:
        raise BlError("--why needs the reason this ticket is being left", 2)
    o["defer_why"] = why
    o["defer_checked"] = now_stamp()
    append_update(o, f"deferred: {why}")
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("defer", a.id)
    print(f"deferred {a.id}: {why}")


def cmd_undefer(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    if not defer_text(o) and not o.get("defer_checked"):
        raise BlError(f"{a.id} is not deferred", 2)
    o.pop("defer_why", None)
    o.pop("defer_checked", None)
    append_update(o, "undeferred" + (f": {a.note}" if a.note else ""))
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("undefer", a.id)
    print(f"undeferred {a.id}")


def cmd_rice(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    old = current_rice(o)
    cls = norm_class(a.cls) if a.cls else old.get("class", "WORK")
    o["rice"] = make_rice([a.r, a.i, a.c, a.e], cls)
    append_update(o, rice_line(o["rice"]))
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("rice", a.id)
    print(f"{a.id}: {rice_line(o['rice'])}")


def cmd_class(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    o = ctx.store.find(rows, a.id)
    cls = norm_class(a.cls)
    if not rice_ok(o.get("rice")):
        raise BlError(f"{a.id} has no valid RICE score; set it first with `bl rice {a.id} R I C E --class {cls}`")
    was = o["rice"].get("class")
    o["rice"]["class"] = cls
    append_update(o, f"class {cls}" + (f" (was {was})" if was else " (was unset)"))
    rows[rows.index(o)] = ordered(o)
    ctx.store.dump(rows)
    ctx.wrote("class", a.id)
    print(f"{a.id}: class {cls}")


def cmd_check(ctx: Ctx, a: argparse.Namespace) -> None:
    problems: list[str] = []
    for o in ctx.store.load():
        if o.get("status") not in OPEN_STATUSES or o.get("kind") in ctx.cfg.exempt_kinds:
            continue
        rc = o.get("rice")
        if rc is None:
            hint = " (legacy RICE text found: run `bl rice-backfill --apply`)" if backfillable(o) else ""
            problems.append(f"{o['id']}: open ticket has no RICE score{hint}; set it with `bl rice {o['id']} R I C E`")
        elif not rice_ok(rc):
            problems.append(f"{o['id']}: rice field is malformed; reset it with `bl rice {o['id']} R I C E`")
        elif not rc.get("class"):
            problems.append(f"{o['id']}: rice has no class; set it with `bl class {o['id']} WORK`")
    if problems:
        raise BlError("\n".join(f"FAIL {p}" for p in problems)
                      + f"\nbl: {len(problems)} open ticket(s) without a valid RICE score and class")
    print("ok, every open ticket has a RICE score and a class")


def cmd_rice_backfill(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    todo: list[tuple[Ticket, dict[str, Any]]] = []
    classed: list[tuple[Ticket, str]] = []
    skipped: list[tuple[str, str]] = []
    for o in rows:
        if o.get("status") not in OPEN_STATUSES:
            continue
        have = o.get("rice")
        found = legacy_matches(o)
        if rice_ok(have):
            if have.get("class"):
                continue
            cls = "WORK"
            if found and found[-1].group(5):
                cls = found[-1].group(5).upper()
                if cls not in CLASSES:
                    skipped.append((o["id"], found[-1].group(0)))
                    continue
            classed.append((o, cls))
            continue
        if not found:
            continue
        vals = [int(g) for g in found[-1].groups()[:4]]
        cls = (found[-1].group(5) or "WORK").upper()
        if any(v not in RICE_LEVELS for v in vals) or cls not in CLASSES:
            skipped.append((o["id"], found[-1].group(0)))
            continue
        todo.append((o, make_rice(vals, cls)))
    for o, rc in todo:
        print(f"{o['id']}: {rice_line(rc)}")
    for o, cls in classed:
        print(f"{o['id']}: class {cls} added to the existing score")
    for bid, text in skipped:
        print(f"{bid}: skipped, factors or class invalid in {text!r}")
    counts = f"{len(todo)} score(s), {len(classed)} class(es), {len(skipped)} skipped"
    if a.apply:
        for o, rc in todo:
            o["rice"] = rc
            rows[rows.index(o)] = ordered(o)
        for o, cls in classed:
            o["rice"]["class"] = cls
            rows[rows.index(o)] = ordered(o)
        if todo or classed:
            ctx.store.dump(rows)
            ctx.wrote("rice-backfill")
        print(f"applied {counts}")
    else:
        print(f"dry run: would apply {counts} (use --apply to write)")


def validate_rows(ctx: Ctx, rows: list[Ticket]) -> list[str]:
    problems: list[str] = []
    archived = {o.get("id") for o in ctx.store.load_archive()}
    seen: set[str] = set()
    for o in rows:
        bid = o.get("id", "<no id>")
        for k in REQUIRED:
            if not o.get(k):
                problems.append(f"{bid}: missing required field '{k}'")
        if ctx.store.id_num(bid) < 0:
            problems.append(f"{bid}: id is not {ctx.cfg.prefix}-NNN")
        if bid in archived:
            rel = os.path.relpath(ctx.cfg.archive, os.getcwd())
            problems.append(f"{bid}: id already used in the archive ({rel})")
        elif bid in seen:
            problems.append(f"{bid}: duplicate id")
        seen.add(bid)
        if o.get("status") not in STATUSES:
            problems.append(f"{bid}: status '{o.get('status')}' not in {sorted(STATUSES)}")
        if o.get("severity") not in SEVERITIES:
            problems.append(f"{bid}: severity '{o.get('severity')}' invalid")
        if o.get("status") == "done" and not o.get("closed"):
            problems.append(f"{bid}: status=done but no 'closed' date")
        if o.get("rice") is not None and not rice_ok(o.get("rice")):
            problems.append(f"{bid}: rice field must hold r, i, c, e each 1, 3 or 9, a score and a class from "
                            + ", ".join(CLASSES))
        if "flow" in o and not isinstance(o["flow"], bool):
            problems.append(f"{bid}: flow must be true or false")
        if o.get("blocked_on") or o.get("blocked_checked"):
            stamp = parse_stamp(o.get("blocked_checked"))
            if not blocked_text(o):
                problems.append(f"{bid}: blocked_checked is set without blocked_on")
            elif o.get("blocked_checked") and stamp is None:
                problems.append(f"{bid}: blocked_checked must be a YYYY-MM-DDTHH:MM stamp")
            elif stamp is not None and stamp_in_future(stamp, datetime.datetime.now()):
                problems.append(f"{bid}: blocked_checked is in the future")
        if o.get("defer_checked") and not defer_text(o):
            problems.append(f"{bid}: defer_checked is set without defer_why")
        elif o.get("defer_checked") and parse_stamp(o.get("defer_checked")) is None:
            problems.append(f"{bid}: defer_checked must be a YYYY-MM-DDTHH:MM stamp")
        if o.get("spec") and not ctx.store.spec_path(o["spec"]).exists():
            problems.append(f"{bid}: spec file '{o['spec']}' is missing")
    return problems


def cmd_validate(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    problems = validate_rows(ctx, rows)
    if problems:
        raise BlError("\n".join(f"FAIL {p}" for p in problems) + f"\nbl: {len(problems)} problem(s)")
    print(f"ok, {len(rows)} tickets, no problems")


def cmd_stats(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    by_status = collections.Counter(o.get("status") for o in rows)
    open_rows = [o for o in rows if o.get("status") == "open"]
    by_area = collections.Counter(o.get("area") for o in open_rows)
    by_sev = collections.Counter(o.get("severity") for o in open_rows)
    print(f"total {len(rows)} | " + " ".join(f"{k}:{v}" for k, v in sorted(by_status.items(), key=str)))
    print("open by severity: " + " ".join(f"{k}:{by_sev.get(k, 0)}" for k in ("high", "medium", "low")))
    print("open by area:     " + " ".join(f"{k}:{v}" for k, v in sorted(by_area.items(), key=str)))


def cmd_archive(ctx: Ctx, a: argparse.Namespace) -> None:
    rows = ctx.store.load()
    size = ctx.cfg.index.stat().st_size if ctx.cfg.index.exists() else 0
    if a.threshold_bytes and size < a.threshold_bytes:
        print(f"index is {size}B (< {a.threshold_bytes}B threshold), nothing archived")
        return
    done = [o for o in rows if o.get("status") in ("done", "deprecated")]
    keep = [o for o in rows if o.get("status") not in ("done", "deprecated")]
    if not done:
        print("no done/deprecated tickets to archive")
        return
    have = ctx.store.load_archive()
    # A row the archive already holds exactly is skipped, so a run that died between the two writes can simply be
    # rerun. A different row with an archived id (a half-finished reopen, or an id handed out twice) is refused:
    # skipping it would lose it, and replacing the archived one could lose that.
    new = [o for o in done if o not in have]
    seen = {o.get("id") for o in have}
    clash = sorted({str(o.get("id")) for o in new if o.get("id") in seen})
    if clash:
        rel = os.path.relpath(ctx.cfg.archive, os.getcwd())
        raise BlError(f"nothing archived: {rel} holds a different row for {', '.join(clash)}. Compare it with the "
                      f"row in {ctx.cfg.index.name}, remove the outdated line (or renumber), then rerun")
    ctx.store.dump(have + new, ctx.cfg.archive)
    ctx.store.dump(keep)
    ctx.wrote("archive")
    print(f"archived {len(done)} closed ticket(s) to {os.path.relpath(ctx.cfg.archive, os.getcwd())}; "
          f"{len(keep)} remain in {ctx.cfg.index.name}")

