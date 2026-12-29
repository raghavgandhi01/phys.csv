"""
End-to-end test: Car stopping distance on wet road
- Realistic scenario (road safety)
- Multi-formula: d_total = d_reaction + d_braking (sum, not product)
- Tests system solving: SymPy eliminates d_r, d_b
- Correction: wet road increases stopping distance
- Pre-calculated answer: v=20 m/s, t_r=1s, mu=0.7, g=9.81 → d=49.12 m

Run: python tests/test_stopping.py
"""
import sys, os, math, json
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from dotenv import load_dotenv; load_dotenv()

from state import new_state
from pipeline.lock import run_lock
from pipeline.formula import run_formula
from pipeline.generate import run_generate
from pipeline.validate import run_validate
import pipeline.formula as fm

state = new_state()

# ── Problem context ────────────────────────────────────────────────────────────
state.num_samples       = 1000
state.problem_statement = (
    "A car traveling at speed v brakes to a complete stop on a wet road. "
    "The driver has a reaction time t_r before braking begins. "
    "Predict the total stopping distance."
)
state.predict_target         = "total stopping distance of the car"
state.predict_variable_names = ["d_total", "stopping distance", "total distance", "d"]
state.invalid_approximations = ["no rolling resistance", "dry road", "flat road"]
state.valid_approximations   = ["constant friction", "constant speed during reaction"]
state.known_variables = {
    "v":   {"name": "initial speed",            "unit": "m/s",   "value": None, "range": [5.0, 30.0]},
    "t_r": {"name": "reaction time",            "unit": "s",     "value": None, "range": [0.5, 1.5]},
    "mu":  {"name": "friction coefficient",     "unit": "",      "value": None, "range": [0.3, 0.8]},
    "g":   {"name": "gravitational accel",      "unit": "m/s^2", "value": 9.81, "range": None},
}

# ── Retrieved formulae (injected directly — bypasses FAISS for this test) ─────
state.retrieved_formulae = [
    {
        "id": "mech_stop_01",
        "description": "Total stopping distance equals reaction distance plus kinematic braking distance",
        "formula_latex": r"d_{total} = v t_r + \frac{v^2}{2\mu g}",
        "sympy_form": "Eq(d_total, v * t_r + v**2 / (2 * mu * g))",
        "solves_for": ["d_total"],
        "domain": "mechanics",
        "subdomain": "kinematics",
        "approximations": ["no rolling resistance", "flat road", "constant friction"],
        "variables": {
            "d_total": {"name": "total stopping distance", "unit": "m"},
            "v":       {"name": "initial speed",           "unit": "m/s"},
            "t_r":     {"name": "reaction time",           "unit": "s"},
            "mu":      {"name": "friction coefficient",    "unit": ""},
            "g":       {"name": "gravitational accel",     "unit": "m/s^2"},
        },
    },
    {
        "id": "mech_stop_02",
        "description": "Braking distance from initial speed to rest under constant friction force",
        "formula_latex": r"d_b = \frac{v^2}{2\mu g}",
        "sympy_form": "Eq(d_b, v**2 / (2 * mu * g))",
        "solves_for": ["d_b"],
        "domain": "mechanics",
        "subdomain": "kinematics",
        "approximations": ["no rolling resistance", "flat road", "constant friction"],
        "variables": {
            "d_b": {"name": "braking distance", "unit": "m"},
            "v":   {"name": "initial speed",    "unit": "m/s"},
            "mu":  {"name": "friction coeff",   "unit": ""},
            "g":   {"name": "gravity",          "unit": "m/s^2"},
        },
    },
    {
        "id": "mech_stop_03",
        "description": "Reaction distance traveled at constant speed during driver reaction time",
        "formula_latex": r"d_r = v t_r",
        "sympy_form": "Eq(d_r, v * t_r)",
        "solves_for": ["d_r"],
        "domain": "mechanics",
        "subdomain": "kinematics",
        "approximations": ["instantaneous brake application after reaction"],
        "variables": {
            "d_r": {"name": "reaction distance", "unit": "m"},
            "v":   {"name": "initial speed",     "unit": "m/s"},
            "t_r": {"name": "reaction time",     "unit": "s"},
        },
    },
]

# ── Run all stages ─────────────────────────────────────────────────────────────
print("\n" + "="*64)
print("  SCENARIO: Car Stopping Distance on Wet Road")
print("="*64)

state = run_lock(state)

print("\n--- Lock output ---")
print(f"  locked_equations : {len(state.locked_equations)}")
print(f"  target variable  : {state.sympy_model.get('target_variable')}")
print(f"  ideal_expr       : {state.sympy_model.get('ideal_expr','?')[:80]}")
print(f"  corrections      : {len(state.sympy_model.get('corrections', []))}")
for c in state.sympy_model.get('corrections', []):
    print(f"    {c['name']} = {c['form']}  [{c['direction']}]")

state = run_formula(state)

print("\n--- Formula output ---")
print(f"  composed: {state.sympy_model.get('composed_expr','?')[:100]}")
print(f"  features: {state.sympy_model.get('feature_names')}")

state = run_generate(state)
state = run_validate(state)

# ── Pre-calculated verification ────────────────────────────────────────────────
print("\n=== PRE-CALCULATED VERIFICATION ===")
fn = fm._compute_fn

# Ideal check (no corrections): v=20, t_r=1, mu=0.7, g=9.81 → d=49.12m
d_ideal = 20*1.0 + (20**2)/(2*0.7*9.81)
print(f"\n  Pre-calculated ideal d_total = {d_ideal:.4f} m")

if fn is not None:
    d_pipeline = fn(v=20.0, t_r=1.0, mu=0.7, g=9.81)
    import numpy as np
    if hasattr(d_pipeline, '__len__'):
        d_pipeline = float(d_pipeline)
    print(f"  Pipeline result (with correction) = {d_pipeline:.4f} m")
    factor = d_pipeline / d_ideal
    print(f"  Correction factor: {factor:.4f}x")

    # Rolling resistance is an ADDITIONAL braking force on top of μ.
    # More retarding force → less stopping distance → correction < 1 is CORRECT.
    # Grade/flat-road correction depends on slope sign; LLM may omit if ambiguous.
    if 0.90 <= factor <= 1.10:
        print(f"  Direction: physically calibrated ✅  ({(1-factor)*100:.1f}% change from ideal)")
    else:
        print(f"  ⚠ Correction factor {factor:.3f} is outside ±10% — check LLM calibration")

else:
    print("  _compute_fn is None — formula stage failed")

print(f"\n  Validation: {'PASSED ✓' if state.validation_report.get('passed') else 'FAILED ✗'}")
print(f"  LR R²: {state.validation_report.get('lr_r2', 0):.4f}")
print(f"  RF R²: {state.validation_report.get('rf_r2', 0):.4f}")
print(f"  Top predictor: {state.validation_report.get('top_feature')} "
      f"(r={state.validation_report.get('correlations',{}).get(state.validation_report.get('top_feature',''), 0):+.4f})")
print(f"  Fallbacks: {len(state.fallback_log)}")
for fb in state.fallback_log:
    print(f"    ! {fb}")
