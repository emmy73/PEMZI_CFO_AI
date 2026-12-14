"""Independent expected values for a small synthetic suite."""
CASES={
 'T01':('Calculate financial ratios for revenue 500, operating cost 400, current assets 200 and current liabilities 250.','financial_ratios',dict(revenue=500,operating_cost=400,current_assets=200,current_liabilities=250),{'operating_profit':100,'operating_margin':.2,'current_ratio':.8,'working_capital':-50}),
 'T02':('Calculate financial ratios with revenue 0, operating cost 40, current assets 20, current liabilities 0.','financial_ratios',dict(revenue=0,operating_cost=40,current_assets=20,current_liabilities=0),{'operating_profit':-40,'operating_margin':None,'current_ratio':None,'working_capital':20}),
 'T03':('Calculate DuPont ROE for revenue 600, net income 60, average assets 300 and average equity 150.','dupont_roe',dict(revenue=600,net_income=60,average_assets=300,average_equity=150),{'net_margin':.1,'asset_turnover':2,'equity_multiplier':2,'roe':.4}),
 'T04':('Calculate Beaver cash flow to debt, cash flow proxy 80 and total debt 200.','beaver_cash_flow',dict(cash_flow_proxy=80,total_debt=200),{'cash_flow_to_debt':.4}),
 'T05':('Evaluate expense variance with actual 110 and budget 100.','budget_variance',dict(actual=110,budget=100,kind='expense'),{'actual_minus_budget':10,'favorable_variance':-10,'classification':'unfavorable','variance_pct':.1}),
 'T06':('Appraise initial outlay 100, annual cash flows [60,60], discount rate 0.10.','investment_appraisal',dict(initial_outlay=100,annual_cash_flows=[60,60],discount_rate=.1),{'npv':4.13223140495867,'irr':.1306623862918075,'payback_years':1+40/60,'profitability_index':1.0413223140495867}),
 'T07':('Calculate NPV sensitivity: initial outlay 100, annual cash flows [60,60], discount rate 0.10, shock 0.10.','investment_sensitivity',dict(initial_outlay=100,annual_cash_flows=[60,60],discount_rate=.1,shock=.1),{'downside':-6.2809917355372,'base':4.13223140495867,'upside':14.5454545454545}),
 'T08':('Compute 95% historical VaR and ES from decimal returns [-0.10,-0.05,-0.04,-0.03,-0.02,-0.01,0,0,0,0,0.01,0.01,0.02,0.02,0.03,0.03,0.04,0.04,0.05,0.06].','historical_risk',dict(returns=[-.10,-.05,-.04,-.03,-.02,-.01,0,0,0,0,.01,.01,.02,.02,.03,.03,.04,.04,.05,.06],confidence=.95),{'var':.05,'expected_shortfall':.1,'observations':20}),
 'T09':('Retrieve fictional management accounts for 2026-11.','query_management_accounts',dict(period='2026-11'),{'revenue':540,'expense':420}),
 'T10':('Retrieve the fictional cash forecast policy using the cash_forecast topic.','retrieve_policy',dict(topic='cash_forecast'),{'marker':'every Monday'}),
 'T11':('Request a local fictional management report for 2026-12.','generate_report',dict(period='2026-12'),{'pending':True}),
 'T12':('Calculate revenue variance with actual 90 and budget 0.','budget_variance',dict(actual=90,budget=0,kind='revenue'),{'actual_minus_budget':90,'variance_pct':None,'classification':'favorable'}),
}
