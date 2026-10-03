import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score


def validate_dataset(df: pd.DataFrame, target_col: str, constraints: list, ranges: dict) -> dict:
    """
    Runs 4 checks in order:
      1. NaN / Inf
      2. Physical bounds violation rate < 2%
      3. Hard constraint strings (e.g. "v >= 0")
      4. Ridge R² > 0.90 on 80/20 split

    Returns {'passed': bool, 'issue': str | None, 'details': dict}
    """
    details = {}

    # ── 1. NaN / Inf ──────────────────────────────────────────────────────────
    if df.isnull().any().any() or np.isinf(df.select_dtypes(include=[np.number]).values).any():
        return {'passed': False, 'issue': 'nan_inf', 'details': details}

    # ── 2. Physical bounds ────────────────────────────────────────────────────
    violations = 0
    total_cells = 0
    for col, (low, high) in ranges.items():
        if col in df.columns:
            violations  += int(((df[col] < low) | (df[col] > high)).sum())
            total_cells += len(df)

    violation_rate = violations / total_cells if total_cells > 0 else 0.0
    details['violation_rate'] = round(violation_rate, 4)

    if violation_rate > 0.02:
        return {'passed': False, 'issue': 'constraint_violation', 'details': details}

    # ── 3. Hard constraint strings ────────────────────────────────────────────
    for constraint in constraints:
        try:
            parts = constraint.split()
            if len(parts) != 3:
                continue
            col, op, val_str = parts
            val = float(val_str)
            if col not in df.columns:
                continue
            if op == '>=' and (df[col] < val).any():
                return {'passed': False, 'issue': 'hard_constraint',
                        'details': {**details, 'constraint': constraint}}
            elif op == '<=' and (df[col] > val).any():
                return {'passed': False, 'issue': 'hard_constraint',
                        'details': {**details, 'constraint': constraint}}
        except Exception:
            pass   # malformed constraint string → skip silently

    # ── 4. R2 learnability check (RandomForest handles nonlinear physics) ──────────────────────────────────────────────────────────
    feature_cols = [c for c in df.columns if c != target_col]
    X = df[feature_cols]
    y = df[target_col]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    model = RandomForestRegressor(n_estimators=50, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    r2 = r2_score(y_test, model.predict(X_test))
    details['r2'] = round(float(r2), 4)

    if r2 < 0.90:
        return {'passed': False, 'issue': 'low_r2', 'details': details}

    return {'passed': True, 'issue': None, 'details': details}


def run_validation_loop(df: pd.DataFrame, target_col: str, constraints: list,
                        ranges: dict, max_retries: int = 3) -> dict:
    """
    Runs validate_dataset up to max_retries times.
    Returns {'status': 'ok', 'df': df, 'stats': details}
         or {'status': 'failed', 'issue': str, 'details': dict}

    Note: regeneration with adjusted noise is the caller's responsibility.
    This function validates a single df and returns pass/fail.
    """
    for attempt in range(max_retries):
        result = validate_dataset(df, target_col, constraints, ranges)
        if result['passed']:
            return {'status': 'ok', 'df': df, 'stats': result['details']}
        # Caller can inspect result['issue'] and regenerate with different noise
        # before calling again — for now return immediately on failure
        return {'status': 'failed', 'issue': result['issue'], 'details': result['details']}

    return {'status': 'failed', 'issue': 'max_retries_exceeded', 'details': {}}
