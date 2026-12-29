"""
Quick standalone test for pipeline/lock.py
Bypasses conversation, physics, retrieve — injects known cricket scenario state directly.
Run: python tests/test_lock.py
"""
import sys, os
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from dotenv import load_dotenv
load_dotenv()

from state import new_state
from pipeline.lock import run_lock

state = new_state()

# ── Inject conversation outputs ───────────────────────────────────────────────
state.problem_statement = (
    "A cricket ball of mass 0.1559 kg and cross-sectional area 0.00364 m² is "
    "launched at speeds between 22 and 33 m/s at angles between 0.52 and 1.05 "
    "radians. Air density is 1.2 kg/m³, drag coefficient 0.47, gravity 9.81 m/s². "
    "Predict the horizontal distance the ball travels."
)
state.known_variables = {
    "v0":    {"name": "initial speed",          "unit": "m/s",   "value": None, "range": [22.0, 33.0]},
    "theta": {"name": "launch angle",           "unit": "rad",   "value": None, "range": [0.52, 1.05]},
    "m":     {"name": "mass",                   "unit": "kg",    "value": 0.1559, "range": None},
    "A":     {"name": "cross-sectional area",   "unit": "m^2",   "value": 0.00364, "range": None},
    "rho":   {"name": "air density",            "unit": "kg/m^3","value": 1.2,    "range": None},
    "Cd":    {"name": "drag coefficient",       "unit": "",      "value": 0.47,   "range": None},
    "g":     {"name": "gravitational accel",    "unit": "m/s^2", "value": 9.81,   "range": None},
}
state.predict_target         = "horizontal distance the ball travels"
state.predict_variable_names = ["horizontal range", "range", "R", "distance"]
state.valid_approximations   = ["constant gravity", "spherical ball", "sea level"]
state.invalid_approximations = ["no air resistance", "vacuum"]
state.complexity_level       = "foundational"

# ── Inject retrieve outputs (cricket retrieval results) ───────────────────────
state.retrieved_formulae = [
    {
        "id": "mech_024",
        "formula_latex": "R = v_0^2 \\sin(2\\theta)/g",
        "description": "Horizontal range of a projectile launched from ground level on flat terrain with no air resistance.",
        "keywords": ["projectile range", "horizontal distance", "launch angle", "initial speed"],
        "domain": "mechanics",
        "subdomain": "projectile motion",
        "variables": {
            "R":     {"name": "horizontal range",  "unit": "m"},
            "v0":    {"name": "initial speed",      "unit": "m/s"},
            "theta": {"name": "launch angle",       "unit": "rad"},
            "g":     {"name": "gravitational accel","unit": "m/s^2"},
        },
        "sympy_form": "Eq(R, v0**2 * sin(2*theta) / g)",
        "solves_for": ["R", "v0", "theta", "g"],
        "equation_type": "explicit",
        "approximations": ["no air resistance", "level ground", "flat earth", "point mass"],
    },
    {
        "id": "flu_015",
        "formula_latex": "F_d = \\frac{1}{2} \\rho C_d A v^2",
        "description": "Quadratic aerodynamic drag force on a spherical object moving through air.",
        "keywords": ["drag force", "air resistance", "quadratic drag", "aerodynamic"],
        "domain": "mechanics",
        "subdomain": "fluid mechanics",
        "variables": {
            "Fd":  {"name": "drag force",       "unit": "N"},
            "rho": {"name": "air density",      "unit": "kg/m^3"},
            "Cd":  {"name": "drag coefficient", "unit": ""},
            "A":   {"name": "cross-section",    "unit": "m^2"},
            "v":   {"name": "speed",            "unit": "m/s"},
        },
        "sympy_form": "Eq(Fd, Rational(1,2) * rho * Cd * A * v**2)",
        "solves_for": ["Fd", "v"],
        "equation_type": "explicit",
        "approximations": ["turbulent flow", "constant Cd", "spherical body"],
    },
    {
        "id": "mech_321",
        "formula_latex": "F_d = 6\\pi\\eta r v",
        "description": "Stokes drag law for a sphere moving slowly through a viscous fluid in laminar creeping flow.",
        "keywords": ["Stokes drag", "viscous drag", "laminar flow", "low Reynolds number"],
        "domain": "mechanics",
        "subdomain": "viscosity",
        "variables": {
            "Fd":  {"name": "drag force",   "unit": "N"},
            "eta": {"name": "viscosity",    "unit": "Pa·s"},
            "r":   {"name": "radius",       "unit": "m"},
            "v":   {"name": "speed",        "unit": "m/s"},
        },
        "sympy_form": "Eq(Fd, 6 * pi * eta * r * v)",
        "solves_for": ["Fd"],
        "equation_type": "explicit",
        "approximations": ["creeping flow Re << 1", "spherical body", "laminar regime"],
    },
    {
        "id": "mech_025",
        "formula_latex": "H = v_0^2 \\sin^2(\\theta) / 2g",
        "description": "Maximum height reached by a projectile launched at angle theta with no air resistance.",
        "keywords": ["projectile max height", "peak height", "vertical range"],
        "domain": "mechanics",
        "subdomain": "projectile motion",
        "variables": {
            "H":     {"name": "maximum height", "unit": "m"},
            "v0":    {"name": "initial speed",  "unit": "m/s"},
            "theta": {"name": "launch angle",   "unit": "rad"},
            "g":     {"name": "gravity",        "unit": "m/s^2"},
        },
        "sympy_form": "Eq(H, v0**2 * sin(theta)**2 / (2*g))",
        "solves_for": ["H", "v0", "theta"],
        "equation_type": "explicit",
        "approximations": ["no air resistance", "level ground", "point mass"],
    },
]

# ── Run lock ──────────────────────────────────────────────────────────────────
state = run_lock(state)

# ── Print final state ─────────────────────────────────────────────────────────
print("\n--- State after Lock ---")
print(state.summary())
print("\nLocked context:")
print(" ", state.locked_context)
print("\nsympy_model:")
import json
print(json.dumps(state.sympy_model, indent=2))
