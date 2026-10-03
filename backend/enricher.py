"""
Layer 0: Scenario Enricher
Single LLM call on the raw user description.
Returns physics context the user never has to provide:
  - domain classification
  - physics sub-steps
  - known constants
  - expected target range
  - suggested features if user gave none

This runs BEFORE the chatbot, invisibly.
"""

import json
from google import genai
from google.genai import types

ENRICHER_PROMPT = """You are a physics domain expert. Given a brief description of a physics scenario,
output a structured JSON that enriches it with domain knowledge the user hasn't provided.

Output ONLY valid JSON, no markdown, no explanation.

{
  "domain": "physics domain name",
  "physics_steps": [
    "step 1: e.g. bat-ball collision using conservation of momentum",
    "step 2: e.g. compute launch angle from impact geometry",
    "step 3: e.g. projectile motion with air drag"
  ],
  "expected_target_range": [min_value, max_value],
  "target_units": "unit string",
  "known_constants": {
    "constant_name": numeric_value
  },
  "suggested_features": [
    {"name": "snake_case_name", "units": "unit", "typical_range": [min, max]}
  ],
  "domain_notes": "any critical physics notes (e.g. COR for cricket ball is 0.55-0.65)"
}

Rules:
- expected_target_range must be physically realistic for the scenario.
  For a cricket six: [40, 150] meters. For Ohm's law current with 1-12V and 10-1000 ohm: [0.001, 1.2] A.
- suggested_features are ONLY filled if the user's scenario is too vague. If the user named features, leave this empty.
- known_constants must have correct SI values.
- Be specific. "projectile motion" is not enough — say which sub-steps of physics are involved.
"""


def enrich_scenario(client: genai.Client, user_description: str) -> dict:
    """
    Call Gemini 2.0 Flash to enrich a raw scenario description with physics context.
    Returns enriched dict or empty dict on failure.
    """
    try:
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=f"Scenario: {user_description}",
            config=types.GenerateContentConfig(
                system_instruction=ENRICHER_PROMPT,
                temperature=0.1,
            ),
        )
        import re
        text = response.text.strip()
        # Try direct parse, then brace-search
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            m = re.search(r'\{[\s\S]*\}', text)
            if m:
                return json.loads(m.group(0))
    except Exception:
        pass
    return {}
