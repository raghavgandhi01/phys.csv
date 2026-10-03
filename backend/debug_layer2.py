"""
Debug Layer 2 directly. Run: python debug_layer2.py
Shows exactly what Gemini 2.5 Flash returns for projectile motion.
"""
import os, json
from dotenv import load_dotenv
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY   = os.getenv("GROQ_API_KEY", "")

LAYER2_PROMPT = """You are an expert physics equation engine. You receive a JSON description of a physics scenario and must output the governing equations needed to compute the target variable from the features.

Rules:
1. Output ONLY a JSON object, no explanation, no markdown, no preamble.
2. All equations must be written in SymPy-compatible Python string syntax.
   - Use ** for exponentiation (not ^)
   - Use * for multiplication
   - Use standard math function names: sin, cos, sqrt, exp, log
   - Write equations in "expression = 0" form
3. Variable names must exactly match those given in the input JSON.
4. Specify which variables are freely sampled (features) vs computed (target + intermediates).
5. Include all necessary physical constants with their values.
6. Add hard constraints (e.g. "v >= 0", "mass > 0").

Output format:
{
  "equations": ["eq1_string", "eq2_string"],
  "solve_for": "target_variable_name",
  "free_variables": ["var1", "var2"],
  "intermediate_variables": ["inter1"],
  "constants": {"g": 9.8},
  "constraints": ["var >= 0"]
}"""

PROJECTILE_L1 = {
    "domain": "kinematics",
    "features": ["u", "theta"],
    "target": "R",
    "units": {"u": "m/s", "theta": "degrees", "R": "m"},
    "ranges": {"u": [10, 50], "theta": [10, 80]},
    "rows": 5000,
    "assumptions": ["flat ground", "no air resistance"]
}

print("=== Testing Layer 2 ===\n")
print(f"GEMINI_API_KEY set: {bool(GEMINI_API_KEY)}")
print(f"GROQ_API_KEY set:   {bool(GROQ_API_KEY)}\n")

raw_text = None

# Try Gemini first
if GEMINI_API_KEY:
    print("--- Trying Gemini 2.5 Flash ---")
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=json.dumps(PROJECTILE_L1),
            config=types.GenerateContentConfig(
                system_instruction=LAYER2_PROMPT,
                temperature=0.1,
            ),
        )
        raw_text = response.text
        print(f"Response length: {len(raw_text)} chars")
        print(f"First 500 chars:\n{raw_text[:500]}")
        print(f"\nLast 200 chars:\n{raw_text[-200:]}")
    except Exception as e:
        print(f"Gemini FAILED: {e}")
else:
    print("No Gemini key — skipping")

# Try Groq fallback
if not raw_text and GROQ_API_KEY:
    print("\n--- Trying Groq Llama 3.3 70B ---")
    try:
        from groq import Groq
        client = Groq(api_key=GROQ_API_KEY)
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": LAYER2_PROMPT},
                {"role": "user",   "content": json.dumps(PROJECTILE_L1)},
            ],
            temperature=0.1,
        )
        raw_text = response.choices[0].message.content
        print(f"Response length: {len(raw_text)} chars")
        print(f"First 500 chars:\n{raw_text[:500]}")
    except Exception as e:
        print(f"Groq FAILED: {e}")

if not raw_text:
    print("\nERROR: No API key set. Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env")
    exit(1)

# Try parsing
print("\n--- JSON extraction ---")
import re

def try_extract(text):
    # Direct
    try:
        return json.loads(text.strip()), "direct"
    except: pass
    # Fenced
    m = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
    if m:
        try: return json.loads(m.group(1).strip()), "fenced"
        except: pass
    # First { }
    m = re.search(r'\{[\s\S]*\}', text)
    if m:
        try: return json.loads(m.group(0)), "brace_search"
        except: pass
    return None, "failed"

result, method = try_extract(raw_text)
if result:
    print(f"Parsed successfully via: {method}")
    print(json.dumps(result, indent=2))
else:
    print("PARSE FAILED — raw text that couldn't be parsed:")
    print(raw_text)
