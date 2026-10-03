"""
Layer 4: Physics Critique Agent
Called ONLY when the numeric spot-check fails.
Gets the wrong equations + actual computed value + expected range,
asks LLM to diagnose and fix, returns corrected Layer 2 JSON.
"""

import json
import re
from google import genai
from google.genai import types

CRITIQUE_PROMPT = """You are a physics equation debugger.
A set of physics equations was generated but produces physically wrong output values.
Your job: find the exact bug and output corrected equations.

You will receive a JSON with:
- scenario: what the user wants
- wrong_equations: the equations that were generated
- sample_inputs: the input values that were tested  
- actual_output: what the equations computed (WRONG)
- expected_range: what the output should be (CORRECT)
- factor_off: how many times off the answer is

COMMON BUGS TO CHECK (in order):
1. Angle in degrees used directly where radians are needed (multiply by pi/180)
2. Connection angle (0-180deg) not properly mapped to launch angle (0-90deg)
   - Correct mapping: launch_angle_rad = (bat_ball_connection_angle / 180) * (pi / 4) * 2
3. Collision exit velocity too small:
   - For cricket: v_exit ≈ (1 + COR) * m_bat/(m_bat+m_ball) * v_bat + (m_ball - COR*m_bat)/(m_bat+m_ball) * v_ball
   - COR = 0.6, m_bat = 1.2, m_ball = 0.156
   - At v_bat=30, v_ball=30: v_exit should be ~40-50 m/s
4. Empirical coefficients applied to already-small numbers (double-reduction)
5. Range formula wrong: range = v_exit**2 * sin(2*theta) / g gives 100+ meters for v=40, theta=45deg
6. Missing factor (e.g. forgot to square v in kinetic energy, or forgot 2* in sin(2*theta))

Output ONLY valid JSON in exactly this format:
{
  "equations": ["expr1 - expr2", ...],
  "solve_for": "target_variable",
  "free_variables": ["var1", "var2"],
  "intermediate_variables": ["inter1", "inter2"],
  "constants": {"g": 9.81},
  "constraints": ["target >= 0"],
  "spot_check": {"inputs": {}, "expected_target_approx": 80},
  "critique_applied": "one sentence: what was wrong and what was fixed"
}

No markdown. No explanation outside the JSON. Fix the ROOT CAUSE.
"""


def build_critique_context(scenario_json: dict, layer2_json: dict,
                           spot_check_result: dict,
                           physics_context: str = "") -> str:
    """Build the user message for the critique LLM."""
    return json.dumps({
        "scenario": scenario_json,
        "physics_steps_required": physics_context,   # from Layer 0 enricher
        "equations_generated": layer2_json,
        "spot_check": {
            "sample_inputs_tested": spot_check_result.get("sample_inputs", {}),
            "all_results_min_mid_max": spot_check_result.get("all_results", {}),
            "actual_output": spot_check_result.get("value"),
            "failed_at": spot_check_result.get("failed_at", "mid"),
            "expected_range": spot_check_result.get("expected_range", []),
            "factor_off": spot_check_result.get("factor_off"),
            "error_description": spot_check_result.get("error", ""),
        },
        "task": (
            "The equations produce wrong output values. "
            "Compare the physics_steps_required against the equations_generated. "
            "Identify which required physics step is missing or incorrectly implemented. "
            "Fix ONLY the root cause — do not just scale numbers. "
            "Output corrected equations as JSON."
        )
    }, indent=2)


def run_critique(client: genai.Client,
                 layer1_json: dict,
                 wrong_layer2_json: dict,
                 spot_check_result: dict,
                 physics_context: str = "",
                 groq_api_key: str = "") -> dict | None:
    """
    Call LLM to critique and fix wrong equations.
    Returns corrected Layer 2 JSON or None on failure.
    """
    context = build_critique_context(layer1_json, wrong_layer2_json, spot_check_result, physics_context)

    # Try Gemini 2.5 Flash (best physics reasoning)
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=context,
            config=types.GenerateContentConfig(
                system_instruction=CRITIQUE_PROMPT,
                temperature=0.1,
            ),
        )
        return _parse_response(response.text)
    except Exception:
        pass

    # Groq fallback
    if groq_api_key:
        try:
            from groq import Groq
            groq = Groq(api_key=groq_api_key)
            resp = groq.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[
                    {"role": "system", "content": CRITIQUE_PROMPT},
                    {"role": "user",   "content": context},
                ],
                temperature=0.1,
            )
            return _parse_response(resp.choices[0].message.content)
        except Exception:
            pass

    return None


def _parse_response(text: str) -> dict | None:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return None
