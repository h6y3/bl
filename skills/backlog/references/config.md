# Configuration: bl.toml

`bl` finds `bl.toml` by walking up from the current directory (or from `$BL_CONFIG`). Without one it uses the defaults and the git root, so an old project keeps working until you run `bl migrate`.

```toml
schema = 1                    # written by `bl init` / `bl migrate`; bl refuses a newer schema
require = ">=0.1.0"           # minimum bl version; `bl doctor` fails when the install is older

[backlog]
prefix = "ACME"               # ticket ids look like ACME-001
dir = "docs/backlog"          # holds index.jsonl, index.archive.jsonl and spec files

[check]
exempt_kinds = []             # kinds `bl check` does not require a score for (default none; epics are common)

[groom]
stale_days = 30               # `bl groom` flags tickets untouched this long
epic_kinds = ["epic"]         # kinds `bl groom` treats as epics (flagged when no ticket cites them)
landed_commits = 500          # `bl groom` scans this many recent commits for open ticket ids; 0 turns it off

[fields]
extra = ["size", "next_step"] # extra scalar fields `bl edit --set` may change (project conventions)

[next]
fresh_hours = 2              # a blocker checked within this many hours counts as current for `bl next` and `bl groom`

[[close.require]]             # repeat for each required field
field = "marketing"           # becomes `bl close ID --marketing VALUE`
kinds = ["feature", "ux"]     # only these kinds must supply it
help = "none: why, or the ticket that updates the public pages"

[hooks]
after_write = "git add docs/backlog && git commit -m \"backlog: $BL_EVENT $BL_ID\" -- docs/backlog"
```

A required field may not take the name of a ticket field or of a `bl close` option (`note`, `landed`, `exercised`, `signal` and so on).

## Environment overrides

| variable | effect |
|----------|--------|
| `BL_CONFIG` | path to a `bl.toml` (its folder becomes the project root); a missing file is an error |
| `BL_PREFIX` | ticket id prefix |
| `BL_INDEX` | index path (scratch indexes, tests, an agent's branch copy); `bl.toml` is then also searched upward from the index's folder, and the after-write hook does not fire |
| `BL_ARCHIVE` | archive path; defaults to `index.archive.jsonl` beside the index |

## The after-write hook

Runs once per write event after the lock is released, with `BL_EVENT` (`add`, `edit`, `close`, `reopen`, `rice`, `class`, `block`, `recheck`, `unblock`, `archive`, `rice-backfill`, `migrate`), `BL_ID`, `BL_INDEX` and `BL_PREFIX` in the environment, from the project root. A failing hook prints a warning and makes the command exit 3; the write is not undone. The hook runs only for the configured index, never for a `BL_INDEX` scratch file. Use a pathspec on `git commit` (as above) so it does not commit other staged files. Off by default. Use it to commit, push or notify; keep it fast and idempotent.

## Blockers and freshness

A ticket that waits on another party carries `blocked_on` (who or what holds it) and `blocked_checked` (local `YYYY-MM-DDTHH:MM`, when someone last confirmed the blocker still holds). `bl block`, `bl recheck` and `bl unblock` write both fields for you; `bl recheck` takes one or more ids and writes nothing unless every id has a blocker. `bl next` reads them: a blocker checked within `[next] fresh_hours` (default 2, `--fresh-hours` overrides) counts as current, and anything older, missing, malformed or more than a few minutes in the future is a ticket whose blocker someone must verify again. `bl groom` reports the stale ones.
<!-- lesson 2026-12-21: a heartbeat agent kept reporting that nothing was unblocked without checking each ticket -->

## Concurrency

Every writing command takes an exclusive `flock` on `index.jsonl.lock` for the whole read-modify-write, so two processes adding at once get distinct ids. The lock protects one working tree; two branches can still each add the same id, and the branch that merges second renumbers. `bl validate` is the backstop. Add the lock file to `.gitignore` (`bl init` does).

## Upgrading

`bl migrate` shows what it would change; `bl migrate --apply` writes `bl.toml` (inferring the prefix from existing ids), parses legacy RICE update lines into the field, and sets the schema. It is safe to run twice.
