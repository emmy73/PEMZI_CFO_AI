import unittest

from copilot_test import AltmanZScoreInputError, calculate_altman_z_score


class CalculateAltmanZScoreTests(unittest.TestCase):
    def test_calculates_score_and_classifies_grey_zone(self) -> None:
        result = calculate_altman_z_score(50, 100, 20, 10, 100, 100, 100)

        self.assertAlmostEqual(result["z_score"], 2.81)
        self.assertEqual(result["classification"], "grey")

    def test_classifies_zone_boundaries(self) -> None:
        grey_boundary = calculate_altman_z_score(0, 100, 0, 0, 0, 100, 181)
        safe_boundary = calculate_altman_z_score(0, 100, 0, 0, 0, 100, 300)
        distress = calculate_altman_z_score(0, 100, 0, 0, 0, 100, 0)

        self.assertEqual(grey_boundary["classification"], "grey")
        self.assertEqual(safe_boundary["classification"], "safe")
        self.assertEqual(distress["classification"], "distress")

    def test_rejects_non_finite_and_boolean_inputs(self) -> None:
        for invalid in (float("nan"), float("inf"), True):
            with self.subTest(invalid=invalid):
                with self.assertRaises(AltmanZScoreInputError):
                    calculate_altman_z_score(invalid, 100, 0, 0, 0, 100, 100)

    def test_rejects_non_positive_denominators(self) -> None:
        with self.assertRaisesRegex(AltmanZScoreInputError, "total_assets"):
            calculate_altman_z_score(0, 0, 0, 0, 0, 100, 100)
        with self.assertRaisesRegex(AltmanZScoreInputError, "total_liabilities"):
            calculate_altman_z_score(0, 100, 0, 0, 0, 0, 100)

    def test_allows_negative_working_capital_and_earnings(self) -> None:
        result = calculate_altman_z_score(-10, 100, -20, -5, 50, 100, 40)
        self.assertEqual(result["classification"], "distress")


if __name__ == "__main__":
    unittest.main()
