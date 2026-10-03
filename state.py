"""
PhysiGen — State Object
Central shared state passed through every pipeline stage.
Stores ALL user-provided context — raw inputs, structured extractions,
pipeline outputs, and miscellaneous physics context.
"""

import re
import math
import unicodedata
from dataclasses import dataclass, field
from typing import Any

# Canonical Greek-to-ASCII transliteration table (universal physics standard)
GREEK_TO_ASCII = {
    "α": "alpha",   "Α": "Alpha",
    "β": "beta",    "Β": "Beta",
    "γ": "gamma",   "Γ": "Gamma",
    "δ": "delta",   "Δ": "Delta",
    "ε": "epsilon", "Ε": "Epsilon",
    "ζ": "zeta",    "Ζ": "Zeta",
    "η": "eta",     "Η": "Eta",
    "θ": "theta",   "Θ": "Theta", "ϑ": "theta",
    "ι": "iota",    "Ι": "Iota",
    "κ": "kappa",   "Κ": "Kappa",
    "λ": "lambda",  "Λ": "Lambda",
    "μ": "mu",      "Μ": "Mu",
    "ν": "nu",      "Ν": "Nu",
    "ξ": "xi",      "Ξ": "Xi",
    "ο": "omicron", "Ο": "Omicron",
    "π": "pi",      "Π": "Pi",
    "ρ": "rho",     "Ρ": "Rho",
    "σ": "sigma",   "Σ": "Sigma", "ς": "sigma",
    "τ": "tau",     "Τ": "Tau",
    "υ": "upsilon", "Υ": "Upsilon",
    "φ": "phi",     "Φ": "Phi",   "ϕ": "phi",
    "χ": "chi",     "Χ": "Chi",
    "ψ": "psi",     "Ψ": "Psi",
    "ω": "omega",   "Ω": "Omega",
}


def canonicalize_symbol(sym: str) -> str:
    """
    Canonicalize a physics variable name:
      - Strips whitespace
      - Transliterates Unicode Greek into canonical ASCII (e.g. θ -> theta, μ -> mu)
      - Normalizes LaTeX notation (e.g. 	heta -> theta)
    """
    if not sym:
        return ""
    s = str(sym).strip()
    if s.startswith("\\"):
        s = s[1:]
    for g, a in GREEK_TO_ASCII.items():
        s = s.replace(g, a)
    s = re.sub(r"\s+", "_", s)
    return s


def canonicalize_expression(expr: str) -> str:
    """
    Canonicalize a physics math expression by transliterating Greek Unicode
    characters into canonical ASCII symbol names, preserving whitespace and operators.
    """
    if not expr:
        return ""
    s = str(expr).strip()
    for g, a in GREEK_TO_ASCII.items():
        s = s.replace(g, a)
    return s


def canonicalize_variables_dict(vars_dict: dict[str, Any]) -> dict[str, Any]:
    """
    Canonicalize keys in known_variables dict.
    If two keys canonicalize to the same string (e.g. 'θ' and 'theta'), merge them cleanly:
    preserves non-empty range, value, and unit.
    """
    if not vars_dict:
        return {}
    canonical_dict: dict[str, Any] = {}
    for k, v in vars_dict.items():
        c_k = canonicalize_symbol(k)
        if not c_k:
            continue
        val_entry = dict(v) if isinstance(v, dict) else {"value": v}
        if c_k not in canonical_dict:
            canonical_dict[c_k] = val_entry
        else:
            existing = canonical_dict[c_k]
            if isinstance(existing, dict) and isinstance(val_entry, dict):
                if not existing.get("range") and val_entry.get("range"):
                    existing["range"] = val_entry["range"]
                if existing.get("value") is None and val_entry.get("value") is not None:
                    existing["value"] = val_entry["value"]
                if not existing.get("unit") and val_entry.get("unit"):
                    existing["unit"] = val_entry["unit"]
                if not existing.get("name") and val_entry.get("name"):
                    existing["name"] = val_entry["name"]
    return canonical_dict


