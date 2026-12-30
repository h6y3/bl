import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import SRC, Project


class Safety(Project):
    def test_symlinked_index_keeps_its_target(self) -> None:
        real = self.root / "real.jsonl"
        real.write_text("")
        self.index.unlink()
        self.index.symlink_to(real)
        self.add()
        self.assertTrue(self.index.is_symlink())
        self.assertIn("ACME-001", real.read_text())

    def test_no_temp_file_is_left_behind(self) -> None:
        self.add()
        self.assertEqual([p.name for p in self.index.parent.glob("*.tmp.*")], [])

    def test_utf8_survives_any_locale(self) -> None:
        self.add("Café ☃ title")
        p = self.bl("show", "ACME-001", env={"LC_ALL": "C", "PYTHONIOENCODING": "utf-8"})
        self.assertIn("Café", p.stdout)
        self.assertIn("Café", self.index.read_bytes().decode("utf-8"))

    def test_archive_refuses_a_newer_row_after_a_half_finished_reopen(self) -> None:
        a = self.add("one")
        self.bl("close", a, "--note", "first fix")
        self.bl("archive")
        archive = self.index.parent / "index.archive.jsonl"
        stale = archive.read_text()
        self.bl("reopen", a)
        archive.write_text(stale)  # reopen wrote the index and died before the archive
        self.bl("close", a, "--note", "second fix")
        index = self.index.read_text()
        err = self.bl("archive", ok=False).stderr
        self.assertIn(a, err)
        self.assertEqual(self.index.read_text(), index)
        self.assertEqual(archive.read_text(), stale)

    def test_archive_refusal_names_only_the_ids_that_differ(self) -> None:
        a, b = self.add("one"), self.add("two")
        self.bl("close", a)
        self.bl("close", b)
        rows = self.rows()
        archive = self.index.parent / "index.archive.jsonl"
        archive.write_text(json.dumps({**rows[0], "title": "another"}) + "\n" + json.dumps(rows[1]) + "\n")
        err = self.bl("archive", ok=False).stderr
        self.assertIn(a, err)
        self.assertNotIn(b, err)

    def test_archive_rerun_does_not_duplicate_rows(self) -> None:
        a = self.add()
        self.bl("close", a)
        archive = self.index.parent / "index.archive.jsonl"
        row = self.rows()[0]
        archive.write_text(json.dumps(row) + "\n")  # a crash left the archive written, index untouched
        self.bl("archive")
        self.assertEqual(len(archive.read_text().splitlines()), 1)

    def test_missing_index_is_an_error_for_reads(self) -> None:
        self.index.unlink()
        for cmd in ("stats", "check", "validate", "ls"):
            p = self.bl(cmd, ok=False)
            self.assertIn("does not exist", p.stderr, cmd)

    def test_malformed_rows_fail_cleanly(self) -> None:
        self.index.write_text('[1, 2]\n{"title": "no id"}\n')
        for cmd in ("validate", "ls", "next-id"):
            p = self.bl(cmd, ok=False)
            self.assertNotIn("Traceback", p.stderr, cmd)


