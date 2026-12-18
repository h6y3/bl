# Grooming

A groom is hygiene. It reconciles the backlog with the code and the pull requests. It closes missed closes and flags stale holds; it does not decompose epics or invent work (that is the [backlog review](backlog-review.md)).

Run it on a schedule, twice a week is enough, and start with `bl groom` for the mechanical findings.

## Steps, in order

1. **Sync every open ticket with the code.** Search merged, open and closed pull requests and the main branch log for its id (`bl groom` does the log search for you and flags a hit). Close a ticket whose `verify` line has shipped. Add an update line naming what is left for a partial. Mark one with an open pull request as in review.
2. **Check the reverse direction.** Every pull request merged since the last groom whose title or branch names a ticket that is still open is a missed close or a partial.
3. **Check holds.** For each HELD ticket, is the gate still real? Has its date passed? Has the owner answered? Release or re-date it with an absolute date.
4. **Check dependencies.** `bl groom` lists tickets whose every dependency is closed (possibly startable) and dependencies that do not exist or are still open. A closed dependency still needs the read described in [premise-checks.md](premise-checks.md).
5. **Check the VERIFY queue.** Run or schedule the live check, then close with the proof.
6. **Score anything unscored** (`bl check`).
7. **Commit the groom as its own change** with the why in the message, and end with `bl validate` clean.

<!-- lesson 2026-11-18: an idle beat said no ticket was ready while about eleven were buildable; two blockers were stale and a finished epic's children did not cite it -->

## What `bl groom` reports

- dependencies that are missing, still open, or all closed
- tickets untouched longer than `[groom] stale_days` (default 30)
- pull request references in the update text (`--check-prs` asks `gh` for each one's state)
- tickets that lack a valid score
- open tickets whose id appears in a commit subject or body of the repository history (the newest `[groom] landed_commits` commits, default 500, 0 turns it off; commits that touch only the backlog folder are skipped, and the id must match whole, so ACME-12 does not match ACME-123). It needs git and a repository, and skips quietly without them. Such a ticket is labeled VERIFY: its work probably landed, so confirm and close it instead of building it again.
- epics no other ticket cites
<!-- lesson 2026-12-17: a ticket whose fix had already merged stayed open, was briefed and was built a second time; another stayed open after its merge and was offered again -->

It never edits the index. Apply what you decide with `bl edit`, `bl class` and `bl close`.

## A groom is not a review

A hygiene groom never surfaced startable work. A full review of every open ticket against a fixed rubric found 38 of 78 tickets startable while two lanes idled.
<!-- lesson 2026-12-16: a hygiene groom never surfaced startable work; a full rubric review found 38 of 78 open tickets startable while two lanes sat idle -->
Run the review in [backlog-review.md](backlog-review.md) periodically, and whenever a lane idles.
