"""phys.csv Pipeline Stage: Formula (Composition & Lambdification).

Receives the multi-step computation chain from the Lock stage.
Uses SEQUENTIAL SUBSTITUTION (mirroring backend/sympy_engine.py lines 62-88)
to eliminate intermediate variables one at a time and collapse the chain into
a single closed-form expression for the target variable in terms of ALL
user-requested input features.

Then multiplies by any validated correction factors, extracts feature ranges,
and lambdifies the final expression into a NumPy-compatible callable for the
Generate stage.
"""

import os
import re
import sys
import numpy as np
import sympy
from sympy import Eq, Symbol, lambdify, sympify, solve as sym_solve
from sympy.parsing.sympy_parser import parse_expr

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from state import PhysiGenState, canonicalize_symbol, canonicalize_expression, classify_unit_domain

_SYMPY_SAFE = {
    name: getattr(sympy, name)
    for name in (
        "sin", "cos", "tan", "asin", "acos", "atan", "atan2",
        "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
        "exp", "log", "log10", "sqrt", "Abs", "sign", "ceiling", "floor",
        "pi", "oo", "nan", "zoo",
        "Rational", "Integer", "Float",
        "Eq", "Symbol", "symbols",
        "Max", "Min", "Piecewise",
    )
    if hasattr(sympy, name)
}

_compute_fn = None

# Standard SI values for well-known physical constants.
# Used as fallback when a symbol appears in the expression but wasn't listed
# by the user as a known variable (e.g. g in "m*g*h" when user only listed m, h).
_PHYSICAL_CONSTANTS = {
    "g":         9.81,        # gravitational acceleration (m/s²)
    "G":         6.674e-11,   # gravitational constant (N·m²/kg²)
    "k_B":       1.381e-23,   # Boltzmann constant (J/K)
    "N_A":       6.022e23,    # Avogadro constant (mol⁻¹)
    "h_bar":     1.055e-34,   # reduced Planck constant (J·s)
    "epsilon_0": 8.854e-12,   # vacuum permittivity (F/m)
    "mu_0":      1.257e-6,    # vacuum permeability (H/m)
    "c_light":   3.0e8,       # speed of light (m/s)
    "R_gas":     8.314,       # ideal gas constant (J/mol·K)
}


def _make_ns(expr_str: str, force_symbols: set = None) -> dict:
    """Build a minimal safe eval namespace for SymPy expressions."""
    ns = dict(_SYMPY_SAFE)
    for token in set(re.findall(r"[A-Za-z_]\w*", expr_str)):
        if token not in ns:
            ns[token] = Symbol(token)
    if force_symbols:
        for sym in force_symbols:
            ns[sym] = Symbol(sym)
    return ns


def _select_physical_solution(solutions: list, var_name: str):
    """
    Selects the physically meaningful branch from multiple SymPy roots.

    Rules applied in order:
      1. Discard explicitly complex/imaginary roots (contain sympy.I).
      2. For non-negative physical quantities (speed, time, distance, mass,
         normal force, radius, height) prefer the positive real branch.
      3. Fall back to candidates[0] — the principal branch SymPy returns.

    Forces (F_, f_) are deliberately NOT in the non-negative list because
    they are legitimately bidirectional (F_net can be negative).
    """
    if not solutions:
        return None
    if len(solutions) == 1:
        return solutions[0]

    # Step 1 — filter imaginary roots
    real_candidates = [s for s in solutions if not s.has(sympy.I)]
    candidates = real_candidates if real_candidates else solutions
    if len(candidates) == 1:
        return candidates[0]

    # Step 2 — non-negative quantity heuristic
    var_lower = var_name.lower()
    _non_neg = ("v", "u", "t", "time", "r", "rad", "d", "dist",
                "h", "height", "n", "m", "mass", "omega", "R", "T", "speed")
    is_non_negative = (
        any(var_lower.startswith(p) for p in _non_neg)
        or "speed" in var_lower
        or "dist" in var_lower
        or "mass" in var_lower
    )

    if is_non_negative:
        pos_candidates = [s for s in candidates
                          if not str(s).strip().startswith("-")]
        if pos_candidates:
            return pos_candidates[0]

    return candidates[0]

