"""L1: Domain Range Enricher — uses Groq (saves Gemini quota)"""
import json
from llm_client import llm_call, parse_json_response

DOMAIN_ENRICHER_PROMPT = """You are a physics domain expert and dataset design specialist.
You receive a scenario description and a list of feature names the user mentioned.
Your job: enrich each feature with correct physical meaning, realistic ranges, and units
based on your domain knowledge — NOT on what the user said.

You may also:
- REMOVE features that are physically irrelevant or redundant for computing the target
- ADD features that are physically essential but missing (mark system_added=true)

Output ONLY valid JSON:
{
  "domain": "precise physics domain name",
  "physics_context": "ordered physics sub-steps: step1 -> step2 -> step3",
  "features": [
    {
      "name": "snake_case_name",
      "units": "SI unit string",
      "range": [realistic_min, realistic_max],
      "physical_meaning": "what this variable represents physically",
      "system_added": false,
      "removal_reason": null
    }
  ],
  "features_removed": [
    {"name": "feature_name", "reason": "why removed"}
  ],
  "target": {
    "name": "target_variable",
    "units": "unit",
    "expected_range": [realistic_min, realistic_max],
    "physical_meaning": "what this represents"
  },
  "domain_knowledge_notes": "key physics facts that constrain this problem"
}

CRITICAL RULES:
1. Ranges must come from real-world physics/domain data.
   cricket ball delivery: 18-45 m/s. Cricket six distance: 30-120 m (max ever recorded ~130m).
2. expected_range for target must be physically realistic — never theoretical maximum without dissipation.
3. Mark system_added=true ONLY for features you are adding that the user did not mention.
4. Output ONLY JSON — no markdown, no explanation.
"""

def enrich_domain(l0_output: dict) -> dict:
    user_content = json.dumps({
        "scenario": l0_output.get("scenario", ""),
        "features_mentioned": l0_output.get("features_mentioned", []),
        "target": l0_output.get("target", ""),
        "extra_notes": l0_output.get("extra_notes", ""),
    })
    text = llm_call(DOMAIN_ENRICHER_PROMPT, user_content, prefer_groq=True)
    result = parse_json_response(text)
    return result or {}
