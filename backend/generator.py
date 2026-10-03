import numpy as np
import pandas as pd


def generate_dataset(solver_result: dict, ranges: dict, n_rows: int, noise_std: float = 0.0) -> pd.DataFrame:
    """
    Sample free variables uniformly from their ranges, compute target via solver.

    solver_result : output of build_solver()
    ranges        : {'var': [min, max], ...}
    n_rows        : number of rows to generate
    noise_std     : optional Gaussian noise added to target column

    Returns a pandas DataFrame with one column per feature + target.
    """
    func      = solver_result['func']
    free_vars = solver_result['free_vars']
    solve_for = solver_result.get('solve_for', 'target')

    # ── Sample free variables ─────────────────────────────────────────────────
    samples = {}
    for var in free_vars:
        low, high = ranges.get(var, [0, 1])
        samples[var] = np.random.uniform(low, high, n_rows)

    # ── Compute target ────────────────────────────────────────────────────────
    if solver_result['status'] == 'ok':
        # Vectorized path (fast)
        raw = func(*[samples[v] for v in free_vars])
        # lambdify can return scalar (constant expr) or 2D array (broadcasting
        # artefact from trig). Flatten to 1D of length n_rows.
        target_values = np.ravel(np.atleast_1d(raw)).astype(float)
        if len(target_values) != n_rows:
            # Broadcasting produced wrong shape — reshape
            target_values = np.broadcast_to(target_values, (n_rows,)).copy().astype(float)
    else:
        # Numerical path (row-by-row via nsolve closure)
        target_values = func(*[samples[v] for v in free_vars])

    # ── Optional noise ────────────────────────────────────────────────────────
    if noise_std > 0:
        target_values = target_values + np.random.normal(0, noise_std, n_rows)

    # ── Assemble DataFrame ────────────────────────────────────────────────────
    df = pd.DataFrame(samples)
    df[solve_for] = target_values

    return df
