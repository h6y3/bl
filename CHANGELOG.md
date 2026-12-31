# Changelog

## 0.11.0 (2026-12-31)

- Backlog skill: an empty queue is checked for work that was never filed before anyone reports nothing to do, because heartbeats that only read the backlog miss it.

## 0.10.1 (2026-12-29)

- `bl close --rare-event` now accepts an `--exercised` log that names its commit as `git describe` prints it (`v1-3-g0123abc`). Reason: the hash after the `g` was not read, so a true log was refused.
- `bl close --rare-event` no longer accepts an abbreviated hash in the log that more than one commit shares. Reason: it passed when any of the matching commits qualified.

## 0.10.0 (2026-12-29)

- `bl archive` now refuses, writing nothing, when the archive holds a different row with the id of a ticket it would move. Exact copies are still skipped, so rerunning after an interrupted archive works. Reason: after a half-finished reopen the newer row was dropped from the index and never archived.
- `bl close --rare-event` now reads the `--exercised` log: it must name a default-branch commit that holds every `--landed` commit, and have another line of text. Reason: any non-empty file newer than the commit passed.

## 0.9.1 (2026-12-29)

- premise-checks.md: a ticket filed from a lane's finding has no id in older pull requests, so also search open pull requests by what the work changes (keys, names, files, screens), not only by the ticket id. Reason: a second lane rebuilt translations an older open pull request already carried.

## 0.9.0 (2026-12-28)

- New `bl close ID --rare-event --landed SHA --exercised PATH --signal TEXT --reopen-if TEXT`: closes a VERIFY ticket whose live check waits on an event too rare to wait for. It refuses a ticket with a blocker, a deferral, an open dependency or an earlier rare-event close, a commit that is not on the default branch or changes only docs, top-level Markdown and the backlog, and a log that is missing, empty or older than the newest commit. It writes the close note and a `rare_event` field. The rubric, including what the command cannot check, is in rare-event-close.md. Reason: tickets with landed fixes stayed open for good.
- `bl reopen` now also restores a ticket from the archive, and returns a ticket that carries `rare_event` to class WORK. Reason: a failure found later must reopen the same ticket.
- New `bl ls --rare-event` lists the tickets ever closed this way, the archive included.
- A `[[close.require]]` field may no longer be named `landed`, `exercised`, `signal` or `rare_event`.
- `bl defer`, `bl undefer` and `bl deprecate` now take the index lock. Reason: they wrote without it, so a concurrent writer could lose their change or its own.

## 0.8.0 (2026-12-22)

- New `bl deprecate ID --why TEXT`: a ticket that will not be done leaves the backlog with its reason, and `bl reopen` brings it back. Reason: the `deprecated` status existed but no command set it, so "won't fix" meant editing the file or calling it done.

## 0.7.0 (2026-12-21)

- `bl ls` now orders by RICE, the same order as `bl next`; `--by-severity` gives the old order, and an unscored ticket shows `RICE pending`. Reason: a list sorted by severity was being read as the priority order.
- New `bl defer ID --why TEXT` and `bl undefer ID`: a ticket left on purpose moves out of ACTIONABLE into a DEFERRED list with its reason, keeps its score, and goes back to RECHECK when the deferral goes stale. `bl recheck` accepts deferred tickets. Reason: skipping the top ticket had no record, so it looked actionable on every beat.

## 0.6.0 (2026-12-21)

- `bl recheck ID [ID ...] [--note TEXT]` now rechecks several blockers in one command, all or nothing: an unknown id, a ticket with no blocker, or anything the single-id form refuses prints that same error naming the id and writes nothing, a repeated id is rechecked once, and the single-id form is unchanged. Reason: re-verifying many blockers one command at a time is error-prone in shell loops.

## 0.5.0 (2026-12-21)

- New ticket fields `blocked_on` (who or what holds it) and `blocked_checked` (local `YYYY-MM-DDTHH:MM` of the last check), so a blocker is data the tool reads instead of text a reader has to trust. `bl edit --set` may set them like any content field.
- New commands `bl block ID --on TEXT [--note]`, `bl recheck ID [--note]` and `bl unblock ID [--note]`: block refuses a ticket that is not open or in progress, recheck refreshes the stamp and logs only when given a note, unblock clears both fields. Each logs a dated update line. Reason: work waiting on a named owner was only ever recorded as prose, and a heartbeat agent kept claiming nothing was unblocked without checking.
- New reader `bl next [--fresh-hours N] [--json]`: open WORK tickets split into ACTIONABLE (ranked like `ls --rank`), RECHECK (blocker missing, malformed or older than the freshness window) and BLOCKED, and it prints NOTHING TO DO only when every open work ticket has a recently verified blocker. New key `[next] fresh_hours`, default 2, documented in config.md. Reason: "nothing to do" becomes a state the tool verifies.
- A `blocked_checked` stamp more than 5 minutes in the future is treated as `recheck` rather than fresh, so a negative age cannot hide a ticket behind a clock skew or a hand-set stamp; `bl next` labels that blocker line "stamp in the future", and `bl validate` flags a malformed stamp, a stamp in the future and a check stamp with no `blocked_on`.
- `bl next --json` gains `nothing_to_do` (true exactly when the text output prints NOTHING TO DO), `bl close` drops `blocked_on` and `blocked_checked` because a done ticket carries no blocker, and `bl unblock` on a ticket with no blocker fails with a clear message and writes nothing.
- `bl ls` appends `[blocked: TEXT]` to a ticket that carries a blocker (not in `--json`), and `bl groom` reports an open WORK ticket whose blocker was not verified within `[next] fresh_hours`.
- grooming.md, agent-lanes.md, SKILL.md and README.md: a heartbeat starts with `bl next`, blocked work is recorded with `bl block --on` naming the owner, and "nothing to do" may be reported only when `bl next` prints NOTHING TO DO, naming the owners from the blocked list. Source: a heartbeat agent kept reporting that nothing was unblocked without checking each ticket.

