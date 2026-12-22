import datetime
import json
import re
import unittest

from helpers import Project
from bl.model import blocker_state

STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


def minutes_ago(n: int) -> str:
    return (datetime.datetime.now() - datetime.timedelta(minutes=n)).strftime("%Y-%m-%dT%H:%M")


def minutes_ahead(n: int) -> str:
    return (datetime.datetime.now() + datetime.timedelta(minutes=n)).strftime("%Y-%m-%dT%H:%M")


class BlockWorkflow(Project):
    def test_block_sets_both_fields_and_logs(self) -> None:
        a = self.add("waiter")
        self.bl("block", a, "--on", "owner: infra team", "--note", "asked on the tracker")
        row = self.rows()[0]
        self.assertEqual(row["blocked_on"], "owner: infra team")
        self.assertRegex(str(row["blocked_checked"]), STAMP)
        self.assertIn("blocked on: owner: infra team", str(row["update"]))
        self.assertIn("asked on the tracker", str(row["update"]))

    def test_block_refuses_a_closed_ticket(self) -> None:
        a = self.add()
        self.bl("close", a)
        p = self.bl("block", a, "--on", "someone", ok=False)
        self.assertEqual(p.returncode, 2)

    def test_block_refuses_an_empty_on(self) -> None:
        a = self.add()
        self.assertEqual(self.bl("block", a, "--on", "   ", ok=False).returncode, 2)
        self.assertNotIn("blocked_on", self.rows()[0])

    def test_edit_may_set_the_fields_like_any_content_field(self) -> None:
        a = self.add()
        self.bl("edit", a, "--set", "blocked_on=waiting on review")
        self.assertEqual(self.rows()[0]["blocked_on"], "waiting on review")


