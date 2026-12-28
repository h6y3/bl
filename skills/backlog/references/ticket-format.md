# Ticket format

Tickets live in `index.jsonl`, one JSON object per line, with an optional markdown spec per ticket. The index line owns status; the spec owns detail. Keep the index `problem` to one line when a spec exists.

## Index schema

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
| `rare_event` | no | written only by `bl close --rare-event`: `closed`, `landed`, `exercised`, `signal`, `reopen_if`. It stays after a reopen and cannot be edited. |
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


## Closing fields

A project can require extra fields when certain kinds close, such as a decision recorded on the ticket. Declare them in `bl.toml` under `[[close.require]]`; see [config.md](config.md).
