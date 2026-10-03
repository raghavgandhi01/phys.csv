"""L5 — Code Generator"""
import json
from llm_client import call, parse_json

SYSTEM = """You are an expert Python scientific computing developer.
Write a complete, self-contained Python script that:

1. Defines CONSTANTS dict with all fixed values
2. Defines FEATURE_RANGES dict — all in_dataset=true variables with (min, max) tuples
3. Implements calculate_target(**kwargs) -> float
   - Follows the computation_sequence EXACTLY, step by step
   - Uses variable names EXACTLY as given
   - Handles edge cases: clamp negative sqrt inputs, avoid log(0), avoid /0
   - Returns max(0.0, result) for physical quantities that can't be negative
   - Returns float('inf') only if the physics genuinely requires it
4. Implements generate_dataset(n_samples=1000, output_file="dataset.csv") -> pd.DataFrame
   - Samples uniformly within each feature range
   - Calls calculate_target for each row
   - Skips rows where result is NaN, Inf, or negative (if negative is unphysical)
   - Returns DataFrame
5. if __name__ == '__main__' block that:
   - Runs calculate_target with mid-range inputs and prints result
   - Generates 100 sample rows and prints describe()

CRITICAL:
- Use ONLY: numpy, math, pandas, scipy (if needs_scipy=true)
- Variable names in calculate_target must EXACTLY match FEATURE_RANGES keys
- The function signature must accept **kwargs so extra args are ignored
- Do not import anything not in the approved list above
- Output ONLY raw Python code — no markdown fences, no explanation"""

def run(l1: dict, l3: list, l4: dict, retry_feedback: str = "") -> str:
    features  = [v for v in l3 if v.get("in_dataset")]
    constants = [v for v in l3 if not v.get("in_dataset")]

    content = json.dumps({
        "scenario": l1.get("scenario_description",""),
        "target_variable": l1.get("target_variable",""),
        "target_units": l1.get("target_units",""),
        "assumptions": l1.get("assumptions",[]),
        "features": features,
        "constants": constants,
        "computation_sequence": l4.get("computation_sequence",[]),
        "needs_scipy": l4.get("needs_scipy", False),
    })
    if retry_feedback:
        content += f"\n\nFIX THESE ISSUES FROM PREVIOUS ATTEMPT:\n{retry_feedback}"

    return call(SYSTEM, content, temperature=0.05)
