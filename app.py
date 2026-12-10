import streamlit as st

from engines_financial_ratios import (calculate_financial_metrics)

st.set_page_config(
    page_title="PEMZI CFO AI",
    page_icon="📊",
    layout="wide"
)

st.title("PEMZI CFO AI")

st.subheader(
    "Financial Performance and Risk Analysis"
)

st.caption("Development Prototype | Version 0.1.0")

st.sidebar.header("Financial Inputs (₦ Million)")

revenue = st.sidebar.number_input(
    "Revenue", min_value=0.0, value=500.0
)

operating_cost = st.sidebar.number_input(
    "Operating Costs", min_value=0.0, value=400.0
)

current_assets = st.sidebar.number_input(
    "Current Assets", min_value=0.0, value=200.0
)

current_liabilities = st.sidebar.number_input(
    "Current Liabilities",
    min_value=0.0,
    value=250.0
)

metrics = calculate_financial_metrics(
    revenue,
    operating_cost,
    current_assets,
    current_liabilities
)

profit = metrics["operating_profit"]
margin = metrics["operating_margin"]
ratio = metrics["current_ratio"]
wc = metrics["working_capital"]

c1, c2, c3, c4 = st.columns(4)

c1.metric("Operating Profit", f"₦{profit:,.2f}m")

c2.metric(
    "Operating Margin",
    f"{margin:.2%}" if margin is not None else "N/A"
)

c3.metric(
    "Current Ratio",
    f"{ratio:.2f}x" if ratio is not None else "N/A"
)

c4.metric("Working Capital", f"₦{wc:,.2f}m")

st.divider()

st.subheader("Financial Risk Assessment")

if wc < 0:
    st.error(
        "Negative working capital. "
        "Investigate short-term liquidity pressure."
    )
elif wc == 0:
    st.warning("The company has zero working capital.")
else:
    st.success("The company has positive working capital.")

if profit < 0:
    st.error("The company is recording an operating loss.")
elif profit == 0:
    st.warning("The company is operating at break-even.")
else:
    st.success("The company is generating an operating profit.")

st.divider()

st.subheader("Management Recommendation")

if wc < 0:
    st.write(
        "Review receivables recovery, cash forecasting, "
        "payment obligations and short-term financing."
    )
else:
    st.write(
        "Monitor profitability, cash conversion "
        "and working capital efficiency."
    )

st.caption(
    "Illustrative financial analysis. "
    "Not a certified financial assessment."
)

from ai_engine import analyze_financials

st.divider()

st.header("PEMZI AI Financial Copilot")

provider = st.selectbox(
    "Select AI Engine",
    ["openai", "ollama"]
)

authorized = st.checkbox(
    "I confirm this is synthetic test data"
)

if st.button("Generate AI Financial Analysis"):

    if not authorized:
        st.warning("Use synthetic test data only.")

    else:
        try:
            with st.spinner("Analyzing financial data..."):

                result = analyze_financials(
                    metrics=metrics,
                    provider=provider,
                    cloud_allowed=authorized
                )

            analysis = result["analysis"]

            st.subheader("Executive Summary")
            st.write(analysis["executive_summary"])

            st.subheader("Key Risks")

            for risk in analysis["key_risks"]:
                st.write("-", risk)

            st.subheader("Management Recommendations")

            for action in analysis["recommendations"]:
                st.write("-", action)

            st.subheader("Evidence")

            for item in analysis["evidence"]:
                st.write(item, metrics[item])

            st.caption(
                f"Model: {result['model']} | "
                f"Time: {result['elapsed_seconds']} sec"
            )

            st.json(result["usage"])

            st.warning("Draft — requires human review.")

        # except Exception as error:

        #     st.error(
        #         f"AI analysis failed: "
        #         f"{type(error).__name__}"
        #     )

        #     st.info(
        #         "Verified financial calculations "
        #         "remain available."
        #     )
        
        except Exception as error:

            st.error(
                f"AI analysis failed: "
                f"{type(error).__name__}"
            )

            st.info(
                "Verified financial calculations "
                "remain available."
            )

            with st.expander("Technical Error Details"):

                st.code(str(error))

                if hasattr(error, "errors"):
                    st.json(error.errors())