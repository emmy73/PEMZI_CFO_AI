import os
import json
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from openai import OpenAI
from ollama import Client

from ai_schemas import FinancialAnalysis
from ai_prompts import SYSTEM_PROMPT


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def validate_analysis(analysis, metrics):

    wc = metrics["working_capital"]

    expected = (
        "negative" if wc < 0
        else "positive" if wc > 0
        else "neutral"
    )

    if analysis.liquidity_signal != expected:
        raise ValueError(
            "Incorrect liquidity classification"
        )

    if not analysis.evidence:
        raise ValueError("No evidence supplied")

    if not set(analysis.evidence).issubset(metrics):
        raise ValueError("Unknown evidence reference")

    if "working_capital" not in analysis.evidence:
        raise ValueError("Liquidity evidence missing")

    if not analysis.recommendations:
        raise ValueError("No recommendations supplied")

    return analysis


def analyze_financials(
    metrics: dict,
    provider: str | None = None,
    cloud_allowed: bool = False
) -> dict:

    provider = (
        provider or os.getenv("AI_PROVIDER", "openai")
    ).strip().lower()

    payload = json.dumps(
        metrics,
        allow_nan=False
    )

    start = perf_counter()
    usage = {}

    if provider == "openai":

        if not cloud_allowed:
            raise PermissionError(
                "Cloud processing is not authorized"
            )

        model = os.environ["OPENAI_MODEL"]

        client = OpenAI(
            timeout=90.0,
            max_retries=1
        )

        response = client.responses.parse(
            model=model,
            instructions=SYSTEM_PROMPT,
            input=payload,
            text_format=FinancialAnalysis,
            max_output_tokens=2000,
            store=False
        )

        analysis = response.output_parsed

        if response.status != "completed" or analysis is None:
            raise RuntimeError(
                "Incomplete or unavailable AI response"
            )

        if response.usage:
            usage = {
                "input_tokens":
                    response.usage.input_tokens,
                "output_tokens":
                    response.usage.output_tokens
            }

    elif provider == "ollama":

        model = os.getenv(
            "OLLAMA_MODEL",
            "llama3.2:1b"
        )

        client = Client(
            host="http://127.0.0.1:11434",
            timeout=180.0
        )

        response = client.chat(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": (
                        "Return JSON for these metrics:\n"
                        + payload
                    )
                }
            ],
            format=FinancialAnalysis.model_json_schema(),
            options={
                "temperature": 0,
                "num_predict": 1024
            }
        )

        analysis = FinancialAnalysis.model_validate_json(
            response.message.content or ""
        )

        usage = {
            "input_tokens":
                response.prompt_eval_count,
            "output_tokens":
                response.eval_count
        }

    else:
        raise ValueError(
            f"Unsupported AI provider: {provider}"
        )

    analysis = validate_analysis(analysis, metrics)

    return {
        "provider": provider,
        "model": model,
        "elapsed_seconds": round(
            perf_counter() - start, 2
        ),
        "usage": usage,
        "status": "DRAFT_FOR_REVIEW",
        "analysis": analysis.model_dump()
    }