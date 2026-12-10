import pandas as pd
from pathlib import Path

from ai_engine import analyze_financials

from engines_financial_ratios import (
    calculate_financial_metrics
)


cases = {
    "Healthy": (500, 350, 300, 150),
    "Liquidity Pressure": (500, 400, 200, 250),
    "Operating Loss": (400, 500, 150, 300),
    "Zero Revenue": (0, 100, 200, 250),
    "Zero Liabilities": (500, 400, 200, 0),
    "Break Even": (500, 500, 250, 250)
}

providers = ["openai", "ollama"]

records = []

for provider in providers:

    for case, values in cases.items():

        metrics = calculate_financial_metrics(*values)

        try:

            result = analyze_financials(
                metrics,
                provider=provider,
                cloud_allowed=True  # Synthetic data
            )

            records.append({
                "Provider": provider,
                "Model": result["model"],
                "Test Case": case,
                "Status": "PASS",
                "Seconds": result["elapsed_seconds"],
                "Input Tokens": result["usage"].get(
                    "input_tokens"
                ),
                "Output Tokens": result["usage"].get(
                    "output_tokens"
                ),
                "Summary": result["analysis"][
                    "executive_summary"
                ],
                "Recommendations": "; ".join(
                    result["analysis"]["recommendations"]
                ),
                "Human Review Score": None
            })

        except Exception as error:

            records.append({
                "Provider": provider,
                "Test Case": case,
                "Status": "FAIL",
                "Error": type(error).__name__
            })


report = pd.DataFrame(records)

Path("outputs").mkdir(exist_ok=True)

report.to_excel(
    "outputs/PEMZI_AI_Benchmark.xlsx",
    index=False
)

print(report.to_string(index=False))
print("\nBenchmark report generated.")