def _substitute_intermediates(expr, computed: dict, known_syms: set):
    """
    Intelligently substitute intermediate variables into an expression.
    Handles exact symbols, case-insensitive variants (e.g. delta_L vs Delta_L),
    and underscore variants (e.g. v_0 vs v0). Runs iteratively until fixpoint.
    """
    if not hasattr(expr, "subs") or not hasattr(expr, "free_symbols"):
        return expr

    for _ in range(5):  # up to 5 passes to resolve chained intermediates
        prev_expr = expr
        # Pass 1: exact symbol substitution
        for inter_name, inter_expr in computed.items():
            expr = expr.subs(Symbol(inter_name), inter_expr)

        # Pass 2: case-insensitive & underscore-flexible match for remaining free symbols
        for sym in list(expr.free_symbols):
            sym_str = str(sym)
            if sym_str in known_syms:
                continue
            clean_sym = sym_str.replace("_", "").lower()
            for inter_name, inter_expr in computed.items():
                clean_inter = inter_name.replace("_", "").lower()
                if clean_sym == clean_inter:
                    expr = expr.subs(sym, inter_expr)
                    break

        if expr == prev_expr:
            break
def _solve_simultaneous_system(bound_eq_strings: list, target_var: str, state: PhysiGenState):
    """
    Solves a simultaneous system of equations for target_var using SymPy,
    automatically eliminating intermediate variables and converting integer fractions
    to exact SymPy Rational objects.
    """
    sym_pool = {}
    def get_sym(name):
        name = str(name).strip()
        if name not in sym_pool:
            sym_pool[name] = Symbol(name, positive=True)
        return sym_pool[name]

    eval_ns = dict(_SYMPY_SAFE)
    eval_ns.update({
        'Eq': Eq,
        'Rational': sympy.Rational,
        'sqrt': sympy.sqrt,
        'sin': sympy.sin,
        'cos': sympy.cos,
        'tan': sympy.tan,
        'pi': sympy.pi,
        'exp': sympy.exp,
    })

    def safe_parse_eq(eq_str):
        eq_str = str(eq_str).strip()
        tokens = set(re.findall(r"[A-Za-z_]\w*", eq_str))
        local_ns = dict(eval_ns)
        for tok in tokens:
            if tok not in local_ns and not tok.isdigit():
                local_ns[tok] = get_sym(tok)
        return parse_expr(eq_str, local_dict=local_ns)

    parsed_eqs = []
    all_free_syms = set()
    for eq_s in bound_eq_strings:
        try:
            eq_obj = safe_parse_eq(eq_s)
            if eq_obj is not True and eq_obj is not False:
                parsed_eqs.append(eq_obj)
                all_free_syms.update(eq_obj.free_symbols)
        except Exception as e:
            print(f"  [Formula] Warning parsing equation '{eq_s}': {e}")

    target_sym = get_sym(target_var)
    known_syms = {get_sym(k) for k in (state.known_variables or {}).keys()}
    intermediate_syms = [s for s in all_free_syms if s not in known_syms and s != target_sym]

    solve_vars = [target_sym] + intermediate_syms
    print(f"  [Formula] Solving {len(parsed_eqs)} simultaneous equations for target '{target_var}' (eliminating {intermediate_syms})...")

    solution = sym_solve(parsed_eqs, solve_vars, dict=True)
    if not solution:
        raise ValueError(
            f"SymPy could not simultaneously solve system for {target_var}.\n"
            f"  Equations: {bound_eq_strings}\n"
            f"  Variables: {solve_vars}"
        )

    # Collect ALL candidates expressed purely in known symbols
    candidates = []
    for sol in solution:
        if target_sym in sol:
            candidate = sol[target_sym]
            unresolved = [s for s in candidate.free_symbols if s not in known_syms]
            if not unresolved:
                candidates.append(candidate)

    if not candidates and solution and target_sym in solution[0]:
        candidates.append(solution[0][target_sym])

    if not candidates:
        raise ValueError(f"Target variable '{target_var}' could not be solved in terms of known variables.")

    if len(candidates) == 1:
        ideal_expr = candidates[0]
    else:
        # Ambiguity guard: evaluate at domain midpoint, keep finite non-negative real roots
        known_vars_data = state.known_variables or {}
        midpoint_subs = {}
        for k, v in known_vars_data.items():
            rng = v.get("range")
            val = v.get("value")
            s = get_sym(k)
            if rng and isinstance(rng, (list, tuple)) and len(rng) == 2:
                midpoint_subs[s] = (float(rng[0]) + float(rng[1])) / 2.0
            elif val is not None:
                midpoint_subs[s] = float(val)
            else:
                midpoint_subs[s] = 1.0
        for const_name, const_val in _PHYSICAL_CONSTANTS.items():
            cs = get_sym(const_name)
            if cs not in midpoint_subs:
                midpoint_subs[cs] = const_val

        viable = []
        for c in candidates:
            try:
                val = complex(c.subs(midpoint_subs))
                if val.imag != 0 or not np.isfinite(val.real):
                    continue
                if val.real >= 0:
                    viable.append(c)
            except Exception:
                continue

        if len(viable) == 0:
            raise ValueError(
                f"No candidate root for '{target_var}' yields a finite non-negative real value "
                f"at domain midpoint.\n  Candidates: {candidates}"
            )
        elif len(viable) == 1:
            ideal_expr = viable[0]
        else:
            # Check if survivors are algebraically equivalent
            distinct = [viable[0]]
            for v in viable[1:]:
                if sympy.simplify(v - viable[0]) != 0:
                    distinct.append(v)
            if len(distinct) == 1:
                ideal_expr = distinct[0]
            else:
                raise ValueError(
                    f"Ambiguous physical roots: {len(distinct)} distinct candidates for '{target_var}' "
                    f"satisfy physical constraints at domain midpoint.\n"
                    f"  Candidates: {distinct}\n"
                    f"  Cannot uniquely determine physical state."
                )

    # Convert any remaining float approximations to exact rationals
    ideal_expr = sympy.nsimplify(ideal_expr, rational=True)
    print(f"  [Formula] Solved exact expression: {target_var} = {ideal_expr}")
    return ideal_expr


