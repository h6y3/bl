import unittest

from helpers import Project


class Defer(Project):
    def test_defer_takes_a_ticket_out_of_actionable_and_shows_why(self) -> None:
        top = self.add("top", "9,9,3,1")
        other = self.add("other", "1,1,1,1")
        self.bl("defer", top, "--why", "waiting for a second device")
        out = self.bl("next").stdout
        self.assertIn("DEFERRED (1):", out)
        self.assertIn("waiting for a second device", out)
        self.assertIn(f"-> {other}", out)
        row = self.rows()[0]
        self.assertEqual(row["defer_why"], "waiting for a second device")
        self.assertIn("deferred: waiting for a second device", str(row["update"]))
        self.assertIn("[deferred: waiting for a second device]", self.bl("ls").stdout)

    def test_all_deferred_or_blocked_is_nothing_to_do_and_says_so(self) -> None:
        a = self.add("a")
        self.bl("defer", a, "--why", "later")
        out = self.bl("next").stdout
        self.assertIn("NOTHING TO DO", out)
        self.assertIn("deferred", out.split("\n")[0])

    def test_a_stale_deferral_is_recheck_and_recheck_refreshes_it(self) -> None:
        a = self.add("a")
        self.bl("defer", a, "--why", "later")
        self.bl("edit", a, "--set", "defer_checked=2020-01-01T00:00")
        self.assertIn("RECHECK (1;", self.bl("next").stdout)
        self.bl("recheck", a)
        self.assertIn("DEFERRED (1):", self.bl("next").stdout)

    def test_undefer_and_close_clear_the_fields(self) -> None:
        a, b = self.add("a"), self.add("b")
        for ticket in (a, b):
            self.bl("defer", ticket, "--why", "later")
        self.bl("undefer", a)
        self.bl("close", b)
        rows = self.rows()
        self.assertNotIn("defer_why", rows[0])
        self.assertNotIn("defer_why", next(r for r in self.rows() if r["id"] == b))

    def test_defer_refuses_a_closed_ticket_and_an_empty_reason(self) -> None:
        a = self.add("a")
        self.assertEqual(self.bl("defer", a, "--why", "  ", ok=False).returncode, 2)
        self.bl("close", a)
        self.assertEqual(self.bl("defer", a, "--why", "later", ok=False).returncode, 2)


class DefaultOrder(Project):
    def test_ls_orders_by_rice_and_severity_only_on_request(self) -> None:
        low = self.add("low score", "1,1,1,9")
        top = self.add("top score", "9,9,9,1")
        out = self.bl("ls").stdout
        self.assertLess(out.index(top), out.index(low))
        out = self.bl("ls", "--by-severity").stdout
        self.assertLess(out.index(low), out.index(top))

    def test_an_unscored_ticket_is_marked_rice_pending(self) -> None:
        self.add("scored", "3,3,3,3")
        self.bl("add", "--title", "unscored", "--area", "x", "--kind", "bug", "--severity", "low",
                "--problem", "p", "--rice-later")
        self.assertIn("RICE pending", self.bl("ls").stdout)
