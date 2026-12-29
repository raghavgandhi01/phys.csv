"""
3 tough pipeline tests:
  1. Ohm + Power      — multi-formula, eliminates intermediate current I
  2. Lens equation    — multi-formula, eliminates intermediate image distance di
  3. Spring SHM       — single formula, correction for damping
Run: python tests/test_tough.py
"""
import sys, os, json
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from dotenv import load_dotenv
load_dotenv()

from state import new_state
from pipeline.lock import run_lock
from pipeline.formula import run_formula, _compute_fn
from pipeline.generate import run_generate
import pipeline.formula as fm

DIVIDER = "\n" + "="*64

def run_scenario(name, problem_statement, predict_target, predict_variable_names,
                 known_variables, locked_equations, invalid_approximations,
                 sympy_model_seed, num_samples=500):
    print(DIVIDER)
    print(f"  SCENARIO: {name}")
    print("="*64)

    state = new_state()
    state.num_samples            = num_samples
    state.problem_statement      = problem_statement
    state.predict_target         = predict_target
    state.predict_variable_names = predict_variable_names
    state.known_variables        = known_variables
    state.locked_equations       = locked_equations
    state.invalid_approximations = invalid_approximations
    state.valid_approximations   = []
    state.sympy_model            = sympy_model_seed

    state = run_lock(state)
    state = run_formula(state)
    state = run_generate(state)

    print(f"\n  composed_expr : {state.sympy_model.get('composed_expr','MISSING')[:100]}")
    print(f"  rows          : {state.dataset.get('num_rows', 0)}")
    print(f"  target range  : [{state.dataset.get('target_min',0):.3f}, {state.dataset.get('target_max',0):.3f}]")
    print(f"  fallbacks     : {len(state.fallback_log)}")
    for fb in state.fallback_log:
        print(f"    ! {fb}")
    return state


# ══════════════════════════════════════════════════════════════════════════════
# TEST 1 — Power dissipated in external resistor (battery with internal resistance)
# Two formulas, intermediate variable: I (current)
# Eq1: I = E / (R + r)
# Eq2: P = I**2 * R
# SymPy should eliminate I → P = E**2 * R / (R + r)**2
# ══════════════════════════════════════════════════════════════════════════════
run_scenario(
    name            = "Power dissipation (Ohm + P=I²R, eliminate current I)",
    problem_statement = "Battery with EMF E and internal resistance r drives external resistor R, predict power in R",
    predict_target  = "power dissipated in external resistor",
    predict_variable_names = ["P", "power", "electrical power"],
    known_variables = {
        "E": {"name": "EMF",                "unit": "V",   "value": None, "range": [1.5, 12.0]},
        "R": {"name": "external resistance","unit": "ohm", "value": None, "range": [10.0, 100.0]},
        "r": {"name": "internal resistance","unit": "ohm", "value": 1.0,  "range": None},
    },
    locked_equations = [
        {"formula_id": "elec_001", "role": "base",
         "sympy_form": "Eq(P, I**2 * R)",
         "solves_for": ["P"], "approximations": ["constant temperature", "ohmic resistor"]},
        {"formula_id": "elec_002", "role": "component",
         "sympy_form": "Eq(I, E / (R + r))",
         "solves_for": ["I"], "approximations": ["ideal battery", "DC circuit"]},
    ],
    invalid_approximations = ["constant temperature"],
    sympy_model_seed = {
        "target_variable": "P",
        "ideal_expr": "E**2 * R / (R + r)**2",
        "corrections": [],
        "feature_names": ["E", "R", "r"],
    },
)

# ══════════════════════════════════════════════════════════════════════════════
# TEST 2 — Lens magnification (eliminate image distance di)
# Eq1: 1/f = 1/do + 1/di  → di = do*f/(do-f)
# Eq2: m = -di/do
# SymPy should eliminate di → m = -f/(do-f)
# ══════════════════════════════════════════════════════════════════════════════
run_scenario(
    name            = "Lens magnification (thin lens, eliminate image distance di)",
    problem_statement = "Thin converging lens forms image of object placed beyond focal length, predict magnification",
    predict_target  = "lateral magnification",
    predict_variable_names = ["m", "magnification", "M"],
    known_variables = {
        "f":  {"name": "focal length",    "unit": "m", "value": None, "range": [0.05, 0.30]},
        "do": {"name": "object distance", "unit": "m", "value": None, "range": [0.40, 2.00]},
    },
    locked_equations = [
        {"formula_id": "opt_011", "role": "base",
         "sympy_form": "Eq(m, -di/do)",
         "solves_for": ["m"], "approximations": ["thin lens", "paraxial rays"]},
        {"formula_id": "opt_012", "role": "component",
         "sympy_form": "Eq(Rational(1,1)/f, Rational(1,1)/do + Rational(1,1)/di)",
         "solves_for": ["di", "do", "f"], "approximations": ["thin lens", "paraxial rays"]},
    ],
    invalid_approximations = [],
    sympy_model_seed = {
        "target_variable": "m",
        "ideal_expr": "-f/(do - f)",
        "corrections": [],
        "feature_names": ["do", "f"],
    },
)

# ══════════════════════════════════════════════════════════════════════════════
# TEST 3 — Spring SHM period with damping correction
# Single formula: T = 2*pi*sqrt(m/k)
# Invalid approx: "no damping" — correction reduces period slightly
# ══════════════════════════════════════════════════════════════════════════════
run_scenario(
    name            = "Spring SHM period (single formula, damping correction)",
    problem_statement = "Mass on spring oscillates in oil bath with light damping, predict oscillation period",
    predict_target  = "period of oscillation",
    predict_variable_names = ["T", "period", "time period"],
    known_variables = {
        "m": {"name": "mass",             "unit": "kg",   "value": None, "range": [0.1, 2.0]},
        "k": {"name": "spring constant",  "unit": "N/m",  "value": None, "range": [10.0, 200.0]},
        "b": {"name": "damping constant", "unit": "kg/s", "value": None, "range": [0.1, 1.0]},
    },
    locked_equations = [
        {"formula_id": "mech_shm_01", "role": "base",
         "sympy_form": "Eq(T, 2*pi*sqrt(m/k))",
         "solves_for": ["T"], "approximations": ["no damping", "small oscillations"]},
    ],
    invalid_approximations = ["no damping"],
    sympy_model_seed = {
        "target_variable": "T",
        "ideal_expr": "2*pi*sqrt(m/k)",
        "corrections": [],
        "feature_names": ["k", "m"],
    },
)

print(DIVIDER)
print("  ALL 3 SCENARIOS COMPLETE")
print("="*64)
