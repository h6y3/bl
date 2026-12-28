"""Behavior of the original single-file scripts/bl, kept as a compatibility suite."""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")
BLCMD = [sys.executable, "-m", "bl"]

ADD_ARGS = ["add", "--title", "T", "--area", "core", "--kind", "bug",
            "--severity", "low", "--problem", "p", "--rice", "3,3,3,3"]


class LegacyBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.index = Path(self.tmp.name) / "index.jsonl"

    def env(self, **extra):
        env = dict(os.environ, BL_INDEX=str(self.index), PYTHONPATH=SRC)
        env.pop("BL_PREFIX", None)
        env.update(extra)
        return env

    def bl(self, *args, **extra):
        return subprocess.run([*BLCMD, *args], env=self.env(**extra),
                              capture_output=True, text=True)

    def test_add_close_validate(self):
        added = self.bl(*ADD_ARGS)
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertIn("BL-001", added.stdout)
        self.assertEqual(self.bl("next-id").stdout.strip(), "BL-002")
        closed = self.bl("close", "BL-001", "--note", "shipped")
        self.assertEqual(closed.returncode, 0, closed.stderr)
        row = json.loads(self.index.read_text().splitlines()[0])
        self.assertEqual(row["status"], "done")
        self.assertIn("closed", row)
        self.assertIn("shipped", row["update"])
        self.assertEqual(list(row)[:6], ["id", "title", "area", "kind", "severity", "status"])
        valid = self.bl("validate")
        self.assertEqual(valid.returncode, 0, valid.stderr)

    def test_prefix_env(self):
        added = self.bl(*ADD_ARGS, BL_PREFIX="EX")
        self.assertIn("EX-001", added.stdout)
        self.assertEqual(self.bl("validate", BL_PREFIX="EX").returncode, 0)
        self.assertNotEqual(self.bl("validate").returncode, 0)

    def test_parallel_adds_unique_ids(self):
        script = ("import subprocess,sys\n"
                  "for _ in range(10):\n"
                  f"    subprocess.run([sys.executable, '-m', 'bl'] + {ADD_ARGS!r}, check=True, capture_output=True)\n")
        procs = [subprocess.Popen([sys.executable, "-c", script], env=self.env()) for _ in range(2)]
        for proc in procs:
            self.assertEqual(proc.wait(timeout=60), 0)
        ids = [json.loads(line)["id"] for line in self.index.read_text().splitlines()]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)
        self.assertEqual(self.bl("validate").returncode, 0)

    def test_writer_waits_for_the_index_lock(self):
        with open(f"{self.index}.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            proc = subprocess.Popen([*BLCMD, *ADD_ARGS], env=self.env(),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(0.4)
            self.assertIsNone(proc.poll(), "add ran while another writer held the lock")
            fcntl.flock(lock, fcntl.LOCK_UN)
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertIn("BL-001", out)

    def test_bad_prefix_is_rejected(self):
        for bad in ("bl", "1X", "A-B", "A B"):
            result = self.bl("next-id", BL_PREFIX=bad)
            self.assertEqual(result.returncode, 1, bad)
            self.assertIn("BL_PREFIX", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_validate_flags_duplicate(self):
        self.bl(*ADD_ARGS)
        line = self.index.read_text().splitlines()[0]
        self.index.write_text(line + "\n" + line + "\n")
        result = self.bl("validate")
        self.assertEqual(result.returncode, 1)
        self.assertIn("duplicate id", result.stderr)


BASE = ["add", "--title", "T", "--area", "core", "--kind", "bug",
        "--severity", "low", "--problem", "p"]
LEGACY = {"id": "BL-001", "title": "t", "area": "a", "kind": "bug", "severity": "low",
          "status": "open", "created": "2026-01-01", "source": "s", "problem": "p"}


class BlRiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.index = Path(self.tmp.name) / "index.jsonl"

    def bl(self, *args):
        env = dict(os.environ, BL_INDEX=str(self.index), PYTHONPATH=SRC)
        env.pop("BL_PREFIX", None)
        return subprocess.run([*BLCMD, *args], env=env,
                              capture_output=True, text=True)

    def rows(self):
        return [json.loads(x) for x in self.index.read_text().splitlines()]

    def add(self, rice="3,3,3,3", *extra):
        r = self.bl(*BASE, "--rice", rice, *extra)
        self.assertEqual(r.returncode, 0, r.stderr)

    def write(self, *rows):
        self.index.write_text("".join(json.dumps(r) + "\n" for r in rows))

    def test_add_requires_rice(self):
        r = self.bl(*BASE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--rice", r.stderr)
        self.assertIn("1, 3 or 9", r.stderr)
        self.assertFalse(self.index.exists())

    def test_add_stores_rice_with_score(self):
        self.add("9,3,3,1")
        self.assertEqual(self.rows()[0]["rice"], {"r": 9, "i": 3, "c": 3, "e": 1, "score": 81, "class": "WORK"})
        self.add("3,3,1,9")
        self.assertEqual(self.rows()[1]["rice"]["score"], 1)
        self.add("1,3,1,9")
        self.assertEqual(self.rows()[2]["rice"]["score"], 0.3)

    def test_add_rejects_bad_values(self):
        for bad in ("2,3,3,3", "3,3,3", "3,3,3,3,3", "a,3,3,3", "0,3,3,3", "10,3,3,3"):
            r = self.bl(*BASE, "--rice", bad)
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("1, 3 or 9", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(self.index.exists())

    def test_rice_later_records_null_and_is_flagged(self):
        r = self.bl(*BASE, "--rice-later")
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.rows()[0]
        self.assertIsNone(row["rice"])
        self.assertIn("RICE pending", row["update"])
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("BL-001", c.stderr)

    def test_rice_and_rice_later_conflict(self):
        r = self.bl(*BASE, "--rice", "3,3,3,3", "--rice-later")
        self.assertEqual(r.returncode, 2)

    def test_rice_command_sets_and_replaces(self):
        self.add("3,3,3,3")
        r = self.bl("rice", "BL-001", "9", "9", "3", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.rows()[0]
        self.assertEqual(row["rice"], {"r": 9, "i": 9, "c": 3, "e": 3, "score": 81, "class": "WORK"})
        self.assertRegex(row["update"], r"\d{4}-\d\d-\d\d RICE R9 I9 C3 E3 = 81")
        bad = self.bl("rice", "BL-001", "9", "9", "3", "4")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(self.rows()[0]["rice"]["score"], 81)

    def test_edit_set_rice(self):
        self.add()
        r = self.bl("edit", "BL-001", "--set", "rice=1,1,1,1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.rows()[0]["rice"]["score"], 1)
        bad = self.bl("edit", "BL-001", "--set", "rice=2,1,1,1")
        self.assertEqual(bad.returncode, 2)

    def test_flow_flag_and_edit(self):
        self.add("3,3,3,3", "--flow")
        self.assertIs(self.rows()[0]["flow"], True)
        self.add()
        self.assertNotIn("flow", self.rows()[1])
        self.bl("edit", "BL-002", "--set", "flow=true")
        self.assertIs(self.rows()[1]["flow"], True)
        self.bl("edit", "BL-002", "--set", "flow=false")
        self.assertIs(self.rows()[1]["flow"], False)
        self.assertEqual(self.bl("edit", "BL-002", "--set", "flow=maybe").returncode, 1)

    def test_ls_rank_order(self):
        self.add("3,3,3,3")                  # BL-001 score 9
        self.add("9,3,3,3")                  # BL-002 score 27, e3
        self.add("3,3,3,1")                  # BL-003 score 27, e1
        self.add("9,3,3,3", "--flow")        # BL-004 score 27, flow first
        self.bl(*BASE, "--rice-later")       # BL-005 unscored
        self.add("9,9,9,9")                  # BL-006 score 81
        out = self.bl("ls", "--rank", "--json")
        ids = [o["id"] for o in json.loads(out.stdout)]
        self.assertEqual(ids, ["BL-006", "BL-004", "BL-003", "BL-002", "BL-001", "BL-005"])
        text = self.bl("ls", "--rank").stdout
        self.assertLess(text.index("BL-006"), text.index("BL-005"))

    def test_ls_orders_by_rice_and_by_severity_on_request(self):
        self.add("3,3,3,3")
        self.add("9,9,9,1")
        out = self.bl("ls", "--json").stdout
        self.assertEqual([o["id"] for o in json.loads(out)], ["BL-002", "BL-001"])
        out = self.bl("ls", "--by-severity", "--json").stdout
        self.assertEqual([o["id"] for o in json.loads(out)], ["BL-001", "BL-002"])

    def test_check_flags_open_without_rice_and_old_rows_load(self):
        done = dict(LEGACY, id="BL-002", status="done", closed="2026-01-02")
        self.write(LEGACY, done)
        self.assertEqual(self.bl("validate").returncode, 0)
        self.assertEqual(self.bl("show", "BL-001").returncode, 0)
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("BL-001", c.stderr)
        self.assertNotIn("BL-002", c.stderr)
        self.bl("rice", "BL-001", "3", "3", "3", "3")
        self.assertEqual(self.bl("check").returncode, 0)

    def test_backfill_dry_run_then_apply_uses_latest_line(self):
        legacy = dict(LEGACY, update="2026-01-02 RICE R1 I1 C1 E1 = 1 | 2026-01-03 note | "
                                     "2026-01-04 RICE R9 I3 C3 E3 = 27")
        none = dict(legacy, id="BL-002", update="nothing")
        done = dict(legacy, id="BL-003", status="done", closed="2026-01-05")
        self.write(legacy, none, done)
        before = self.index.read_text()
        r = self.bl("rice-backfill")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BL-001", r.stdout)
        self.assertIn("dry run", r.stdout)
        self.assertEqual(self.index.read_text(), before)
        r = self.bl("rice-backfill", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = self.rows()
        self.assertEqual(rows[0]["rice"], {"r": 9, "i": 3, "c": 3, "e": 3, "score": 27, "class": "WORK"})
        self.assertNotIn("rice", rows[1])
        self.assertNotIn("rice", rows[2])
        self.assertEqual(rows[0]["update"], legacy["update"])

    def test_backfill_skips_invalid_factors(self):
        self.write(dict(LEGACY, update="RICE R5 I3 C3 E3 = 15"))
        r = self.bl("rice-backfill", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped", r.stdout)
        self.assertNotIn("rice", self.rows()[0])

    def test_class_default_case_and_rejection(self):
        self.add("3,3,3,3")
        self.add("3,3,3,3", "--class", "verify")
        self.assertEqual([r["rice"]["class"] for r in self.rows()], ["WORK", "VERIFY"])
        r = self.bl(*BASE, "--rice", "3,3,3,3", "--class", "later")
        self.assertEqual(r.returncode, 2)
        self.assertIn("WORK, VERIFY, HELD, DUPLICATE, STALE", r.stderr)
        self.assertEqual(len(self.rows()), 2)
        r = self.bl(*BASE, "--rice-later", "--class", "held")
        self.assertEqual(r.returncode, 2)

    def test_rice_keeps_class_unless_given(self):
        self.add("3,3,3,3", "--class", "HELD")
        self.bl("rice", "BL-001", "9", "9", "3", "3")
        self.assertEqual(self.rows()[0]["rice"]["class"], "HELD")
        self.bl("rice", "BL-001", "9", "9", "3", "3", "--class", "stale")
        self.assertEqual(self.rows()[0]["rice"]["class"], "STALE")
        self.assertEqual(self.bl("rice", "BL-001", "1", "1", "1", "1", "--class", "x").returncode, 2)
        self.bl("edit", "BL-001", "--set", "rice=3,3,3,3")
        self.assertEqual(self.rows()[0]["rice"]["class"], "STALE")

    def test_class_command_changes_only_class(self):
        self.add("9,3,3,1")
        r = self.bl("class", "BL-001", "verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.rows()[0]
        self.assertEqual(row["rice"], {"r": 9, "i": 3, "c": 3, "e": 1, "score": 81, "class": "VERIFY"})
        self.assertRegex(row["update"], r"\d{4}-\d\d-\d\d class VERIFY \(was WORK\)")
        self.assertEqual(self.bl("class", "BL-001", "nope").returncode, 2)
        self.bl(*BASE, "--rice-later")
        self.assertEqual(self.bl("class", "BL-002", "WORK").returncode, 1)

    def test_rank_lists_work_only_by_default(self):
        self.add("9,9,9,1", "--class", "VERIFY")     # BL-001 score 729
        self.add("3,3,3,3")                           # BL-002 score 9, WORK
        self.add("9,3,3,1")                           # BL-003 score 81, WORK
        self.write(*self.rows(), dict(LEGACY, id="BL-004"))   # old row, no rice: unscored WORK
        ids = lambda *a: [o["id"] for o in json.loads(self.bl("ls", "--rank", "--json", *a).stdout)]
        self.assertEqual(ids(), ["BL-003", "BL-002", "BL-004"])
        self.assertEqual(ids("--class", "verify"), ["BL-001"])
        self.assertEqual(ids("--all-classes"), ["BL-001", "BL-003", "BL-002", "BL-004"])
        text = self.bl("ls", "--rank", "--all-classes").stdout
        self.assertIn("VERIFY", text)
        self.assertNotIn("VERIFY", self.bl("ls", "--rank").stdout)
        self.assertEqual([o["id"] for o in json.loads(self.bl("ls", "--json").stdout)],
                         ["BL-001", "BL-003", "BL-002", "BL-004"])

    def test_check_flags_missing_class(self):
        self.write(dict(LEGACY, rice={"r": 3, "i": 3, "c": 3, "e": 3, "score": 9}))
        self.assertEqual(self.bl("validate").returncode, 0)
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("bl class BL-001 WORK", c.stderr)
        self.bl("class", "BL-001", "WORK")
        self.assertEqual(self.bl("check").returncode, 0)

    def test_backfill_parses_class_and_classes_existing_rice(self):
        a = dict(LEGACY, update="RICE R9 I9 C3 E3 = 81 (verify), scored 2026-12-16")
        b = dict(LEGACY, id="BL-002", update="RICE R9 I9 C3 E3 = 81")
        c = dict(LEGACY, id="BL-003", rice={"r": 3, "i": 3, "c": 3, "e": 3, "score": 9},
                 update="RICE R3 I3 C3 E3 = 9 (HELD)")
        d = dict(LEGACY, id="BL-004", rice={"r": 3, "i": 3, "c": 3, "e": 3, "score": 9})
        e = dict(LEGACY, id="BL-005", rice={"r": 3, "i": 3, "c": 3, "e": 3, "score": 9, "class": "STALE"})
        self.write(a, b, c, d, e)
        before = self.index.read_text()
        r = self.bl("rice-backfill")
        self.assertIn("dry run", r.stdout)
        self.assertIn("2 score(s), 2 class(es), 0 skipped", r.stdout)
        self.assertEqual(self.index.read_text(), before)
        r = self.bl("rice-backfill", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("applied 2 score(s), 2 class(es)", r.stdout)
        got = [row["rice"]["class"] for row in self.rows()]
        self.assertEqual(got, ["VERIFY", "WORK", "HELD", "WORK", "STALE"])
        self.assertEqual(self.bl("check").returncode, 0)

    def test_backfill_skips_unknown_class(self):
        self.write(dict(LEGACY, update="RICE R3 I3 C3 E3 = 9 (maybe)"))
        r = self.bl("rice-backfill", "--apply")
        self.assertIn("skipped", r.stdout)
        self.assertNotIn("rice", self.rows()[0])

    def test_null_update_rows_do_not_crash_check_or_backfill(self):
        self.write(dict(LEGACY, update=None))
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("FAIL BL-001", c.stderr)
        self.assertNotIn("Traceback", c.stderr)
        self.assertNotIn("rice-backfill", c.stderr)
        r = self.bl("rice-backfill", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_forged_rice_is_invalid_and_never_ranks(self):
        forged = {"r": True, "i": 3.0, "c": 3, "e": 1, "score": 999}
        wrong_score = {"r": 3, "i": 3, "c": 3, "e": 3, "score": 999, "class": "WORK"}
        self.write(dict(LEGACY, rice=forged), dict(LEGACY, id="BL-002", rice=wrong_score))
        self.assertEqual(self.bl("validate").returncode, 1)
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("BL-001", c.stderr)
        self.assertIn("BL-002", c.stderr)
        self.assertIn("malformed", c.stderr)
        self.add("3,3,3,3")                       # BL-003 score 9, valid
        out = self.bl("ls", "--rank", "--json").stdout
        self.assertEqual(json.loads(out)[0]["id"], "BL-003")

    def test_check_hint_only_when_backfill_can_apply(self):
        self.write(dict(LEGACY, update="RICE R5 I3 C3 E3 = 15"),
                   dict(LEGACY, id="BL-002", update="RICE R3 I3 C3 E3 = 9"))
        err = self.bl("check").stderr
        bl1 = [x for x in err.splitlines() if "BL-001" in x][0]
        bl2 = [x for x in err.splitlines() if "BL-002" in x][0]
        self.assertNotIn("rice-backfill", bl1)
        self.assertIn("rice-backfill", bl2)

    def test_in_progress_tickets_are_checked_and_backfilled(self):
        self.write(dict(LEGACY, status="in-progress", update="RICE R3 I3 C3 E3 = 9"))
        self.assertEqual(self.bl("check").returncode, 1)
        self.bl("rice-backfill", "--apply")
        self.assertEqual(self.rows()[0]["rice"]["score"], 9)
        self.assertEqual(self.bl("check").returncode, 0)

    def test_validate_flags_bad_rice(self):
        self.write(dict(LEGACY, rice={"r": 2, "i": 3, "c": 3, "e": 3, "score": 6}))
        v = self.bl("validate")
        self.assertEqual(v.returncode, 1)
        self.assertIn("rice", v.stderr)

    def test_check_flags_malformed_rice(self):
        self.write(dict(LEGACY, rice={"r": 2, "i": 3, "c": 3, "e": 3, "score": 6}))
        c = self.bl("check")
        self.assertEqual(c.returncode, 1)
        self.assertIn("malformed", c.stderr)

    def test_edit_set_rice_appends_update_line(self):
        self.add("3,3,3,3")
        self.bl("edit", "BL-001", "--set", "rice=9,3,3,1")
        self.assertRegex(self.rows()[0]["update"], r"\d{4}-\d\d-\d\d RICE R9 I3 C3 E1 = 81 \(WORK\)")

    def test_rice_and_class_commands_take_the_index_lock(self):
        self.add("3,3,3,3")
        for args in (("rice", "BL-001", "9", "3", "3", "1"), ("class", "BL-001", "VERIFY")):
            with open(f"{self.index}.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                proc = subprocess.Popen([*BLCMD, *args], env=dict(
                    os.environ, BL_INDEX=str(self.index), PYTHONPATH=SRC), stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True)
                time.sleep(0.4)
                self.assertIsNone(proc.poll(), f"{args[0]} ran while another writer held the lock")
                fcntl.flock(lock, fcntl.LOCK_UN)
            out, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, err)

    def test_defer_and_undefer_take_the_index_lock(self):
        self.add("3,3,3,3")
        for args in (("defer", "BL-001", "--why", "later"), ("undefer", "BL-001")):
            with open(f"{self.index}.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                proc = subprocess.Popen([*BLCMD, *args], env=dict(
                    os.environ, BL_INDEX=str(self.index), PYTHONPATH=SRC), stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True)
                time.sleep(0.4)
                self.assertIsNone(proc.poll(), f"{args[0]} ran while another writer held the lock")
                fcntl.flock(lock, fcntl.LOCK_UN)
            out, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, err)


    def test_deprecate_takes_the_index_lock(self):
        self.add("3,3,3,3")
        for args in (("deprecate", "BL-001", "--why", "dropped"),):
            with open(f"{self.index}.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                proc = subprocess.Popen([*BLCMD, *args], env=dict(
                    os.environ, BL_INDEX=str(self.index), PYTHONPATH=SRC), stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True)
                time.sleep(0.4)
                self.assertIsNone(proc.poll(), f"{args[0]} ran while another writer held the lock")
                fcntl.flock(lock, fcntl.LOCK_UN)
            out, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, err)

if __name__ == "__main__":
    unittest.main()
