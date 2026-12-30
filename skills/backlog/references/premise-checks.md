# Premise checks

A ticket written weeks ago may describe a problem that later work already fixed, that no longer reproduces, or that an open pull request already carries. The ranking cannot see that. Check before you build.

## Before you launch work on a ticket

1. **Search the pull requests, open and closed, for the ticket id and for the file or page it adds.** A ticket stays open when its pull request was folded into a bundle, and a merged pull request does not always close its ticket. Read the closing comment of any closed one. When the work is elsewhere, note where on the ticket.
<!-- lesson 2026-11-23: a lane started a page whose pull request had been folded into a bundled pull request hours earlier; the ticket still read as unbuilt -->
A ticket filed from a lane's finding has no id in any older pull request, so searching by id finds nothing. Also search open pull requests by what the work changes: the catalog keys, the function or constant names, the file and the screens it touches (`gh pr list --state open --search "<key or name>"`, or grep the diff of each open pull request that touches the same file). Two lanes then do not build the same change.
<!-- lesson 2026-12-29: a ticket filed from one lane's finding was built by a second lane while an older open pull request already carried the same translations; the id search found nothing because the ticket was new, and the duplicate was caught only when the older pull request's own lane reported -->
2. **Search closed tickets too.** A match is a regression, not new work: file it against the old id.
<!-- lesson 2026-11-05: a clipped control found in review matched a ticket already closed as fixed -->
3. **Read what a closed dependency delivered.** Closed means finished, not shipped: a spike that failed its gate, a ticket closed as wrong and an eval-only experiment all close. Read the dependency's close note and confirm the code exists on the main branch before briefing work on top of it.
<!-- lesson 2026-11-09: a ticket was built to hand questions to a check whose dependency had closed as a spike that failed its gate -->
4. **Look for newer work.** Drafts and plans move on in working notes after the ticket was filed. Search the notes for the topic as well as the id and read the newest artifact first.
<!-- lesson 2026-11-22: a ticket was marked as needing rewrites when a script written two days later already existed under a different name -->
5. **Reproduce on the current main branch.** Make this the first step of every lane brief on a ranked ticket: reproduce, and stop with a report instead of a change when it does not reproduce. Close the ticket with the proof (the fixing commit, the repeat counts).

## Put the search in the command that launches work

A rule that lives only in a document is read after the second duplicate. Have the launch command read the first ticket id the brief names, list the open pull requests that mention it, and refuse a code lane while any exist. Give a deliberate replacement an explicit override (an environment marker, or the brief saying it supersedes pull request N).
<!-- lesson 2026-12-16: two lanes in one day were launched on tickets that already had open pull requests, one a complete, mergeable pull request unqueued for five days -->

## A wait that can never end

A ticket that waits on a pull request closed without a merge will wait forever, and its work may sit on an orphan branch. In a review, look up every pull request a ticket's update text says it waits on, not only the `depends_on` field. Merged means the wait is over. Closed without a merge means no event will release the ticket: search the remote branches for its commits, and either reopen the work as a new pull request or close the ticket with the reason. `bl groom --check-prs` flags these.
<!-- lesson 2026-12-16: a review found eleven tickets waiting on pull requests closed unmerged; two, one a high severity honesty bug, had finished fixes on a fold branch five commits ahead of main -->
