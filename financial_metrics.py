"""Financial statement metrics for a single reporting period."""

from __future__ import annotations

from math import isfinite
from typing import TypedDict


class FinancialMetricsError(ValueError):
    """Raised for invalid financial inputs or undefined financial ratios."""


class FinancialMetrics(TypedDict):
    """Calculated financial values; ratios are multiples unless marked percent."""

    revenue: float
    operating_profit: float
    net_profit_margin_pct: float
    current_ratio: float
    debt_to_equity_ratio: float
    return_on_equity_pct: float


def _validate_amount(
    name: str, value: int | float, *, allow_negative: bool = False
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FinancialMetricsError(f"{name} must be an integer or float.")

    try:
        amount = float(value)
    except OverflowError as exc:
        raise FinancialMetricsError(f"{name} is too large to represent.") from exc

    if not isfinite(amount):
        raise FinancialMetricsError(f"{name} must be finite.")
    if not allow_negative and amount < 0:
        raise FinancialMetricsError(f"{name} cannot be negative.")
    return amount


def _divide(numerator: float, denominator: float, metric: str) -> float:
    if denominator <= 0:
        raise FinancialMetricsError(
            f"{metric} is undefined when its denominator is zero or negative."
        )
    result = numerator / denominator
    if not isfinite(result):
        raise FinancialMetricsError(f"{metric} is outside the supported numeric range.")
    return result


def _percentage(numerator: float, denominator: float, metric: str) -> float:
    result = _divide(numerator, denominator, metric) * 100
    if not isfinite(result):
        raise FinancialMetricsError(f"{metric} is outside the supported numeric range.")
    return result


def calculate_financial_metrics(
    revenue: int | float,
    cost_of_goods_sold: int | float,
    operating_expenses: int | float,
    net_income: int | float,
    current_assets: int | float,
    current_liabilities: int | float,
    total_debt: int | float,
    total_equity: int | float,
    average_equity: int | float | None = None,
    opening_equity: int | float | None = None,
) -> FinancialMetrics:
    """Calculate key profitability, liquidity, leverage, and return measures.

    Formulas: operating profit = revenue - cost of goods sold - operating
    expenses; net profit margin = net income / revenue * 100; current ratio =
    current assets / current liabilities; debt-to-equity = interest-bearing
    debt / period-end equity; return on equity = net income / average equity
    * 100. Margin and ROE are percentages; the two liquidity/leverage ratios
    are multiples. ``total_debt`` means interest-bearing debt, not total
    liabilities.

    Return on equity uses the average of ``opening_equity`` and period-end
    ``total_equity`` when opening equity is provided. Otherwise it uses the
    explicit ``average_equity`` when provided, falling back to period-end
    equity as a documented proxy when average equity is unavailable. Supplying
    both ``opening_equity`` and ``average_equity`` is ambiguous and rejected.

    All required fields must be provided as finite integers or floats (not
    booleans); ``None`` is not a valid value for a required field. Revenue,
    costs, assets, liabilities, and interest-bearing debt must be non-negative.
    Net income and equity may be negative financial results, but debt-to-equity
    and return on equity are undefined/not meaningful when their equity
    denominator is zero or negative. Zero revenue likewise makes net profit
    margin undefined, and zero current liabilities makes current ratio
    undefined. Undefined ratios raise :class:`FinancialMetricsError`; they are
    never substituted with zero. Negative operating profit and net income are
    valid results. Calculations use binary floating-point and are not rounded;
    use decimal arithmetic for ledger-grade currency precision.

    Args:
        revenue: Total revenue for the reporting period.
        cost_of_goods_sold: Direct costs attributable to goods or services sold.
        operating_expenses: Other operating costs for the reporting period.
        net_income: Profit after interest, tax, and other non-operating items.
        current_assets: Assets expected to be realized within one year.
        current_liabilities: Obligations due within one year.
        total_debt: Interest-bearing debt, excluding non-interest-bearing
            liabilities such as trade payables.
        total_equity: Shareholders' equity at the reporting date (closing equity).
        average_equity: Average shareholders' equity during the period, if known.
            Mutually exclusive with ``opening_equity``.
        opening_equity: Shareholders' equity at the start of the period. When
            provided, ROE uses the arithmetic average of this and ``total_equity``.

    Returns:
        A mapping with revenue, operating profit, and the four requested ratios.

    Raises:
        FinancialMetricsError: If data is missing/invalid, equity inputs are
            ambiguous, a value overflows supported numeric range, or a ratio
            is undefined or not meaningful.
    """
    amounts = {
        "revenue": _validate_amount("revenue", revenue),
        "cost_of_goods_sold": _validate_amount("cost_of_goods_sold", cost_of_goods_sold),
        "operating_expenses": _validate_amount("operating_expenses", operating_expenses),
        "net_income": _validate_amount("net_income", net_income, allow_negative=True),
        "current_assets": _validate_amount("current_assets", current_assets),
        "current_liabilities": _validate_amount("current_liabilities", current_liabilities),
        "total_debt": _validate_amount("total_debt", total_debt),
        "total_equity": _validate_amount("total_equity", total_equity, allow_negative=True),
    }

    roe_equity = (
        _validate_amount("average_equity", average_equity, allow_negative=True)
        if average_equity is not None
        else amounts["total_equity"]
    )
    if opening_equity is not None:
        if average_equity is not None:
            raise FinancialMetricsError(
                "Provide either average_equity or opening_equity, not both."
            )
        opening = _validate_amount("opening_equity", opening_equity, allow_negative=True)
        roe_equity = opening / 2 + amounts["total_equity"] / 2
        if not isfinite(roe_equity):
            raise FinancialMetricsError(
                "Average equity is outside the supported numeric range."
            )

    operating_profit = (
        amounts["revenue"]
        - amounts["cost_of_goods_sold"]
        - amounts["operating_expenses"]
    )
    if not isfinite(operating_profit):
        raise FinancialMetricsError("Operating profit is outside the supported numeric range.")

    return {
        "revenue": amounts["revenue"],
        "operating_profit": operating_profit,
        "net_profit_margin_pct": _percentage(
            amounts["net_income"], amounts["revenue"], "Net profit margin"
        ),
        "current_ratio": _divide(
            amounts["current_assets"], amounts["current_liabilities"], "Current ratio"
        ),
        "debt_to_equity_ratio": _divide(
            amounts["total_debt"], amounts["total_equity"], "Debt-to-equity ratio"
        ),
        "return_on_equity_pct": _percentage(
            amounts["net_income"], roe_equity, "Return on equity"
        ),
    }
