# Backlog review and roadmap

Trigger: the owner says "run the backlog review" (or "re-plan the roadmap"), a feature merges, a lane idles, or you are picking the next thing. Run the whole routine without asking for the steps again.

## 1. Audit every open ticket against reality

Read the index (`bl ls`, `bl show`) and cross-check the code, recent commits and what shipped. Give each open ticket one row and one label from the rubric:

| label | meaning |
|-------|---------|
| `STARTABLE_NOW` | a lane can begin; its premise holds |
| `NEEDS_DECOMPOSE` | an epic with no concrete next child |
| `BLOCKED_ON_<gate>` | name the gate and who holds it |
| `BLOCKED_BY_DEPENDENCY` | check each dependency is real and still open |
| `STALE_OR_DONE` | the work shipped or no longer matters |
| `DUPLICATE` | another ticket carries it |

`bl groom --rubric` prints a draft label per ticket. Treat it as a draft. Be skeptical: a row that says it waits whose gate is a stale dependency, a passed date or an answered question is startable.

Also flag scope creep (a ticket grown past its line), backwards or dangling `depends_on`, and meaningful gaps (real work nobody filed).

## 2. File the gaps

`bl add` each one, with a spec file when a cold session could not act from one line. You decide what is one ticket and what is several.

## 3. Clean and link

Fix stale `update` notes, remove duplicates, set or clear `depends_on` edges, and turn every relative date into an absolute one. Use `bl edit` for all of it.

## 4. Re-plan

Cluster the open set by shared code surface (the rework trap is the same files reopened by unrelated-sounding tickets), name the enablers that unblock each cluster, and sequence the work so each surface is opened once.

## 5. Present the roadmap

A clusters table (ticket to state), then a clear recommendation for the next pick with the reasoning, then the main alternatives. Lead with the recommendation, not a list of options.

## 6. Guardrails

Drive every change through `bl`. End with `bl validate` and `bl check` clean. Commit the reconciliation as its own change with the why in the message.

Keep it honest: surface contradictions and stale assumptions instead of smoothing them over. The output is a decision the owner can act on in one read, not an exhaustive survey.

## A cap that counts waiting tickets can be gamed

If the project caps open work, count tickets whose wait state is missing, whose event time has passed without a recorded check, or whose review deadline has passed. Pushing a due date out must not clear a breach: keep the original date. List every exclusion with its reason in the gate's output; an exclusion list that quietly edits the count is itself a defect.
<!-- lesson 2026-12-11: a backlog cap counted tickets waiting on scheduled events and was gamed by exclusions -->
