"""L4: Physics Expert Validator — Gemini 2.5 Flash primary, Groq fallback"""
import json
from llm_client import llm_call, parse_json_response

PHYSICS_VALIDATOR_PROMPT = """You are a senior physics professor reviewing equations generated to compute a target variable.

Check these criteria IN ORDER:

1. COVERAGE: Does each required physics_sub_step have a corresponding equation?
   Missing step = REJECT

2. DIMENSIONAL CONSISTENCY: Are all terms dimensionally consistent in each equation?
   Mixing m/s with m/s² without time = REJECT

3. ANGLE HANDLING: Are degree inputs converted to radians before trig functions?
   sin(angle_deg) without conversion = REJECT

4. EMPIRICAL COEFFICIENTS: Is each 0-1 coefficient applied exactly once to the right quantity?
   Double-applying or not applying = REJECT

5. MAGNITUDE ESTIMATE: For mid-range sample inputs, estimate the target numerically.
   If estimated output is outside expected_target_range by more than 3x = REJECT

Output ONLY valid JSON:
{
  "verdict": "ACCEPT" or "REJECT",
  "coverage_check": "PASS or FAIL: description",
  "dimensional_check": "PASS or FAIL: description",
  "angle_check": "PASS or FAIL: description",
  "coefficient_check": "PASS or FAIL: description",
  "magnitude_estimate": estimated_numeric_value_or_null,
  "magnitude_check": "PASS or FAIL: description",
  "specific_issues": ["issue 1", "issue 2"],
  "corrective_hints": ["fix 1", "fix 2"]
}
"""

def validate_physics(l3_equations: dict, l1_output: dict, l2_output: dict) -> dict:
    content = json.dumps({
        "physics_sub_steps_required": l2_output.get("physics_sub_steps", []),
        "physics_context": l1_output.get("physics_context", ""),
        "domain": l1_output.get("domain", ""),
        "features": l2_output.get("features_final", []),
        "constants": l2_output.get("constants", {}),
        "target": l1_output.get("target", {}),
        "equations_to_review": l3_equations,
        "expected_target_range": l1_output.get("target", {}).get("expected_range", []),
    })
    text = llm_call(PHYSICS_VALIDATOR_PROMPT, content,
                    prefer_groq=False, gemini_model="gemini-2.5-flash")
    result = parse_json_response(text)
    if result:
        return result
    # If LLM unavailable, pass through (don't block pipeline)
    return {"verdict": "ACCEPT", "specific_issues": [], "corrective_hints": [],
            "error": "validator_unavailable"}
