# Closing a ticket whose live check waits on a rare event

A VERIFY ticket can sit open for months because the only thing left is an event that almost never happens. This rubric says when it may close without that event, and `bl close ID --rare-event` enforces the parts a program can check. A failure seen later reopens the same ticket.

## Eligible only when all six hold

1. **Built and live.** Every item in the ticket's fix is on the default branch as code, config or schedule changes, and active where it runs: installed, registered or loaded. Name each commit; a commit that only names the ticket or touches docs does not count. No build work or owed decision remains.
2. **The event is rare.** It cannot be triggered safely, and is not expected to happen by itself within 7 days (it depends on a third party, a fault or a rare real input). A forced run counts only if it gets real input. Anything that can be run for real is run and closed the normal way.
3. **The path was exercised now.** On the current default branch, run the real code and read the output. If a past real instance exists (a message, a log, a payload), replay it read-only; use synthetic input only when none exists, and say why. Running the tests from the landing again does not count.
4. **A failure would be seen.** Name a signal that fires when the failure happens, including when an expected event never arrives: an alert, a receipt, or a log line that a check reads. "The user would notice" does not count.
5. **A failure is recoverable.** Not eligible if a failure could lose or delete data, send to a wrong or new recipient, spend money, or weaken credentials, security or a guard.
6. **The missing event is the only gap.** A check that failed, or was never attempted although it could be, keeps the ticket open.

## The command

```bash
bl close ACME-012 --rare-event \
  --landed 1a2b3c4 --landed 5d6e7f8 \
  --exercised logs/replay.log \
  --signal "the nightly report prints an ERROR line" \
  --reopen-if "the report shows that line, or the report stops arriving"
```

It refuses, and writes nothing, unless all of these hold:

- the ticket is open or in progress, its class is VERIFY, it has no recorded blocker or deferral, and every ticket it depends on is closed;
- the ticket has never been closed this way before;
- each `--landed` value is a commit hash that is an ancestor of the default branch and changes at least one file outside `docs/`, the backlog folder and the top-level Markdown files (such as a README or a changelog);
- `--exercised` names a file that is not empty and was modified after the newest of those commits;
- that file names the commit the path ran on: at least 7 characters of the hash of a commit on the default branch that holds every `--landed` commit, and enough that no other commit shares them (for example, write `git rev-parse HEAD` to the log before the run; `git describe` output also works when it ends in `-g<hash>`), and it has at least one other line of text, the output;
- `--signal` and `--reopen-if` are not empty.

The default branch is the one `origin/HEAD` names (its local or remote copy). Without that, it is the first of `init.defaultBranch`, `main` and `master` that exists.

A log inside the project root is stored as a path relative to it; a log outside the root is stored as an absolute path, which names a place on one machine.

The close note is written from those values, so `--note` is refused. The ticket also gets a `rare_event` field that `bl edit` cannot set or clear. `bl ls --rare-event` lists every ticket that carries it, open, closed or archived.

## What the command cannot check

Passing the command does not make a ticket eligible. You judge these, and the command takes your word:

- whether the event is rare, and whether it could be triggered for real;
- whether a failure is recoverable;
- whether the named commits are the whole fix and are live where it runs;
- whether the log shows a real run of the path with a good result (the command reads only the commit hash in it and that some other line exists; it cannot tell that the hash was written by the run or what the output means);
- whether the signal exists and would fire.

## Reopening

A failure seen later, by anyone, reopens the same ticket: `bl reopen ID`, then `bl edit ID --append-update` with the evidence. Do not file a new one. This works after `bl archive` too: the ticket moves back to the index. A reopened ticket keeps its `rare_event` field, goes back to class WORK, and can never close this way again.
<!-- lesson 2026-12-22: tickets with landed fixes stayed open for good because their live check waited on an event that almost never happens -->
