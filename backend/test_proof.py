"""
REAL test: give the LLM ONLY feature names + target.
No physics model hints. No constants. No formula hints.
The LLM must figure all of that out itself.
"""
import os, re
from dotenv import load_dotenv
load_dotenv()

GROQ_KEY = os.getenv("GROQ_API_KEY", "")

# NO physics hints. NO constants. NO formula hints.
PROMPT = """Write a Python function called `compute_distance` with these inputs:
  ball_speed, bat_speed, body_balance_coefficient, timing_coefficient, bat_ball_connection_angle

Returns: the distance in meters a cricket ball travels after being hit for a six.

Use correct physics. Return ONLY the function, no explanation."""

from groq import Groq
groq = Groq(api_key=GROQ_KEY)
resp = groq.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[{"role": "user", "content": PROMPT}],
    temperature=0.1,
    max_tokens=2000,
)
code = resp.choices[0].message.content.strip()
code = re.sub(r'^```python\s*', '', code)
code = re.sub(r'^```\s*', '', code)
code = re.sub(r'\s*```$', '', code)

print("GENERATED FUNCTION:")
print("=" * 60)
print(code)
print("=" * 60)

namespace = {}
exec(code, namespace)
fn = namespace["compute_distance"]

tests = {
    "MIN": dict(ball_speed=18,   bat_speed=10,  body_balance_coefficient=0.3,  timing_coefficient=0.3,  bat_ball_connection_angle=30),
    "MID": dict(ball_speed=31.5, bat_speed=25,  body_balance_coefficient=0.65, timing_coefficient=0.65, bat_ball_connection_angle=90),
    "MAX": dict(ball_speed=45,   bat_speed=40,  body_balance_coefficient=1.0,  timing_coefficient=1.0,  bat_ball_connection_angle=120),
}

print("\nRESULTS (expected: MID around 60-100m, MAX < 130m):")
for label, inputs in tests.items():
    result = float(fn(**inputs))
    print(f"  {label}: {result:.2f} m")