def _solve_chain_sequential(locked_eqs: list, sympy_model: dict, state: PhysiGenState):
    """
    Sequential substitution engine (backend/sympy_engine.py pattern, lines 62-88).

    Walks the chain steps in order. For each step:
      1. Parses the sympy_form into a SymPy Eq object.
      2. Solves the Eq for the variable it computes.
      3. Substitutes all previously-computed intermediate definitions into the result.
      4. Stores the fully-reduced expression.

    After all steps, the target variable expression contains only
    user-requested input symbols (no intermediate leakage).

    Returns: (ideal_expr: sympy.Expr)
    Raises:  ValueError on any unresolvable step.
    """
    target_var    = sympy_model.get("target_variable", "target")
    intermediate_set = set(sympy_model.get("intermediate_variables", []))
    known_syms    = set((state.known_variables or {}).keys())

    computed = {}   # intermediate_name -> sympy expression (fully reduced to inputs)
    sorted_steps = sorted(locked_eqs, key=lambda eq: eq.get("step", 999))

    for step in sorted_steps:
        computes = step.get("computes", "")
        form_str = step.get("sympy_form", "")
        step_num = step.get("step", "?")

        if not computes or not form_str:
            print(f"    Step {step_num}: skipped (missing computes or sympy_form)")
            continue

        # Build namespace: known inputs + all currently computed intermediates
        all_defined = known_syms | {computes} | set(computed.keys())
        ns = _make_ns(form_str, force_symbols=all_defined)

        try:
            eq_obj = eval(form_str.strip(), {"__builtins__": {}}, ns)
        except Exception as exc:
            raise ValueError(
                f"Step {step_num}: cannot parse sympy_form '{form_str}': {exc}"
            )

        computes_sym = Symbol(computes)

        # Solve for the variable this step computes
        if hasattr(eq_obj, "lhs") and hasattr(eq_obj, "rhs"):
            lhs_str = str(eq_obj.lhs).strip()
            rhs_str = str(eq_obj.rhs).strip()
            if lhs_str == computes:
                expr = eq_obj.rhs
            elif rhs_str == computes:
                expr = eq_obj.lhs
            else:
                sol = sym_solve(eq_obj, computes_sym)
                if not sol:
                    print(f"    Step {step_num}: '{computes}' not in equation — "
                          f"treating as annotation step, skipping.")
                    continue
                expr = _select_physical_solution(sol, computes)
        else:
            sol = sym_solve(eq_obj, computes_sym)
            if not sol:
                print(f"    Step {step_num}: '{computes}' not in equation — "
                      f"treating as annotation step, skipping.")
                continue
            expr = _select_physical_solution(sol, computes)

        # Intelligently substitute all previously-computed intermediates
        expr = _substitute_intermediates(expr, computed, known_syms)

        computed[computes] = expr
        short = str(expr)
        short = short[:80] + "..." if len(short) > 80 else short
        print(f"    Step {step_num}: {computes} = {short}")

    if target_var not in computed:
        raise ValueError(
            f"Target '{target_var}' was not produced by the computation chain. "
            f"Chain computed: {list(computed.keys())}"
        )

    # Multi-pass reduction on the final target expression
    ideal_expr = _substitute_intermediates(computed[target_var], computed, known_syms)

    # ── Strict Zero-Ghost Invariant ──────────────────────────────────────────
    # Verify no unresolved intermediate symbols remain before returning.
    allowed_symbols = (
        {Symbol(s) for s in known_syms}
        | {Symbol(s) for s in _PHYSICAL_CONSTANTS}
        | {Symbol("pi"), Symbol("E")}
    )
    unresolved = ideal_expr.free_symbols - allowed_symbols - {Symbol(target_var)}
    if unresolved:
        # Check if any unresolved symbol is a casing variant of a known user symbol
        for sym in list(unresolved):
            clean_unres = str(sym).replace("_", "").lower()
            for k in known_syms:
                if clean_unres == k.replace("_", "").lower():
                    ideal_expr = ideal_expr.subs(sym, Symbol(k))
                    unresolved.discard(sym)
                    break

    # If still unresolved, hard fail with clear diagnosis
    if unresolved:
        ghost_names = sorted(str(s) for s in unresolved)
        raise ValueError(
            f"Chain resolution failed: unresolved intermediate symbol(s) {ghost_names} "
            f"remain in the expression '{ideal_expr}'. All intermediate variables "
            f"must be defined in terms of known inputs."
        )

    return ideal_expr


