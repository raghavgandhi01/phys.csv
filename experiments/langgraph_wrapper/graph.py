"""Standalone LangGraph wrapper around PhysiGen's existing v2 pipeline functions.

Strictly isolated in experiments/langgraph_wrapper/ — does NOT modify any file in
pipeline/, backend/, frontend/, db/, or root requirements.txt.

Graph topology:
  conversation -> physics --(ODE?)--> scope_exceeded -> END
                          --(else)--> retrieve -> lock --(locked?)--> formula
                                                       --(retry?)---> lock
                                                       --(exhausted)-> lock_failed -> END
  formula --(valid?)--> review --(passed?)--> generate -> validate -> END
          --(invalid)-> formula_failed -> END
                               --(failed?)--> review_failed -> END

No LLM calls are mocked or stubbed inside this module. By default, every node
calls the real v2 pipeline function from pipeline/. For offline unit tests,
callers can inject custom callables via PipelineFunctions.
"""

from __future__ import annotations

import operator
import os
import sys
from dataclasses import dataclass
from typing import Annotated, Any, Callable, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

# Ensure repository root is importable when run from any working directory.
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from state import PhysiGenState, new_state  # noqa: E402
from pipeline.lock import MAX_RETRIES as LOCK_MAX_RETRIES  # noqa: E402


# ---------------------------------------------------------------------------
# Typed LangGraph state
# ---------------------------------------------------------------------------

class PhysiGenGraphState(TypedDict):
    """Typed LangGraph state wrapping the live PhysiGenState dataclass."""

    physigen_state: PhysiGenState
    scenario: str
    known: str
    predict: str
    samples: int
    noise_level: float

    # Control / routing fields
    status: str
    halted_reason: Optional[str]
    ode_phenomena: list[str]
    lock_attempts: int
    max_lock_retries: int
    review_passed: bool
    review_diagnosis: Optional[str]

    # Append-only execution event log (mirrors backend/api/routes.py SSE stages)
    events: Annotated[list[dict[str, Any]], operator.add]


# ---------------------------------------------------------------------------
# Dependency container (defaults to the real v2 pipeline functions)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PipelineFunctions:
    """Injectable callables so offline tests never touch live APIs."""

    conversation: Callable[..., PhysiGenState]
    physics: Callable[[PhysiGenState], PhysiGenState]
    retrieve: Callable[[PhysiGenState], PhysiGenState]
    lock: Callable[[PhysiGenState], PhysiGenState]
    formula: Callable[[PhysiGenState], PhysiGenState]
    review: Callable[[PhysiGenState], PhysiGenState]
    generate: Callable[[PhysiGenState], PhysiGenState]
    validate: Callable[[PhysiGenState], PhysiGenState]


def default_pipeline_functions() -> PipelineFunctions:
    """Import and return the real existing v2 pipeline stage functions."""
    from pipeline.conversation import run_conversation_from_inputs
    from pipeline.formula import run_formula
    from pipeline.generate import run_generate
    from pipeline.lock import run_lock
    from pipeline.physics import run_physics
    from pipeline.retrieve import run_retrieve
    from pipeline.review import run_review
    from pipeline.validate import run_validate

    return PipelineFunctions(
        conversation=run_conversation_from_inputs,
        physics=run_physics,
        retrieve=run_retrieve,
        lock=run_lock,
        formula=run_formula,
        review=run_review,
        generate=run_generate,
        validate=run_validate,
    )


def make_initial_state(
    scenario: str,
    known: str = "",
    predict: str = "",
    samples: int = 1000,
    noise_level: float = 0.0,
    max_lock_retries: int = LOCK_MAX_RETRIES,
    physigen_state: Optional[PhysiGenState] = None,
) -> PhysiGenGraphState:
    """Construct an initial graph state for a pipeline run."""
    return {
        "physigen_state": physigen_state if physigen_state is not None else new_state(),
        "scenario": scenario,
        "known": known,
        "predict": predict,
        "samples": samples,
        "noise_level": noise_level,
        "status": "running",
        "halted_reason": None,
        "ode_phenomena": [],
        "lock_attempts": 0,
        "max_lock_retries": max_lock_retries,
        "review_passed": True,
        "review_diagnosis": None,
        "events": [],
    }


