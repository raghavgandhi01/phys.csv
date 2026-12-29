"""Offline unit tests for the standalone LangGraph wrapper.

Verifies graph compilation, real v2 default binding (without making any API calls),
state transitions, and every conditional branch using explicit stubs confined to
this test file. Zero live LLM or network spend.
"""

from __future__ import annotations

import os
import sys
import unittest

WRAPPER_DIR = os.path.dirname(os.path.abspath(__file__))
if WRAPPER_DIR not in sys.path:
    sys.path.insert(0, WRAPPER_DIR)

from graph import (  # noqa: E402
    LOCK_MAX_RETRIES,
    PipelineFunctions,
    build_graph,
    default_pipeline_functions,
    make_initial_state,
)
from state import PhysiGenState  # noqa: E402


def _make_stub_pipeline(
    trace: list[str],
    *,
    equation_type_hints: list[str] | None = None,
    lock_fail_count: int = 0,
    formula_ok: bool = True,
    review_passed: bool = True,
    review_diagnosis: str | None = None,
) -> PipelineFunctions:
    """Build deterministic offline stubs that record call order in `trace`."""
    lock_calls = {"n": 0}

    def conv(
        ps: PhysiGenState,
        *,
        scenario: str,
        known: str,
        predict: str,
        samples: int,
    ) -> PhysiGenState:
        trace.append("conversation")
        ps.raw_scenario = scenario
        ps.raw_known = known
        ps.raw_predict = predict
        ps.num_samples = samples
        ps.problem_statement = scenario
        ps.known_variables = {
            "v0": {"name": "initial velocity", "unit": "m/s", "range": [5.0, 20.0]},
            "theta": {"name": "angle", "unit": "rad", "range": [0.2, 1.3]},
            "g": {"name": "gravity", "unit": "m/s^2", "value": 9.81},
        }
        ps.predict_target = predict or "range R"
        return ps

    def phys(ps: PhysiGenState) -> PhysiGenState:
        trace.append("physics")
        hints = equation_type_hints if equation_type_hints is not None else ["explicit"]
        ps.phenomena = [f"phenomenon_{i}" for i in range(len(hints))]
        ps.equation_type_hints = list(hints)
        ps.retrieval_queries = ["projectile horizontal range"]
        return ps

    def retr(ps: PhysiGenState) -> PhysiGenState:
        trace.append("retrieve")
        ps.retrieved_formulae = [{"id": "mech_001", "sympy_form": "Eq(R, v0**2*sin(2*theta)/g)"}]
        return ps

    def lock(ps: PhysiGenState) -> PhysiGenState:
        lock_calls["n"] += 1
        trace.append(f"lock#{lock_calls['n']}")
        if lock_calls["n"] <= lock_fail_count:
            ps.locked_equations = []
        else:
            ps.locked_equations = [
                {"stage": 1, "formula_id": "mech_001", "computes": "R"}
            ]
            ps.sympy_model = {"target_variable": "R", "feature_names": ["v0", "theta", "g"]}
        return ps

    def formula(ps: PhysiGenState) -> PhysiGenState:
        trace.append("formula")
        if formula_ok:
            ps.sympy_model.update(
                {
                    "composed_expr": "v0**2*sin(2*theta)/g",
                    "_compute_fn": lambda v0, theta, g: v0**2,
                }
            )
        else:
            ps.sympy_model.update(
                {
                    "composed_expr": "",
                    "_compute_fn": None,
                    "_formula_error": "SymPy could not solve system",
                }
            )
        return ps

    def review(ps: PhysiGenState) -> PhysiGenState:
        trace.append("review")
        ps.review_passed = review_passed
        ps.review_diagnosis = review_diagnosis
        return ps

    def generate(ps: PhysiGenState) -> PhysiGenState:
        trace.append("generate")
        ps.dataset = {"num_rows": ps.num_samples, "csv_path": "stub.csv"}
        return ps

    def validate(ps: PhysiGenState) -> PhysiGenState:
        trace.append("validate")
        ps.validation_report = {
            "passed": True,
            "verification_tier": "LEVEL_3_PHYSICALLY_VERIFIED",
        }
        return ps

    return PipelineFunctions(
        conversation=conv,
        physics=phys,
        retrieve=retr,
        lock=lock,
        formula=formula,
        review=review,
        generate=generate,
        validate=validate,
    )


