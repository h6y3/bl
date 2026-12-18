# Migrating from a copied `scripts/bl`

Projects that copied the older single-file `scripts/bl` can move to this package without touching their tickets.

1. Install bl (`pipx install git+https://github.com/h6y3/bl`) and check `bl --version`.
2. Dry run: `bl migrate`. It prints the prefix it inferred from your ids, how many legacy `RICE R9 I3 C3 E1 = 81 (WORK)` update lines it would parse into the `rice` field, and writes nothing.
3. Apply: `bl migrate --apply`. It writes `bl.toml` (schema 1) and the parsed scores.
4. Port any project-specific behavior the old script carried into `bl.toml`. A close that required a decision becomes:

   ```toml
   [[close.require]]
   field = "marketing"
   kinds = ["feature", "improvement", "ux"]
   help = "none: why, or the ticket that updates the public pages"
   ```

5. Replace `scripts/bl` with a three-line wrapper so existing hooks and docs keep working while you update them:

   ```sh
   #!/bin/sh
   exec bl "$@"
   ```

6. Two behavior notes: spec paths now resolve against the folder holding `bl.toml` (the old script used its own folder), and `[check] exempt_kinds` defaults to none, as the old template did; add `exempt_kinds = ["epic"]` if your copy exempted epics.
7. Run `bl doctor`, `bl check` and `bl validate`. Pin the minimum version in `bl.toml` with `require = ">=0.1.0"` and have CI install the same version.

The read commands print byte-identical output to the single-file script it replaces; the index is rewritten in the same key order.
