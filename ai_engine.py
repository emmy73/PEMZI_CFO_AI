import os
import json
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from openai import OpenAI
from ollama import Client

from ai_schemas import FinancialAnalysis
from ai_prompts import SYSTEM_PROMPT


# ROOT = Path(__file__).resolve().parents[1]
# load_dotenv(ROOT / ".env")

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

if not ENV_PATH.is_file():
    raise FileNotFoundError(
        f"Environment file not found: {ENV_PATH}"
    )

load_dotenv(ENV_PATH)

print("ENV file:", ENV_PATH)
print("API Key Loaded:", bool(os.getenv("OPENAI_API_KEY")))
print("Selected Model:", os.getenv("OPENAI_MODEL"))

# def validate_analysis(analysis, metrics):

#     wc = metrics["working_capital"]

#     expected = (
#         "negative" if wc < 0
#         else "positive" if wc > 0
#         else "neutral"
#     )

#     if analysis.liquidity_signal != expected:
#         raise ValueError(
#             "Incorrect liquidity classification"
#         )

#     if not analysis.evidence:
#         raise ValueError("No evidence supplied")

#     # if not set(analysis.evidence).issubset(metrics):
#     #     raise ValueError("Unknown evidence reference")

#     unknown_evidence = set(analysis.evidence) - set(metrics)

#     if unknown_evidence:
#         raise ValueError(
#             f"Unknown evidence references: {sorted(unknown_evidence)}. "
#             f"Allowed references: {sorted(metrics.keys())}"
#         )
        
    
#     if "working_capital" not in analysis.evidence:
#         raise ValueError("Liquidity evidence missing")

#     if not analysis.recommendations:
#         raise ValueError("No recommendations supplied")

#     return analysis

# def validate_analysis(analysis, metrics):

#     if "working_capital" not in metrics:
#         raise ValueError(
#             "Required working capital metric missing."
#         )

#     wc = metrics["working_capital"]

#     if wc is None:
#         raise ValueError(
#             "Working capital value is unavailable."
#         )

#     # Validate liquidity classification
#     expected = (
#         "negative" if wc < 0
#         else "positive" if wc > 0
#         else "neutral"
#     )

#     if analysis.liquidity_signal != expected:
#         raise ValueError(
#             f"Incorrect liquidity classification. "
#             f"Expected: {expected}. "
#             f"Received: {analysis.liquidity_signal}"
#         )

#     # Validate evidence availability
#     if not analysis.evidence:
#         raise ValueError("No evidence supplied.")

#     valid_evidence = {
#         key for key, value in metrics.items()
#         if value is not None
#     }

#     unknown_evidence = (
#         set(analysis.evidence) - valid_evidence
#     )

#     unknown_evidence = set(analysis.evidence) - set(metrics)

#     if unknown_evidence:
#         raise ValueError(
#             f"Unknown evidence references: {sorted(unknown_evidence)}. "
#             f"Allowed references: {sorted(metrics.keys())}"
#         )
    
#     if unknown_evidence:
#         raise ValueError(
#             f"Unknown or unavailable evidence: "
#             f"{sorted(unknown_evidence)}. "
#             f"Allowed: {sorted(valid_evidence)}"
#         )

#     # Working capital evidence is mandatory
#     if "working_capital" not in analysis.evidence:
#         raise ValueError(
#             "Mandatory working capital evidence missing."
#         )

#     # Validate recommendations
#     if not analysis.recommendations:
#         raise ValueError(
#             "No management recommendations supplied."
#         )

#     print("\nAI RESPONSE VALIDATION: PASSED")
#     print("Liquidity Signal:", analysis.liquidity_signal)
#     print("Verified Evidence:", analysis.evidence)

