# bl

A backlog that lives in your repository. One JSON line per ticket, a CLI that keeps the file tidy, RICE scoring on a base of three, work classes, and a set of grooming rituals written down so a person or an agent can run them the same way every time.

No service, no sync, no account. `git log` is the audit trail and `grep` is the search.

```console
$ bl ls --rank
ACME-001 open     score 81          web/bug          high Checkout total shows the wrong currency
ACME-002 open     score 9 flow      api/feature      medium Export a report as CSV
ACME-003 open     score 9           docs/docs        low Explain the retry policy
ACME-004 open     score 1           api/epic         medium Reports roadmap

4 ticket(s).
$ bl groom
ACME-002 Export a report as CSV
         - waits on open: ACME-001
ACME-004 Reports roadmap
         - epic with no ticket citing it: needs decomposing
ACME-006 Handle expired sessions on mobile
         - mentions PR #42 (rerun with --check-prs)

3 of 6 open ticket(s) have findings.
```

## Why

Issue trackers drift from the code, and a backlog nobody can rank gets ignored. bl keeps tickets next to the code that closes them, makes every ticket carry a score at the moment it is filed, and gives each ticket a class so the ranking only shows work someone can start. It was extracted from the tooling two teams run their coding agents with, so the rules are written to be followed by an agent as much as by a person.

- **Plain files.** `docs/backlog/index.jsonl` is the source of truth. Diffs are one line per change and key order is stable.
- **Scored at filing.** `bl add` refuses without `--rice R,I,C,E`. Each factor is exactly 1, 3 or 9, so ties are rare and every score is a decision. [How the method works](skills/backlog/references/rice.md).
- **Ranked by value, filtered by class.** `WORK`, `VERIFY`, `HELD`, `DUPLICATE`, `STALE`. Lanes fill from `bl ls --rank`, which lists `WORK` only. [Classes](skills/backlog/references/work-classes.md).
- **Nothing to do is a state the tool verifies.** `bl next` prints NOTHING TO DO only when every open work ticket carries a blocker whose claim was checked recently; otherwise it lists what to work or which blockers to verify.
- **Safe for concurrent writers.** An exclusive lock around every read-modify-write hands out distinct ids even when many agents file at once.
- **Rituals included.** [Grooming](skills/backlog/references/grooming.md), [backlog review and roadmap](skills/backlog/references/backlog-review.md), [premise checks](skills/backlog/references/premise-checks.md) and [rules for agent operators](skills/backlog/references/agent-lanes.md), as a Claude Code skill and as plain Markdown.
- **Zero dependencies.** Python 3.11 or newer, standard library only, strictly typed.

## Install

With pipx or uv:

```bash
pipx install git+https://github.com/h6y3/bl
# or
uv tool install git+https://github.com/h6y3/bl
```

As a Claude Code plugin (adds the `bl` command to the session and the two skills):

```bash
claude plugin marketplace add h6y3/bl
claude plugin install backlog@bl
```

Pin a release with `@backlog--v0.1.0` on the git URL.

## Quickstart

```bash
cd your-repo
bl init --prefix ACME                  # writes bl.toml, docs/backlog/index.jsonl and a README
bl add --title "Checkout shows the wrong currency" --area web --kind bug --severity high \
       --problem "EUR carts render with a dollar sign" --rice 9,3,3,1
bl ls --rank                           # what to work on next
bl next                                # actionable, recheck and blocked, in one view
bl edit ACME-001 --append-update "reproduced on main"
bl close ACME-001 --note "fixed in the checkout formatter"
bl check && bl validate                # wire these into pre-commit or CI
```

More: [docs/quickstart.md](docs/quickstart.md), [migrating from a copied `scripts/bl`](docs/migrating.md), [design notes](docs/design.md).

## Commands

| command | does |
|---------|------|
| `bl init` | create `bl.toml`, an empty index, a README and a `.gitignore` line |
| `bl ls` | list and filter, ordered by RICE; `--by-severity`, `--rank` (WORK only), `--all-classes`, `--class`, `--json` |
| `bl next` | actionable tickets in rank order, holds to recheck, blocked and deferred tickets; `--fresh-hours`, `--json` |
| `bl defer`, `bl undefer` | leave a ticket on purpose with its reason, and put it back |
| `bl deprecate` | drop a ticket that will not be done, with the reason; `bl reopen` undoes it |
| `bl show ID` | one ticket plus a spec-file check |
| `bl add` | file a ticket; needs `--rice` |
| `bl edit ID` | `--set FIELD=VALUE`, `--append-update`, `--add-depends`, `--clear` |
| `bl block ID --on TEXT` | record who or what holds an open ticket, and log it |
| `bl recheck ID [ID ...]` | confirm the recorded blockers still hold (refreshes the check time); all or nothing |
| `bl unblock ID` | clear the blocker and log it |
| `bl rice ID R I C E` | set or replace the score; keeps the class unless `--class` |
| `bl class ID CLASS` | change only the work class |
| `bl close ID` / `bl reopen ID` | lifecycle; `close` may require configured fields; `reopen` also restores an archived ticket |
| `bl close ID --rare-event` | close a VERIFY ticket whose live check waits on a rare event, under [this rubric](skills/backlog/references/rare-event-close.md); `bl ls --rare-event` lists them |
| `bl check` | exit 1 on an open ticket without a valid score and class |
| `bl validate` | schema, duplicate ids, archive reuse, status drift, missing specs |
| `bl groom` | hygiene findings and draft rubric labels; never edits |
| `bl archive` | move closed tickets to `index.archive.jsonl` (ids stay reserved); refuses when the archive holds a different row with the same id |
| `bl stats` | counts by status, area, severity |
| `bl migrate` | bring an older project to the current schema (dry run by default) |
| `bl doctor` | check install, config, schema and index; `--latest` compares with the newest release |

## Configuration

`bl.toml` at the repo root sets the prefix, the directory, required close fields, an after-write hook and more. [Reference](skills/backlog/references/config.md).

## Skills for Claude Code and other agents

The `backlog` skill teaches an agent to file, score, rank, groom and review tickets the same way each time. The `backlog-harvest` skill lets a team that runs bl with agents contribute what it learned back here as a versioned pull request. Both are plain Markdown under [`skills/`](skills), so any agent that reads files can use them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md). MIT licensed.
