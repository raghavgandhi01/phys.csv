"""phys.csv Pipeline Stage: Generate (Numerical Dataset Generation).

Uses the lambdified NumPy compute function produced in the Formula stage to:
1. Sample input features uniformly across physical ranges (iterative rejection sampling).
2. Evaluate exact ground-truth target  (target_true).
3. Accumulate only finite rows across multiple batches until N_requested is reached.
4. Apply Errors-in-Variables (EIV) noise model:
     target_measured : sensor noise on the output (multiplicative)
     target_derived  : fn evaluated on internally-noisy inputs (not exported)
5. Export dataset: feature columns (true values) + three target columns.
6. Record dataset summary metadata on PhysiGenState.

Noise rules (sigma = state.noise_level, default 0.0):
  sigma == 0  -> _true == _measured == _derived (exact, backward-compatible)
  Angular vars (theta/phi/angle/alpha/beta/gamma/omega/psi/rad):
      additive noise: clip(val + sigma * span * Z, lo, hi)
  All other vars (positive physical quantities):
      multiplicative noise: max(0, val * (1 + sigma * Z))
"""

import os
import re
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pipeline.formula as formula_module
from state import PhysiGenState, classify_unit_domain

def _is_angle(sym: str, units_dict: dict = None) -> bool:
    """Classify angular variables strictly by unit (no name keywords)."""
    u = (units_dict or {}).get(sym, "")
    return classify_unit_domain(u)["type"].startswith("angle")


