# Backlog rules for agent operators

When a coordinator (the operator) launches coding agents (lanes) against tickets, the backlog is the work queue. These rules keep it a queue and not a pile.

## Who writes the index

The operator owns writes to the index on the main branch (the integrator, when the project has one). Lanes propose tickets in their reports and never write the shared index. A lane on a branch may edit its branch copy. The operator files each proposal with `bl add` on main, one call at a time, so ids stay monotonic and `bl validate` stays clean.

Reserve any other single-writer sequence (migration numbers, for example) on the main branch at the moment you reserve it, never on a feature branch. A reservation committed on a lane's branch is invisible to every other lane until it merges.
<!-- lesson 2026-10-27: a build lane took a migration number already used on an unrecorded spike branch -->

## Fill lanes from the ranking

`bl ls --rank` lists WORK tickets by score. Launch from the top, not in filing order: take the first ACTIONABLE ticket of `bl next`, or record why not with `bl defer ID --why TEXT`. A direct request from the owner may jump the queue only after it is filed with its RICE score, with the ticket it displaces deferred. Priority labels such as P1 or P2 are not used; RICE is the only order. <!-- lesson 2026-12-21: severity order and priority labels were followed instead of RICE, and skips went unrecorded --> Start each cycle's beat with `bl next` first: it ranks the actionable tickets, lists the blockers that need a check, and prints NOTHING TO DO only when every open work ticket has a blocker verified within `[next] fresh_hours`. Run `bl check` as well; if it fails, score the unscored tickets now.

## First step of every lane brief

Reproduce the problem on the current main branch and stop with a report, not a change, if it does not reproduce. See [premise-checks.md](premise-checks.md).

## The launch guard

Put the duplicate-pull-request search in the command that launches a lane: read the first ticket id in the brief, list open pull requests that mention it, refuse a code lane while any exist, and allow an explicit override. Test the guard with the exact launch form the operator uses (wrappers such as `nice` or `nohup` before the launcher defeated one guard that was only tested with the bare command).
<!-- lesson 2026-12-16: a guard's command pattern did not allow a priority wrapper before the launcher, so a duplicate lane ran -->

## Holds and due dates live on the ticket

A hold, a due date or a scheduled check that exists only in an operator's notes is lost on the next restart. Put it on the ticket (class HELD plus an update line with the absolute date) and let the groom check it.
<!-- lesson 2026-12-16: an overdue gated run was found late because its hold lived only in the operator's notes -->

Work that waits on another party is recorded with `bl block ID --on "who or what"`, naming the owner, not only in update text: `bl next` reads that field, so a blocker written into prose leaves the ticket looking startable. `bl recheck ID [ID ...]` refreshes the check time once you have confirmed the blockers still hold, and `bl unblock ID` clears one.
<!-- lesson 2026-12-21: a heartbeat agent kept reporting that nothing was unblocked without checking each ticket -->

## A lane's tickets are findings, not commitments

Treat what a lane proposes as a finding. Search closed tickets and pull requests before filing, score it, and decide. A lane that cannot reproduce its ticket reports that; closing the ticket with the proof is a good outcome.

## After a merge

Close the ticket in the same commit when you can; otherwise `bl close` right after the merge lands, with the pull request in the note. A merged pull request does not always close its ticket, which is why the groom checks the reverse direction.

Make the close part of the landing step itself: the landing command or checklist includes `bl close ID --note <commit>`, so no landed work leaves its ticket open.

Before you brief or build any open ticket, search the history for its id in landed commit subjects and bodies (`bl groom` flags such tickets, or run `git log --grep=<id>`). If the id is there, verify the fix and close the ticket instead of building it again.
<!-- lesson 2026-12-17: a ticket whose fix had already merged stayed open, was briefed and was built a second time; another stayed open after its merge and was offered again -->

## A bulk change to the index meets live writers

A migration, a field backfill or any transform over every ticket conflicts with nearly every line the other writers touch while it is in review. Do not merge it by hand. Take the other side's version of the file, re-run the transform on it, and check that the only differences are the transform's own fields. Hold shared-index pushes while the transform is in review (a marker the push helper honors, so no writer lands a line the transform would miss), and release the hold the moment it merges. Finish with `bl validate` and `bl check`.
<!-- lesson 2026-12-16: a pull request that rewrote the whole index conflicted with the operator's ticket edits; resolving by taking main's lines and overlaying the new fields kept every concurrent edit -->

## Contribute back

Lessons that hold in any project go to this tool through the `backlog-harvest` skill.
