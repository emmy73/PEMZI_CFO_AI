def calculate_financial_metrics(
    revenue: float,
    operating_cost: float,
    current_assets: float,
    current_liabilities: float
) -> dict:

    operating_profit = revenue - operating_cost

    operating_margin = (
        operating_profit / revenue
        if revenue > 0 else None
    )

    current_ratio = (
        current_assets / current_liabilities
        if current_liabilities > 0 else None
    )

    working_capital = (
        current_assets - current_liabilities
    )

    return {
        "operating_profit": operating_profit,
        "operating_margin": operating_margin,
        "current_ratio": current_ratio,
        "working_capital": working_capital
    }