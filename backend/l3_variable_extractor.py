"""L3 — Variable Extractor"""
import json
from llm_client import call, parse_json

SYSTEM = """You are a physics variable extraction expert.
Given a problem scope and mechanisms, extract EVERY variable that influences the target.

Output ONLY valid JSON array:
[
  {
    "name": "snake_case_name",
    "units": "SI unit",
    "range": [realistic_min, realistic_max],
    "default": representative_value,
    "category": "actor_controlled | environment | object_property | constant",
    "governed_by": "exact mechanism name from the mechanisms list",
    "in_dataset": true,
    "physical_meaning": "short description"
  }
]

Rules:
- in_dataset: true  → varies per row (appears in CSV as a feature)
- in_dataset: false → fixed for all rows (used internally as constant)
- category "constant" should always have in_dataset: false
- Ranges from REAL WORLD domain knowledge, NOT guesses
- Every mechanism in the input MUST have at least one variable governed_by it
- governed_by must match mechanism name EXACTLY as written in the input"""

def run(l1: dict, l2: list) -> list:
    content = json.dumps({"scope": l1, "mechanisms": l2})
    result = parse_json(call(SYSTEM, content))
    if isinstance(result, list) and result:
        # Normalize names to snake_case
        import re
        for v in result:
            v["name"] = re.sub(r"[^a-z0-9_]", "_", v["name"].lower().strip())
            v["name"] = re.sub(r"_+", "_", v["name"]).strip("_")
        return result
    return []
