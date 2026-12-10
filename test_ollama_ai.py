import json

from ai_engine import analyze_financials

metrics = {
    "operating_profit": 100,
    "operating_margin": 0.20,
    "current_ratio": 0.80,
    "working_capital": -50
}

print("=" * 60)
print("PEMZI CFO AI — OLLAMA TEST")
print("=" * 60)

try:

    result = analyze_financials(
        metrics=metrics,
        provider="ollama",
        cloud_allowed=False
    )

    print(json.dumps(result, indent=4))

    print("\nOLLAMA AI TEST: PASSED")

except Exception as error:

    print("\nOLLAMA AI TEST: FAILED")
    print("Error Type:", type(error).__name__)
    print("Error Details:", str(error))

    if hasattr(error, "errors"):
        print(error.errors())