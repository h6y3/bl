# Design notes

- **JSONL in the repo.** Status changes with the code in one commit, `git blame` explains every change, offline work just works, and an agent can read and grep it without an API. The cost is that two branches can each add the same id, so `bl validate` catches duplicates and the second merge renumbers.
- **One writer for the shared index.** A person or an operator owns main; branches propose. See [agent lane rules](../skills/backlog/references/agent-lanes.md).
- **RICE on a base of three.** Ten point scales invite false precision. Three levels make you pick a side, and the divisor on Effort keeps cheap wins visible.
- **Scores rank value, not truth.** The class and the premise check exist because a top-ranked ticket can already be fixed. The tool refuses scores outside the levels; the rituals handle the rest.
- **Checks over prose.** When a rule can be a refusal (a score outside 1, 3, 9; a close missing a configured field; a reused archived id), it is one.
- **Extensions are configuration.** The first deployment had one project's rules compiled in. They are `bl.toml` entries now (`[[close.require]]`, `[hooks]`), so no project's rules live in the core.
- **Schema versions.** `schema` in `bl.toml` lets future formats migrate with a command instead of hand edits; a bl that does not know the schema refuses to write.
- **No dependencies.** The whole tool is `import`s from the standard library, so it installs anywhere Python 3.11 does.