#     return analysis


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

        # model = os.environ["OPENAI_MODEL"]
        
        model = os.getenv("OPENAI_MODEL")

        if not model or not model.strip():
            raise ValueError(
                "OPENAI_MODEL is missing from the .env file."
                )

        model = model.strip()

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

    # elif provider == "ollama":

    #     model = os.getenv(
    #         "OLLAMA_MODEL",
    #         "llama3.2:1b"
    #     )

    #     client = Client(
    #         host="http://127.0.0.1:11434",
    #         timeout=180.0
    #     )

    #     response = client.chat(
    #         model=model,
    #         messages=[
    #             {
    #                 "role": "system",
    #                 "content": SYSTEM_PROMPT
    #             },
    #             {
    #                 "role": "user",
    #                 "content": (
    #                     "Return JSON for these metrics:\n"
    #                     + payload
    #                 )
    #             }
    #         ],
    #         format=FinancialAnalysis.model_json_schema(),
    #         options={
    #             "temperature": 0,
    #             "num_predict": 1024
    #         }
    #     )
    
    elif provider == "ollama":

        model = os.getenv(
            "OLLAMA_MODEL",
            "llama3.2:1b"
        )

        client = Client(
            host=os.getenv("OLLAMA_HOST",
            host="http://127.0.0.1:11434"),
            timeout=300.0
        )

        schema = FinancialAnalysis.model_json_schema()

        allowed_evidence = [
            key for key, value in metrics.items()
            if value is not None
        ]

        user_prompt = f"""
    Analyze the following verified financial metrics:

    {payload}

    Allowed evidence identifiers:
    {json.dumps(allowed_evidence)}

    Requirements:
    1. Return only valid JSON.
    2. Include all required fields.
    3. Use exact evidence identifiers.
    4. Include working_capital in evidence.
    5. Do not invent financial figures.
    6. Do not include markdown or code fences.
    7. Keep the response concise.

    Required JSON schema:

    {json.dumps(schema)}
    """

        response = client.chat(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ],
            format=schema,
            stream=False,
            options={
                "temperature": 0,
                "num_gpu":0,
                "num_ctx": 2048,
                "num_predict": 1024,
                "num_batch":64
            }
        )

        raw_response = response.message.content or ""

        # Development diagnostics — synthetic data only
        print("\nOLLAMA MODEL:", model)
        print("Completion reason:", response.done_reason)

        print("\nOLLAMA RAW RESPONSE:")
        print(raw_response)

        analysis = FinancialAnalysis.model_validate_json(
            raw_response
        )

        usage = {
            "input_tokens":
                response.prompt_eval_count,
            "output_tokens":
                response.eval_count
        }
    
    
    
    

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

    # if not set(analysis.evidence).issubset(metrics):
    #     raise ValueError("Unknown evidence reference")

    unknown_evidence = set(analysis.evidence) - set(metrics)

    if unknown_evidence:
        raise ValueError(
            f"Unknown evidence references: {sorted(unknown_evidence)}. "
            f"Allowed references: {sorted(metrics.keys())}"
        )
        
    
    if "working_capital" not in analysis.evidence:
        raise ValueError("Liquidity evidence missing")

    if not analysis.recommendations:
        raise ValueError("No recommendations supplied")

    return analysis

