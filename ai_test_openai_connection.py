import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI()

response = client.responses.create(
    model=os.environ["OPENAI_MODEL"],
    input=(
        "Confirm that the PEMZI CFO AI "
        "connection is successful in one sentence."
    )
)

print(response.output_text)