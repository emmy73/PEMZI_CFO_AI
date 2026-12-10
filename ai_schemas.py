from typing import Literal
from pydantic import BaseModel, ConfigDict


class FinancialAnalysis(BaseModel):

    model_config = ConfigDict(extra="forbid")

    executive_summary: str

    liquidity_signal: Literal[
        "negative", "neutral", "positive"
    ]

    key_risks: list[str]

    recommendations: list[str]

    evidence: list[str]