## 0.4.0 (2026-12-17)

- rice.md: a ticket that needs a second team, session or reviewer to build, decide or run something takes one step more Effort, so work one party can finish ranks above work that waits in another party's queue. Source: an owner ruling in a project with a separate operator session.

## 0.3.0 (2026-12-17)

- `bl groom` flags an open ticket whose id appears in a commit subject or body, and labels it VERIFY in `--rubric`: the work probably landed, so verify and close instead of briefing a second build. The id must match whole (ACME-12 does not match ACME-123), commits that only touch the backlog folder are skipped, and the check skips quietly without git or a repository. New key `[groom] landed_commits` (default 500 commits, 0 turns it off).
- agent-lanes.md and grooming.md: the landing step includes `bl close ID --note <commit>`, and an open ticket is searched for in landed commits before it is briefed. Source: a fix that had already merged was briefed and built twice, and another ticket stayed open after its merge.

## 0.2.0 (2026-12-17)

Fixes from an independent review that ran bl against a second project's real 502 line index.

- The index write follows a symlinked index to its real file instead of replacing the link, writes UTF-8, syncs before the swap and removes its temp file on failure.
- `bl.toml` is found from the `BL_INDEX` location when the working directory has none, so a close gate no longer vanishes when a scratch or absolute index is used; a `BL_CONFIG` that does not exist is an error.
- The after-write hook runs only for the configured index (not for `BL_INDEX` scratch files), and a failing hook makes the command exit 3 with the write kept.
- `bl archive` writes the archive first and skips ids already there, so a run that died between the two writes can be rerun without duplicates.
- Reading commands fail with a clear message when the index file does not exist, and a malformed row (not an object, or no id) fails cleanly instead of with a traceback. Python older than 3.11 gets a plain message.
- New keys: `[groom] epic_kinds` (what `bl groom` calls an epic) and `[fields] extra` (project fields `bl edit --set` may change). `[check] exempt_kinds` now defaults to none, matching the original script; set `["epic"]` to exempt epics.
- `[[close.require]]` refuses names that collide with ticket fields or `--note`.
- `bl groom`: a ticket's own id no longer counts as a citation, a `#N` only counts as a pull request after words like PR or "waits on", and `--check-prs` looks pull requests up in parallel with a shorter timeout.
- `bl migrate` adds the lock-file ignore line and tells you when the old hard-coded close rule has no equivalent yet; docs point at files that exist; the hook example commits only the backlog path.

## 0.1.1 (2026-12-17)

- agent-lanes.md: a bulk change to the index (migration or backfill) is not merged by hand when other writers keep editing; take the other side's file, re-run the transform, hold shared-index pushes while it is in review, and finish with `bl validate` and `bl check`. Source: the first team to run a whole-index rewrite while the operator kept filing tickets.
- Tests: the 34 behavior tests of the original single-file script run against the package as a compatibility suite.

## 0.1.0 (2026-12-17)

First public release, extracted from the single-file `scripts/bl` that two projects had been copying and editing.

- `bl` CLI as a typed, stdlib-only Python package (3.11 or newer): `ls`, `show`, `next-id`, `add`, `edit`, `close`, `reopen`, `rice`, `class`, `rice-backfill`, `check`, `validate`, `stats`, `archive`. Output and index bytes match the single-file script on a 1,235 ticket index for every read command.
- `bl.toml` project configuration: prefix, directory, required close fields (`[[close.require]]`, replacing a hard-coded marketing flag), exempt kinds, an after-write hook, a groom staleness threshold and a minimum bl version.
- Versioned schema: `schema = 1`, `bl migrate` (dry run by default) upgrades projects that predate `bl.toml`, and bl refuses a newer schema.
- New: `bl init`, `bl doctor [--latest]`, `bl version --json`, and `bl groom [--rubric] [--check-prs]`, which reports hygiene findings and draft rubric labels without editing the index.
- Claude Code plugin `backlog` with the `backlog` skill (RICE on a base of three, work classes, premise checks, grooming, backlog review, agent lane rules) and the `backlog-harvest` skill.
