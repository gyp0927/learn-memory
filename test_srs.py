"""Unit tests for the SM-2 engine. Run: python -m unittest test_srs -v"""
import unittest

import srs


class TestSM2(unittest.TestCase):

    def test_q5_first_success(self):
        r = srs.update(ease_factor=2.5, interval=0, repetitions=0, state="new",
                       lapses=0, q=5)
        self.assertAlmostEqual(r["ease_factor"], 2.6)
        self.assertEqual(r["interval_days"], 1.0)
        self.assertEqual(r["repetitions"], 1)
        self.assertEqual(r["state"], "learning")

    def test_q4_leaves_ef_unchanged(self):
        r = srs.update(ease_factor=2.5, interval=0, repetitions=0, state="new",
                       lapses=0, q=4)
        self.assertAlmostEqual(r["ease_factor"], 2.5)

    def test_q3_lowers_ef(self):
        r = srs.update(ease_factor=2.5, interval=0, repetitions=0, state="new",
                       lapses=0, q=3)
        self.assertAlmostEqual(r["ease_factor"], 2.36)

    def test_low_rating_is_lapse(self):
        r = srs.update(ease_factor=2.5, interval=10, repetitions=3, state="mastered",
                       lapses=1, q=2)
        self.assertAlmostEqual(r["ease_factor"], 2.18)
        self.assertEqual(r["interval_days"], 1.0)
        self.assertEqual(r["repetitions"], 0)
        self.assertEqual(r["state"], "learning")
        self.assertEqual(r["lapses"], 2)

    def test_zero_rating(self):
        r = srs.update(ease_factor=2.5, interval=0, repetitions=0, state="new",
                       lapses=0, q=0)
        self.assertAlmostEqual(r["ease_factor"], 1.7)

    def test_ef_floor(self):
        r = srs.update(ease_factor=1.3, interval=0, repetitions=0, state="new",
                       lapses=0, q=0)
        self.assertAlmostEqual(r["ease_factor"], 1.3)

    def test_second_success_is_six_days(self):
        r = srs.update(ease_factor=2.6, interval=1, repetitions=1, state="learning",
                       lapses=0, q=5)
        self.assertEqual(r["interval_days"], 6.0)
        self.assertEqual(r["repetitions"], 2)

    def test_third_success_multiplies(self):
        r = srs.update(ease_factor=2.7, interval=6, repetitions=2, state="learning",
                       lapses=0, q=5)
        self.assertAlmostEqual(r["ease_factor"], 2.8)
        self.assertEqual(r["interval_days"], 17.0)  # round(6 * 2.8)
        self.assertEqual(r["repetitions"], 3)

    def test_mastered_above_21_days(self):
        r = srs.update(ease_factor=2.8, interval=17, repetitions=3, state="learning",
                       lapses=0, q=5)
        self.assertEqual(r["interval_days"], 49.0)  # round(17 * 2.9)
        self.assertEqual(r["state"], "mastered")

    def test_rating_clamped(self):
        r = srs.update(ease_factor=2.5, interval=0, repetitions=0, state="new",
                       lapses=0, q=99)
        self.assertAlmostEqual(r["ease_factor"], 2.6)  # clamped to 5


if __name__ == "__main__":
    unittest.main()