# ---------------------------------------------------------------------------
# Routing predicates (mirror backend/api/routes.py halt guards)
# ---------------------------------------------------------------------------

def _detect_ode_phenomena(ps: PhysiGenState) -> list[str]:
    return [
        ph
        for ph, hint in zip(ps.phenomena or [], ps.equation_type_hints or [])
        if str(hint).lower() == "ode"
    ]


def route_after_physics(gstate: PhysiGenGraphState) -> str:
    """Halt on ODE-requiring phenomena (mirrors backend/api/routes.py:86-106)."""
    if gstate["ode_phenomena"]:
        return "scope_exceeded"
    return "retrieve"


def route_after_lock(gstate: PhysiGenGraphState) -> str:
    """Proceed if locked_equations exists; else retry up to max_lock_retries."""
    ps = gstate["physigen_state"]
    if ps.locked_equations:
        return "formula"
    if gstate["lock_attempts"] < gstate["max_lock_retries"]:
        return "lock"
    return "lock_failed"


def route_after_formula(gstate: PhysiGenGraphState) -> str:
    """Mirror backend/api/routes.py:149-158 halt guard for composed formula."""
    model = gstate["physigen_state"].sympy_model or {}
    if model.get("composed_expr") and model.get("_compute_fn"):
        return "review"
    return "formula_failed"