# ── Dimensional consistency gate ──────────────────────────────────────────────

def _verify_dimensional_consistency(ideal_expr, target_var: str, state) -> None:
    """
    Post-composition dimensional consistency gate (general, domain-agnostic).

    SymPy is a pure algebra engine — it has no unit system.  If the LLM writes
    Eq(delta_T, Q_expression) where Q has units of joules and delta_T is kelvin,
    SymPy faithfully returns Q_expression as the formula for delta_T.  This gate
    catches that class of error AFTER SymPy has composed the expression.

    Makes a single lightweight LLM call:
      "Given this formula and this target variable, are the output dimensions correct?"

    If NOT → raises ValueError → formula stage hard-fails → pipeline logs the issue.
    If check itself fails (network/parse) → warning only, pipeline continues.
    """
    from llm_client import chat, MODEL_HEAVY
    import json, re as _re

    # Recombine split log terms so the dim gate sees log(a/b), not log(a)-log(b)
    gate_expr = sympy.logcombine(ideal_expr, force=True)
    formula_str  = str(gate_expr)
    known_vars   = getattr(state, "known_variables", {}) or {}
    feature_syms = sorted(str(s) for s in ideal_expr.free_symbols)

    # Collect unit hints from known variables
    unit_pairs = [(sym, (known_vars.get(sym) or {}).get("unit", ""))
                  for sym in feature_syms]
    unit_hint_str = ", ".join(f"{k} [{v}]" for k, v in unit_pairs if v)

    system = """\
You are a physics dimensional analysis checker for a dataset generation engine.
Given a composed formula and a target variable name, determine if the formula's
output has the correct physical dimensions for that target variable.

Respond with ONLY a valid JSON object — no markdown, no explanation:
  {"ok": true}
  {"ok": false, "issue": "one-sentence explanation of the dimensional mismatch"}

Common mismatches to detect:
- Formula output is energy (joules, J = kg·m²/s²) but target is temperature (kelvin, K)
- Formula output is kinetic energy (J) but target is velocity (m/s)
- Formula output is elastic PE (J) but target is compression distance (m)
- Formula output is force (N = kg·m/s²) but target is displacement (m)
- Any case where the target name implies a different physical dimension than what the formula computes
"""
    predict_target = ""
    if hasattr(state, "predict_target"):
        predict_target = state.predict_target
    user_msg = (
        f"Target variable: {target_var}\n"
        f"Target description: {predict_target or target_var}\n"
        f"Composed formula: {formula_str}\n"
        f"Input variable units (where known): {unit_hint_str or 'not provided'}\n\n"
        f"Is the formula's output dimensionally consistent with computing '{predict_target or target_var}'?"
    )

    try:
        raw     = chat(system=system, user=user_msg, model=MODEL_HEAVY,
                       max_tokens=200, temperature=0.0)
        cleaned = _re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()
        result  = json.loads(cleaned)

        if not result.get("ok", True):
            issue = result.get("issue", "dimensional mismatch detected")
            raise ValueError(
                f"DIMENSIONAL GATE FAILED — {issue}\n"
                f"  Target   : {target_var}\n"
                f"  Formula  : {formula_str}\n"
                f"  Fix      : Add the missing domain-bridging step(s) to the computation chain."
            )
        print(f"  [Formula] Dimensional gate: PASSED")

    except ValueError as exc:
        if "DIMENSIONAL GATE FAILED" in str(exc):
            raise   # genuine dimensional mismatch — propagate to hard fail
        # json.JSONDecodeError (subclass of ValueError) from empty/malformed LLM response
        print(f"  [Formula] Warning: dimensional gate returned bad JSON ({exc}). Proceeding.")
    except Exception as exc:
        # Network error / timeout, etc. — warn but do not block pipeline
        print(f"  [Formula] Warning: dimensional gate could not run ({exc}). Proceeding.")


