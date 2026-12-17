import unittest

import helpers  # noqa: F401  (puts src on sys.path)
from bl.model import BlError, calc_score, make_rice, norm_class, parse_rice, rice_ok, work_class


class RiceTests(unittest.TestCase):
    def test_score_is_r_times_i_times_c_over_e(self) -> None:
        self.assertEqual(calc_score(9, 3, 3, 1), 81)
        self.assertEqual(calc_score(1, 1, 1, 9), 0.1)

    def test_only_levels_1_3_9_are_accepted(self) -> None:
        for bad in ("2,3,3,3", "3,3,3", "3,3,3,3,3", "a,b,c,d", "0,3,3,3"):
            with self.assertRaises(BlError) as cm:
                parse_rice(bad)
            self.assertEqual(cm.exception.code, 2)

    def test_rice_ok_rejects_bools_floats_and_wrong_scores(self) -> None:
        good = make_rice([3, 3, 3, 3])
        self.assertTrue(rice_ok(good))
        self.assertFalse(rice_ok({**good, "score": 5}))
        self.assertFalse(rice_ok({**good, "r": True}))
        self.assertFalse(rice_ok({**good, "r": 3.0}))
        self.assertFalse(rice_ok({**good, "class": "NOPE"}))
        self.assertFalse(rice_ok(None))

    def test_class_is_case_insensitive_and_defaults_to_work(self) -> None:
        self.assertEqual(norm_class(" held "), "HELD")
        self.assertEqual(work_class({}), "WORK")
        self.assertEqual(work_class({"rice": make_rice([3, 3, 3, 3], "verify")}), "VERIFY")
        with self.assertRaises(BlError):
            norm_class("later")


if __name__ == "__main__":
    unittest.main()
