"""Ticket schema: field order, RICE scoring and work classes."""

from __future__ import annotations

import datetime
import re
from typing import Any, TypeGuard

Ticket = dict[str, Any]

REQUIRED = ["id", "title", "area", "kind", "severity", "status", "created", "source", "problem"]
# `edit` owns content fields only; identity and lifecycle stay with add/close/reopen.
PROTECTED = {"id", "status", "created", "closed", "rare_event"}
LIST_FIELDS = {"depends_on", "files"}
STATUSES = {"open", "in-progress", "done", "deprecated"}
OPEN_STATUSES = ("open", "in-progress")
SEVERITIES = {"low", "medium", "high"}
SEV_RANK = {"high": 0, "medium": 1, "low": 2}
# Canonical key order for rows; unknown keys keep their place after these.
KEY_ORDER = ["id", "title", "area", "kind", "severity", "status", "target",
             "phase", "created", "closed", "source", "files", "spec", "problem",
             "fix", "verify", "depends_on", "notes", "blocked_on", "blocked_checked",
             "defer_why", "defer_checked", "rice",
             "flow", "rare_event", "update"]
RICE_LEVELS = (1, 3, 9)
RICE_RULE = ("RICE rule: give R,I,C,E as four integers, each exactly 1, 3 or 9 "
             "(base 3; Effort is the divisor), for example --rice 9,3,3,1")
RICE_LEGACY = re.compile(r"RICE R(\d+) I(\d+) C(\d+) E(\d+)\s*=\s*[\d.]+(?:\s*\(([A-Za-z]+)\))?")
CLASSES = ("WORK", "VERIFY", "HELD", "DUPLICATE", "STALE")
CLASS_RULE = ("class must be one of WORK, VERIFY, HELD, DUPLICATE, STALE "
              "(WORK = lane work; VERIFY = fix landed, awaits a live check)")


class BlError(Exception):
    """A user-facing failure; the CLI prints it and exits with `code`."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def today() -> str:
    return datetime.date.today().isoformat()


def ordered(o: Ticket) -> Ticket:
    out = {k: o[k] for k in KEY_ORDER if k in o}
    for k in o:
        if k not in out:
            out[k] = o[k]
    return out


STAMP_FORMAT = "%Y-%m-%dT%H:%M"
# Clock skew and DST can push a fresh stamp slightly past `now`; beyond this it is not a check.
FUTURE_GRACE = datetime.timedelta(minutes=5)


def now_stamp() -> str:
    return datetime.datetime.now().strftime(STAMP_FORMAT)


def parse_stamp(text: object) -> datetime.datetime | None:
    """A local `YYYY-MM-DDTHH:MM` stamp, or None when it is missing or malformed."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, STAMP_FORMAT)
    except ValueError:
        return None


def stamp_in_future(stamp: datetime.datetime, now: datetime.datetime) -> bool:
    """True when a stamp lies more than `FUTURE_GRACE` after `now`."""
    return stamp - now > FUTURE_GRACE


def defer_text(o: Ticket) -> str:
    text = o.get("defer_why")
    return text.strip() if isinstance(text, str) else ""


def blocked_text(o: Ticket) -> str:
    text = o.get("blocked_on")
    return text.strip() if isinstance(text, str) else ""


def blocker_state(o: Ticket, fresh_hours: int, now: datetime.datetime) -> str:
    """`actionable`, `recheck`, `blocked` or `deferred` for one ticket, by the freshness of its hold's stamp."""
    if blocked_text(o):
        state, checked = "blocked", "blocked_checked"
    elif defer_text(o):
        state, checked = "deferred", "defer_checked"
    else:
        return "actionable"
    stamp = parse_stamp(o.get(checked))
    if stamp is None or stamp_in_future(stamp, now) or now - stamp > datetime.timedelta(hours=fresh_hours):
        return "recheck"
    return state


def append_update(o: Ticket, note: str) -> None:
    """Append a date-stamped line to `update`, joined with ` | ` onto any existing entry."""
    stamp = f"{today()} {note}"
    o["update"] = (o["update"] + " | " + stamp) if o.get("update") else stamp


def norm_class(text: object) -> str:
    c = str(text).strip().upper()
    if c not in CLASSES:
        raise BlError(f"{CLASS_RULE} (got {text!r})", 2)
    return c


def calc_score(r: int, i: int, c: int, e: int) -> int | float:
    score = r * i * c / e
    return int(score) if score == int(score) else round(score, 1)


def make_rice(vals: list[int], cls: str = "WORK") -> dict[str, Any]:
    if len(vals) != 4 or any(v not in RICE_LEVELS for v in vals):
        raise BlError(f"{RICE_RULE} (got {','.join(str(v) for v in vals)})", 2)
    r, i, c, e = vals
    return {"r": r, "i": i, "c": c, "e": e, "score": calc_score(r, i, c, e), "class": norm_class(cls)}


def parse_rice(text: str, cls: str = "WORK") -> dict[str, Any]:
    parts = [t.strip() for t in str(text).split(",")]
    try:
        vals = [int(t) for t in parts]
    except ValueError:
        raise BlError(f"{RICE_RULE} (got {text!r})", 2) from None
    return make_rice(vals, cls)


def rice_line(rc: dict[str, Any]) -> str:
    cls = f" ({rc['class']})" if rc.get("class") else ""
    return f"RICE R{rc['r']} I{rc['i']} C{rc['c']} E{rc['e']} = {rc['score']}{cls}"


def rice_ok(rc: object) -> TypeGuard[dict[str, Any]]:
    """Four plain ints from 1, 3, 9, a stored score equal to the recomputed one, and a known class."""
    if not isinstance(rc, dict):
        return False
    if not all(type(rc.get(k)) is int and rc.get(k) in RICE_LEVELS for k in "rice"):
        return False
    if type(rc.get("score")) not in (int, float) or rc["score"] != calc_score(rc["r"], rc["i"], rc["c"], rc["e"]):
        return False
    return bool(rc.get("class", "WORK") in CLASSES)


def current_rice(o: Ticket) -> dict[str, Any]:
    """The ticket's valid rice dict, or an empty dict when it has none."""
    rc = o.get("rice")
    return rc if rice_ok(rc) else {}


def legacy_matches(o: Ticket) -> list[re.Match[str]]:
    return list(RICE_LEGACY.finditer(o.get("update") or ""))


def backfillable(o: Ticket) -> bool:
    found = legacy_matches(o)
    if not found:
        return False
    vals = [int(g) for g in found[-1].groups()[:4]]
    cls = (found[-1].group(5) or "WORK").upper()
    return all(v in RICE_LEVELS for v in vals) and cls in CLASSES


def work_class(o: Ticket) -> str:
    """Old rows without a class, and unscored rows, count as WORK."""
    rc = o.get("rice")
    return str(rc.get("class", "WORK")) if rice_ok(rc) else "WORK"
