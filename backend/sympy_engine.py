from sympy import symbols, solve, sympify, lambdify
from sympy import nsolve as sym_nsolve
from sympy.core.sympify import SympifyError
import numpy as np

# Explicit numpy math namespace for lambdify.
# Avoids the 'Mul has no callable sin' error when numpy tries to call
# SymPy symbolic objects instead of real numpy ufuncs.
_NUMPY_NS = {
    'sin': np.sin, 'cos': np.cos, 'tan': np.tan,
    'sqrt': np.sqrt, 'exp': np.exp, 'log': np.log,
    'pi': np.pi, 'abs': np.abs, 'arcsin': np.arcsin,
    'arccos': np.arccos, 'arctan': np.arctan,
}


def build_solver(layer2_json: dict) -> dict:
    """
    Takes normalized Layer 2 JSON.
    Returns {'status': 'ok', 'func': callable, 'free_vars': [...], 'solve_for': str}
      or    {'status': 'ok_numerical', ...}
      or    {'status': 'error', 'message': str}

    func signature (vectorized): func(arr1, arr2, ...) → np.ndarray
    """
    equations_str   = layer2_json['equations']
    solve_for_name  = layer2_json['solve_for']
    free_vars       = layer2_json['free_variables']
    constants       = layer2_json.get('constants', {})

    # ── 1. Collect every variable name that appears in the equations ──────────
    all_var_names = set(free_vars) | {solve_for_name}
    # First parse with no locals to discover symbols
    for eq_str in equations_str:
        try:
            expr = sympify(eq_str)
            for sym in expr.free_symbols:
                all_var_names.add(str(sym))
        except SympifyError:
            return {'status': 'error', 'message': f'Cannot parse equation: {eq_str}'}

    # ── 2. Build symbol dict ──────────────────────────────────────────────────
    sym_dict = {name: symbols(name) for name in all_var_names}

    # ── 3. Substitute constants (skip 'pi' — SymPy already knows it) ───────────
    const_subs = {sym_dict[k]: v for k, v in constants.items()
                  if k in sym_dict and k != 'pi'}

    # ── 4. Parse equations with sym_dict as locals (critical!) ────────────────
    eqs = []
    for eq_str in equations_str:
        try:
            expr = sympify(eq_str, locals=sym_dict)
            expr = expr.subs(const_subs)
            eqs.append(expr)
        except SympifyError as e:
            return {'status': 'error', 'message': str(e)}

    solve_sym  = sym_dict[solve_for_name]
    free_syms  = [sym_dict[v] for v in free_vars]

    # ── 5. Eliminate intermediate variables via direct substitution ───────────
    # For each intermediate (e.g. theta_rad), find the equation that defines it,
    # solve for it symbolically, then substitute its expression into every other
    # equation. This reduces the system to a single equation in free_vars + solve_for,
    # which lambdify can then convert to a clean numpy function.
    intermediate_vars = layer2_json.get('intermediate_variables', [])

    for inter_name in intermediate_vars:
        if inter_name not in sym_dict:
            continue
        inter_sym = sym_dict[inter_name]

        # Find the defining equation for this intermediate
        definition = None
        remaining  = []
        for eq in eqs:
            if definition is None:
                sol = solve(eq, inter_sym)
                if sol:
                    definition = sol[0]   # e.g. 0.01745 * theta
                    continue              # don't keep this eq in remaining
            remaining.append(eq)

        if definition is not None:
            # Substitute the definition into all remaining equations
            eqs = [eq.subs(inter_sym, definition) for eq in remaining]

    # ── 6. Try symbolic solve → lambdify ─────────────────────────────────────
    try:
        solution = solve(eqs, solve_sym)
        if not solution:
            raise ValueError('Empty solution set from solve()')

        # solve() can return list or dict
        if isinstance(solution, dict):
            sol_expr = solution[solve_sym]
        else:
            sol_expr = solution[0]   # take first branch

        # modules: explicit numpy namespace so trig ufuncs work on arrays
        func = lambdify(free_syms, sol_expr, modules=[_NUMPY_NS, 'numpy'])

        return {
            'status':    'ok',
            'func':      func,
            'free_vars': free_vars,
            'solve_for': solve_for_name,
        }

    except Exception as sym_err:
        # ── 6. Numerical fallback: nsolve per row ─────────────────────────
        try:
            def numerical_solver(*args):
                """args = arrays aligned with free_vars, returns array of target values."""
                results = []
                for row_vals in zip(*args):
                    subs = {sym_dict[k]: v for k, v in zip(free_vars, row_vals)}
                    subs.update(const_subs)
                    substituted = [eq.subs(subs) for eq in eqs]
                    try:
                        val = sym_nsolve(substituted, solve_sym, 1.0)
                        results.append(float(val))
                    except Exception:
                        results.append(float('nan'))
                return np.array(results)

            return {
                'status':    'ok_numerical',
                'func':      numerical_solver,
                'free_vars': free_vars,
                'solve_for': solve_for_name,
            }

        except Exception as num_err:
            return {'status': 'error', 'message': str(num_err)}
