"""L1 — Scope & Assumptions Builder"""
from llm_client import call, parse_json

SYSTEM = """You are a physics problem scoping expert.
Convert a vague scenario into a precise, deterministic problem definition.
Fill ALL missing details with documented assumptions. Never ask questions.

Output ONLY valid JSON:
{
  "scenario_description": "precise 1-2 sentence description",
  "target_variable": "snake_case_name",
  "target_units": "SI unit",
  "expected_target_range": [realistic_min, realistic_max],
  "exclusions": ["excluded effect — reason"],
  "precision_level": "engineering",
  "assumptions": [
    {"what": "coefficient of restitution", "value": 0.7, "source": "standard rubber ball"}
  ],
  "n_rows": 5000
}

expected_target_range MUST be from real-world domain knowledge:
  cricket six distance → [30, 120]
  bouncing ball count  → [2, 60]
  projectile range     → [10, 500]
  electrical current   → [0.001, 10]
n_rows: use what user said, default 5000."""

def run(user_text: str) -> dict:
    result = parse_json(call(SYSTEM, user_text))
    if not result or not isinstance(result, dict):
        return {}
    if not result.get("expected_target_range") or len(result["expected_target_range"]) != 2:
        retry = user_text + "\nIMPORTANT: expected_target_range [min, max] is mandatory with realistic values."
        result = parse_json(call(SYSTEM, retry)) or {}
    return result
