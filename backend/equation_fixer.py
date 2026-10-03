"""L5: Equation Fixer — Gemini 2.5 Flash primary, Groq fallback"""
import json
from llm_client import llm_call, parse_json_response

EQUATION_FIXER_PROMPT = """You are a physics equation debugger.
Fix equations that failed validation. Fix ONLY the root cause — NEVER just scale numbers.

Input contains:
- physics_sub_steps_required: what physics must be covered
- equations_that_failed: the broken equations
- l4_issues: specific problems found by physics expert
- l45_numeric_results: actual computed values at min/mid/max inputs
- expected_target_range: what the output should be

Fix strategy (in order):
1. Fix every issue in l4_issues.specific_issues
2. If max_input_output > expected_range[1]*1.5 → missing dissipation (drag/friction) — ADD IT
3. If mid_input_output < expected_range[0]/3 → collision/transfer velocity too small — fix formula
4. If dimensional issue → fix units in that equation
5. If coverage issue → add the missing physics step as new equation + intermediate

Output ONLY valid JSON (same format as equation generator):
{
  "equations": ["expr1 - expr2"],
  "solve_for": "target_variable",
  "free_variables": ["var1"],
  "intermediate_variables": ["inter1"],
  "constants": {"g": 9.81},
  "constraints": ["target >= 0"],
  "spot_check": {"inputs": {}, "expected_target_approx": 75},
  "fixes_applied": ["description of each fix"]
}
"""

def fix_equations(l3_equations: dict, l4_result: dict, l45_result: dict,
                   l1_output: dict, l2_output: dict) -> dict | None:
    content = json.dumps({
        "physics_sub_steps_required": l2_output.get("physics_sub_steps", []),
        "physics_context": l1_output.get("physics_context", ""),
        "domain": l1_output.get("domain", ""),
        "target": l1_output.get("target", {}),
        "expected_target_range": l1_output.get("target", {}).get("expected_range", []),
        "features": l2_output.get("features_final", []),
        "constants_available": l2_output.get("constants", {}),
        "equations_that_failed": l3_equations,
        "l4_issues": {
            "verdict": l4_result.get("verdict"),
            "coverage_check": l4_result.get("coverage_check"),
            "dimensional_check": l4_result.get("dimensional_check"),
            "angle_check": l4_result.get("angle_check"),
            "coefficient_check": l4_result.get("coefficient_check"),
            "specific_issues": l4_result.get("specific_issues", []),
            "corrective_hints": l4_result.get("corrective_hints", []),
        },
        "l45_numeric_results": {
            "min_input_output": l45_result.get("all_results", {}).get("min"),
            "mid_input_output": l45_result.get("all_results", {}).get("mid"),
            "max_input_output": l45_result.get("all_results", {}).get("max"),
            "failed_at": l45_result.get("failed_at"),
            "error_description": l45_result.get("error", ""),
        },
    })
    text = llm_call(EQUATION_FIXER_PROMPT, content,
                    prefer_groq=False, gemini_model="gemini-2.5-flash")
    return parse_json_response(text)