def run_formula(state: PhysiGenState) -> PhysiGenState:

    """Compose the final physical expression, derive feature properties, lambdify."""
    global _compute_fn

    print("\n  [Formula] Composing expression via sequential substitution...")

    if not hasattr(state, "sympy_model") or not isinstance(state.sympy_model, dict):
        state.log_fallback("formula:parse", "Missing or invalid sympy_model in state.")
        return state

    sympy_model = state.sympy_model
    target_var  = sympy_model.get("target_variable", "target")
    locked_eqs  = state.locked_equations or []

    if not locked_eqs:
        state.log_fallback("formula:parse", "No locked_equations in state.")
        return state

    # ── Step 1: Solve the computation chain ───────────────────────────────────
    # Detect chain format (new) vs legacy single-formula format (old)
    is_chain = bool(locked_eqs[0].get("computes"))

    try:
        bound_eq_strings = sympy_model.get("bound_equations", [])
        if not bound_eq_strings and locked_eqs and "bound_sympy_form" in locked_eqs[0]:
            bound_eq_strings = [eq["bound_sympy_form"] for eq in locked_eqs if eq.get("bound_sympy_form")]

        if bound_eq_strings:
            ideal_expr = _solve_simultaneous_system(bound_eq_strings, target_var, state)
        elif is_chain:
            ideal_expr = _solve_chain_sequential(locked_eqs, sympy_model, state)
        else:
            # Legacy: parse all equations as a system and sym_solve simultaneously
            all_forms = [eq["sympy_form"] for eq in locked_eqs if eq.get("sympy_form")]
            known_sym_names = set((state.known_variables or {}).keys()) | {target_var}
            combined_ns = _make_ns(" ".join(all_forms), force_symbols=known_sym_names)
            sym_eqs     = [eval(f.strip(), {"__builtins__": {}}, combined_ns)
                           for f in all_forms]
            target_sym  = combined_ns[target_var]
            known_syms  = {combined_ns.get(s, Symbol(s))
                           for s in (state.known_variables or {})}
            all_free     = set().union(*[e.free_symbols for e in sym_eqs])
            intermediate = all_free - known_syms - {target_sym}

            if len(sym_eqs) == 1 and not intermediate:
                eq_obj     = sym_eqs[0]
                ideal_expr = (eq_obj.rhs if str(eq_obj.lhs) == target_var
                              else eq_obj.lhs)
            else:
                solve_for = [target_sym] + list(intermediate)
                solution  = sym_solve(sym_eqs, solve_for, dict=True)
                if not solution:
                    raise ValueError(
                        f"SymPy could not solve system for {target_var}. "
                        f"Equations: {all_forms}"
                    )
                ideal_expr = solution[0][target_sym]

        # ── Dimensional consistency gate ───────────────────────────────────────
        # SymPy has no unit system. This call catches any cross-domain assignment
        # (e.g. Q [J] → delta_T [K]) that SymPy would silently accept as algebra.
        _verify_dimensional_consistency(ideal_expr, target_var, state)

    except Exception as exc:
        err_str = str(exc)
        # Store the real reason on state so the route halt-guard can surface it
        if isinstance(getattr(state, "sympy_model", None), dict):
            state.sympy_model["_formula_error"] = err_str
        print(f"  [Formula] HARD FAIL — {err_str}")
        return state

    ideal_expr_str = str(ideal_expr)
    sympy_model["ideal_expr"] = ideal_expr_str

    # ── Step 2: Apply correction factors ─────────────────────────────────────
    corrections = sympy_model.get("corrections", []) or []
    composed    = ideal_expr

    for c in corrections:
        form_str = c.get("form", "1.0")
        try:
            factor_ns = _make_ns(form_str)
            factor    = sympify(form_str, locals=factor_ns)
            # Strict physical invariant: reject unphysical flat scalars (must be parametric)
            if factor.is_number or len(factor.free_symbols) == 0:
                print(f"  [Formula] Skipping flat scalar correction '{c.get('name', '?')}' ('{form_str}'). "
                      f"Only parametric corrections are permitted.")
                continue
            composed  = composed * factor
        except Exception as exc:
            state.log_fallback(
                "formula:compose",
                f"Failed to compose correction '{c.get('name', '?')}' "
                f"('{form_str}'): {exc}"
            )

    composed_str              = str(composed)
    sympy_model["composed_expr"] = composed_str

    # ── Step 3: Collect free symbols → feature_names ─────────────────────────
    intermediate_set  = set(sympy_model.get("intermediate_variables", []))
    intermediate_syms = {Symbol(iv) for iv in intermediate_set}

    all_symbols   = sorted(composed.free_symbols, key=lambda s: str(s))
    feature_syms  = [s for s in all_symbols if s not in intermediate_syms]
    formula_features = [str(s) for s in feature_syms]

    # Include all user-requested known variables so variables that algebraically
    # canceled out (e.g. rod length L, mass m) are still sampled and exported in the CSV.
    known_vars_dict = getattr(state, "known_variables", {}) or {}
    known_features  = [
        canonicalize_symbol(k) for k in known_vars_dict.keys()
        if canonicalize_symbol(k) != target_var and canonicalize_symbol(k) not in intermediate_set
    ]
    canonical_formula_features = [canonicalize_symbol(s) for s in formula_features]
    feature_names = list(dict.fromkeys(known_features + canonical_formula_features))

    sympy_model["feature_names"]  = feature_names
    sympy_model["lambdify_args"]  = feature_names

    # ── Step 4: Build feature_ranges, constant_features, and units ───────────
    known_vars        = getattr(state, "known_variables", {}) or {}
    feature_ranges    = {}
    constant_features = {}   # {sym: exact_value} — these do NOT vary row-to-row
    units             = {}

    for sym in feature_names:
        info = known_vars.get(sym, {})
        rng  = info.get("range")
        val  = info.get("value")
        unit = info.get("unit", "")
        unit_meta = classify_unit_domain(unit)

        if rng and isinstance(rng, (list, tuple)) and len(rng) == 2:
            try:
                r_lo, r_hi = float(rng[0]), float(rng[1])
                if r_lo > r_hi:
                    r_lo, r_hi = r_hi, r_lo
                feature_ranges[sym] = [r_lo, r_hi]
            except (ValueError, TypeError):
                feature_ranges[sym] = unit_meta["default_range"]
        elif val is not None:
            try:
                numeric_val = float(val)
                feature_ranges[sym]    = [numeric_val, numeric_val]
                constant_features[sym] = numeric_val
            except (ValueError, TypeError):
                feature_ranges[sym] = unit_meta["default_range"]
        elif sym in _PHYSICAL_CONSTANTS:
            std_val = _PHYSICAL_CONSTANTS[sym]
            feature_ranges[sym]    = [std_val, std_val]
            constant_features[sym] = std_val
            print(f"  [Formula] Auto-constant: {sym} = {std_val} (standard SI value)")
        else:
            feature_ranges[sym] = unit_meta["default_range"]
            print(f"  [Formula] Info: using unit-based domain range for '{sym}' ({unit}): {unit_meta['default_range']}")

        units[sym] = unit

    sympy_model["feature_ranges"]    = feature_ranges
    sympy_model["constant_features"] = constant_features
    sympy_model["units"]             = units


    # ── Step 5: Lambdify ──────────────────────────────────────────────────────
    sym_objects = [Symbol(s) for s in feature_names]

    try:
        fn = lambdify(sym_objects, composed, modules="numpy")
        _compute_fn = fn                    # global: backward compat with CLI
        sympy_model["_compute_fn"] = fn     # on state: concurrency-safe for web API
    except Exception as exc:
        state.log_fallback("formula:lambdify", f"lambdify failed: {exc}")
        _compute_fn = None
        return state

    # ── Step 5b: Verify and Lambdify Regime Condition (Pillar 3) ──────────────
    regime_info = sympy_model.get("regime_condition")
    if regime_info and isinstance(regime_info, dict) and regime_info.get("expression"):
        expr_str = canonicalize_expression(regime_info.get("expression", ""))
        ineq     = regime_info.get("inequality", ">= 0")
        try:
            reg_ns = {s: Symbol(s, positive=True) for s in feature_names}
            reg_ns.update({
                'sin': sympy.sin, 'cos': sympy.cos, 'tan': sympy.tan,
                'sqrt': sympy.sqrt, 'exp': sympy.exp, 'pi': sympy.pi
            })
            reg_expr = parse_expr(expr_str, local_dict=reg_ns)
            reg_syms = sorted([str(s) for s in reg_expr.free_symbols])

            missing_syms = set(reg_syms) - set(feature_names)
            if missing_syms:
                print(f"  [Formula] Warning: regime condition contains unknown symbols {missing_syms}. Discarding.")
            else:
                reg_obj_syms = [Symbol(s) for s in reg_syms]
                reg_fn = lambdify(reg_obj_syms, reg_expr, modules="numpy")
                sympy_model["_regime_fn"] = reg_fn
                sympy_model["_regime_syms"] = reg_syms
                sympy_model["_regime_ineq"] = ineq
                print(f"  [Formula] Verified & lambdified regime condition: {reg_expr} {ineq} (symbols: {reg_syms})")
        except Exception as exc:
            print(f"  [Formula] Warning: could not verify/lambdify regime condition '{expr_str}': {exc}")

    # ── Validation: evaluate at feature midpoints ─────────────────────────────
    midpoints     = [(r[0] + r[1]) / 2.0 for r in [feature_ranges[s] for s in feature_names]]
    test_eval_str = "None"

    try:
        test_val = _compute_fn(*midpoints)
        if isinstance(test_val, np.ndarray):
            test_val = float(test_val.flat[0])
        else:
            test_val = float(test_val)

        if np.isnan(test_val) or np.isinf(test_val):
            state.log_fallback("formula:validate",
                               f"Midpoint evaluation returned {test_val}")
            _compute_fn   = None
            test_eval_str = f"INVALID ({test_val})"
        else:
            test_eval_str = f"{test_val:.4f}"
    except Exception as exc:
        state.log_fallback("formula:validate",
                           f"Midpoint evaluation raised: {exc}")
        _compute_fn   = None
        test_eval_str = f"ERROR ({exc})"

    # ── Display ───────────────────────────────────────────────────────────────
    truncated = composed_str[:120] + ("..." if len(composed_str) > 120 else "")
    print(f"\n  Target     : {target_var}")
    print(f"  Expression : {truncated}")
    print(f"  Features   : {len(feature_names)}  {feature_names}")
    print(f"  Test eval  : {target_var} = {test_eval_str}")
    print("\n  Feature ranges:")
    for sym in feature_names:
        r = feature_ranges[sym]
        u = units.get(sym, "")
        if sym in constant_features:
            print(f"    {sym:12s}  CONSTANT = {constant_features[sym]:.6g}  {u}")
        else:
            print(f"    {sym:12s}  [{r[0]:.4f}, {r[1]:.4f}]  {u}")
    if constant_features:
        print(f"  Constants ({len(constant_features)}): {list(constant_features.keys())} — "
              f"fixed values, NOT randomly sampled")

    return state