def classify_unit_domain(unit_str: str) -> dict:
    """
    Classify a variable's physical domain strictly by its unit (no name keywords).
    Returns physical domain bounds and default fallback range:
      - type: 'angle_rad' | 'angle_deg' | 'temperature' | 'ratio' | 'general'
      - default_range: [lo, hi]
      - hard_bounds: (min_allowed, max_allowed)
    """
    u = (unit_str or "").strip().lower()
    u = u.replace("°", "deg")

    rad_units   = {"rad", "radian", "radians", "mrad"}
    deg_units   = {"deg", "degree", "degrees"}
    temp_units  = {"k", "kelvin"}
    ratio_units = {"%", "percent", "fraction"}

    if u in deg_units:
        return {
            "type": "angle_deg",
            "default_range": [5.0, 85.0],
            "hard_bounds": (-360.0, 360.0)
        }
    elif u in rad_units:
        return {
            "type": "angle_rad",
            "default_range": [0.087, 1.48],
            "hard_bounds": (-float(2.0 * math.pi), float(2.0 * math.pi))
        }
    elif u in temp_units:
        return {
            "type": "temperature",
            "default_range": [250.0, 400.0],
            "hard_bounds": (0.0, float("inf"))
        }
    elif u in ratio_units:
        return {
            "type": "ratio",
            "default_range": [0.05, 0.95],
            "hard_bounds": (0.0, 1.0)
        }
    else:
        return {
            "type": "general",
            "default_range": [0.1, 10.0],
            "hard_bounds": (0.0, float("inf"))
        }


def sanitize(text: str) -> str:
    """
    Normalize Unicode to ASCII-safe equivalents.
    Replaces typographic spaces, dashes, quotes, and Greek characters with clean ASCII.
    Call on all LLM outputs before storing in state.
    """
    # Normalize unicode (NFC form)
    text = unicodedata.normalize("NFC", text)
    # Replace all unicode space variants with regular space
    space_variants = [
        "\u00a0",  # non-breaking space
        "\u202f",  # narrow no-break space
        "\u2009",  # thin space
        "\u2007",  # figure space
        "\u2060",  # word joiner
        "\u3000",  # ideographic space
    ]
    for ch in space_variants:
        text = text.replace(ch, " ")
    # Normalize dashes
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    # Normalize quotes
    text = (
        text.replace("\u2018", "'").replace("\u2019", "'")
            .replace("\u201c", '"').replace("\u201d", '"')
    )
    # Transliterate Greek symbols to ASCII
    for g, a in GREEK_TO_ASCII.items():
        text = text.replace(g, a)
    return text.strip()


