import unittest

from financial_metrics import FinancialMetricsError, calculate_financial_metrics


class CalculateFinancialMetricsTests(unittest.TestCase):
    def test_calculates_metrics_and_uses_average_equity_for_roe(self) -> None:
        result = calculate_financial_metrics(
            revenue=1_000,
            cost_of_goods_sold=400,
            operating_expenses=250,
            net_income=100,
            current_assets=300,
            current_liabilities=150,
            total_debt=200,
            total_equity=400,
            average_equity=500,
        )

        self.assertEqual(
            result,
            {
                "revenue": 1000.0,
                "operating_profit": 350.0,
                "net_profit_margin_pct": 100 / 1000 * 100,
                "current_ratio": 2.0,
                "debt_to_equity_ratio": 0.5,
                "return_on_equity_pct": 20.0,
            },
        )

    def test_accepts_a_net_loss(self) -> None:
        result = calculate_financial_metrics(100, 40, 30, -10, 20, 10, 5, 20)
        self.assertEqual(result["net_profit_margin_pct"], -10.0)
        self.assertEqual(result["return_on_equity_pct"], -50.0)

    def test_accepts_negative_operating_profit(self) -> None:
        result = calculate_financial_metrics(100, 80, 30, -10, 20, 10, 5, 20)
        self.assertEqual(result["operating_profit"], -10.0)

    def test_zero_revenue_makes_net_profit_margin_undefined(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "Net profit margin"):
            calculate_financial_metrics(0, 0, 0, 0, 20, 10, 5, 20)

    def test_zero_current_liabilities_make_current_ratio_undefined(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "Current ratio"):
            calculate_financial_metrics(100, 40, 30, 10, 20, 0, 5, 20)

    def test_zero_or_negative_equity_makes_debt_to_equity_undefined(self) -> None:
        for equity in (0, -20):
            with self.subTest(equity=equity):
                with self.assertRaisesRegex(FinancialMetricsError, "Debt-to-equity"):
                    calculate_financial_metrics(100, 40, 30, 10, 20, 10, 5, equity)

    def test_non_positive_average_equity_makes_roe_undefined(self) -> None:
        for average_equity in (0, -20):
            with self.subTest(average_equity=average_equity):
                with self.assertRaisesRegex(FinancialMetricsError, "Return on equity"):
                    calculate_financial_metrics(
                        100, 40, 30, 10, 20, 10, 5, 20, average_equity
                    )

    def test_uses_opening_and_closing_equity_to_average_roe_denominator(self) -> None:
        result = calculate_financial_metrics(
            1_000, 400, 250, 100, 300, 150, 200, 500, opening_equity=300
        )
        self.assertEqual(result["return_on_equity_pct"], 25.0)

    def test_averages_extremely_large_opening_and_closing_equity_safely(self) -> None:
        result = calculate_financial_metrics(
            1e308, 1e308, 0, 1e308, 1e308, 1e308, 1e308, 1e308,
            opening_equity=1e308,
        )
        self.assertEqual(result["return_on_equity_pct"], 100.0)

    def test_rejects_ambiguous_average_and_opening_equity(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "either average_equity"):
            calculate_financial_metrics(
                100, 40, 30, 10, 20, 10, 5, 20, 20, opening_equity=20
            )

    def test_none_is_rejected_as_missing_required_financial_data(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "revenue"):
            calculate_financial_metrics(None, 40, 30, 10, 20, 10, 5, 20)  # type: ignore[arg-type]

    def test_omitted_required_data_raises_type_error(self) -> None:
        with self.assertRaises(TypeError):
            calculate_financial_metrics(100, 40, 30, 10, 20, 10, 5)  # type: ignore[call-arg]

    def test_rejects_invalid_data_types_and_booleans(self) -> None:
        for invalid in ("100", None, [], {}, True):
            with self.subTest(invalid=invalid):
                with self.assertRaises(FinancialMetricsError):
                    calculate_financial_metrics(invalid, 40, 30, 10, 20, 10, 5, 20)  # type: ignore[arg-type]

    def test_rejects_nan_and_infinity_in_each_input_field(self) -> None:
        valid = [100, 40, 30, 10, 20, 10, 5, 20]
        for index, name in enumerate(
            (
                "revenue",
                "cost_of_goods_sold",
                "operating_expenses",
                "net_income",
                "current_assets",
                "current_liabilities",
                "total_debt",
                "total_equity",
            )
        ):
            for invalid in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=name, invalid=invalid):
                    values = valid.copy()
                    values[index] = invalid
                    with self.assertRaisesRegex(FinancialMetricsError, name):
                        calculate_financial_metrics(*values)

    def test_rejects_non_finite_optional_equity_inputs(self) -> None:
        for field in ("average_equity", "opening_equity"):
            for invalid in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, invalid=invalid):
                    kwargs = {field: invalid}
                    with self.assertRaisesRegex(FinancialMetricsError, field):
                        calculate_financial_metrics(
                            100, 40, 30, 10, 20, 10, 5, 20, **kwargs
                        )

    def test_handles_extremely_large_finite_amounts(self) -> None:
        result = calculate_financial_metrics(
            1e308, 1e308, 0, 1e308, 1e308, 1e308, 1e308, 1e308
        )
        self.assertEqual(result["operating_profit"], 0.0)
        self.assertEqual(result["current_ratio"], 1.0)
        self.assertEqual(result["debt_to_equity_ratio"], 1.0)
        self.assertEqual(result["net_profit_margin_pct"], 100.0)

    def test_rejects_unrepresentably_large_values_and_arithmetic_overflow(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "too large"):
            calculate_financial_metrics(10**1000, 0, 0, 1, 1, 1, 0, 1)
        with self.assertRaisesRegex(FinancialMetricsError, "Operating profit"):
            calculate_financial_metrics(0, 1.7e308, 1.7e308, 1, 1, 1, 0, 1)

    def test_debt_to_equity_uses_interest_bearing_debt_not_total_liabilities(self) -> None:
        # Interest-bearing debt is 200; other liabilities such as payables are
        # intentionally not an input and must not be added to total_debt.
        result = calculate_financial_metrics(100, 40, 30, 10, 20, 10, 200, 400)
        self.assertEqual(result["debt_to_equity_ratio"], 0.5)

    def test_rejects_negative_costs(self) -> None:
        with self.assertRaisesRegex(FinancialMetricsError, "cost_of_goods_sold"):
            calculate_financial_metrics(100, -1, 30, 10, 20, 10, 5, 20)


if __name__ == "__main__":
    unittest.main()
