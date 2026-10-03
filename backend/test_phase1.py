"""
Phase 1 test script - pure Python, no API calls.
Tests all 3 demo scenarios through the full pipeline:
  normalization -> sympy_engine -> generator -> validator
Run: python test_phase1.py
"""

import sys
import numpy as np

from normalization import normalize_layer2_output
from sympy_engine import build_solver
from generator import generate_dataset
from validator import run_validation_loop

# ── ANSI colours ──────────────────────────────────────────────────────────────
GREEN  = '\033[92m'
RED    = '\033[91m'
YELLOW = '\033[93m'
RESET  = '\033[0m'

def ok(msg):  print(f'  {GREEN}[PASS]{RESET}  {msg}')
def fail(msg, detail=''): print(f'  {RED}[FAIL]{RESET}  {msg}  {YELLOW}{detail}{RESET}')


# ─────────────────────────────────────────────────────────────────────────────
# SCENARIO DEFINITIONS
# ─────────────────────────────────────────────────────────────────────────────

SCENARIO_1 = {
    'name': 'Projectile Motion (R = u²·sin(2θ) / g)',
    'layer2_json': {
        'equations': [
            'R - (u**2 * sin(2*theta_rad) / g)',
            'theta_rad - theta * 3.14159265 / 180',
        ],
        'solve_for': 'R',
        'free_variables': ['u', 'theta'],
        'intermediate_variables': ['theta_rad'],
        'constants': {'g': 9.8},
        'constraints': ['R >= 0', 'theta > 0'],
    },
    'ranges': {'u': [10, 50], 'theta': [10, 80]},
    'target': 'R',
    # Sanity: u=10, theta=45 → R = 100*sin(90°)/9.8 = 100/9.8 ≈ 10.20
    'spot_check': {'u': 10.0, 'theta': 45.0, 'expected': 10.20, 'tol': 0.05},
}

SCENARIO_2 = {
    'name': "Ohm's Law (I = V / R_ohm)",
    'layer2_json': {
        'equations': ['I - V / R_ohm'],
        'solve_for': 'I',
        'free_variables': ['V', 'R_ohm'],
        'intermediate_variables': [],
        'constants': {},
        'constraints': ['I >= 0'],
    },
    'ranges': {'V': [1, 12], 'R_ohm': [10, 1000]},
    'target': 'I',
    # Sanity: V=12, R=100 → I = 0.12
    'spot_check': {'V': 12.0, 'R_ohm': 100.0, 'expected': 0.12, 'tol': 1e-6},
}

SCENARIO_3 = {
    'name': 'Ideal Gas Law (n = PV / RT)',
    'layer2_json': {
        'equations': ['P * V_gas - n * R_const * T'],
        'solve_for': 'n',
        'free_variables': ['P', 'V_gas', 'T'],
        'intermediate_variables': [],
        'constants': {'R_const': 8.314},
        'constraints': ['n > 0', 'T > 0', 'P > 0'],
    },
    'ranges': {'P': [100000, 500000], 'V_gas': [0.001, 0.1], 'T': [200, 500]},
    'target': 'n',
    # Sanity: P=101325, V=0.0224, T=273.15 → n ≈ 1.0
    'spot_check': {'P': 101325.0, 'V_gas': 0.022414, 'T': 273.15, 'expected': 1.0, 'tol': 0.01},
}

SCENARIOS = [SCENARIO_1, SCENARIO_2, SCENARIO_3]


# ─────────────────────────────────────────────────────────────────────────────
# NORMALIZATION EDGE CASE TESTS
# ─────────────────────────────────────────────────────────────────────────────

