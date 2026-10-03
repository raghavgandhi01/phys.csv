"""L3: Equation Generator — Gemini 2.5 Flash primary, Groq fallback"""
import json
from llm_client import llm_call, parse_json_response

EQUATION_GEN_PROMPT = """You are an expert physics equation engine.
Generate SymPy-compatible algebraic equations to compute the target from the features.

MANDATORY RULES:

1. JSON only — no markdown, no explanation.

2. Equation format:
   - "left_expr - right_expr"  (equals zero implicitly, NO "= 0" suffix)
   - CORRECT:   "v_exit - sqrt(u**2 + 2*a*s)"
   - WRONG:     "v_exit = sqrt(...)"  or  "... = 0"

3. SymPy syntax:
   - ** for powers, * for every multiplication
   - Functions: sin, cos, tan, sqrt, exp, log, asin, acos, atan2, pi

4. DECOMPOSE into one equation per physics sub-step with named intermediates.

5. Degree inputs MUST be converted: "angle_rad - angle_deg * pi / 180"

6. Empirical 0-1 coefficients: apply ONCE to the correct physical quantity.

7. If physics_sub_steps includes drag/friction/dissipation, you MUST include it.
   Projectile drag approximation (algebraic, no ODE):
     k_drag = Cd * rho_air * pi * r**2 / (2 * m * g)
     range = (v_exit**2 * sin(2 * launch_angle_rad) / g) * (1 - k_drag * v_exit)

8. SELF-VERIFY: mentally compute target for mid-range inputs.
   If not in expected_target_range → FIX before outputting.

Output:
{
  "equations": ["expr1 - expr2"],
  "solve_for": "target_variable_name",
  "free_variables": ["var1"],
  "intermediate_variables": ["inter1"],
  "constants": {"g": 9.81},
  "constraints": ["target >= 0"],
  "spot_check": {"inputs": {}, "expected_target_approx": 75}
}
"""

def generate_equations(l1_output: dict, l2_output: dict, critique_feedback: str = "") -> dict | None:
    content_obj = {
        "domain": l1_output.get("domain", ""),
        "physics_sub_steps": l2_output.get("physics_sub_steps", []),
        "physics_context": l1_output.get("physics_context", ""),
        "features": l2_output.get("features_final", []),
        "constants": l2_output.get("constants", {}),
        "target": l1_output.get("target", {}),
        "domain_knowledge_notes": l1_output.get("domain_knowledge_notes", ""),
    }
    if critique_feedback:
        content_obj["PREVIOUS_ATTEMPT_FAILED"] = critique_feedback

    text = llm_call(EQUATION_GEN_PROMPT, json.dumps(content_obj),
                    prefer_groq=False, gemini_model="gemini-2.5-flash")
    return parse_json_response(text)
