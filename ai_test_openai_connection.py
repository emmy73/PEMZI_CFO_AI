import os
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from openai import OpenAI, APIError

# Load environment variables
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

api_key = os.getenv("OPENAI_API_KEY")
model = os.getenv("OPENAI_MODEL")

print("=" * 60)
print("PEMZI CFO AI — API CONNECTION TEST")
print("=" * 60)

print("API Key Loaded:", bool(api_key))
print("Selected Model:", model)

try:
    if not api_key:
        raise ValueError("API key is missing.")

    if not model:
        raise ValueError("Model is not configured.")

    client = OpenAI(
        api_key=api_key,
        timeout=60.0
    )

    start = perf_counter()

    response = client.responses.create(
        model=model,
        input="What is 2 + 2? Reply with only the answer.",
        max_output_tokens=500,
        store=False
    )

    elapsed = perf_counter() - start

    print("\nAPI Status:", response.status)
    print("Response ID:", response.id)
    print("Model Used:", response.model)
    print("AI Response:", response.output_text)
    print(f"Response Time: {elapsed:.2f} seconds")

    if response.usage:
        print("Input Tokens:", response.usage.input_tokens)
        print("Output Tokens:", response.usage.output_tokens)
        print("Total Tokens:", response.usage.total_tokens)

    if response.status == "completed":
        print("\nAPI CONNECTION: SUCCESSFUL")

        if response.output_text.strip() == "4":
            print("FUNCTIONAL TEST: PASSED")
        else:
            print("FUNCTIONAL TEST: REVIEW REQUIRED")
    else:
        print("\nAPI RESPONSE: INCOMPLETE OR FAILED")

except APIError as error:
    print("\nAPI CONNECTION TEST: FAILED")
    print("Error Type:", type(error).__name__)
    print("Error Details:", error)

except Exception as error:
    print("\nTEST FAILED:", str(error))

print("=" * 60)