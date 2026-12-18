# Changelog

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
