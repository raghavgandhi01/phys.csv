"""
PhysiGen — Stage 5b: Formula Review Gate

A lightweight pre-generation checkpoint that verifies the composed formula
is physically correct for the stated problem. Two-call architecture:

  Call 1 (Verdict)   — Is the formula wrong? YES or NO. Only "wrong" means
                       wrong physics, wrong relationship, wrong quantity.
                       NOT "could be better", "missing optional effects",
                       or "ranges seem off".

  Call 2 (Diagnosis) — Fires ONLY on NO. Explains what is wrong and what
                       the user should change in their scenario input.
"""

import json
import re
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from llm_client import chat, MODEL_HEAVY
from state import PhysiGenState


VERDICT_SYSTEM = """\
You are a physics formula correctness verifier.

You will receive a physics problem and the formula the system composed to solve it.

Your ONLY job: is the formula PHYSICALLY WRONG for computing the stated target variable?

Answer YES (the formula is correct) if:
  - The formula correctly relates the target variable to the known inputs
  - The formula uses the right physical law for this scenario
  - The formula computes the right physical quantity (same dimensions as target)

Answer NO (the formula is wrong) ONLY if:
  - The formula computes a DIFFERENT physical quantity than the target
    (e.g. energy instead of speed, force instead of displacement)
  - The formula uses a physically INCORRECT relationship
    (e.g. elastic collision formula for a perfectly inelastic scenario)
  - The formula is MISSING a critical step that makes it dimensionally wrong
    (e.g. computing KE but target is velocity — missing the sqrt(2*KE/m) step)
  - A known variable that is CENTRAL to the problem is completely absent
    from the formula (e.g. coefficient of friction given but formula has no friction term,
    when friction is what the problem is fundamentally about)

DO NOT answer NO for:
  - Missing optional real-world effects the user didn't ask for (air drag, thermal losses)
  - Feature ranges being too wide or too narrow
  - The model being "idealized" — that is expected at foundational level
  - Subjective quality concerns ("a better model would...")
  - ML learnability concerns

Output ONLY valid JSON:
  {"correct": true}
  {"correct": false}
"""


DIAGNOSIS_SYSTEM = """\
You are a physics teaching assistant helping a student fix their experiment setup.

The system tried to compose a formula for the student's problem, but the formula is wrong.

You will receive the problem, the wrong formula, and the variables.

Your job: explain in 1-2 SHORT, SPECIFIC sentences:
  1. What is physically wrong with the formula.
  2. What the student should change in their problem description to get a correct result.

Be concrete and actionable. Do not lecture. Do not suggest "consult a textbook."

Output ONLY valid JSON:
  {"diagnosis": "The formula computes kinetic energy (joules) but you asked for speed (m/s). Add 'speed' as the prediction target or specify that you want the final kinetic energy."}
"""


def run_review(state: PhysiGenState) -> PhysiGenState:
    """
    Pre-generation formula review gate.
    Sets state.review_passed (bool) and state.review_diagnosis (str or None).
    """
    sympy_model = getattr(state, "sympy_model", {}) or {}
    composed = sympy_model.get("composed_expr", "")
    target   = sympy_model.get("target_variable", "")

    if not composed or not target:
        # Nothing to review — let downstream halt guards handle it
        state.review_passed = True
        state.review_diagnosis = None
        return state

    known_vars = state.known_variables or {}
    feature_names = sympy_model.get("feature_names", [])
    locked_eqs = state.locked_equations or []

    # Build chain summary for context
    chain_summary = []
    for eq in locked_eqs:
        chain_summary.append(
            f"Stage {eq.get('stage', '?')}: {eq.get('governing_law', eq.get('stage_name', ''))}"
            f" → {eq.get('formula_id', '?')} → computes {eq.get('computes', '?')}"
        )

    verdict_payload = {
        "problem": state.problem_statement or "",
        "target_variable": target,
        "composed_formula": composed,
        "known_variables": {
            k: {"name": v.get("name", k), "unit": v.get("unit", "")}
            for k, v in known_vars.items()
        },
        "features_in_formula": feature_names,
        "computation_chain": chain_summary,
    }

    # ── Call 1: Verdict ────────────────────────────────────────────────────────
    print("\n  [Review] Checking formula correctness...")
    try:
        raw = chat(
            system=VERDICT_SYSTEM,
            user=json.dumps(verdict_payload),
            model=MODEL_HEAVY,
            max_tokens=300,
            temperature=0.0,
        )
        cleaned = re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()
        result = json.loads(cleaned)
        is_correct = result.get("correct", True)
    except Exception as e:
        # If the check itself fails, don't block the pipeline
        print(f"  [Review] Verdict call failed ({e}) — approving by default.")
        state.review_passed = True
        state.review_diagnosis = None
        return state

    if is_correct:
        print("  [Review] Formula correctness: APPROVED")
        state.review_passed = True
        state.review_diagnosis = None
        return state

    # ── Call 2: Diagnosis (only on failure) ─────────────────────────────────────
    print("  [Review] Formula flagged as incorrect — running diagnosis...")
    try:
        diag_raw = chat(
            system=DIAGNOSIS_SYSTEM,
            user=json.dumps(verdict_payload),
            model=MODEL_HEAVY,
            max_tokens=300,
            temperature=0.0,
        )
        diag_cleaned = re.sub(r"```(?:json)?\s*", "", diag_raw).replace("```", "").strip()
        diag_result = json.loads(diag_cleaned)
        diagnosis = diag_result.get("diagnosis", "The formula may not match your problem. Try rephrasing.")
    except Exception:
        diagnosis = "The composed formula appears incorrect for your problem. Try adjusting your scenario description."

    print(f"  [Review] Diagnosis: {diagnosis}")
    state.review_passed = False
    state.review_diagnosis = diagnosis
    return state
