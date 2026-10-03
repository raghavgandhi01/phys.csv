"""L4 — Mathematical Formalizer"""
import json
from llm_client import call, parse_json

SYSTEM = """You are a mathematical physics formalization expert.
Given a scope, mechanisms, and variables, write the EXACT computation sequence
to calculate the target from the input variables.

STRICT RULES:
1. Every equation must be EXPLICIT: left side = right side expression
   CORRECT:  "v0 = sqrt(2 * g * drop_height)"
   WRONG:    "sqrt(2*g*h) = v0"  or  "v0^2 = 2*g*h" (implicit)

2. Computation must be SEQUENTIAL — each step only uses:
   - Input features (from variables list with in_dataset=true)
   - Constants (from variables with in_dataset=false)
   - Intermediates defined in EARLIER steps

3. NO circular dependencies (A depends on B, B depends on A)

4. If integration is needed (ODEs), write explicit RK4 steps or use:
   scipy.integrate.solve_ivp notation

5. ALL feature variable names must EXACTLY match names from the variables list

6. The final step must compute the target variable

Output ONLY valid JSON:
{
  "computation_sequence": [
    {
      "step": 1,
      "variable": "intermediate_or_target_name",
      "equation": "variable = python_expression",
      "depends_on": ["var1", "var2"],
      "units": "unit",
      "plain_english": "what this step computes"
    }
  ],
  "target_step": final_step_number,
  "needs_scipy": false
}"""

def run(l1: dict, l2: list, l3: list, retry_feedback: str = "") -> dict:
    content = json.dumps({
        "scope": l1,
        "mechanisms": l2,
        "variables": l3,
    })
    if retry_feedback:
        content = content + f"\n\nFIX THESE ISSUES FROM PREVIOUS ATTEMPT:\n{retry_feedback}"

    result = parse_json(call(SYSTEM, content))
    if isinstance(result, dict) and result.get("computation_sequence"):
        return result
    return {}
