import pytest

from engines_financial_ratios import (
    calculate_financial_metrics
)

def test_operating_profit():

    result = calculate_financial_metrics(
        500, 400, 200, 250
    )

    assert result["operating_profit"] == 100

def test_operating_margin():

    result = calculate_financial_metrics(
        500, 400, 200, 250
    )

    assert result["operating_margin"] == pytest.approx(0.20)

def test_current_ratio():

    result = calculate_financial_metrics(
        500, 400, 200, 250
    )

    assert result["current_ratio"] == pytest.approx(0.80)

def test_working_capital():

    result = calculate_financial_metrics(
        500, 400, 200, 250
    )

    assert result["working_capital"] == -50

def test_zero_current_liabilities():

    result = calculate_financial_metrics(
        500, 400, 200, 0
    )

    assert result["current_ratio"] is None

def test_zero_revenue():

    result = calculate_financial_metrics(
        0, 400, 200, 250
    )

    assert result["operating_margin"] is None