def run_generate(state: PhysiGenState) -> PhysiGenState:
    """Sample features, evaluate three EIV target columns, and write CSV."""
    print("\n  [Generate] Sampling features and computing target...")

    # -- Validate compute function and state prerequisites ------------------
    fn = (state.sympy_model.get("_compute_fn")
          if hasattr(state, "sympy_model") and isinstance(state.sympy_model, dict)
          else None)
    regime_fn   = state.sympy_model.get("_regime_fn")
    regime_syms = state.sympy_model.get("_regime_syms", [])
    regime_ineq = state.sympy_model.get("_regime_ineq", ">= 0")
    if fn is None:
        fn = getattr(formula_module, "_compute_fn", None)
    if fn is None:
        state.log_fallback("generate:fn", "Compute function not available from formula stage.")
        return state

    if not hasattr(state, "sympy_model") or not isinstance(state.sympy_model, dict):
        state.log_fallback("generate:state", "sympy_model missing in state.")
        return state

    feature_names     = state.sympy_model.get("feature_names", [])
    feature_ranges    = state.sympy_model.get("feature_ranges", {})
    constant_features = state.sympy_model.get("constant_features", {})
    target_var        = state.sympy_model.get("target_variable", "target")
    units             = state.sympy_model.get("units", {})
    N_requested       = getattr(state, "num_samples", 1000) or 1000
    sigma             = float(getattr(state, "noise_level", 0.0))
    noiseless         = abs(sigma) < 1e-10

    # -- Iterative multi-batch Monte Carlo rejection sampling ---------------
    # Generates batches, keeps only finite rows, accumulates until N_requested.
    # Handles sqrt(negative), division-by-zero, trig singularities correctly.
    batch_size   = max(N_requested, 500)
    max_attempts = 15

    np.random.seed(42)
    accumulated_samples: dict = {sym: [] for sym in feature_names}
    accumulated_target: list  = []
    attempts = 0

    while len(accumulated_target) < N_requested and attempts < max_attempts:
        attempts += 1

        # Sample one batch
        batch: dict = {}
        try:
            for sym in feature_names:
                if sym in constant_features:
                    batch[sym] = np.full(batch_size, float(constant_features[sym]))
                    continue
                rng = feature_ranges.get(sym, [0.1, 10.0])
                lo, hi = float(rng[0]), float(rng[1])
                if lo > hi:
                    lo, hi = hi, lo
                elif lo == hi:
                    lo = lo * 0.95 if lo != 0 else -0.05
                    hi = hi * 1.05 if hi != 0 else 0.05
                batch[sym] = np.random.uniform(lo, hi, batch_size)
        except Exception as e:
            state.log_fallback("generate:sampling", f"Feature sampling failed: {e}")
            return state

        # Evaluate target for this batch
        try:
            raw_target = fn(*[batch[s] for s in feature_names])
            if np.isscalar(raw_target):
                raw_target = np.full(batch_size, float(raw_target), dtype=float)
            else:
                raw_target = np.asarray(raw_target, dtype=float)
        except Exception as e:
            state.log_fallback("generate:eval", f"Compute function evaluation failed: {e}")
            return state

        # Evaluate regime condition if present (Pillar 3: Active Regime Rejection Sampling)
        regime_mask = np.ones(batch_size, dtype=bool)
        if regime_fn is not None and regime_syms:
            try:
                regime_inputs = [batch[s] for s in regime_syms]
                raw_regime = regime_fn(*regime_inputs)
                if np.isscalar(raw_regime):
                    raw_regime = np.full(batch_size, float(raw_regime), dtype=float)
                else:
                    raw_regime = np.asarray(raw_regime, dtype=float)

                if ">=" in regime_ineq:
                    regime_mask = (raw_regime >= 0) & np.isfinite(raw_regime)
                elif "<=" in regime_ineq:
                    regime_mask = (raw_regime <= 0) & np.isfinite(raw_regime)
                elif ">" in regime_ineq:
                    regime_mask = (raw_regime > 0) & np.isfinite(raw_regime)
                elif "<" in regime_ineq:
                    regime_mask = (raw_regime < 0) & np.isfinite(raw_regime)
            except Exception as e:
                print(f"  [Generate] Warning: regime check evaluation raised: {e}")
                regime_mask = np.ones(batch_size, dtype=bool)

        # Keep only rows that are mathematically finite AND satisfy the physical regime
        valid_mask = np.isfinite(raw_target) & regime_mask
        n_valid    = int(valid_mask.sum())
        n_dropped  = batch_size - n_valid

        if n_valid > 0:
            for sym in feature_names:
                accumulated_samples[sym].extend(batch[sym][valid_mask].tolist())
            accumulated_target.extend(raw_target[valid_mask].tolist())

        # Adaptive batch scaling if acceptance rate is low
        acceptance_rate = n_valid / batch_size
        if attempts >= 2 and acceptance_rate < 0.20 and len(accumulated_target) < N_requested:
            new_batch_size = min(batch_size * 2, 8000)
            if new_batch_size != batch_size:
                print(f"  [Generate] Low acceptance rate ({acceptance_rate:.1%}) on attempt {attempts}; scaling batch size {batch_size} -> {new_batch_size}")
                batch_size = new_batch_size

        print(f"  [Generate] Attempt {attempts}: batch {batch_size}, "
              f"valid {n_valid}, dropped {n_dropped}, "
              f"total {len(accumulated_target)}/{N_requested}")

    # -- Validate accumulated results ---------------------------------------
    if len(accumulated_target) == 0:
        state.log_fallback(
            "generate:validate",
            f"All samples produced non-finite target values after {max_attempts} attempts. "
            "Check that feature ranges avoid formula singularities."
        )
        return state

    if len(accumulated_target) < N_requested:
        print(f"  [Generate] Warning: only {len(accumulated_target)} valid rows gathered "
              f"after {max_attempts} attempts (requested {N_requested}). "
              "Physical domain may be highly constrained.")

    # Convert to arrays, trim to exactly N_requested
    final_n = min(len(accumulated_target), N_requested)
    samples    = {sym: np.array(accumulated_samples[sym][:final_n]) for sym in feature_names}
    target_true = np.array(accumulated_target[:final_n])

    # -- Physical domain guard (strict dimensional bounds) -----------------
    for sym in feature_names:
        u = units.get(sym, "")
        u_meta = classify_unit_domain(u)
        sampled_vals = samples[sym]
        if u_meta["type"] == "temperature":
            assert sampled_vals.min() > 0, (
                f"Non-physical negative absolute temperature sampled for '{sym}' ({u}): {sampled_vals.min():.4f}"
            )
        elif u_meta["type"] == "ratio":
            assert sampled_vals.min() >= 0.0 and sampled_vals.max() <= 1.0, (
                f"Non-physical ratio/efficiency outside [0, 1] sampled for '{sym}'"
            )

    # -- Build internally-noisy features for target_derived -----------------
    if noiseless:
        noisy_samples = {sym: samples[sym].copy() for sym in feature_names}
    else:
        noisy_samples = {}
        for sym in feature_names:
            val = samples[sym]
            if sym in constant_features:
                noisy_samples[sym] = val.copy()
            elif _is_angle(sym, units):
                rng  = feature_ranges.get(sym, [0.1, 10.0])
                lo_r = float(min(rng[0], rng[1]))
                hi_r = float(max(rng[0], rng[1]))
                span = hi_r - lo_r
                Z    = np.random.normal(0.0, 1.0, len(val))
                noisy_samples[sym] = np.clip(val + sigma * span * Z, lo_r, hi_r)
            else:
                Z = np.random.normal(0.0, 1.0, len(val))
                raw_noisy = val * (1.0 + sigma * Z)
                if np.all(val >= 0):
                    noisy_samples[sym] = np.maximum(0.0, raw_noisy)
                elif np.all(val <= 0):
                    noisy_samples[sym] = np.minimum(0.0, raw_noisy)
                else:
                    noisy_samples[sym] = raw_noisy

    # -- Compute target_measured and target_derived -------------------------
    if noiseless:
        target_measured = target_true.copy()
        target_derived  = target_true.copy()
    else:
        Z_out        = np.random.normal(0.0, 1.0, final_n)
        measured_raw = target_true * (1.0 + sigma * Z_out)
        if np.all(target_true >= 0):
            target_measured = np.maximum(0.0, measured_raw)
        elif np.all(target_true <= 0):
            target_measured = np.minimum(0.0, measured_raw)
        else:
            target_measured = measured_raw

        try:
            derived_raw = fn(*[noisy_samples[s] for s in feature_names])
            if np.isscalar(derived_raw):
                derived_raw = np.full(final_n, float(derived_raw), dtype=float)
            else:
                derived_raw = np.asarray(derived_raw, dtype=float)
            derived_clean = np.where(np.isfinite(derived_raw), derived_raw, target_true)
            if np.all(target_true >= 0):
                target_derived = np.maximum(0.0, derived_clean)
            elif np.all(target_true <= 0):
                target_derived = np.minimum(0.0, derived_clean)
            else:
                target_derived = derived_clean
        except Exception as e:
            state.log_fallback("generate:derived", f"target_derived evaluation failed: {e}")
            target_derived = target_true.copy()

    # -- Build DataFrame ----------------------------------------------------
    df = pd.DataFrame(samples) if samples else pd.DataFrame()
    df[f"{target_var}_true"]     = target_true
    df[f"{target_var}_measured"] = target_measured
    df[f"{target_var}_derived"]  = target_derived
    df[target_var]               = target_true

    # -- Write CSV ----------------------------------------------------------
    ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(ROOT, "outputs")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        state.log_fallback("generate:dir", f"Could not create outputs dir: {e}")

    problem_raw = getattr(state, "problem_statement", "") or "physigen_dataset"
    words       = re.sub(r"[^a-z0-9 ]", "", problem_raw.lower()).split()[:5]
    fname       = "_".join(words or ["physigen", "dataset"]) + ".csv"
    csv_path    = os.path.join(out_dir, fname)

    try:
        df.to_csv(csv_path, index=False)
    except Exception as e:
        state.log_fallback("generate:csv", f"CSV write failed at '{csv_path}': {e}")

    # -- Write state.dataset ------------------------------------------------
    state.dataset = {
        "columns":     list(df.columns),
        "num_rows":    int(len(df)),
        "csv_path":    csv_path,
        "target_min":  float(target_true.min()),
        "target_max":  float(target_true.max()),
        "target_mean": float(target_true.mean()),
        "noise_level": sigma,
    }

    # -- Display ------------------------------------------------------------
    print(f"\n  Rows generated : {len(df)}")
    print(f"  Target         : {target_var}")
    print(f"    min  = {target_true.min():.4f}")
    print(f"    max  = {target_true.max():.4f}")
    print(f"    mean = {target_true.mean():.4f}")
    print(f"  Noise level    : sigma={sigma:.3f} "
          f"{'noiseless -- all 3 targets identical' if noiseless else 'EIV noise applied'}")
    print(f"\n  Features ({len(feature_names)} total, "
          f"{len(constant_features)} constant, "
          f"{len(feature_names) - len(constant_features)} random):")
    for sym in feature_names:
        u = units.get(sym, "")
        if sym in constant_features:
            print(f"    {sym:10s}  CONSTANT = {constant_features[sym]:.6g}  {u}")
        else:
            rng = feature_ranges.get(sym, [0.0, 0.0])
            print(f"    {sym:10s}  [{rng[0]:.4f}, {rng[1]:.4f}]  {u}")
    print(f"\n  CSV -> {csv_path}")

    return state
