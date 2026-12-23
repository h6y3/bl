import unittest

from helpers import Project


class Deprecate(Project):
    def test_deprecate_takes_a_ticket_off_the_backlog_with_its_reason(self) -> None:
        a = self.add("a")
        self.bl("defer", a, "--why", "later")
        self.bl("deprecate", a, "--why", "won't fix: nobody needs it")
        row = self.rows()[0]
        self.assertEqual(row["status"], "deprecated")
        self.assertIn("closed", row)
        self.assertNotIn("defer_why", row)
        self.assertIn("deprecated: won't fix: nobody needs it", str(row["update"]))
        self.assertNotIn(a, self.bl("ls").stdout)
        self.assertIn(a, self.bl("ls", "--status", "deprecated").stdout)
        self.assertEqual(self.bl("validate").returncode, 0)

    def test_reopen_brings_it_back(self) -> None:
        a = self.add("a")
        self.bl("deprecate", a, "--why", "no")
        self.bl("reopen", a)
        self.assertEqual(self.rows()[0]["status"], "open")
        self.assertIn(a, self.bl("next").stdout)

    def test_it_needs_a_reason_and_an_open_ticket(self) -> None:
        a = self.add("a")
        self.assertEqual(self.bl("deprecate", a, "--why", "  ", ok=False).returncode, 2)
        self.bl("close", a)
        self.assertEqual(self.bl("deprecate", a, "--why", "no", ok=False).returncode, 2)


if __name__ == "__main__":
    unittest.main()
