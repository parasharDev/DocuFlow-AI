# Save as test.py and run: python test.py

import os
import boto3
from dotenv import load_dotenv

load_dotenv()

client = boto3.client("bedrock-runtime", region_name="eu-north-1")

response = client.converse(
    modelId="openai.gpt-oss-120b-1:0",
    messages=[{"role": "user", "content": [{"text": "In one sentence, what is Amazon Bedrock?"}]}],
    inferenceConfig={"maxTokens": 512},
)

print(response["output"]["message"]["content"][0]["text"])
usage = response["usage"]
print(f"\n[{usage['inputTokens']} in, {usage['outputTokens']} out]")