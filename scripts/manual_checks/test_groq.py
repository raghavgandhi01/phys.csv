"""Quick debug — run: python tests/test_groq.py"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI

api_key = os.environ.get("GROQ_API_KEY")
print(f"API key present: {bool(api_key)}")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1",
)

models_to_try = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]

for model in models_to_try:
    print(f"\n--- Testing {model} ---")
    try:
        response = client.chat.completions.create(
            model=model,
            max_tokens=64,
            temperature=0.2,
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user",   "content": "Say: hello world"},
            ],
        )
        choice = response.choices[0]
        msg = choice.message
        print(f"  finish_reason : {choice.finish_reason}")
        print(f"  content       : {repr(msg.content)}")
        # reasoning models may put output here
        if hasattr(msg, "reasoning_content"):
            print(f"  reasoning_content: {repr(msg.reasoning_content)}")
    except Exception as e:
        print(f"  ERROR: {e}")
