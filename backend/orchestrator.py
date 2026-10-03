"""
Orchestrator — runs the full 7-step pipeline and yields SSE events.
"""
from typing import AsyncGenerator
import json

import l1_scope_builder      as L1
import l2_mechanism_decomposer as L2
import l3_variable_extractor  as L3
import check_a                as CheckA
import l4_math_formalizer     as L4
import check_b                as CheckB
import l5_code_generator      as L5
import check_c                as CheckC
import dataset_runner         as DatasetRunner

MAX_L5_RETRIES = 3


def _ev(layer: str, status: str, msg: str, data: dict = None) -> dict:
    e = {"layer": layer, "status": status, "message": msg}
    if data:
        e["data"] = data
    return e


async def run_pipeline(user_text: str) -> AsyncGenerator[dict, None]:

    # ── L1: Scope & Assumptions ───────────────────────────────────────────────
    yield _ev("L1", "running", "Building problem scope and assumptions…")
    l1 = L1.run(user_text)
    if not l1.get("target_variable"):
        yield _ev("L1", "failed", "Could not parse scenario. Be more specific.")
        return
    yield _ev("L1", "done",
              f"Target: {l1['target_variable']} ({l1.get('target_units','')}) | "
              f"Expected range: {l1.get('expected_target_range')} | "
              f"Assumptions: {len(l1.get('assumptions',[]))}")

    # ── L2: Mechanism Decomposer ──────────────────────────────────────────────
    yield _ev("L2", "running", "Identifying governing physical mechanisms…")
    l2 = L2.run(l1)
    if not l2:
        yield _ev("L2", "failed", "Could not identify mechanisms. Try describing the physics more.")
        return
    yield _ev("L2", "done", f"{len(l2)} mechanisms identified: " +
              ", ".join(m["mechanism"][:40] for m in l2[:3]) + ("…" if len(l2) > 3 else ""))

    # ── L3: Variable Extractor ────────────────────────────────────────────────
    yield _ev("L3", "running", "Extracting all variables with ranges from domain knowledge…")
    l3 = L3.run(l1, l2)

    # Check A — alignment
    check_a = CheckA.run(l2, l3)
    if not check_a["passed"]:
        yield _ev("L3", "running", f"Fixing variable gaps: {check_a['errors'][0]}")
        l3 = L3.run(l1, l2)   # one retry with same input (LLM is non-deterministic)
        check_a = CheckA.run(l2, l3)
        if not check_a["passed"]:
            yield _ev("L3", "failed", "Variable-mechanism alignment failed: " + "; ".join(check_a["errors"][:2]))
            return

    features  = check_a["features"]
    constants = check_a["constants"]
    n_features = len(features)
    n_const    = len(constants)
    yield _ev("L3", "done",
              f"{n_features} dataset features + {n_const} constants | "
              + ", ".join(f["name"] for f in features[:5]) + ("…" if n_features > 5 else ""))

    # ── L4: Math Formalizer ───────────────────────────────────────────────────
    yield _ev("L4", "running", "Writing computation sequence (explicit equations)…")
    l4 = L4.run(l1, l2, l3)

    check_b = CheckB.run(l3, l4)
    if not check_b["passed"]:
        yield _ev("L4", "running", "Fixing equation issues: " + check_b["errors"][0][:60])
        l4 = L4.run(l1, l2, l3, retry_feedback=check_b["retry_prompt"])
        check_b = CheckB.run(l3, l4)
        if not check_b["passed"]:
            yield _ev("L4", "failed", "Equation consistency failed: " + "; ".join(check_b["errors"][:2]))
            return

    n_steps = len(l4.get("computation_sequence", []))
    yield _ev("L4", "done", f"{n_steps} computation steps | "
              + " → ".join(s["variable"] for s in l4.get("computation_sequence", [])[:4])
              + ("…" if n_steps > 4 else ""))

    # ── L5 + Check C retry loop ───────────────────────────────────────────────
    expected_range = l1.get("expected_target_range", [])
    code       = None
    retry_fb   = ""

    for attempt in range(1, MAX_L5_RETRIES + 1):
        suffix = f" (attempt {attempt}/{MAX_L5_RETRIES})" if attempt > 1 else ""

        yield _ev("L5", "running", f"Generating Python compute function{suffix}…")
        code = L5.run(l1, l3, l4, retry_feedback=retry_fb)
        if not code or len(code) < 100:
            retry_fb = "Generated code was too short or empty. Provide the full script."
            yield _ev("L5", "failed", "Empty response from code generator")
            continue

        yield _ev("CheckC", "running", f"Testing compute function at 7 input points{suffix}…")
        check_c = CheckC.run(code, features, expected_range)

        if check_c["passed"]:
            r = check_c["results"]
            yield _ev("L5",     "done", "Code generation passed ✓")
            yield _ev("CheckC", "done",
                      f"All 7 test points valid ✓ — "
                      f"min={r.get('min','?')}  mid={r.get('mid','?')}  max={r.get('max','?')}")
            break
        else:
            yield _ev("CheckC", "failed",
                      f"Test failed: {check_c['failures'][0][:80]}" if check_c["failures"] else "Unknown failure")
            retry_fb = check_c["retry_prompt"]
            if attempt == MAX_L5_RETRIES:
                yield _ev("pipeline", "failed",
                          f"Could not produce valid code after {MAX_L5_RETRIES} attempts.")
                return

    # ── Dataset Generation ────────────────────────────────────────────────────
    n_rows     = l1.get("n_rows", 5000)
    target_col = l1.get("target_variable", "target")

    yield _ev("Generate", "running", f"Generating {n_rows:,} rows…")
    result = DatasetRunner.run(code, n_rows, target_col, expected_range)

    if result["status"] != "ok":
        yield _ev("Generate", "failed", result.get("message","Generation failed"))
        return

    df    = result["df"]
    stats = result["stats"]
    r2    = stats.get("r2")
    r2_str = f"R²={round(r2*100)}%" if r2 is not None else "R²=n/a"
    viol   = round(stats.get("violation_rate",0)*100, 1)

    yield _ev("Generate", "done",
              f"{len(df):,} rows generated ✓ | {r2_str} | violations={viol}%")

    # ── Final output ──────────────────────────────────────────────────────────
    yield _ev("pipeline", "complete", "Dataset ready", {
        "csv":      df.to_csv(index=False),
        "preview":  df.head(10).to_dict(orient="records"),
        "stats":    stats,
        "rows":     len(df),
        "features": [f["name"] for f in features],
        "target":   target_col,
        "domain":   l1.get("scenario_description",""),
        "assumptions": l1.get("assumptions",[]),
        "mechanisms": [m["mechanism"] for m in l2],
    })