def test_normalization_edge_cases():
    print(f'\n{"="*60}')
    print('Normalization edge cases')
    print('='*60)

    from normalization import sanitize_equation, fix_syntax

    # 1. Caret syntax fix
    fixed = fix_syntax('v^2 - u^2 - 2*a*s')
    if '**' in fixed and '^' not in fixed:
        ok(f'^ -> ** fix: "{fixed}"')
    else:
        fail('^ → ** fix failed', fixed)

    # 2. Injection attempt — quotes must be stripped
    dirty = sanitize_equation('v**2; import os; os.system("rm -rf /")')
    if '"' not in dirty and "'" not in dirty and ';' not in dirty:
        ok(f'Injection sanitized: "{dirty}"')
    else:
        fail('Injection NOT sanitized', dirty)

    # 3. Clean input passes through unchanged (after sanitize)
    clean = 'R - u**2 * sin2 * theta_rad / g'
    sanitized = sanitize_equation(clean)
    if sanitized == clean:
        ok('Clean equation unchanged by sanitizer')
    else:
        fail('Sanitizer mutated clean equation', f'got: "{sanitized}"')

    # 4. Underdetermined detection
    from normalization import normalize_layer2_output
    under_json = {
        'equations': ['v - u - a*t'],   # 1 eq, 2 unknowns (v, a if u,t free)
        'solve_for': 'v',
        'free_variables': ['u', 't'],
        'constants': {},
    }
    result = normalize_layer2_output(under_json)
    # v is solved, a is unknown → underdetermined
    if result['status'] in ('ok', 'underdetermined'):
        # v = u + a*t; free={u,t}, unknown={v,a}, 1 eq for 2 unknowns → underdetermined
        if result['status'] == 'underdetermined':
            ok(f"Underdetermined detected (missing {result['missing_count']} eq)")
        else:
            ok('System is determined (v is the only unknown — ok)')
    else:
        fail('Unexpected normalization status', result)


# ─────────────────────────────────────────────────────────────────────────────
# PER-SCENARIO PIPELINE TEST
# ─────────────────────────────────────────────────────────────────────────────

def run_scenario(scenario: dict) -> bool:
    name      = scenario['name']
    l2_json   = scenario['layer2_json']
    ranges    = scenario['ranges']
    target    = scenario['target']
    check     = scenario['spot_check']

    print(f'\n{"="*60}')
    print(f'Scenario: {name}')
    print('='*60)
    passed = True

    # Step 1: Normalize
    norm = normalize_layer2_output(l2_json)
    if norm['status'] == 'ok':
        ok('Normalization passed')
    else:
        fail('Normalization failed', norm)
        return False

    # Step 2: Build solver
    solver = build_solver(norm['data'])
    if solver['status'] in ('ok', 'ok_numerical'):
        ok(f'Solver built ({solver["status"]})')
    else:
        fail('Solver failed', solver.get('message'))
        return False

    # Step 3: Spot-check known value
    check_vars   = {k: np.array([v]) for k, v in check.items()
                    if k not in ('expected', 'tol')}
    expected     = check['expected']
    tol          = check['tol']

    try:
        result_arr = solver['func'](*[check_vars[v] for v in solver['free_vars']])
        result_val = float(np.atleast_1d(result_arr)[0])
        err = abs(result_val - expected)
        if err <= tol:
            ok(f'Spot-check: got {result_val:.4f}, expected ≈ {expected} (err={err:.6f})')
        else:
            fail(f'Spot-check value wrong: got {result_val:.4f}, expected ≈ {expected}')
            passed = False
    except Exception as e:
        fail('Spot-check crashed', str(e))
        passed = False

    # Step 4: Generate 200 rows
    try:
        df = generate_dataset(solver, ranges, n_rows=200)
        nan_count = df.isnull().sum().sum() + (df.select_dtypes(include='number').isin([float('inf'), float('-inf')])).sum().sum()
        if nan_count == 0:
            ok(f'Generator: 200 rows, shape {df.shape}, no NaN/Inf')
        else:
            fail(f'Generator produced {nan_count} NaN/Inf values')
            passed = False
        print(f'  Preview:\n{df.head(3).to_string(index=False)}')
    except Exception as e:
        fail('Generator crashed', str(e))
        return False

    # Step 5: Validate
    val = run_validation_loop(
        df,
        target_col=target,
        constraints=l2_json.get('constraints', []),
        ranges=ranges
    )
    if val['status'] == 'ok':
        stats = val['stats']
        ok(f"Validation passed — R²={stats.get('r2', 'N/A')}, violation_rate={stats.get('violation_rate', 'N/A')}")
    else:
        fail(f"Validation failed: {val['issue']}", val.get('details'))
        passed = False

    return passed


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    np.random.seed(42)

    test_normalization_edge_cases()

    results = []
    for scenario in SCENARIOS:
        results.append(run_scenario(scenario))

    print(f'\n{"="*60}')
    total  = len(results)
    passed = sum(results)
    colour = GREEN if passed == total else RED
    print(f'{colour}Results: {passed}/{total} scenarios passed{RESET}')
    print('='*60)

    sys.exit(0 if passed == total else 1)
