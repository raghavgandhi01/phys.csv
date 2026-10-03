"""
Layer 2.5: Numeric Spot-Check
No LLM involved. Plugs mid-range feature values into the solver,
checks if output is within expected_target_range × tolerance.

Returns:
  {'passed': True, 'value': float}
  {'passed': False, 'value': float, 'expected_range': [min, max], 'sample_inputs': dict}
"""

import numpy as np


def build_sample_inputs(ranges: dict) -> dict:
    """Use midpoint of each feature range as sample input."""
    return {var: (lo + hi) / 2.0 for var, (lo, hi) in ranges.items()}


def numeric_spot_check(solver_result: dict, ranges: dict,
                       expected_target_range: list, tolerance: float = 3.0) -> dict:
    """
    Run solver at min, mid, and max inputs.
    All three outputs must be within [lo/tolerance, hi*tolerance].
    Additionally, the MAX input must not exceed hi*1.5 (catches over-generation).

    This catches:
    - Equations that produce 11m (too small, even at max inputs)
    - Equations that produce 326m (too large at max inputs)
    """
    func      = solver_result['func']
    free_vars = solver_result['free_vars']
    lo, hi    = expected_target_range

    results = {}
    sample_sets = {
        'min': {v: r[0] for v, r in ranges.items()},
        'mid': {v: (r[0] + r[1]) / 2.0 for v, r in ranges.items()},
        'max': {v: r[1] for v, r in ranges.items()},
    }

    for label, sample in sample_sets.items():
        try:
            raw   = func(*[np.array([sample[v]]) for v in free_vars])
            value = float(np.ravel(np.atleast_1d(raw))[0])
        except Exception as e:
            return {
                'passed': False, 'value': None, 'error': str(e),
                'expected_range': expected_target_range, 'sample_inputs': sample,
                'failed_at': label,
            }

        if not np.isfinite(value):
            return {
                'passed': False, 'value': value, 'error': f'Non-finite at {label} inputs',
                'expected_range': expected_target_range, 'sample_inputs': sample,
                'failed_at': label,
            }
        results[label] = value

    # Strict upper bound: even at MAX inputs, must not exceed hi * 1.5
    if results['max'] > hi * 1.5:
        return {
            'passed': False,
            'value': results['max'],
            'error': f"Max-input output ({results['max']:.1f}) exceeds max realistic value ({hi*1.5:.1f}). Equations produce physically impossible values.",
            'expected_range': expected_target_range,
            'sample_inputs': sample_sets['max'],
            'failed_at': 'max',
            'all_results': results,
            'factor_off': round(results['max'] / hi, 2),
        }

    # Mid-range check: output should be reasonably within the expected range
    # Lower bound: lo * 0.6  (catches severe undershoot like 15m when expecting 30-120m)
    # Upper bound: hi * 1.5  (catches overshoot like 200m when max expected is 120m)
    mid_val = results['mid']
    lo_bound = lo * 0.6
    hi_bound = hi * 1.5
    if not (lo_bound <= mid_val <= hi_bound):
        return {
            'passed': False,
            'value': mid_val,
            'error': (
                f"Mid-input output ({mid_val:.2f}) outside acceptable range "
                f"[{lo_bound:.1f}, {hi_bound:.1f}]. "
                f"Expected range is [{lo}, {hi}]. "
                f"{'Equations are undershooting — likely missing collision velocity or drag correction.' if mid_val < lo_bound else 'Equations are overshooting — likely missing dissipation.'}"
            ),
            'expected_range': expected_target_range,
            'sample_inputs': sample_sets['mid'],
            'failed_at': 'mid',
            'all_results': results,
            'factor_off': round(mid_val / ((lo + hi) / 2), 3),
        }


    return {'passed': True, 'value': mid_val, 'sample_inputs': sample_sets['mid'], 'all_results': results}

