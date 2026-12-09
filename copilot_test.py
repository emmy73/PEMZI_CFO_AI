"""Altman Z-Score calculation for publicly traded manufacturing companies."""

from __future__ import annotations

from math import isfinite
from typing import Literal, TypedDict


class AltmanZScoreResult(TypedDict):
    """Altman Z-Score and its conventional distress-zone classification."""

    z_score: float
    classification: Literal["safe", "grey", "distress"]


class AltmanZScoreInputError(ValueError):
    """Raised when financial inputs are invalid or the score is undefined."""


def _validate_amount(name: str, value: int | float, *, allow_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AltmanZScoreInputError(f"{name} must be an integer or float.")

    try:
        amount = float(value)
    except OverflowError as exc:
        raise AltmanZScoreInputError(f"{name} is too large to represent.") from exc

    if not isfinite(amount):
        raise AltmanZScoreInputError(f"{name} must be finite.")
    if not allow_negative and amount < 0:
        raise AltmanZScoreInputError(f"{name} cannot be negative.")
    return amount


def _ratio(numerator: float, denominator: float, name: str) -> float:
    if denominator <= 0:
        raise AltmanZScoreInputError(f"{name} requires a positive denominator.")
    result = numerator / denominator
    if not isfinite(result):
        raise AltmanZScoreInputError(f"{name} is outside the supported numeric range.")
    return result


def calculate_altman_z_score(
    working_capital: int | float,
    total_assets: int | float,
    retained_earnings: int | float,
    ebit: int | float,
    market_value_equity: int | float,
    total_liabilities: int | float,
    sales: int | float,
) -> AltmanZScoreResult:
    """Calculate the original Altman Z-Score for a public manufacturer.

    The formula is:
    ``1.2*(working_capital/total_assets) + 1.4*(retained_earnings/total_assets)
    + 3.3*(EBIT/total_assets) + 0.6*(market_value_equity/total_liabilities)
    + 1.0*(sales/total_assets)``.

    Conventional interpretation: ``z_score >= 3.0`` is the safe zone,
    ``1.81 <= z_score < 3.0`` is the grey zone, and ``z_score < 1.81`` is the
    distress zone. These are screening thresholds, not a guarantee of
    solvency or default, and this original model is not intended for private
    companies, non-manufacturers, or financial institutions.

    Args:
        working_capital: Current assets less current liabilities.
        total_assets: Total assets; must be positive.
        retained_earnings: Accumulated retained earnings; may be negative.
        ebit: Earnings before interest and taxes; may be negative.
        market_value_equity: Market capitalization; must be non-negative.
        total_liabilities: Total liabilities; must be positive.
        sales: Revenue for the period; must be non-negative.

    Returns:
        A mapping with the numeric ``z_score`` and ``classification``.

    Raises:
        AltmanZScoreInputError: If an input is non-numeric, non-finite,
            impermissibly negative, or a required denominator is not positive.
    """
    wc = _validate_amount("working_capital", working_capital, allow_negative=True)
    assets = _validate_amount("total_assets", total_assets)
    retained = _validate_amount("retained_earnings", retained_earnings, allow_negative=True)
    operating_profit = _validate_amount("ebit", ebit, allow_negative=True)
    market_equity = _validate_amount("market_value_equity", market_value_equity)
    liabilities = _validate_amount("total_liabilities", total_liabilities)
    revenue = _validate_amount("sales", sales)
    if assets == 0:
        raise AltmanZScoreInputError("total_assets must be greater than zero.")
    if liabilities == 0:
        raise AltmanZScoreInputError("total_liabilities must be greater than zero.")

    score = (
        1.2 * _ratio(wc, assets, "Working capital to total assets")
        + 1.4 * _ratio(retained, assets, "Retained earnings to total assets")
        + 3.3 * _ratio(operating_profit, assets, "EBIT to total assets")
        + 0.6 * _ratio(market_equity, liabilities, "Market equity to total liabilities")
        + _ratio(revenue, assets, "Sales to total assets")
    )
    if not isfinite(score):
        raise AltmanZScoreInputError("Calculated Z-Score is outside the supported numeric range.")

    if score >= 3.0:
        classification: Literal["safe", "grey", "distress"] = "safe"
    elif score >= 1.81:
        classification = "grey"
    else:
        classification = "distress"

    return {"z_score": score, "classification": classification}
