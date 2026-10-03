"""L0: Intent Parser — uses Groq (saves Gemini quota)"""
import json
from llm_client import llm_call, parse_json_response

INTENT_PARSER_PROMPT = """You are a dataset request parser.
Extract only what the user explicitly stated. Do not infer or add anything.

Output ONLY valid JSON:
{
  "scenario": "one sentence describing what the user wants",
  "features_mentioned": ["exactly_as_user_said_in_snake_case"],
  "target": "target variable name in snake_case",
  "n_rows": integer or 5000 if not specified,
  "extra_notes": "any other constraints the user mentioned"
}

Rules:
- If user did not mention features, set features_mentioned to []
- Convert all names to snake_case
- Do not add physics knowledge yet
- n_rows: if user said "10000 rows" set 10000, default 5000
"""

def parse_intent(user_text: str) -> dict:
    text = llm_call(INTENT_PARSER_PROMPT, user_text, prefer_groq=True)
    result = parse_json_response(text)
    if result and result.get("scenario"):
        return result
    return {"scenario": user_text, "features_mentioned": [], "target": "target", "n_rows": 5000, "extra_notes": ""}
