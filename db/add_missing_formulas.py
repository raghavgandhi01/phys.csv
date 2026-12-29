"""
Adds missing critical formulas to db/formulae_meta.json.
Run from repo root: python db/add_missing_formulas.py
"""
import json, os

JSON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "formulae_meta.json")

NEW_FORMULAS = [
    {
        "id": "flu_015",
        "formula_latex": "F_d = \\frac{1}{2} \\rho C_d A v^2",
        "description": (
            "Quadratic aerodynamic drag force on an object moving through a fluid; "
            "the resistive force is proportional to the square of the object's speed, "
            "the fluid density, the drag coefficient, and the cross-sectional area. "
            "Acts opposite to the direction of motion. Valid in the turbulent regime "
            "at high Reynolds numbers (Re > ~1000)."
        ),
        "keywords": [
            "quadratic drag", "aerodynamic drag force", "air resistance",
            "drag coefficient", "velocity squared drag", "fluid resistance",
            "turbulent drag", "bluff body drag"
        ],
        "domain": "mechanics",
        "subdomain": "fluid mechanics",
        "variables": {
            "F_d": {"name": "aerodynamic drag force",             "unit": "N"},
            "rho": {"name": "fluid density",                       "unit": "kg m^-3"},
            "C_d": {"name": "drag coefficient",                    "unit": "dimensionless"},
            "A":   {"name": "cross-sectional area of object",      "unit": "m^2"},
            "v":   {"name": "speed of object relative to fluid",   "unit": "m s^-1"}
        },
        "sympy_form": "Eq(F_d, Rational(1, 2) * rho * C_d * A * v**2)",
        "solves_for": ["F_d", "v"],
        "equation_type": "explicit",
        "approximations": [
            "incompressible flow",
            "constant drag coefficient",
            "turbulent regime",
            "high Reynolds number",
            "rigid body"
        ]
    },
    {
        "id": "flu_016",
        "formula_latex": "v_t = \\sqrt{\\frac{2mg}{\\rho C_d A}}",
        "description": (
            "Terminal velocity of an object falling under gravity through a fluid "
            "with quadratic aerodynamic drag; the speed at which gravitational force "
            "exactly balances the drag force so the object falls at constant speed."
        ),
        "keywords": [
            "terminal velocity", "quadratic drag terminal speed",
            "free fall constant speed", "drag equilibrium",
            "maximum falling speed", "drag equals gravity",
            "terminal speed quadratic"
        ],
        "domain": "mechanics",
        "subdomain": "fluid mechanics",
        "variables": {
            "v_t": {"name": "terminal velocity",           "unit": "m s^-1"},
            "m":   {"name": "mass of object",              "unit": "kg"},
            "g":   {"name": "gravitational acceleration",  "unit": "m s^-2"},
            "rho": {"name": "fluid density",               "unit": "kg m^-3"},
            "C_d": {"name": "drag coefficient",            "unit": "dimensionless"},
            "A":   {"name": "cross-sectional area",        "unit": "m^2"}
        },
        "sympy_form": "Eq(v_t, sqrt(2 * m * g / (rho * C_d * A)))",
        "solves_for": ["v_t"],
        "equation_type": "explicit",
        "approximations": [
            "quadratic drag",
            "constant drag coefficient",
            "constant gravity",
            "vertical motion only",
            "turbulent regime"
        ]
    }
]

def main():
    with open(JSON_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    existing_ids = {f["id"] for f in data}
    added = []
    for formula in NEW_FORMULAS:
        if formula["id"] in existing_ids:
            print(f"  SKIP {formula['id']} — already exists")
        else:
            data.append(formula)
            added.append(formula["id"])
            print(f"  ADDED {formula['id']} — {formula['description'][:60]}...")

    with open(JSON_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    print(f"\nDone. {len(data)} total formulas. Added: {added}")

if __name__ == "__main__":
    main()
