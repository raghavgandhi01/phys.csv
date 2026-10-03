"""L2: Feature Completeness Agent — uses Groq (saves Gemini quota)"""
import json
from llm_client import llm_call, parse_json_response

COMPLETENESS_PROMPT = """You are a physics completeness checker.
You receive an enriched feature set for a physics scenario.
Your job: determine all physical constants and intermediate quantities needed.

Output ONLY valid JSON:
{
  "features_final": [
    {
      "name": "snake_case",
      "units": "unit",
      "range": [min, max],
      "physical_meaning": "description",
      "in_csv": true
    }
  ],
  "constants": {
    "constant_name": {
      "value": numeric_value,
      "units": "unit",
      "source": "where this value comes from"
    }
  },
  "completeness_verdict": "COMPLETE or INCOMPLETE",
  "missing_physics": "description of anything missing (empty if COMPLETE)",
  "physics_sub_steps": [
    "step 1: equation/model",
    "step 2: ...",
    "step N: ..."
  ]
}

RULES:
1. in_csv=true if variable varies meaningfully per data row.
2. Constants are fixed for all rows — use correct SI/domain values.
   Correct values: g=9.81 m/s², rho_air=1.225 kg/m³, R_gas=8.314 J/(mol·K)
3. For sport physics: include object mass, radius, drag coefficient as constants.
4. physics_sub_steps must be ordered from input to output (causal chain).
5. Output ONLY JSON — no markdown, no explanation.
"""

def check_completeness(l1_output: dict) -> dict:
    content = json.dumps({
        "scenario": l1_output.get("domain", "") + ": " + l1_output.get("physics_context", ""),
        "features": l1_output.get("features", []),
        "target": l1_output.get("target", {}),
        "domain_notes": l1_output.get("domain_knowledge_notes", ""),
    })
    text = llm_call(COMPLETENESS_PROMPT, content, prefer_groq=True)
    result = parse_json_response(text)
    return result or {}
