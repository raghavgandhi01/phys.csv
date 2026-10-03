"""
Dataset Runner — executes validated generate_dataset() and runs final checks.
"""
import re, math, io
import numpy as np
import pandas as pd


def _strip_fences(code: str) -> str:
    code = re.sub(r"^```python\s*", "", code.strip())
    code = re.sub(r"^```\s*",       "", code.strip())
    code = re.sub(r"\s*```$",       "", code.strip())
    return code


def run(code: str, n_rows: int, target_col: str, expected_range: list) -> dict:
    code = _strip_fences(code)
    namespace = {}
    try:
        exec(compile(code, "<generated>", "exec"), namespace)
    except Exception as e:
        return {"status": "error", "message": f"Code execution failed: {e}"}

    gen_fn = namespace.get("generate_dataset")
    if not gen_fn:
        return {"status": "error", "message": "'generate_dataset' not found"}

    # Run generation into a StringIO to capture CSV
    buf = io.StringIO()
    try:
        df = gen_fn(n_samples=n_rows, output_file=buf)
        if df is None or not isinstance(df, pd.DataFrame):
            # Try reading from buf
            buf.seek(0)
            df = pd.read_csv(buf)
    except Exception as e:
        return {"status": "error", "message": f"generate_dataset() failed: {e}"}

    if df is None or len(df) == 0:
        return {"status": "error", "message": "generate_dataset() returned empty DataFrame"}

    # Find target column (flexible naming)
    if target_col not in df.columns:
        candidates = [c for c in df.columns if target_col in c or c in target_col]
        if candidates:
            target_col = candidates[0]
        else:
            target_col = df.columns[-1]

    # Drop NaN/Inf rows
    df = df.replace([np.inf, -np.inf], np.nan).dropna()
    if len(df) < n_rows * 0.5:
        return {"status": "error", "message": f"Too many invalid rows: only {len(df)}/{n_rows} valid"}

    # Range check
    lo, hi = expected_range
    in_range = df[target_col].between(lo * 0.3, hi * 2.0).mean()
    violation_rate = round(1 - in_range, 4)

    # Quick R² with RandomForest
    r2 = None
    try:
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.model_selection import cross_val_score
        feature_cols = [c for c in df.columns if c != target_col]
        if len(df) >= 100 and feature_cols:
            sample = df.sample(min(500, len(df)), random_state=42)
            X = sample[feature_cols].values
            y = sample[target_col].values
            scores = cross_val_score(RandomForestRegressor(n_estimators=30, random_state=42),
                                     X, y, cv=3, scoring="r2")
            r2 = round(float(scores.mean()), 4)
    except Exception:
        pass

    stats = {
        "rows": len(df),
        "target_mean":   round(float(df[target_col].mean()), 3),
        "target_std":    round(float(df[target_col].std()), 3),
        "target_min":    round(float(df[target_col].min()), 3),
        "target_max":    round(float(df[target_col].max()), 3),
        "violation_rate": violation_rate,
        "r2":            r2,
    }

    return {
        "status": "ok",
        "df":    df,
        "stats": stats,
        "target_col": target_col,
    }
