from typing import Literal
from pydantic import BaseModel, ConfigDict


EvidenceKey = Literal[
    "operating_profit",
    "operating_margin",
    "current_ratio",
    "working_capital"
]


class FinancialAnalysis(BaseModel):

    model_config = ConfigDict(extra="forbid")

    executive_summary: str

    liquidity_signal: Literal[
        "negative",
        "neutral",
        "positive"
    ]

    key_risks: list[str]

    recommendations: list[str]

    evidence: list[EvidenceKey]