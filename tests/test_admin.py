import json
import re
import shutil
import subprocess
import unittest

from helpers import Project

LEGACY = {"id": "ZED-001", "title": "t", "area": "a", "kind": "bug", "severity": "low", "status": "open",
          "created": "2026-01-01", "source": "s", "problem": "p",
          "update": "2026-01-02 RICE R9 I3 C3 E1 = 81 (WORK)"}


class Init(Project):
    def test_init_writes_config_index_readme_and_gitignore(self) -> None:
        self.assertTrue((self.root / "bl.toml").exists())
        self.assertTrue((self.root / "docs/backlog/README.md").exists())
        self.assertIn("docs/backlog/index.jsonl.lock", (self.root / ".gitignore").read_text())
        self.bl("init", ok=False)

    def test_doctor_passes_on_a_fresh_project(self) -> None:
        self.assertIn("ok", self.bl("doctor").stdout)


class Migrate(Project):
    def test_legacy_project_without_config_migrates(self) -> None:
        (self.root / "bl.toml").unlink()
        self.index.write_text(json.dumps(LEGACY) + "\n")
        self.bl("check", ok=False)
        dry = self.bl("migrate")
        self.assertIn("dry run", dry.stdout)
        self.assertFalse((self.root / "bl.toml").exists())
        self.bl("migrate", "--apply")
        self.assertIn('prefix = "ZED"', (self.root / "bl.toml").read_text())
        rice = self.rows()[0]["rice"]
        assert isinstance(rice, dict)
        self.assertEqual(rice["score"], 81)
        self.bl("check")
        self.assertIn("already current", self.bl("migrate").stdout)

    def test_a_newer_schema_is_refused(self) -> None:
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text().replace("schema = 1", "schema = 99"))
        p = self.bl("ls", ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("upgrade bl", p.stderr)

    def test_doctor_enforces_a_required_version(self) -> None:
        cfg = self.root / "bl.toml"
        cfg.write_text(re.sub(r'# require = ".*"', 'require = ">=99.0.0"', cfg.read_text()))
        self.assertIn("requires", self.bl("doctor", ok=False).stderr)


class Groom(Project):
    def test_groom_reports_dependencies_and_labels(self) -> None:
        a = self.add("first")
        b = self.add("second", depends=a)
        c = self.add("third", depends="ACME-404")
        out = self.bl("groom").stdout
        self.assertIn(f"waits on open: {a}", out)
        self.assertIn("ACME-404 does not exist", out)
        rubric = self.bl("groom", "--rubric").stdout
        self.assertRegex(rubric, rf"{a}\s+STARTABLE_NOW")
        self.assertRegex(rubric, rf"{b}\s+BLOCKED_BY_DEPENDENCY")
        self.bl("close", a)
        self.assertIn("every dependency is closed", self.bl("groom").stdout)
        self.assertEqual(c, "ACME-003")

    def test_groom_flags_pr_references_and_staleness(self) -> None:
        a = self.add()
        rows = self.rows()
        rows[0]["created"] = "2020-01-01"
        rows[0]["update"] = "2020-01-02 waiting on #123"
        self.index.write_text(json.dumps(rows[0]) + "\n")
        out = self.bl("groom").stdout
        self.assertIn("mentions PR #123", out)
        self.assertIn("untouched for", out)
        self.assertEqual(a, "ACME-001")

    def test_held_and_verify_classes_label_themselves(self) -> None:
        self.add("held", cls="HELD")
        self.add("verify", cls="VERIFY")
        out = self.bl("groom", "--rubric").stdout
        self.assertIn("BLOCKED_ON_GATE", out)
        self.assertIn("VERIFY", out)

    def commit(self, message: str, path: str = "code.txt") -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(message)
        git = ["git", "-c", "user.name=t", "-c", "user.email=none"]
        subprocess.run([*git, "add", path], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", message], cwd=self.root, check=True)

    def test_groom_flags_open_ticket_whose_id_is_in_a_commit_subject_or_body(self) -> None:
        a = self.add("landed by subject")
        b = self.add("landed by body")
        c = self.add("never mentioned")
        self.commit(f"Fix the parser ({a})")
        self.commit(f"Tidy up\n\nCloses {b} for good.", "other.txt")
        out = self.bl("groom").stdout
        self.assertIn("landed in commit", out)
        self.assertEqual(out.count("landed in commit"), 2)
        self.assertNotRegex(out, rf"{c}\s")
        self.assertRegex(self.bl("groom", "--rubric").stdout, rf"{a}\s+VERIFY")
        self.assertRegex(self.bl("groom", "--rubric").stdout, rf"{c}\s+STARTABLE_NOW")

    def test_landed_match_uses_word_boundaries(self) -> None:
        short = self.add("short id")  # ACME-001
        for _ in range(11):
            self.add("filler")
        self.commit("Fix ACME-0010 and myACME-001 and ACME-0011x")
        self.assertNotIn("landed in commit", self.bl("groom").stdout)
        self.assertEqual(short, "ACME-001")
        self.commit("Fix ACME-001.", "again.txt")
        out = self.bl("groom").stdout
        self.assertEqual(out.count("landed in commit"), 1)

    def test_landed_ignores_commits_that_only_touch_the_backlog(self) -> None:
        a = self.add()
        self.commit(f"backlog: add {a}", "docs/backlog/notes.md")
        self.assertNotIn("landed in commit", self.bl("groom").stdout)

    def test_landed_ignores_closed_tickets(self) -> None:
        a = self.add()
        self.commit(f"Fix {a}")
        self.bl("close", a)
        self.assertNotIn("landed in commit", self.bl("groom").stdout)

    def test_landed_check_skips_quietly_without_a_repository_or_git(self) -> None:
        a = self.add()
        self.commit(f"Fix {a}")
        out = self.bl("groom", env={"PATH": ""}).stdout
        self.assertNotIn("landed in commit", out)
        shutil.rmtree(self.root / ".git")
        p = self.bl("groom", env={"GIT_CEILING_DIRECTORIES": str(self.root.parent)})
        self.assertNotIn("landed in commit", p.stdout)
        self.assertEqual(p.stderr, "")

    def test_landed_scan_is_capped_and_can_be_turned_off(self) -> None:
        a = self.add()
        self.commit(f"Fix {a}")
        self.commit("Unrelated one", "b.txt")
        self.commit("Unrelated two", "c.txt")
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + "\n[groom]\nlanded_commits = 2\n")
        self.assertNotIn("landed in commit", self.bl("groom").stdout)
        cfg.write_text(cfg.read_text().replace("landed_commits = 2", "landed_commits = 3"))
        self.assertIn("landed in commit", self.bl("groom").stdout)
        cfg.write_text(cfg.read_text().replace("landed_commits = 3", "landed_commits = 0"))
        self.assertNotIn("landed in commit", self.bl("groom").stdout)

    def test_epic_nobody_cites_needs_decomposing(self) -> None:
        e = self.add("big", kind="epic", rice="3,3,3,3")
        self.assertIn("NEEDS_DECOMPOSE", self.bl("groom", "--rubric").stdout)
        self.assertEqual(e, "ACME-001")


if __name__ == "__main__":
    unittest.main()