@dataclass
class PhysiGenState:

    # ── Raw user inputs (preserved exactly as typed) ──────────────────────────
    raw_scenario:  str = ""   # what the user described as the scenario
    raw_known:     str = ""   # what the user listed as known variables
    raw_predict:   str = ""   # what the user wants to predict
    raw_enhanced:  str = ""   # enhancer output (if enhancer was used, else "")
    num_samples:   int = 1000
    noise_level:   float = 0.0   # instrument noise sigma (0.0 = exact/noiseless)
    complexity_level: str = "foundational"  # future: "foundational" | "advanced" | "postgrad"

    # ── Structured extraction (from conversation LLM) ─────────────────────────
    problem_statement: str = ""
    # e.g. {"m": {"name": "mass", "unit": "kg", "value": 0.1559, "range": null}}
    known_variables: dict[str, Any] = field(default_factory=dict)
    predict_target:  str = ""
    predict_symbol:  str = ""   # math symbol for target (e.g. "d", "R", "v")
    # Physics-relevant context that isn't a direct variable
    # e.g. {"wind": "10-15 km/h from mid-on", "backspin": "present from bowler"}
    miscellaneous: dict[str, str] = field(default_factory=dict)

    # ── Physics stage outputs ─────────────────────────────────────────────────
    phenomena:             list[str]  = field(default_factory=list)  # physical phenomena identified (e.g. "projectile motion", "quadratic drag")
    retrieval_queries:     list[str]  = field(default_factory=list)  # one search query per phenomenon — pure natural language, no formula notation
    domain_filter:         list[str]  = field(default_factory=list)  # DB domains the formulae must belong to
    predict_variable_names: list[str] = field(default_factory=list)  # what solves_for should contain
    valid_approximations:  list[str]  = field(default_factory=list)  # assumptions that hold in this scenario
    invalid_approximations: list[str] = field(default_factory=list)  # assumptions that do NOT hold — formulae with these get ranked down
    equation_type_hints:   list[str]  = field(default_factory=list)  # explicit/ode/implicit hint per phenomenon

    # ── Later stage outputs ───────────────────────────────────────────────────
    retrieved_formulae: list[dict]       = field(default_factory=list)

    # locked_equations: list of formula entries selected by the Lock stage.
    # Each entry has:
    #   formula_id        (str)  — DB ID e.g. "mech_024"
    #   role              (str)  — "base" (defines target) | "component" (used inside base)
    #   sympy_form        (str)  — raw sympy expression string from DB
    #   solves_for        (str)  — variable this formula calculates
    #   approximations    (list) — assumptions the DB formula makes (used to build corrections)
    locked_equations:   list[dict]       = field(default_factory=list)
    locked_context:     str              = ""   # plain English explanation from Lock stage

    # sympy_model: the complete SymPy-based function for generating dataset rows.
    # Produced by the Formula stage from locked_equations + corrections.
    # Schema:
    #   target_variable   (str)        — name of the output column e.g. "R"
    #   feature_names     (list[str])  — ordered list of input features e.g. ["v0","theta","g"]
    #   feature_ranges    (dict)        — {feature: [min, max]} for NumPy sampling
    #   ideal_expr        (str)        — SymPy expression string for the ideal formula
    #   corrections       (list[dict]) — [{"name", "form", "type", "removes_approximation"}]
    #                                    type: "multiplicative" | "rational" | "additive"
    #   composed_expr     (str)        — full composed expression after all corrections applied
    #   units             (dict)        — {feature: unit_string} for CSV column headers
    sympy_model:        dict[str, Any]   = field(default_factory=dict)

    # dataset: populated by Generate stage.
    # Schema: {"columns": [str], "num_rows": int, "csv_path": str,
    #          "target_min": float, "target_max": float, "target_mean": float}
    dataset:            dict[str, Any]   = field(default_factory=dict)

    # validation_report: populated by Validate stage.
    # Schema: {"passed": bool, "lr_r2": float, "rf_r2": float,
    #          "target_cv": float, "issues": [str], "report_path": str, ...}
    validation_report:  dict[str, Any]   = field(default_factory=dict)

    # ── Review Gate (populated by Review stage, between Formula and Generate) ─
    review_passed:     bool              = True
    review_diagnosis:  str | None        = None

    # ── Meta ──────────────────────────────────────────────────────────────────
    fallback_log: list[str]       = field(default_factory=list)
    retry_count:  dict[str, int]  = field(default_factory=dict)


    # ── Helpers ───────────────────────────────────────────────────────────────
    def log_fallback(self, stage: str, message: str) -> None:
        entry = f"[{stage}] {message}"
        self.fallback_log.append(entry)
        print(f"  ⚠ FALLBACK {entry}")

    def increment_retry(self, key: str) -> int:
        self.retry_count[key] = self.retry_count.get(key, 0) + 1
        return self.retry_count[key]

    def is_ready_for(self, stage: str) -> bool:
        """
        Guard used by main.py between pipeline stages.
        Returns False (and logs a warning) if the state is missing
        required fields for the next stage to run.
        """
        checks = {
            "physics":   lambda: bool(self.problem_statement),
            "retrieve":  lambda: bool(self.retrieval_queries),
            "lock":      lambda: bool(self.retrieved_formulae),
            "formula":   lambda: bool(self.locked_equations and self.sympy_model.get("target_variable")),
            "generate":  lambda: bool(self.sympy_model.get("composed_expr")),
        }
        check = checks.get(stage)
        if check is None:
            return True
        if not check():
            print(f"  ⚠ State not ready for [{stage}] stage — skipping.")
            return False
        return True

    def full_context(self) -> str:
        """
        Build a rich context string for LLM prompts in downstream stages.
        Every stage injects this so the model always has the full picture.
        """
        lines = []

        # Scope is always foundational until DB is expanded
        lines.append("COMPLEXITY LEVEL: Foundational Physics (Class 11-12 / JEE Main equivalent)")
        lines.append(
            "SCOPE: Restrict all physics to foundational concepts — Newton's laws, kinematics, "
            "projectile motion, energy and momentum conservation, collisions, coefficient of restitution, "
            "SHM, basic thermodynamics, basic circuits, optics, waves, and standard electrostatics. "
            "Do not use Magnus effect, advanced aerodynamics, or graduate-level physics."
        )

        if self.problem_statement:
            lines.append(f"PROBLEM STATEMENT:\n{self.problem_statement}")

        if self.known_variables:
            lines.append("\nKNOWN VARIABLES:")
            for sym, info in self.known_variables.items():
                name  = info.get("name", sym)
                unit  = info.get("unit", "?")
                val   = info.get("value")
                rng   = info.get("range")
                if rng:
                    lines.append(f"  {sym} ({name}): {rng[0]}–{rng[1]} {unit}")
                elif val is not None:
                    lines.append(f"  {sym} ({name}): {val} {unit}")
                else:
                    lines.append(f"  {sym} ({name}): [unspecified] {unit}")

        if self.predict_target:
            lines.append(f"\nPREDICTION TARGET:\n  {self.predict_target}")

        if self.miscellaneous:
            lines.append("\nADDITIONAL PHYSICS CONTEXT:")
            for k, v in self.miscellaneous.items():
                lines.append(f"  {k}: {v}")

        if self.valid_approximations:
            lines.append(f"\nAPPROXIMATIONS THAT HOLD IN THIS SCENARIO:")
            for a in self.valid_approximations:
                lines.append(f"  - {a}")

        if self.invalid_approximations:
            lines.append(f"\nAPPROXIMATIONS THAT DO NOT HOLD (reject formulae assuming these):")
            for a in self.invalid_approximations:
                lines.append(f"  - {a}")

        if self.locked_context:
            lines.append(f"\nCONFIRMED PHYSICS (from Lock stage):\n{self.locked_context}")

        if self.raw_enhanced:
            lines.append(f"\nUSER'S ORIGINAL SCENARIO DESCRIPTION:\n{self.raw_enhanced}")
        elif self.raw_scenario:
            lines.append(f"\nUSER'S ORIGINAL SCENARIO DESCRIPTION:\n{self.raw_scenario}")

        return "\n".join(lines)

    def reset(self) -> None:
        self.__init__()

    def summary(self) -> str:
        kv_count   = len(self.known_variables)
        misc_count = len(self.miscellaneous)
        ps = self.problem_statement
        ps_display = (ps[:120] + f"… [{len(ps)} chars total]") if len(ps) > 120 else ps
        return (
            f"problem_statement : {ps_display!r}\n"
            f"predict_target    : {self.predict_target!r}\n"
            f"known_variables   : {kv_count} variable(s) — {list(self.known_variables.keys())}\n"
            f"miscellaneous     : {misc_count} factor(s) — {list(self.miscellaneous.keys())}\n"
            f"num_samples           : {self.num_samples}\n"
            f"complexity_level      : {self.complexity_level}\n"
            f"phenomena             : {self.phenomena}\n"
            f"domain_filter         : {self.domain_filter}\n"
            f"valid_approx          : {self.valid_approximations}\n"
            f"invalid_approx        : {self.invalid_approximations}\n"
            f"retrieval_queries     : {len(self.retrieval_queries)} queries\n"
            f"retrieved_formulae    : {len(self.retrieved_formulae)} entries\n"
            f"locked_equations      : {len(self.locked_equations)} selected\n"
            f"sympy_model           : {'composed ✓' if self.sympy_model.get('composed_expr') else 'ideal only' if self.sympy_model.get('ideal_expr') else 'empty'}\n"
            f"corrections           : {len(self.sympy_model.get('corrections', []))} factor(s)\n"
            f"dataset               : {len(self.dataset.get('rows', [])):,} rows\n"
            f"fallback_log          : {len(self.fallback_log)} event(s)\n"
            f"retry_count           : {self.retry_count}\n"
        )


def new_state() -> PhysiGenState:
    return PhysiGenState()