class TestPhysiGenLangGraphWrapper(unittest.TestCase):
    def test_real_pipeline_binding_compiles_without_api_calls(self):
        pf = default_pipeline_functions()
        self.assertEqual(pf.conversation.__name__, "run_conversation_from_inputs")
        self.assertEqual(pf.physics.__name__, "run_physics")
        self.assertEqual(pf.retrieve.__name__, "run_retrieve")
        self.assertEqual(pf.lock.__name__, "run_lock")
        self.assertEqual(pf.formula.__name__, "run_formula")
        self.assertEqual(pf.review.__name__, "run_review")
        self.assertEqual(pf.generate.__name__, "run_generate")
        self.assertEqual(pf.validate.__name__, "run_validate")

        compiled = build_graph(pf)
        nodes = set(compiled.get_graph().nodes.keys())
        expected = {
            "__start__",
            "__end__",
            "conversation",
            "physics",
            "scope_exceeded",
            "retrieve",
            "lock",
            "lock_failed",
            "formula",
            "formula_failed",
            "review",
            "review_failed",
            "generate",
            "validate",
        }
        self.assertEqual(nodes, expected)

    def test_happy_path_linear_into_validate(self):
        trace: list[str] = []
        app = build_graph(_make_stub_pipeline(trace))
        result = app.invoke(
            make_initial_state(
                scenario="Projectile launched on flat ground",
                known="v0=5..20 m/s, theta=0.2..1.3 rad",
                predict="horizontal range R",
                samples=250,
                noise_level=0.01,
            )
        )
        self.assertEqual(
            trace,
            [
                "conversation",
                "physics",
                "retrieve",
                "lock#1",
                "formula",
                "review",
                "generate",
                "validate",
            ],
        )
        self.assertEqual(result["status"], "complete")
        self.assertIsNone(result["halted_reason"])
        self.assertEqual(result["lock_attempts"], 1)
        self.assertEqual(result["physigen_state"].noise_level, 0.01)
        self.assertEqual(result["physigen_state"].dataset["num_rows"], 250)
        self.assertEqual(
            result["physigen_state"].validation_report["verification_tier"],
            "LEVEL_3_PHYSICALLY_VERIFIED",
        )
        self.assertEqual(len(result["events"]), 8)

    def test_ode_halt_guard_routes_to_scope_exceeded_end(self):
        trace: list[str] = []
        app = build_graph(
            _make_stub_pipeline(trace, equation_type_hints=["explicit", "ode"])
        )
        result = app.invoke(
            make_initial_state(
                scenario="Projectile with quadratic air drag",
                predict="range",
            )
        )
        self.assertEqual(trace, ["conversation", "physics"])
        self.assertEqual(result["status"], "scope_exceeded")
        self.assertEqual(result["ode_phenomena"], ["phenomenon_1"])
        self.assertIn("ODE-requiring phenomena", result["halted_reason"])
        self.assertEqual(result["events"][-1]["event"], "scope_exceeded")

    def test_lock_retry_recovers_on_second_attempt(self):
        trace: list[str] = []
        app = build_graph(_make_stub_pipeline(trace, lock_fail_count=1))
        result = app.invoke(
            make_initial_state(scenario="Ideal projectile", max_lock_retries=2)
        )
        self.assertEqual(
            trace,
            [
                "conversation",
                "physics",
                "retrieve",
                "lock#1",
                "lock#2",
                "formula",
                "review",
                "generate",
                "validate",
            ],
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["lock_attempts"], 2)
        self.assertEqual(result["physigen_state"].retry_count.get("lock"), 1)

    def test_lock_retry_exhaustion_halts_at_lock_failed(self):
        trace: list[str] = []
        app = build_graph(_make_stub_pipeline(trace, lock_fail_count=LOCK_MAX_RETRIES + 5))
        result = app.invoke(
            make_initial_state(
                scenario="Unresolvable chain",
                max_lock_retries=LOCK_MAX_RETRIES,
            )
        )
        expected_locks = [f"lock#{i}" for i in range(1, LOCK_MAX_RETRIES + 1)]
        self.assertEqual(trace, ["conversation", "physics", "retrieve", *expected_locks])
        self.assertEqual(result["status"], "lock_failed")
        self.assertEqual(result["lock_attempts"], LOCK_MAX_RETRIES)
        self.assertEqual(result["events"][-1]["event"], "lock_failed")

    def test_formula_failure_halts_before_review(self):
        trace: list[str] = []
        app = build_graph(_make_stub_pipeline(trace, formula_ok=False))
        result = app.invoke(make_initial_state(scenario="Broken algebra"))
        self.assertEqual(trace, ["conversation", "physics", "retrieve", "lock#1", "formula"])
        self.assertEqual(result["status"], "formula_failed")
        self.assertIn("SymPy could not solve system", result["halted_reason"])
        self.assertEqual(result["events"][-1]["event"], "formula_failed")

    def test_review_gate_fail_halts_before_generate(self):
        trace: list[str] = []
        diagnosis = "Formula computes kinetic energy (J) instead of speed (m/s)."
        app = build_graph(
            _make_stub_pipeline(
                trace,
                review_passed=False,
                review_diagnosis=diagnosis,
            )
        )
        result = app.invoke(make_initial_state(scenario="Energy vs speed mismatch"))
        self.assertEqual(
            trace,
            ["conversation", "physics", "retrieve", "lock#1", "formula", "review"],
        )
        self.assertEqual(result["status"], "review_failed")
        self.assertFalse(result["review_passed"])
        self.assertEqual(result["review_diagnosis"], diagnosis)
        self.assertIn(diagnosis, result["halted_reason"])
        self.assertEqual(result["events"][-1]["event"], "review_failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