def route_after_review(gstate: PhysiGenGraphState) -> str:
    """Route approved formulas to generate; stop/report on rejection."""
    if gstate["review_passed"]:
        return "generate"
    return "review_failed"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_graph(funcs: Optional[PipelineFunctions] = None):
    """Build and compile the PhysiGen LangGraph StateGraph.

    Args:
        funcs: Optional injectable stage functions. When omitted, binds directly
            to the real v2 functions in pipeline/.
    """
    pf = funcs if funcs is not None else default_pipeline_functions()

    # -- Pipeline stage nodes -------------------------------------------------

    def conversation_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.conversation(
            gstate["physigen_state"],
            scenario=gstate["scenario"],
            known=gstate["known"],
            predict=gstate["predict"],
            samples=gstate["samples"],
        )
        ps.noise_level = gstate["noise_level"]
        return {
            "physigen_state": ps,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "conversation",
                    "variables": list(ps.known_variables.keys()),
                    "predict": ps.predict_target,
                }
            ],
        }

    def physics_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.physics(gstate["physigen_state"])
        ode_phenomena = _detect_ode_phenomena(ps)
        return {
            "physigen_state": ps,
            "ode_phenomena": ode_phenomena,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "physics",
                    "phenomena": list(ps.phenomena or []),
                    "ode_phenomena": ode_phenomena,
                }
            ],
        }

    def scope_exceeded_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ode_names = "; ".join(gstate["ode_phenomena"])
        reason = (
            f"Scope exceeded: ODE-requiring phenomena detected ({ode_names}). "
            "PhysiGen supports algebraic closed-form solutions only."
        )
        return {
            "status": "scope_exceeded",
            "halted_reason": reason,
            "events": [{"event": "scope_exceeded", "reason": reason}],
        }

    def retrieve_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.retrieve(gstate["physigen_state"])
        return {
            "physigen_state": ps,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "retrieve",
                    "count": len(ps.retrieved_formulae or []),
                }
            ],
        }

    def lock_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = gstate["physigen_state"]
        attempt = gstate["lock_attempts"] + 1
        if attempt > 1:
            ps.increment_retry("lock")
        ps = pf.lock(ps)
        return {
            "physigen_state": ps,
            "lock_attempts": attempt,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "lock",
                    "attempt": attempt,
                    "locked_count": len(ps.locked_equations or []),
                }
            ],
        }

    def lock_failed_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        reason = (
            f"Lock stage failed to build a valid computation chain after "
            f"{gstate['lock_attempts']} attempt(s) "
            f"(max_lock_retries={gstate['max_lock_retries']})."
        )
        return {
            "status": "lock_failed",
            "halted_reason": reason,
            "events": [{"event": "lock_failed", "reason": reason}],
        }

    def formula_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.formula(gstate["physigen_state"])
        model = ps.sympy_model or {}
        return {
            "physigen_state": ps,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "formula",
                    "expression": model.get("composed_expr", ""),
                    "has_compute_fn": bool(model.get("_compute_fn")),
                }
            ],
        }

    def formula_failed_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        detail = (gstate["physigen_state"].sympy_model or {}).get("_formula_error", "")
        reason = "Formula stage failed to produce a valid closed-form expression."
        if detail:
            reason = f"{reason} Reason: {detail}"
        return {
            "status": "formula_failed",
            "halted_reason": reason,
            "events": [{"event": "formula_failed", "reason": reason}],
        }

    def review_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.review(gstate["physigen_state"])
        passed = bool(ps.review_passed)
        diagnosis = ps.review_diagnosis
        return {
            "physigen_state": ps,
            "review_passed": passed,
            "review_diagnosis": diagnosis,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "review",
                    "review_passed": passed,
                    "diagnosis": diagnosis,
                }
            ],
        }

    def review_failed_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        diagnosis = (
            gstate["review_diagnosis"]
            or "The composed formula appears incorrect for this problem."
        )
        reason = f"Formula review failed: {diagnosis}"
        return {
            "status": "review_failed",
            "halted_reason": reason,
            "events": [
                {"event": "review_failed", "diagnosis": diagnosis, "reason": reason}
            ],
        }

    def generate_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.generate(gstate["physigen_state"])
        ds = ps.dataset or {}
        return {
            "physigen_state": ps,
            "events": [
                {
                    "event": "stage_done",
                    "stage": "generate",
                    "num_rows": ds.get("num_rows", 0),
                    "csv_path": ds.get("csv_path"),
                }
            ],
        }

    def validate_node(gstate: PhysiGenGraphState) -> dict[str, Any]:
        ps = pf.validate(gstate["physigen_state"])
        vr = ps.validation_report or {}
        return {
            "physigen_state": ps,
            "status": "complete",
            "events": [
                {
                    "event": "stage_done",
                    "stage": "validate",
                    "passed": vr.get("passed", False),
                    "verification_tier": vr.get("verification_tier"),
                }
            ],
        }

    # -- Assemble StateGraph --------------------------------------------------

    workflow = StateGraph(PhysiGenGraphState)

    workflow.add_node("conversation", conversation_node)
    workflow.add_node("physics", physics_node)
    workflow.add_node("scope_exceeded", scope_exceeded_node)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("lock", lock_node)
    workflow.add_node("lock_failed", lock_failed_node)
    workflow.add_node("formula", formula_node)
    workflow.add_node("formula_failed", formula_failed_node)
    workflow.add_node("review", review_node)
    workflow.add_node("review_failed", review_failed_node)
    workflow.add_node("generate", generate_node)
    workflow.add_node("validate", validate_node)

    workflow.add_edge(START, "conversation")
    workflow.add_edge("conversation", "physics")

    workflow.add_conditional_edges(
        "physics",
        route_after_physics,
        {"scope_exceeded": "scope_exceeded", "retrieve": "retrieve"},
    )
    workflow.add_edge("scope_exceeded", END)

    workflow.add_edge("retrieve", "lock")

    workflow.add_conditional_edges(
        "lock",
        route_after_lock,
        {"formula": "formula", "lock": "lock", "lock_failed": "lock_failed"},
    )
    workflow.add_edge("lock_failed", END)

    workflow.add_conditional_edges(
        "formula",
        route_after_formula,
        {"review": "review", "formula_failed": "formula_failed"},
    )
    workflow.add_edge("formula_failed", END)

    workflow.add_conditional_edges(
        "review",
        route_after_review,
        {"generate": "generate", "review_failed": "review_failed"},
    )
    workflow.add_edge("review_failed", END)

    # Linear flow into validate
    workflow.add_edge("generate", "validate")
    workflow.add_edge("validate", END)

    return workflow.compile()


if __name__ == "__main__":
    app = build_graph()
    print("Compiled PhysiGen LangGraph wrapper successfully.")
    print("Nodes:", sorted(app.get_graph().nodes.keys()))
