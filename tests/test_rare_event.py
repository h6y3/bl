import hashlib
import itertools
import json
import os
import subprocess
import unittest

from helpers import Project

GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null")


class RareEvent(Project):
    def setUp(self) -> None:
        super().setUp()
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.sha = self.commit("src/fix.py")
        self.log = self.ran_on(self.sha)
        self.tid = self.add("waits", cls="VERIFY")

    def git(self, *args: str) -> str:
        return subprocess.run([*GIT, *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, name: str, text: str) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return name

    def commit(self, name: str) -> str:
        self.write(name, f"{name}\n")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def ran_on(self, sha: str) -> str:
        return self.write("run.log", f"commit {sha}\nran the path: ok\n")

    def close(self, ok: bool = True, tid: str = "", **over: object) -> str:
        opts: dict[str, object] = {"landed": [self.sha], "exercised": self.log, "signal": "an ERROR line",
                                   "reopen_if": "the line appears", **over}
        args = ["close", tid or self.tid, "--rare-event"]
        for key, value in opts.items():
            for v in value if isinstance(value, list) else [value]:
                if v is not None:
                    args += [f"--{key.replace('_', '-')}", str(v)]
        p = self.bl(*args, ok=ok)
        return p.stdout + p.stderr

    def refused(self, why: str, **over: object) -> None:
        before = self.index.read_text()
        self.assertIn(why, self.close(ok=False, **over))
        self.assertEqual(self.index.read_text(), before)

    def test_close_writes_the_note_and_the_mark(self) -> None:
        second = self.commit("config.toml")
        self.ran_on(second)
        self.close(landed=[self.sha[:10], second])
        row = self.rows()[0]
        self.assertEqual(row["status"], "done")
        self.assertIn(f"Rare-event close: landed {self.sha[:12]}, {second[:12]}; exercised run.log; "
                      "a failure shows as an ERROR line; reopen if the line appears", str(row["update"]))
        mark = row["rare_event"]
        assert isinstance(mark, dict)
        self.assertEqual(mark["landed"], [self.sha, second])
        self.assertEqual((mark["exercised"], mark["signal"], mark["reopen_if"]),
                         ("run.log", "an ERROR line", "the line appears"))
        self.bl("validate")

    def test_only_a_verify_ticket(self) -> None:
        for cls in ("WORK", "HELD"):
            self.bl("class", self.tid, cls)
            self.refused("VERIFY")

    def test_no_blocker_and_no_deferral(self) -> None:
        self.bl("block", self.tid, "--on", "someone")
        self.refused("blocker")
        self.bl("unblock", self.tid)
        self.bl("defer", self.tid, "--why", "later")
        self.refused("deferral")

    def test_only_an_open_ticket(self) -> None:
        self.bl("close", self.tid)
        self.refused("done")

    def test_every_input_is_required(self) -> None:
        self.refused("--landed", landed=None)
        self.refused("--exercised", exercised=None)
        for key, flag in (("signal", "--signal"), ("reopen_if", "--reopen-if")):
            self.refused(flag, **{key: None})
            self.refused(flag, **{key: "  "})

    def test_note_and_stray_flags_are_refused(self) -> None:
        self.refused("--note", note="mine")
        self.assertIn("--rare-event", self.bl("close", self.tid, "--signal", "x", ok=False).stderr)
        self.assertEqual(self.rows()[0]["status"], "open")

    def test_landed_must_be_a_commit_hash_on_the_default_branch(self) -> None:
        self.refused("commit hash", landed="main")
        self.refused("not a commit", landed="0" * 40)
        self.git("checkout", "-q", "-b", "side")
        side = self.commit("src/other.py")
        self.refused("not on the default branch", landed=[self.sha, side])

    def test_landed_must_touch_a_file_outside_docs_and_the_backlog(self) -> None:
        self.refused("outside docs/", landed=self.commit("docs/note.md"))
        self.refused("outside docs/", landed=[self.sha, self.commit("docs/backlog/note.md")])

    def test_a_merge_commit_counts_what_it_brought_in(self) -> None:
        self.git("checkout", "-q", "-b", "side")
        self.commit("src/other.py")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-edit", "side")
        merge = self.git("rev-parse", "HEAD")
        self.ran_on(merge)
        self.close(landed=merge)

    def test_origin_head_names_the_default_branch(self) -> None:
        self.git("update-ref", "refs/remotes/origin/trunk", self.sha)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        later = self.commit("src/unpushed.py")
        os.utime(self.root / self.log)
        self.refused("not on the default branch", landed=later)
        self.close()

    def test_no_default_branch_is_refused(self) -> None:
        self.git("branch", "-m", "main", "elsewhere")
        self.refused("default branch")

    def test_the_log_must_exist_hold_text_and_be_newer(self) -> None:
        self.refused("does not exist", exercised="missing.log")
        self.refused("does not exist", exercised="src")
        self.refused("empty", exercised=self.write("empty.log", ""))
        landed_at = int(self.git("log", "-1", "--format=%ct", self.sha))
        os.utime(self.root / self.log, (landed_at - 10, landed_at - 10))
        self.refused("older")

    def test_the_log_must_name_the_commit_it_ran_on(self) -> None:
        self.refused("name the commit", exercised=self.write("note.log", "TODO: run the path\n"))

    def test_the_named_commit_must_hold_every_landed_one_on_the_default_branch(self) -> None:
        later = self.commit("src/more.py")
        self.ran_on(self.sha)
        self.refused("name the commit", landed=[self.sha, later])
        self.git("checkout", "-q", "-b", "side")
        self.ran_on(self.commit("src/side.py"))
        self.refused("name the commit")
        self.refused("name the commit", exercised=self.write("bare.log", f"{later}\n\n"))
        self.close(exercised=self.write("short.log", f"HEAD {later[:7]}\nreplayed: ok\n"))

    def test_the_log_may_name_the_commit_as_git_describe_prints_it(self) -> None:
        self.git("tag", "-a", "v1", "-m", "v1")
        later = self.commit("src/more.py")
        described = self.git("describe", "--abbrev=7")
        self.assertIn(f"-g{later[:7]}", described)
        self.close(landed=[self.sha, later], exercised=self.write("d.log", f"{described}\nreplayed: ok\n"))

    def twin_commits(self) -> tuple[str, str]:
        """Two commits on HEAD whose hashes share their first 7 characters."""
        tree, parent = self.git("rev-parse", "HEAD^{tree}"), self.git("rev-parse", "HEAD")
        algorithm = self.git("rev-parse", "--show-object-format")
        head = f"tree {tree}\nparent {parent}\nauthor t <t@localhost> 2000000000 +0000\n" \
               f"committer t <t@localhost> 2000000000 +0000\n\n"
        seen: dict[str, str] = {}
        for n in itertools.count():
            body = f"{head}twin {n}\n".encode()
            sha = hashlib.new(algorithm, b"commit %d\0" % len(body) + body).hexdigest()
            if sha[:7] in seen:
                break
            seen[sha[:7]] = f"{head}twin {n}\n"
        pair = []
        for text in (seen[sha[:7]], body.decode()):
            pair.append(self.git("hash-object", "-t", "commit", "-w", self.write("twin.txt", text)))
        self.assertEqual(pair[0][:7], pair[1][:7])
        self.assertNotEqual(pair[0], pair[1])
        return pair[0], pair[1]

    def test_an_ambiguous_abbreviation_does_not_name_a_commit(self) -> None:
        first, second = self.twin_commits()
        self.git("update-ref", "refs/heads/main", first)
        self.git("update-ref", "refs/heads/side", second)
        self.refused("name the commit", exercised=self.write("a.log", f"HEAD {first[:7]}\nreplayed: ok\n"))
        self.close(exercised=self.write("full.log", f"HEAD {first}\nreplayed: ok\n"))

    def test_reopen_keeps_the_mark_returns_to_work_and_cannot_close_this_way_again(self) -> None:
        self.close()
        self.bl("reopen", self.tid)
        row = self.rows()[0]
        self.assertIn("rare_event", row)
        rice = row["rice"]
        assert isinstance(rice, dict)
        self.assertEqual(rice["class"], "WORK")
        self.bl("class", self.tid, "VERIFY")
        self.refused("before")
        self.bl("close", self.tid)
        self.assertIn("rare_event", self.rows()[0])

    def test_edit_cannot_set_or_clear_the_mark(self) -> None:
        self.close()
        self.bl("edit", self.tid, "--clear", "rare_event", ok=False)
        self.bl("edit", self.tid, "--set", "rare_event=x", ok=False)

    def test_an_archived_ticket_is_listed_and_can_be_reopened(self) -> None:
        self.close()
        other = self.add("plain")
        self.bl("close", other)
        self.bl("archive")
        out = self.bl("ls", "--rare-event").stdout
        self.assertIn(self.tid, out)
        self.assertNotIn(other, out)
        self.bl("reopen", self.tid)
        self.assertEqual([r["id"] for r in self.rows()], [self.tid])
        self.assertNotIn(self.tid, (self.index.parent / "index.archive.jsonl").read_text())
        self.bl("validate")
        self.bl("reopen", "ACME-999", ok=False)

    def archive_rows(self, *rows: dict[str, object]) -> None:
        (self.index.parent / "index.archive.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def test_reopen_of_an_index_ticket_keeps_a_different_archived_row_with_its_id(self) -> None:
        self.close()
        row = self.rows()[0]
        other = {**row, "title": "another ticket"}
        self.archive_rows(other, row)
        self.bl("reopen", self.tid)
        archived = (self.index.parent / "index.archive.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(line) for line in archived], [other])

    def test_reopen_from_the_archive_takes_only_the_row_it_restores(self) -> None:
        self.close()
        row = self.rows()[0]
        other = {**row, "title": "another ticket"}
        self.index.write_text("")
        self.archive_rows(row, other)
        self.bl("reopen", self.tid)
        self.assertEqual([r["title"] for r in self.rows()], ["waits"])
        self.assertIn("another ticket", (self.index.parent / "index.archive.jsonl").read_text())

    def test_ls_lists_one_id_once(self) -> None:
        self.close()
        self.archive_rows(self.rows()[0])
        self.assertIn("1 ticket(s).", self.bl("ls", "--rare-event").stdout)

    def test_top_level_markdown_is_not_landed_work(self) -> None:
        for name in ("CHANGELOG.md", "README.md"):
            self.refused("outside docs/", landed=self.commit(name))
        nested = self.commit("skills/x/SKILL.md")
        self.ran_on(nested)
        self.close(landed=nested)

    def test_an_open_dependency_is_refused(self) -> None:
        dep = self.add("needed first")
        self.bl("edit", self.tid, "--add-depends", dep)
        self.refused(f"depends on open {dep}")
        self.bl("close", dep)
        self.bl("archive")
        self.close()

    def test_configured_close_fields_still_apply(self) -> None:
        with open(self.root / "bl.toml", "a") as f:
            f.write('\n[[close.require]]\nfield = "decision"\nkinds = ["bug"]\n')
        self.refused("--decision")
        self.close(decision="kept")

    def test_a_close_field_may_not_take_a_rare_event_flag_name(self) -> None:
        with open(self.root / "bl.toml", "a") as f:
            f.write('\n[[close.require]]\nfield = "signal"\nkinds = ["bug"]\n')
        self.assertIn("reserved", self.bl("ls", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
