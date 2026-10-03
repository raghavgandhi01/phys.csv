"""L2 — Mechanism Decomposer"""
import json
from llm_client import call, parse_json

SYSTEM = """You are a physics mechanisms expert.
Given a problem scope, list every governing physical/mathematical principle
that determines the target variable.

Each mechanism MUST specify what it governs — not just its name.
This prevents vague entries like "Newtonian mechanics" that give no direction.

Output ONLY valid JSON array:
[
  {
    "mechanism": "Coefficient of restitution collision model",
    "governs": "exit velocity after each impact",
    "relevant_because": "determines fraction of velocity retained per bounce"
  },
  {
    "mechanism": "Kinematic equations under constant gravity",
    "governs": "apex height from exit velocity",
    "relevant_because": "connects exit velocity to next bounce height"
  }
]

Rules:
- List 3-8 mechanisms. More is better than less.
- Each must be specific enough that an engineer can write an equation from it.
- Do not list variables. Only principles."""

def run(l1: dict) -> list:
    result = parse_json(call(SYSTEM, json.dumps(l1)))
    if isinstance(result, list) and result:
        return result
    return []
