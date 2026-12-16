import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from continuous_fantasy_scoring.normalization import (  # noqa: E402
    carry_continuous_rating,
    league_season_scores,
    percentile_display,
    period_z_scores,
    regularize,
)


class PeriodZScoresTest(unittest.TestCase):
    def test_standardizes_within_league(self):
        z = period_z_scores({"a": 100.0, "b": 90.0, "c": 80.0})
        self.assertAlmostEqual(z["b"], 0.0)
        self.assertAlmostEqual(z["a"], 1.0)  # sample stdev of 100/90/80 is 10
        self.assertAlmostEqual(z["c"], -1.0)
        self.assertAlmostEqual(sum(z.values()), 0.0)

    def test_tied_period_carries_no_information(self):
        self.assertEqual(
            period_z_scores({"a": 50.0, "b": 50.0}), {"a": 0.0, "b": 0.0}
        )

    def test_single_team_is_zero(self):
        self.assertEqual(period_z_scores({"a": 123.0}), {"a": 0.0})


class LeagueSeasonScoresTest(unittest.TestCase):
    def test_weighted_mean_by_period_length(self):
        periods = [({"a": 1.0, "b": -1.0}, 7.0), ({"a": -1.0, "b": 1.0}, 1.0)]
        scores = league_season_scores(periods)
        self.assertAlmostEqual(scores["a"], 6.0 / 8.0)
        self.assertAlmostEqual(scores["b"], -6.0 / 8.0)

    def test_missing_period_does_not_dilute(self):
        periods = [({"a": 2.0}, 1.0), ({"a": 2.0, "b": 0.0}, 1.0)]
        scores = league_season_scores(periods)
        self.assertAlmostEqual(scores["a"], 2.0)
        self.assertAlmostEqual(scores["b"], 0.0)

    def test_nonpositive_weight_rejected(self):
        with self.assertRaises(ValueError):
            league_season_scores([({"a": 1.0}, 0.0)])


class RegularizeTest(unittest.TestCase):
    def test_small_league_shrinks_harder(self):
        small = regularize(1.0, n_members=8, n_periods=4)
        large = regularize(1.0, n_members=14, n_periods=17)
        self.assertLess(small, large)
        self.assertLess(large, 1.0)

    def test_exact_shrinkage_factor(self):
        # n_eff = 10 * 4 = 40, k = 40 -> half weight
        self.assertAlmostEqual(regularize(2.0, 10, 4, k=40.0), 1.0)

    def test_sign_preserved(self):
        self.assertLess(regularize(-1.5, 12, 10), 0.0)


class DisplayAndCarryTest(unittest.TestCase):
    def test_percentile(self):
        self.assertAlmostEqual(percentile_display(0.0), 50.0)
        self.assertAlmostEqual(percentile_display(1.0), 84.134, places=2)

    def test_carry_decay(self):
        self.assertAlmostEqual(carry_continuous_rating(1.0, -1.0, decay=0.5), 0.0)
        self.assertTrue(math.isfinite(carry_continuous_rating(0.3, 0.9)))


if __name__ == "__main__":
    unittest.main()
