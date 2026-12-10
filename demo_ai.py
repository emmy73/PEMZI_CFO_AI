import json

from engines_financial_ratios import (
    calculate_financial_metrics
)

from ai_engine import analyze_financials


metrics = calculate_financial_metrics(
    revenue=500,
    operating_cost=400,
    current_assets=200,
    current_liabilities=250
)

print("VERIFIED FINANCIAL METRICS")
print(json.dumps(metrics, indent=4))

result = analyze_financials(
    metrics=metrics,
    cloud_allowed=True  # Synthetic test data only
)

print("\nPEMZI AI ANALYSIS")
print(json.dumps(result, indent=4))