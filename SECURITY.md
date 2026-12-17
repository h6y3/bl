# Security

bl reads and writes plain files in your repository and runs, at most, the `after_write` command you put in `bl.toml`. It makes no network calls except `bl groom --check-prs` and `bl doctor --latest`, which call the `gh` CLI you already have.

Report a vulnerability by opening a private security advisory on the GitHub repository (Security tab, "Report a vulnerability"). Please do not open a public issue for one. Expect a first reply within a week.

Treat `bl.toml` like code: its `after_write` hook runs with your permissions, so review changes to it in pull requests.
