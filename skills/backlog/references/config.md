# Configuration: bl.toml

`bl` finds `bl.toml` by walking up from the current directory (or from `$BL_CONFIG`). Without one it uses the defaults and the git root, so an old project keeps working until you run `bl migrate`.

```toml
schema = 1                    # written by `bl init` / `bl migrate`; bl refuses a newer schema
require = ">=0.1.0"           # minimum bl version; `bl doctor` fails when the install is older

[backlog]
prefix = "ACME"               # ticket ids look like ACME-001
dir = "docs/backlog"          # holds index.jsonl, index.archive.jsonl and spec files

[check]
exempt_kinds = ["epic"]       # kinds `bl check` does not require a score for

[groom]
stale_days = 30               # `bl groom` flags tickets untouched this long

[[close.require]]             # repeat for each required field
field = "marketing"           # becomes `bl close ID --marketing VALUE`
kinds = ["feature", "ux"]     # only these kinds must supply it
help = "none: why, or the ticket that updates the public pages"

[hooks]
after_write = "git add docs/backlog && git commit -m \"backlog: $BL_EVENT $BL_ID\""
```

## Environment overrides

| variable | effect |
|----------|--------|
| `BL_CONFIG` | path to a `bl.toml` (its folder becomes the project root) |
| `BL_PREFIX` | ticket id prefix |
| `BL_INDEX` | index path (scratch indexes, tests, an agent's branch copy) |
| `BL_ARCHIVE` | archive path; defaults to `index.archive.jsonl` beside the index |

## The after-write hook

Runs once per write event after the lock is released, with `BL_EVENT` (`add`, `edit`, `close`, `reopen`, `rice`, `class`, `archive`, `rice-backfill`, `migrate`), `BL_ID`, `BL_INDEX` and `BL_PREFIX` in the environment, from the project root. A failing hook prints a warning and does not undo the write. Off by default. Use it to commit, push or notify; keep it fast and idempotent.

## Concurrency

Every writing command takes an exclusive `flock` on `index.jsonl.lock` for the whole read-modify-write, so two processes adding at once get distinct ids. The lock protects one working tree; two branches can still each add the same id, and the branch that merges second renumbers. `bl validate` is the backstop. Add the lock file to `.gitignore` (`bl init` does).

## Upgrading

`bl migrate` shows what it would change; `bl migrate --apply` writes `bl.toml` (inferring the prefix from existing ids), parses legacy RICE update lines into the field, and sets the schema. It is safe to run twice.
