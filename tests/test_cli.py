import json
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

from helpers import SRC, Project


class AddAndRank(Project):
    def test_add_requires_rice(self) -> None:
        p = self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low",
                    "--problem", "p", ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("--rice", p.stderr)

    def test_rice_later_is_flagged_by_check(self) -> None:
        self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low",
                "--problem", "p", "--rice-later")
        p = self.bl("check", ok=False)
        self.assertIn("ACME-001", p.stderr)
        self.assertIn("no RICE score", p.stderr)

    def test_rank_orders_by_score_then_flow_then_effort_and_lists_work_only(self) -> None:
        low = self.add("low", "1,1,1,1")
        top = self.add("top", "9,9,3,1")
        held = self.add("held", "9,9,9,1", cls="HELD")
        out = self.bl("ls", "--rank").stdout
        self.assertLess(out.index(top), out.index(low))
        self.assertNotIn(held, out)
        self.assertIn(held, self.bl("ls", "--rank", "--all-classes").stdout)

    def test_flow_breaks_a_score_tie(self) -> None:
        a = self.add("plain", "3,3,3,3")
        self.bl("add", "--title", "flowy", "--area", "a", "--kind", "bug", "--severity", "medium",
                "--problem", "p", "--rice", "3,3,3,3", "--flow")
        lines = [ln for ln in self.bl("ls", "--rank").stdout.splitlines() if ln.startswith("ACME-")]
        self.assertTrue(lines[0].startswith("ACME-002"), lines)
        self.assertEqual(a, "ACME-001")

    def test_ids_are_never_reused_after_archive(self) -> None:
        a = self.add("one")
        self.bl("close", a)
        self.bl("archive")
        self.assertEqual(self.add("two"), "ACME-002")


class EditAndLifecycle(Project):
    def test_edit_protects_lifecycle_fields(self) -> None:
        a = self.add()
        p = self.bl("edit", a, "--set", "status=done", ok=False)
        self.assertIn("close/reopen", p.stderr)

    def test_edit_sets_appends_and_clears(self) -> None:
        a = self.add(fix="old")
        self.bl("edit", a, "--set", "severity=high", "--append-update", "regraded", "--clear", "fix")
        row = self.rows()[0]
        self.assertEqual(row["severity"], "high")
        self.assertNotIn("fix", row)
        self.assertIn("regraded", str(row["update"]))

    def test_close_and_reopen(self) -> None:
        a = self.add()
        self.bl("close", a, "--note", "shipped")
        row = self.rows()[0]
        self.assertEqual(row["status"], "done")
        self.assertIn("closed", row)
        self.bl("reopen", a)
        self.assertNotIn("closed", self.rows()[0])

    def test_rice_command_keeps_class_and_logs_a_line(self) -> None:
        a = self.add(cls="VERIFY")
        self.bl("rice", a, "9", "3", "3", "1")
        rc = self.rows()[0]["rice"]
        assert isinstance(rc, dict)
        self.assertEqual(rc["class"], "VERIFY")
        self.assertEqual(rc["score"], 81)
        self.assertIn("RICE R9 I3 C3 E1 = 81 (VERIFY)", str(self.rows()[0]["update"]))

    def test_class_command_needs_a_score(self) -> None:
        self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low",
                "--problem", "p", "--rice-later")
        self.bl("class", "ACME-001", "HELD", ok=False)


class Validate(Project):
    def test_validate_flags_duplicates_missing_spec_and_done_without_closed(self) -> None:
        a = self.add(spec="ACME-001-x.md")
        rows = self.rows()
        rows.append({**rows[0], "status": "done"})
        self.index.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        p = self.bl("validate", ok=False)
        self.assertIn("duplicate id", p.stderr)
        self.assertIn("spec file", p.stderr)
        self.assertIn("no 'closed'", p.stderr)
        self.assertEqual(a, "ACME-001")

    def test_validate_flags_malformed_and_future_blocker_stamps(self) -> None:
        bad = self.add("bad stamp")
        self.bl("edit", bad, "--set", "blocked_on=owner", "--set", "blocked_checked=yesterday")
        future = self.add("future stamp")
        self.bl("edit", future, "--set", "blocked_on=owner", "--set", "blocked_checked=2099-01-01T00:00")
        p = self.bl("validate", ok=False)
        self.assertIn("blocked_checked must be a YYYY-MM-DDTHH:MM stamp", p.stderr)
        self.assertIn("blocked_checked is in the future", p.stderr)

    def test_validate_flags_a_check_stamp_without_a_blocker(self) -> None:
        a = self.add()
        self.bl("edit", a, "--set", "blocked_checked=2026-01-01T00:00")
        self.assertIn("blocked_checked is set without blocked_on", self.bl("validate", ok=False).stderr)

    def test_validate_flags_an_id_that_is_archived(self) -> None:
        a = self.add()
        self.bl("close", a)
        self.bl("archive")
        row = {"id": a, "title": "t", "area": "a", "kind": "bug", "severity": "low", "status": "open",
               "created": "2026-01-01", "source": "s", "problem": "p"}
        self.index.write_text(json.dumps(row) + "\n")
        self.assertIn("archive", self.bl("validate", ok=False).stderr)


class CloseRules(Project):
    def setUp(self) -> None:
        super().setUp()
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[[close.require]]\nfield = "marketing"\n'
                       'kinds = ["feature"]\nhelp = "say none: why, or the ticket"\n')

    def test_configured_kinds_need_the_flag(self) -> None:
        f = self.add("feat", kind="feature")
        p = self.bl("close", f, ok=False)
        self.assertIn("--marketing", p.stderr)
        self.assertIn("none: why", p.stderr)
        self.bl("close", f, "--marketing", "none: invisible")
        self.assertEqual(self.rows()[0]["marketing"], "none: invisible")

    def test_other_kinds_close_without_it(self) -> None:
        self.bl("close", self.add("bugfix", kind="bug"))


class Concurrency(Project):
    def test_parallel_adds_get_distinct_ids(self) -> None:
        def one(n: int) -> str:
            return self.add(f"t{n}")

        with ThreadPoolExecutor(8) as ex:
            ids = list(ex.map(one, range(16)))
        self.assertEqual(len(set(ids)), 16)
        self.assertEqual(self.bl("validate").returncode, 0)


class Hooks(Project):
    def test_after_write_hook_runs_with_event_and_id(self) -> None:
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[hooks]\nafter_write = "echo $BL_EVENT $BL_ID >> hook.log"\n')
        self.add()
        self.assertEqual((self.root / "hook.log").read_text().strip(), "add ACME-001")


class Environment(Project):
    def test_bl_index_override_points_elsewhere(self) -> None:
        scratch = self.root / "scratch.jsonl"
        self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low", "--problem", "p",
                "--rice", "3,3,3,3", env={"BL_INDEX": str(scratch)})
        self.assertTrue(scratch.exists())
        self.assertEqual(self.index.read_text(), "")

    def test_runs_from_a_subdirectory(self) -> None:
        self.add()
        sub = self.root / "deep" / "er"
        sub.mkdir(parents=True)
        p = subprocess.run([sys.executable, "-m", "bl", "ls"], cwd=sub, capture_output=True, text=True,
                           env={"PYTHONPATH": SRC, "PATH": "/usr/bin:/bin"})
        self.assertIn("ACME-001", p.stdout)


if __name__ == "__main__":
    unittest.main()
