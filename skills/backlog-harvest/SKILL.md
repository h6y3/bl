---
name: backlog-harvest
description: Use when asked to harvest backlog lessons, contribute what a project learned about tickets, RICE scoring, grooming or backlog review back to the bl repository, or to add a command or flag to bl. Reads a project's lessons, keeps the general ones, rewrites them for any project and proposes them to the bl repo as a versioned pull request.
---

# Harvest lessons into bl

Projects that use bl learn things: a check that would have caught a mistake, a groom step that found hidden work, a command the CLI lacked. This skill folds the general ones back into the bl repository so every project starts with them.

## Before you start

1. Find a clone of the bl repo (`gh repo clone h6y3/bl` into your projects folder if you have none) and make a branch from an up to date `main`: `git fetch && git switch -c harvest/<project>-<date> origin/main`. Never write into the installed plugin's cache folder; the next update replaces it.
2. The clone must have no uncommitted changes. Pull first; if it cannot fast-forward, stop.
3. Read the repository's `CHANGELOG.md` top entries and open pull requests so you do not collide with another contributor.

## Sources

Read only: the project's lessons inbox (if any), the operator's feedback memories about backlog handling, and the closed tickets and incident notes that taught something. Never copy a source file whole.

## Steps

1. **Classify each lesson** as general (it would hold in a project with other tools and people), project-specific (stays in the project's own briefs) or already covered (compare against `skills/backlog/references/` and `docs/` first; if the repo says it more weakly, strengthen the existing line instead of adding a second one).
2. **Prefer a check to prose.** If a mistake could be refused by a command (a launch on a ticket with an open pull request, a close missing a decision, a score outside the levels), put the check in `src/bl/` with a test, not only in a reference. A rule that lives only in a reference is read after the mistake.
3. **Write general lessons** into the right file, rewritten for any project: no project names, people, paths, ticket ids or hostnames; turn measured numbers into dated examples, never defaults.
4. **Add a provenance line** next to each rule: `<!-- lesson <YYYY-MM-DD>: <one-line source, no names> -->`. The date is the date of the lesson.
5. **Bump the version** (minor for a rule, command or template; patch for wording or a bug) in `src/bl/__init__.py`, `.claude-plugin/plugin.json` and the plugin entry in `.claude-plugin/marketplace.json`, with a `CHANGELOG.md` entry at the top: `## <version> (<YYYY-MM-DD>)` and one line per change saying what and why. Choose the number from the remote: fetch first and go above the remote's version.
6. **Run the full suite** and read the result: `python3 -m unittest discover -s tests` and `uv run --with mypy mypy src`. Gate the commit on the suite's own exit status, never on a pipeline that ends in `tail` or `grep`.
7. **Commit** by naming files, with a message that says what the lesson was and why it matters. Do not add attribution lines.
8. **Push the branch and open a pull request.** Merges to `main` are fast-forward only. When the remote moved while you worked, fetch, rebase, renumber above its version (changelog heading, `__init__.py`, both plugin files), rerun the suite and push again. A conflict in a version file is mechanical; a conflict in a reference is not, so read it.
9. **After the release is tagged**, update your install (`claude plugin marketplace update bl`, `claude plugin update backlog@bl`, and `pipx upgrade bl-backlog` if you installed the CLI that way) and run `bl doctor --latest`.

## What never crosses over

Secrets of any kind; personal identifiers (names, emails, hostnames, home paths); real ticket content or session transcripts; project facts presented as defaults. If unsure whether a line identifies something, leave it out and list it in your report.

## Report

A few lines: the new version, how many lessons were general, project-specific and already covered, the files changed, the test result, the pull request link. List anything left out on purpose.