class Next(Project):
    def test_actionable_is_ranked_with_an_arrow_on_the_first(self) -> None:
        low = self.add("low", "1,1,1,1")
        top = self.add("top", "9,9,3,1")
        out = self.bl("next").stdout
        self.assertIn("ACTIONABLE (2, ranked; work the first one):", out)
        lines = [ln for ln in out.splitlines() if ln.startswith(("-> ", low, top))]
        self.assertTrue(lines[0].startswith("-> "), lines)
        self.assertIn(top, lines[0])
        self.assertFalse(lines[1].startswith("-> "), lines)

    def test_fresh_blocker_is_in_blocked(self) -> None:
        a = self.add("held by review")
        self.bl("block", a, "--on", "reviewer")
        out = self.bl("next").stdout
        self.assertIn("BLOCKED (1):", out)
        self.assertNotIn("RECHECK", out)

    def test_stale_missing_and_malformed_stamps_are_recheck(self) -> None:
        stale = self.add("stale", "9,9,9,1")
        missing = self.add("missing", "3,3,3,3")
        bad = self.add("bad", "1,1,1,1")
        self.bl("block", stale, "--on", "owner one")
        self.bl("edit", stale, "--set", "blocked_checked=2020-01-01T00:00")
        self.bl("block", missing, "--on", "owner two")
        self.bl("edit", missing, "--clear", "blocked_checked")
        self.bl("block", bad, "--on", "owner three")
        self.bl("edit", bad, "--set", "blocked_checked=yesterday")
        out = self.bl("next").stdout
        self.assertIn("RECHECK (3; verify each blocker still holds", out)
        self.assertIn(f"{stale} ", out)
        self.assertIn("blocked on: owner one (checked ", out)
        self.assertIn("blocked on: owner two (never checked)", out)
        self.assertNotIn("NOTHING TO DO", out)

    def test_nothing_to_do_only_when_every_ticket_is_blocked_and_fresh(self) -> None:
        a = self.add("one")
        b = self.add("two", "1,1,1,1")
        self.bl("block", a, "--on", "owner one")
        self.bl("block", b, "--on", "owner two")
        out = self.bl("next").stdout
        self.assertTrue(out.startswith(
            "NOTHING TO DO: all 2 open work tickets are blocked and each blocker was verified within 2 hours."), out)
        self.assertIn("BLOCKED (2):", out)
        self.assertNotIn("ACTIONABLE", out)

    def test_nothing_to_do_never_shows_with_recheck_or_actionable(self) -> None:
        free = self.add("free")
        held = self.add("held", "1,1,1,1")
        self.bl("block", held, "--on", "owner")
        self.assertNotIn("NOTHING TO DO", self.bl("next").stdout)
        self.bl("close", free)
        self.bl("edit", held, "--set", "blocked_checked=2020-01-01T00:00")
        self.assertNotIn("NOTHING TO DO", self.bl("next").stdout)

    def test_other_classes_and_closed_tickets_are_ignored(self) -> None:
        self.add("verify", "9,9,9,1", cls="VERIFY")
        held = self.add("held class", "9,9,3,1", cls="HELD")
        done = self.add("done", "3,3,3,3")
        self.bl("close", done)
        out = self.bl("next").stdout
        self.assertEqual(out.strip(), "(no open work tickets)", out)
        self.assertNotIn(held, out)

    def test_no_open_work_tickets_message(self) -> None:
        self.assertIn("(no open work tickets)", self.bl("next").stdout)

    def test_json_shape(self) -> None:
        a = self.add("free")
        b = self.add("fresh", "1,1,1,1")
        c = self.add("stale", "3,3,9,1")
        self.bl("block", b, "--on", "owner")
        self.bl("block", c, "--on", "owner")
        self.bl("edit", c, "--set", "blocked_checked=2020-01-01T00:00")
        data = json.loads(self.bl("next", "--json").stdout)
        self.assertEqual(data, {"next": a, "actionable": [a], "recheck": [c], "blocked": [b], "deferred": [],
                                "fresh_hours": 2, "nothing_to_do": False})

    def test_fresh_hours_zero_makes_an_old_stamp_stale(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", f"blocked_checked={minutes_ago(1)}")
        out = self.bl("next", "--fresh-hours", "0").stdout
        self.assertIn("RECHECK (1;", out)
        self.assertNotIn("BLOCKED", out)

    def test_a_stamp_in_the_future_is_recheck_not_blocked_forever(self) -> None:
        a = self.add("future stamp")
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", "blocked_checked=2099-01-01T00:00")
        out = self.bl("next").stdout
        self.assertIn("RECHECK (1;", out)
        self.assertIn("stamp in the future", out)
        self.assertNotIn("NOTHING TO DO", out)

    def test_a_stamp_three_minutes_ahead_is_still_fresh(self) -> None:
        a = self.add("skewed clock")
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", f"blocked_checked={minutes_ahead(3)}")
        out = self.bl("next").stdout
        self.assertIn("BLOCKED (1):", out)
        self.assertIn("NOTHING TO DO", out)

    def test_nothing_to_do_needs_no_recheck_ticket_either(self) -> None:
        fresh = self.add("fresh", "9,9,9,1")
        stale = self.add("stale", "1,1,1,1")
        self.bl("block", fresh, "--on", "owner one")
        self.bl("block", stale, "--on", "owner two")
        self.bl("edit", stale, "--set", "blocked_checked=2020-01-01T00:00")
        out = self.bl("next").stdout
        self.assertNotIn("NOTHING TO DO", out)
        recheck, blocked = out.split("RECHECK (1;", 1)[1].split("BLOCKED (1):", 1)
        self.assertIn(stale, recheck)
        self.assertNotIn(fresh, recheck)
        self.assertIn(fresh, blocked)

    def test_json_reports_nothing_to_do(self) -> None:
        a = self.add("held")
        self.bl("block", a, "--on", "owner")
        self.assertTrue(json.loads(self.bl("next", "--json").stdout)["nothing_to_do"])
        self.bl("edit", a, "--set", "blocked_checked=2020-01-01T00:00")
        self.assertFalse(json.loads(self.bl("next", "--json").stdout)["nothing_to_do"])
        self.bl("close", a)
        self.assertFalse(json.loads(self.bl("next", "--json").stdout)["nothing_to_do"])

    def test_fresh_hours_override_shows_under_blocked_again(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", f"blocked_checked={minutes_ago(150)}")
        self.assertIn("RECHECK (1;", self.bl("next").stdout)
        self.assertIn("BLOCKED (1):", self.bl("next", "--fresh-hours", "3").stdout)


class FreshBoundary(Project):
    def test_the_boundary_itself_is_still_blocked(self) -> None:
        ticket = {"blocked_on": "owner", "blocked_checked": "2026-01-01T09:00"}
        edge = datetime.datetime(2026, 1, 1, 10, 0)
        self.assertEqual(blocker_state(ticket, 1, edge), "blocked")
        self.assertEqual(blocker_state(ticket, 1, edge + datetime.timedelta(minutes=1)), "recheck")

    def test_fifty_nine_minutes_is_blocked_and_sixty_one_is_recheck(self) -> None:
        a = self.add("edge")
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", f"blocked_checked={minutes_ago(59)}")
        self.assertIn("BLOCKED (1):", self.bl("next", "--fresh-hours", "1").stdout)
        self.bl("edit", a, "--set", f"blocked_checked={minutes_ago(61)}")
        self.assertIn("RECHECK (1;", self.bl("next", "--fresh-hours", "1").stdout)


class RecheckAndUnblock(Project):
    def test_recheck_refreshes_the_stamp_and_logs_only_with_a_note(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        self.bl("edit", a, "--set", "blocked_checked=2020-01-01T00:00")
        before = str(self.rows()[0]["update"])
        self.bl("recheck", a)
        row = self.rows()[0]
        self.assertRegex(str(row["blocked_checked"]), STAMP)
        self.assertNotEqual(row["blocked_checked"], "2020-01-01T00:00")
        self.assertEqual(row["update"], before)
        self.bl("recheck", a, "--note", "still waiting on the owner")
        self.assertIn("blocker rechecked", str(self.rows()[0]["update"]))
        self.assertIn("still waiting on the owner", str(self.rows()[0]["update"]))

    def test_recheck_fails_without_a_blocker(self) -> None:
        a = self.add()
        p = self.bl("recheck", a, ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("blocked_on", p.stderr)

    def test_unblock_without_a_blocker_fails_and_writes_nothing(self) -> None:
        a = self.add()
        before = self.index.read_text()
        p = self.bl("unblock", a, ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn("no blocker", p.stderr)
        self.assertEqual(self.index.read_text(), before)

    def test_recheck_takes_several_ids_and_logs_the_note_for_each(self) -> None:
        a, b, c = self.add("one"), self.add("two"), self.add("three")
        for bid in (a, b, c):
            self.bl("block", bid, "--on", "owner")
            self.bl("edit", bid, "--set", "blocked_checked=2020-01-01T00:00")
        out = self.bl("recheck", a, b, c, "--note", "all three still wait")
        for bid in (a, b, c):
            self.assertIn(f"{bid}: blocker rechecked", out.stdout)
            row = next(r for r in self.rows() if r["id"] == bid)
            self.assertNotEqual(row["blocked_checked"], "2020-01-01T00:00")
            self.assertRegex(str(row["blocked_checked"]), STAMP)
            self.assertIn("blocker rechecked: all three still wait", str(row["update"]))

    def test_recheck_with_one_unblocked_id_writes_nothing_and_names_it(self) -> None:
        a, b = self.add("blocked"), self.add("free")
        self.bl("block", a, "--on", "owner")
        before = self.index.read_text()
        p = self.bl("recheck", a, b, ok=False)
        self.assertEqual(p.returncode, 2)
        self.assertIn(f"{b} has no blocked_on", p.stderr)
        self.assertNotIn(a, p.stderr)
        self.assertEqual(self.index.read_text(), before)
        self.assertEqual(self.bl("recheck", b, ok=False).stderr, p.stderr)

    def test_recheck_with_an_unknown_id_writes_nothing_and_names_it(self) -> None:
        a = self.add("blocked")
        self.bl("block", a, "--on", "owner")
        before = self.index.read_text()
        p = self.bl("recheck", a, "ACME-999", "--note", "should not land", ok=False)
        self.assertIn("ACME-999 not found", p.stderr)
        self.assertEqual(self.index.read_text(), before)

    def test_recheck_of_a_repeated_id_logs_one_line(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        out = self.bl("recheck", a, a, a, "--note", "checked once")
        self.assertEqual(out.stdout.count("blocker rechecked"), 1)
        self.assertEqual(str(self.rows()[0]["update"]).count("blocker rechecked"), 1)

    def test_unblock_clears_both_fields_and_logs(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        self.bl("unblock", a, "--note", "owner answered")
        row = self.rows()[0]
        self.assertNotIn("blocked_on", row)
        self.assertNotIn("blocked_checked", row)
        self.assertIn("unblocked", str(row["update"]))
        self.assertIn("owner answered", str(row["update"]))


class Visibility(Project):
    def test_ls_shows_the_blocker_but_not_in_json(self) -> None:
        a = self.add("waiting")
        self.bl("block", a, "--on", "owner: platform")
        out = self.bl("ls").stdout
        self.assertIn(f"{a} ", out)
        self.assertIn("[blocked: owner: platform]", out)
        data = json.loads(self.bl("ls", "--json").stdout)[0]
        self.assertEqual(data["blocked_on"], "owner: platform")
        self.assertNotIn("[blocked:", json.dumps(data))

    def test_close_drops_the_blocker_and_reopen_does_not_restore_it(self) -> None:
        a = self.add()
        self.bl("block", a, "--on", "owner")
        self.bl("close", a)
        row = self.rows()[0]
        self.assertNotIn("blocked_on", row)
        self.assertNotIn("blocked_checked", row)
        self.bl("reopen", a)
        row = self.rows()[0]
        self.assertEqual(row["status"], "open")
        self.assertNotIn("blocked_on", row)
        self.assertNotIn("blocked_checked", row)

    def test_groom_reports_a_stale_blocker(self) -> None:
        a = self.add("waiting")
        self.bl("block", a, "--on", "owner: platform")
        self.bl("edit", a, "--set", "blocked_checked=2020-01-01T00:00")
        out = self.bl("groom").stdout
        self.assertIn("blocker not verified in 2 hours", out)
        self.assertIn(a, out)

    def test_groom_is_quiet_about_a_fresh_blocker(self) -> None:
        a = self.add("waiting")
        self.bl("block", a, "--on", "owner: platform")
        self.assertNotIn("blocker not verified", self.bl("groom").stdout)


if __name__ == "__main__":
    unittest.main()
