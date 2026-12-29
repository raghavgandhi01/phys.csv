"""
Quick standalone test for pipeline/formula.py
Injects state as if lock stage already ran successfully.
Run: python tests/test_formula.py
"""
import sys, os
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from dotenv import load_dotenv
load_dotenv()

from state import new_state
from pipeline.formula import run_formula, _compute_fn as fn_ref
import pipeline.formula as formula_module

state = new_state()

# ── Inject everything lock stage would have written ───────────────────────────
state.known_variables = {
    "v0":    {"name": "initial speed",        "unit": "m/s",    "value": None,   "range": [22.0, 33.0]},
    "theta": {"name": "launch angle",         "unit": "rad",    "value": None,   "range": [0.52, 1.05]},
    "m":     {"name": "mass",                 "unit": "kg",     "value": 0.1559, "range": None},
    "A":     {"name": "cross-sectional area", "unit": "m^2",    "value": 0.00364,"range": None},
    "rho":   {"name": "air density",          "unit": "kg/m^3", "value": 1.2,    "range": None},
    "Cd":    {"name": "drag coefficient",     "unit": "",       "value": 0.47,   "range": None},
    "g":     {"name": "gravitational accel",  "unit": "m/s^2",  "value": 9.81,   "range": None},
}
state.predict_target = "horizontal distance the ball travels"

state.locked_equations = [
    {
        "formula_id":   "mech_024",
        "role":         "base",
        "sympy_form":   "Eq(R, v0**2 * sin(2*theta) / g)",
        "solves_for":   ["R"],
        "approximations": ["no air resistance", "level ground"],
    }
]

state.sympy_model = {
    "target_variable": "R",
    "ideal_expr":      "v0**2*sin(2*theta)/g",
    "corrections": [
        {
            "name": "drag_correction",
            "form": "1/(0.04*A*Cd*rho*v0**2/(g*m) + 1)",
            "removes_approximation": "no air resistance",
            "direction": "less_than_one",
        }
    ],
    "feature_names": ["A", "Cd", "g", "m", "rho", "theta", "v0"],
}

# ── Run formula ───────────────────────────────────────────────────────────────
state = run_formula(state)

# ── Check results ─────────────────────────────────────────────────────────────
print("\n--- sympy_model after formula stage ---")
import json
safe = {k: v for k, v in state.sympy_model.items() if not k.startswith("_")}
print(json.dumps(safe, indent=2))

print("\n--- _compute_fn callable test ---")
fn = formula_module._compute_fn
if fn is None:
    print("  FAIL — _compute_fn is None")
else:
    # Cricket ball at 30 m/s, 45 degrees
    import math
    result = fn(A=0.00364, Cd=0.47, g=9.81, m=0.1559, rho=1.2,
                theta=math.pi/4, v0=30.0)
    print(f"  R at v0=30 m/s, theta=45 deg = {result:.2f} m")
    print(f"  Ideal (no drag) would be: {30**2 * math.sin(2*math.pi/4) / 9.81:.2f} m")

print("\n--- Fallback log ---")
for f in state.fallback_log:
    print(" ", f)
print(f"  Total: {len(state.fallback_log)} event(s)")
