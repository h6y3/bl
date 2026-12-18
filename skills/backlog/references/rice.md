# RICE on a base of three

Every ticket is scored when it is filed. The score ranks the open work so the next pick comes from the top of the list, not from filing order.

## The method

Score four factors, each exactly **1, 3 or 9**:

| factor | question | 1 | 3 | 9 |
|--------|----------|---|---|---|
| Reach (R) | how many people or runs does this touch? | few | some | most |
| Impact (I) | how much does it change for each of them? | small | clear | large |
| Confidence (C) | how sure are we of R, I and E? | a guess | likely | measured |
| Effort (E) | how much work, as a divisor | small | medium | large |

`score = R x I x C / E`. Three levels force a decision and give fewer false distinctions than a ten point scale, and exact levels make ties easy to break.

`bl add --rice 9,3,3,1` stores `{"r":9,"i":3,"c":3,"e":1,"score":81,"class":"WORK"}`. `bl rice ID R I C E` replaces a score and logs a dated `update` line. `bl validate` recomputes the score from the factors, so a hand-edited score is caught.

## Tie-breaks

Equal scores rank by: tickets marked `flow` first (they touch the owner's daily path), then lower Effort, then lower id. Unscored tickets rank last.

## Rules

- **Score at filing.** A ticket without a score is a defect found at the next beat. `bl check` exits 1 on any open ticket without one; epics are exempt by default (`[check] exempt_kinds`).
- **Re-score when the facts change.** A new measurement changes Confidence; a landed prerequisite changes Effort.
- **Anything that breaks the operator's own tooling rates high Reach and Impact.** Delivery failures, auth failures and failing scheduled jobs make the whole system hard to use, so score them at the top level on both.
<!-- lesson 2026-12-16: owner ruling: failures of the assistant's own communication, gateway, provider, auth and scheduled jobs rate high Reach and Impact -->
- **A score ranks value, not truth.** Check the premise before building: see [premise-checks.md](premise-checks.md). Cut Confidence to 1 when the premise cannot be checked.
<!-- lesson 2026-12-16: of the first ten lanes launched from a RICE ranking, three found their ticket already fixed or not reproducible, and two duplicated open pull requests -->
- **Work that needs another party costs more Effort.** A ticket that needs a second team, session or reviewer to build, decide or run something beyond the routine review and install handoff takes one step more Effort than the work alone (1 becomes 3, 3 becomes 9, 9 stays 9), because it waits in that party's queue and passes a live gate you do not control. Say in the ticket which party and which step.
<!-- lesson 2026-12-17: owner ruling in a project with a separate operator session: tickets that need the operator rank below work one session can finish -->
- **A method the owner chose wins.** If the owner prefers another scale, store it in the ticket's `notes` and say so in `bl.toml`; do not run two methods side by side.

## Scoring a whole backlog once

When a project adopts bl with unscored tickets: list them (`bl ls --json`), score every open ticket in one pass with the table above, apply with `bl rice`, and record the ranked result (highest first) where the owner can read it. Then `bl check` must be clean.

Older tickets may carry a legacy update line such as `RICE R9 I3 C3 E1 = 81 (WORK)`. `bl rice-backfill` parses the latest one into the field (dry run by default, `--apply` writes).
<!-- lesson 2026-12-16: a rank mixed landed-fix verification items into lane fill, which is why the class exists -->
