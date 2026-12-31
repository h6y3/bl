---
name: backlog
description: Use when a project keeps its backlog with the bl CLI, or when asked to file, score, rank, groom, review or close tickets, set up an in-repo backlog, or explain RICE scoring and work classes. Covers the bl commands, the ticket format, RICE on a base of three, work classes, the grooming and backlog review rituals, and the rules for agents that write tickets.
---

# Backlog with bl

`bl` is a small CLI over `docs/backlog/index.jsonl`, an issue tracker that lives in the repository next to the code. One JSON object per line, no service, no sync. This skill is how to use it well: the commands, the scoring method and the rituals that keep a backlog honest.

## Start here

1. Confirm the CLI: `bl doctor`. If `bl` is not on PATH, the plugin ships it at `<plugin>/bin/bl`, or install it with `pipx install git+https://github.com/h6y3/bl`.
2. A new project: `bl init --prefix ACME`. An existing project with the older single-file `scripts/bl`: `bl migrate` (dry run) then `bl migrate --apply`.
3. Read the open work in rank order: `bl ls --rank`. Lanes and people fill from the top of this list.

Take the first ACTIONABLE ticket of `bl next`. To leave it, record why with `bl defer ID --why TEXT` (undo with `bl undefer ID`); do not rank work with priority labels such as P1 or P2.

## The commands you use daily

```bash
bl ls [--rank] [--status all] [--area X] [--class VERIFY | --all-classes] [--json]
bl next [--fresh-hours N] [--json]   # actionable in rank order, holds to recheck, blocked, deferred
bl defer ACME-012 --why "waits for a second user"   # leave the top ticket on purpose; `bl undefer` puts it back
bl show ACME-012
bl add --title T --area A --kind K --severity S --problem P --rice R,I,C,E [--class WORK] [--flow] [--depends ACME-001] [--spec FILE]
bl rice ACME-012 9 3 3 1 [--class VERIFY]
bl class ACME-012 HELD
bl edit ACME-012 --set severity=high --append-update "what changed"
bl block ACME-012 --on "owner: platform team"   # who or what holds it, logged
bl recheck ACME-012 [ACME-014 ...] --note "owner confirms it still waits"
bl unblock ACME-012 --note "owner answered"
bl close ACME-012 --note "what shipped"
bl deprecate ACME-012 --why "will not be done"   # not done and not wanted; never close that as done
bl close ACME-012 --rare-event --landed SHA --exercised run.log --signal S --reopen-if R   # see references/rare-event-close.md
bl check            # every open ticket has a valid RICE score and class
bl validate         # schema, duplicate ids, status drift, missing spec files
bl groom [--rubric] [--check-prs]   # findings (incl. open tickets already named in a commit) and draft labels, never edits
```

Never hand-edit `index.jsonl` and never change it with an ad-hoc `jq` or `python` one-liner. If `bl` cannot express an edit, that is a gap in the tool: add a command or flag (see the `backlog-harvest` skill), then use it.

## Rules that matter

- **Score at filing.** `bl add` refuses without `--rice R,I,C,E`. `--rice-later` exists for the rare ticket that cannot be scored yet, and `bl check` flags it until it is. Method: [references/rice.md](references/rice.md).
- **Every score carries a class.** WORK is lane work, VERIFY means the fix landed and awaits a live check, HELD waits on a named gate, DUPLICATE and STALE are leftovers to close. `bl ls --rank` lists WORK only. See [references/work-classes.md](references/work-classes.md). A VERIFY ticket whose live check waits on a rare event may close only under [references/rare-event-close.md](references/rare-event-close.md).
- **A score ranks value, not truth.** A top-ranked ticket can already be fixed, no longer reproduce, or be built by an open pull request. Check the premise before you build. See [references/premise-checks.md](references/premise-checks.md).
- **One writer for the shared index.** Agents on a branch hand findings to the operator in their report; the operator files them on the main branch one `bl add` at a time. This keeps ids monotonic and `bl validate` clean.
- **Search closed tickets before filing.** A finding that matches a closed ticket is a regression: file it against the old id and ask what brought it back.
- **Close in the same commit as the fix**, with a note that says what shipped. Keep the line for the trail.
- **Dates are absolute.** Write `2027-01-01`, never "next week".
- **Nothing to do is checked, not assumed.** Start a heartbeat with `bl next`. Work the first actionable ticket; for each recheck ticket verify the blocker from its source, then `bl recheck` or `bl unblock`. Say nothing is unblocked only when `bl next` prints NOTHING TO DO, and name the owners from the blocked list.
<!-- lesson 2026-12-21: a heartbeat agent kept reporting that nothing was unblocked without checking each ticket -->
- **An empty queue may mean unfiled work.** Before saying there is nothing to do, look for what was seen and never ticketed: flaky or waved-off failing checks, warnings, the doubts listed in agent reports, limits accepted on the way, remarks from the people who use the thing, and whether what is running is what is on the main branch. File and score each real one, then work it. Say what you looked at when you find nothing.
<!-- lesson 2026-12-31: a night of heartbeats reported nothing to do while flaky checks and an unmerged release branch had no ticket -->

## The rituals

- **Groom on a schedule** (twice a week is enough): [references/grooming.md](references/grooming.md). Hygiene: missed closes, stale holds, dependencies that are really done.
- **Backlog review and roadmap** on request, or when picking the next thing: [references/backlog-review.md](references/backlog-review.md). A full rubric review of every open ticket, then a roadmap with a recommendation.
- **Run the beat check** at the start of each operator cycle: if any open ticket lacks a score, score it now; pull work from the top of `bl ls --rank`.

## Setting up and configuring

Config lives in `bl.toml` at the repo root: prefix, directory, extra close requirements, an after-write hook, the groom staleness threshold, and a `require` line that pins the minimum bl version. Details: [references/config.md](references/config.md). The ticket fields and spec file template: [references/ticket-format.md](references/ticket-format.md).

## Working with an agent operator

When a coordinator launches coding agents against tickets, read [references/agent-lanes.md](references/agent-lanes.md): who writes the index, the premise check as the first step of a lane brief, and the launch guard that refuses a second agent on a ticket that already has an open pull request.