class Config(Project):
    def setUp(self) -> None:
        super().setUp()
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[[close.require]]\nfield = "marketing"\nkinds = ["feature"]\nhelp = "why"\n')

    def test_scratch_index_inside_the_project_finds_bl_toml_from_elsewhere(self) -> None:
        f = self.add("feat", kind="feature")
        other = self.root.parent
        p = subprocess.run([sys.executable, "-m", "bl", "close", f], cwd=other, capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": SRC, "BL_INDEX": str(self.index), "BL_PREFIX": "ACME"})
        self.assertNotEqual(p.returncode, 0, "the close gate vanished")
        self.assertIn("--marketing", p.stderr)

    def test_missing_bl_config_is_an_error(self) -> None:
        p = self.bl("ls", ok=False, env={"BL_CONFIG": str(self.root / "nope.toml")})
        self.assertIn("nope.toml", p.stderr)

    def test_reserved_close_field_names_are_refused(self) -> None:
        cfg = self.root / "bl.toml"
        for name in ("note", "status", "id", "update"):
            cfg.write_text(cfg.read_text().split("[[close.require]]")[0] + f'[[close.require]]\nfield = "{name}"\nkinds = ["bug"]\n')
            p = self.bl("ls", ok=False)
            self.assertIn("reserved", p.stderr, name)

    def test_epic_exemption_is_off_unless_configured_and_groom_has_its_own_key(self) -> None:
        e = self.add("big", kind="epic")
        self.bl("rice", e, "3", "3", "3", "3")  # scored, so check passes either way
        self.bl("add", "--title", "u", "--area", "a", "--kind", "epic", "--severity", "low", "--problem", "p",
                "--rice-later")
        self.bl("check", ok=False)  # default: no kind is exempt
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[check]\nexempt_kinds = ["epic"]\n')
        self.bl("check")
        self.assertIn("NEEDS_DECOMPOSE", self.bl("groom", "--rubric").stdout)
        cfg.write_text(cfg.read_text() + '\n[groom]\nepic_kinds = []\n')
        self.assertNotIn("NEEDS_DECOMPOSE", self.bl("groom", "--rubric").stdout)

    def test_extra_fields_are_editable(self) -> None:
        a = self.add()
        self.bl("edit", a, "--set", "size=M", ok=False)
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[fields]\nextra = ["size", "next_step"]\n')
        self.bl("edit", a, "--set", "size=M", "--set", "next_step=reproduce")
        row = self.rows()[0]
        self.assertEqual((row["size"], row["next_step"]), ("M", "reproduce"))


class Hooks(Project):
    def setUp(self) -> None:
        super().setUp()
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[hooks]\nafter_write = "echo $BL_EVENT >> hook.log"\n')

    def test_hook_does_not_fire_for_a_scratch_index(self) -> None:
        self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low", "--problem", "p",
                "--rice", "3,3,3,3", env={"BL_INDEX": str(self.root / "scratch.jsonl")})
        self.assertFalse((self.root / "hook.log").exists())

    def test_a_failing_hook_fails_the_command(self) -> None:
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text().replace("echo $BL_EVENT >> hook.log", "exit 7"))
        p = self.bl("add", "--title", "t", "--area", "a", "--kind", "bug", "--severity", "low", "--problem", "p",
                    "--rice", "3,3,3,3", ok=False)
        self.assertEqual(p.returncode, 3)
        self.assertEqual(len(self.rows()), 1)  # the write happened


class Migrate(Project):
    def test_migrate_adds_the_lock_ignore_line_and_warns_about_the_close_gate(self) -> None:
        (self.root / "bl.toml").unlink()
        (self.root / ".gitignore").unlink()
        p = self.bl("migrate", "--apply")
        self.assertIn("index.jsonl.lock", (self.root / ".gitignore").read_text())
        self.assertIn("[[close.require]]", p.stdout)


class Groom(Project):
    def test_own_id_is_not_a_citation_and_priority_hash_is_not_a_pr(self) -> None:
        e = self.add("big", kind="epic")
        rows = self.rows()
        rows[0]["update"] = f"2026-12-01 {e} mentions itself; this is #1 priority"
        self.index.write_text(json.dumps(rows[0]) + "\n")
        cfg = self.root / "bl.toml"
        cfg.write_text(cfg.read_text() + '\n[check]\nexempt_kinds = ["epic"]\n')
        out = self.bl("groom").stdout
        self.assertIn("needs decomposing", out)
        self.assertNotIn("mentions PR", out)


class Docs(unittest.TestCase):
    def test_docs_pointers_exist(self) -> None:
        root = Path(SRC).parent
        for rel in ("src/bl/admin.py", "src/bl/groom.py"):
            text = (root / rel).read_text()
            for ref in ("docs/config.md", "docs/grooming.md"):
                self.assertNotIn(ref, text, f"{rel} points at a file that does not exist")


if __name__ == "__main__":
    unittest.main()
