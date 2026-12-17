# Backlog: low-fidelity in-repo issue tracker

Known-but-unaddressed work lives here, committed with the code. No external service, no
sync, fully greppable. Two layers:

- `index.jsonl`: one JSON object per line. The queryable triage layer with id, title,
  area, kind, severity, status, target, and optionally a pointer to a spec file. Use it
  to list, filter, and see status at a glance.
- `<PREFIX>-NNN-<slug>.md`: a markdown spec for any item that needs more than a one-line
  fix. Features, design work, and bug investigations get a spec file you can engineer from.
  Trivial items (a rename, a doc typo) stay index-only.

The index line is the source of truth for status; the spec file holds the detail.
When an item has a spec, keep the index `problem` to a one-liner and put the depth in the
file so they do not drift.

`<PREFIX>` is set in `bl.toml` (or `$BL_PREFIX`). Ids look like `<PREFIX>-001`.

## index.jsonl schema

| field | required | notes |
|-------|----------|-------|
| `id` | yes | `<PREFIX>-NNN`, monotonic, never reused |
| `title` | yes | short imperative or noun phrase |
| `area` | yes | a short area tag such as `core`, `server`, `docs`, `repo` |
| `kind` | yes | `bug`, `feature`, `ux`, `cosmetic`, `style`, `coverage`, `docs` |
| `severity` | yes | `low`, `medium`, `high` |
| `status` | yes | `open`, `in-progress`, `done`, `deprecated` |
| `target` | no | milestone grouping, e.g. `v1.1` |
| `phase` | no | optional roadmap-phase tag set when planning a sprint, e.g. `P1-measure`, `parked`. `bl ls --by-phase` groups by it. |
| `created` | yes | ISO date |
| `closed` | no | ISO date, set when `status` becomes `done` |
| `source` | yes | where it came from (session, usage notes, review) |
| `files` | no | array of `path` or `path:line` |
| `spec` | no | filename of the spec doc in this dir, e.g. `<PREFIX>-NNN-short-slug.md` |
| `problem` | yes | one-line description (full detail goes in the spec) |
| `fix` | no | one-line intended direction, or "see spec" |
| `verify` | no | how we will know it is done |
| `depends_on` | no | array of ids this ticket waits on |
| `rice` | yes for open tickets | `{"r","i","c","e","score","class"}`: R, I, C, E each exactly 1, 3 or 9, `score` = R*I*C/E (recomputed and checked), `class` one of `WORK`, `VERIFY` (fix landed, awaits a live check), `HELD`, `DUPLICATE`, `STALE`. `bl add` requires `--rice` (or the flagged `--rice-later`, which stores null). |
| `flow` | no | `true` when the ticket touches the owner's daily flow; breaks RICE ties in `bl ls --rank` |
| `update` | no | running log; `bl close --note` and `bl edit --append-update` add date-stamped entries joined by ` | ` |

## Spec file template

```markdown
# <PREFIX>-NNN: <title>

- Status: open. Area: ... Kind: ... Severity: ... Target: ...
- Created: YYYY-MM-DD. Source: ...

## Observation / problem
What was seen, in concrete terms (quote the user note if it came from one).

## Desired behavior
What "fixed" looks like from the user's point of view.

## Design notes / approach
Ideas, options, tradeoffs. Code references (`path:line`). External references.

## Acceptance criteria (draft)
- [ ] ...

## Open questions
- ...
```

## Attaching screenshots and assets

Binary references (screenshots, diagrams) live in `assets/`, named by the owning item:
`assets/<PREFIX>-NNN-<desc>.png`. Reference them from the spec file with a relative markdown
image, which keeps the image next to its spec and versioned in git with no external host.
Prefer PNG for UI screenshots. Copy the file in; do not link to a path outside the repo.

## Conventions

- Add: run `bl add`. Write a spec file too if a cold session could not engineer it from one
  line.
- Close: flip `status` to `done` and set `closed` in the same commit as the fix, with
  `bl close`. Keep the line (and spec) for the trail rather than deleting.
- Group: use `target` to batch items for a release.
- Never hand-patch `index.jsonl`. If `bl` cannot express the edit, extend `bl` and then use it.

## Tooling: `bl`

The `bl` CLI (stdlib Python, https://github.com/h6y3/bl) over `index.jsonl`. The JSONL stays the source of
truth; the tool is ergonomics, and it preserves key order so diffs stay small.

```bash
bl ls                       # open tickets, severity-sorted (the default view)
bl ls --area core --status all
bl ls --severity high
bl show BL-001              # full ticket plus spec-file existence check
bl stats                    # counts by status, open-by-area, open-by-severity
bl next-id                  # next free id

bl add --title "..." --area core --kind bug --severity medium \
                 --problem "one-liner" --rice 3,3,3,3 [--class WORK] [--flow] \
                 [--fix ... --verify ... --depends BL-001 --spec FILE]
bl rice BL-002 9 3 3 1 [--class VERIFY]   # re-score; class kept when omitted
bl class BL-002 VERIFY                    # change only the work class
bl ls --rank [--class VERIFY | --all-classes]   # WORK only by default: lanes fill from it
bl check                    # exit 1 on an open ticket without a RICE score or class
bl edit BL-002 --set severity=high --append-update "re-graded after review"
bl close BL-002 --note "what shipped"   # status done, closed=today, append update
bl reopen BL-002

bl validate                 # required fields, dup ids, status drift, missing spec files; exit 1 on any
bl archive --threshold-bytes 150000     # move done/deprecated to index.archive.jsonl when the index gets large
```

`BL_INDEX=/path/to/scratch.jsonl bl ...` points the tool at another index (tests, an
agent's branch copy).

### Concurrent writers and the lock

Every command that writes takes an exclusive `flock` on `index.jsonl.lock` (next to the index)
for the whole read-modify-write. Two processes adding at once now get distinct ids, because the
second waits until the first has written. This prevents a duplicate-id race when two processes run `bl add` at the same moment and both read the same index. Add
`index.jsonl.lock` to `.gitignore`.

The lock protects one working tree. Two branches can still each add the same id, because
they hold separate copies of the file. `bl validate` is the backstop: it flags duplicate ids,
and the branch that merges second renumbers its entry to the next free id.

### Who writes the index on main

The integrator owns writes to the backlog index on main. When the project has no integrator,
the operator owns them. Lanes working on a branch may add and edit tickets in their branch copy,
and they hand new tickets to the operator in their report so the main copy is updated in one
place. This keeps ids monotonic and keeps `bl validate` clean on main.

### Validate on commit

Run `bl validate` before committing any change to `index.jsonl`. A pre-commit hook is a
good place for it: validate the staged content and block the commit on a problem such as a
`done` with no `closed`, a `spec` pointing at a missing file, or a duplicate id.
