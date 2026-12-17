# Quickstart

## 1. Install and initialize

```bash
pipx install git+https://github.com/h6y3/bl
cd your-repo
bl init --prefix ACME
git add bl.toml docs/backlog .gitignore && git commit -m "Add a bl backlog"
```

`bl init` writes `bl.toml`, an empty `docs/backlog/index.jsonl`, a README that explains the format, and an ignore line for the lock file.

## 2. File tickets

Every ticket needs a title, an area, a kind, a severity, a one-line problem and a RICE score.

```bash
bl add --title "Export a report as CSV" --area api --kind feature --severity medium \
       --problem "Customers copy tables by hand" --rice 3,3,3,3 --flow
```

Score each factor 1, 3 or 9. If you are unsure how, read [the RICE guide](../skills/backlog/references/rice.md). A ticket that needs more than one line of context gets a spec file `ACME-NNN-slug.md` in `docs/backlog/`, named by `--spec`.

## 3. Pick the next thing

```bash
bl ls --rank
```

The list shows `WORK` tickets by score; ties go to `flow` tickets, then lower effort, then lower id.

## 4. Keep it honest

```bash
bl groom             # findings: stale tickets, dependencies, pull request references
bl groom --rubric    # a draft label per ticket for a full review
bl check             # every open ticket scored
bl validate          # structure
```

Run `bl check` and `bl validate` in pre-commit or CI so the index never drifts. The rituals are written in [the skill references](../skills/backlog/references).

## 5. Close in the same commit as the fix

```bash
bl close ACME-002 --note "shipped in the export endpoint"
```

## Try the sample

`examples/sample-backlog` holds a small synthetic backlog:

```bash
cd examples/sample-backlog && bl ls --rank && bl groom --rubric
```