def validate_analysis(analysis, metrics):

    if "working_capital" not in metrics:
        raise ValueError(
            "Required working capital metric missing."
        )

    wc = metrics["working_capital"]

    if wc is None:
        raise ValueError(
            "Working capital value is unavailable."
        )

    # Validate liquidity classification
    expected = (
        "negative" if wc < 0
        else "positive" if wc > 0
        else "neutral"
    )

    if analysis.liquidity_signal != expected:
        raise ValueError(
            f"Incorrect liquidity classification. "
            f"Expected: {expected}. "
            f"Received: {analysis.liquidity_signal}"
        )

    # Validate evidence availability
    if not analysis.evidence:
        raise ValueError("No evidence supplied.")

    valid_evidence = {
        key for key, value in metrics.items()
        if value is not None
    }

    unknown_evidence = (
        set(analysis.evidence) - valid_evidence
    )

    unknown_evidence = set(analysis.evidence) - set(metrics)

    if unknown_evidence:
        raise ValueError(
            f"Unknown evidence references: {sorted(unknown_evidence)}. "
            f"Allowed references: {sorted(metrics.keys())}"
        )
    
    if unknown_evidence:
        raise ValueError(
            f"Unknown or unavailable evidence: "
            f"{sorted(unknown_evidence)}. "
            f"Allowed: {sorted(valid_evidence)}"
        )

    # Working capital evidence is mandatory
    if "working_capital" not in analysis.evidence:
        raise ValueError(
            "Mandatory working capital evidence missing."
        )

    # Validate recommendations
    if not analysis.recommendations:
        raise ValueError(
            "No management recommendations supplied."
        )

    print("\nAI RESPONSE VALIDATION: PASSED")
    print("Liquidity Signal:", analysis.liquidity_signal)
    print("Verified Evidence:", analysis.evidence)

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

        # model = os.environ["OPENAI_MODEL"]
        
        model = os.getenv("OPENAI_MODEL")

        if not model or not model.strip():
            raise ValueError(
                "OPENAI_MODEL is missing from the .env file."
                )

        model = model.strip()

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
            "llama3.2:3b"
        )

        host = os.getenv(
            "OLLAMA_HOST",
            "http://127.0.0.1:11435"
        )

        num_gpu = int(
            os.getenv("OLLAMA_NUM_GPU", "0")
        )

        num_ctx = int(
            os.getenv("OLLAMA_NUM_CTX", "2048")
        )

        num_batch = int(
            os.getenv("OLLAMA_NUM_BATCH", "64")
        )

        num_predict = int(
            os.getenv("OLLAMA_NUM_PREDICT", "1024")
        )

        timeout = float(
            os.getenv("OLLAMA_TIMEOUT", "300")
        )

        print("\nOLLAMA CONFIGURATION")
        print("Model:", model)
        print("Host:", host)
        print("GPU Layers:", num_gpu)
        print("Context:", num_ctx)
        print("Batch Size:", num_batch)

        client = Client(
            host=host,
            timeout=timeout
        )

        schema = FinancialAnalysis.model_json_schema()

        allowed_evidence = [
            key for key, value in metrics.items()
            if value is not None
        ]

        user_prompt = f"""
    Analyze these verified financial metrics:

    {payload}

    Allowed evidence identifiers:
    {json.dumps(allowed_evidence)}

    Mandatory requirements:
    - Return valid JSON only.
    - Include all required fields.
    - Use exact evidence identifiers.
    - Include working_capital in evidence.
    - Do not invent figures.
    - Keep the analysis concise.

    Required JSON schema:
    {json.dumps(schema)}
    """

        response = client.chat(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ],
            format=schema,
            stream=False,
            keep_alive="5m",
            options={
                "temperature": 0,
                "num_gpu": num_gpu,
                "num_ctx": num_ctx,
                "num_batch": num_batch,
                "num_predict": num_predict
            }
        )

        raw_response = response.message.content or ""

        print("\nCOMPLETION REASON:")
        print(response.done_reason)

        print("\nOLLAMA RAW RESPONSE:")
        print(raw_response)

        analysis = FinancialAnalysis.model_validate_json(
            raw_response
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



# def validate_analysis(analysis, metrics):

#     if "working_capital" not in metrics:
#         raise ValueError(
#             "Required working capital metric missing."
#         )

#     wc = metrics["working_capital"]

#     if wc is None:
#         raise ValueError(
#             "Working capital value is unavailable."
#         )

#     # Validate liquidity classification
#     expected = (
#         "negative" if wc < 0
#         else "positive" if wc > 0
#         else "neutral"
#     )

#     if analysis.liquidity_signal != expected:
#         raise ValueError(
#             f"Incorrect liquidity classification. "
#             f"Expected: {expected}. "
#             f"Received: {analysis.liquidity_signal}"
#         )

#     # Validate evidence availability
#     if not analysis.evidence:
#         raise ValueError("No evidence supplied.")

#     valid_evidence = {
#         key for key, value in metrics.items()
#         if value is not None
#     }

#     unknown_evidence = (
#         set(analysis.evidence) - valid_evidence
#     )

#     if unknown_evidence:
#         raise ValueError(
#             f"Unknown or unavailable evidence: "
#             f"{sorted(unknown_evidence)}. "
#             f"Allowed: {sorted(valid_evidence)}"
#         )

#     # Working capital evidence is mandatory
#     if "working_capital" not in analysis.evidence:
#         raise ValueError(
#             "Mandatory working capital evidence missing."
#         )

#     # Validate recommendations
#     if not analysis.recommendations:
#         raise ValueError(
#             "No management recommendations supplied."
#         )

#     print("\nAI RESPONSE VALIDATION: PASSED")
#     print("Liquidity Signal:", analysis.liquidity_signal)
#     print("Verified Evidence:", analysis.evidence)

#     return analysis