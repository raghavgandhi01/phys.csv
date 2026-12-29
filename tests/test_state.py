"""Offline unit tests for deterministic helpers in state.py.

Requires zero API keys, zero network access, and zero ML dependencies.
Run: python -m unittest discover -s tests -v
"""

import math
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from state import (  # noqa: E402
    canonicalize_expression,
    canonicalize_symbol,
    canonicalize_variables_dict,
    classify_unit_domain,
    new_state,
    sanitize,
)


class TestCanonicalization(unittest.TestCase):
    def test_canonicalize_symbol_greek_and_latex(self):
        self.assertEqual(canonicalize_symbol("θ"), "theta")
        self.assertEqual(canonicalize_symbol(r"\theta"), "theta")
        self.assertEqual(canonicalize_symbol("  μ s "), "mu_s")
        self.assertEqual(canonicalize_symbol(""), "")

    def test_canonicalize_expression_preserves_operators(self):
        expr = "μ * m * g * cos(θ) + ω**2"
        self.assertEqual(canonicalize_expression(expr), "mu * m * g * cos(theta) + omega**2")

    def test_canonicalize_variables_dict_merges_collisions(self):
        raw = {
            "θ": {"name": "launch angle", "unit": "rad", "range": None, "value": None},
            "theta": {"name": "", "unit": "", "range": [0.2, 1.2], "value": None},
        }
        merged = canonicalize_variables_dict(raw)
        self.assertEqual(list(merged.keys()), ["theta"])
        self.assertEqual(merged["theta"]["name"], "launch angle")
        self.assertEqual(merged["theta"]["unit"], "rad")
        self.assertEqual(merged["theta"]["range"], [0.2, 1.2])

    def test_sanitize_normalizes_unicode_dashes_quotes_and_greek(self):
        raw = " \u00a0“θ” — 30\u202fdeg "
        self.assertEqual(sanitize(raw), "'theta' - 30 deg".replace("'", '"'))


class TestClassifyUnitDomain(unittest.TestCase):
    def test_degrees(self):
        meta = classify_unit_domain("°")
        self.assertEqual(meta["type"], "angle_deg")
        self.assertEqual(meta["hard_bounds"], (-360.0, 360.0))

    def test_radians(self):
        meta = classify_unit_domain("rad")
        self.assertEqual(meta["type"], "angle_rad")
        self.assertAlmostEqual(meta["hard_bounds"][1], 2.0 * math.pi)

    def test_temperature_kelvin(self):
        meta = classify_unit_domain("K")
        self.assertEqual(meta["type"], "temperature")
        self.assertEqual(meta["hard_bounds"], (0.0, float("inf")))

    def test_ratio(self):
        meta = classify_unit_domain("%")
        self.assertEqual(meta["type"], "ratio")
        self.assertEqual(meta["hard_bounds"], (0.0, 1.0))

    def test_general_fallback(self):
        meta = classify_unit_domain("m/s")
        self.assertEqual(meta["type"], "general")
        self.assertEqual(meta["default_range"], [0.1, 10.0])


class TestPhysiGenStateHelpers(unittest.TestCase):
    def test_is_ready_for_guards(self):
        s = new_state()
        self.assertFalse(s.is_ready_for("physics"))
        s.problem_statement = "Projectile on level ground"
        self.assertTrue(s.is_ready_for("physics"))

        self.assertFalse(s.is_ready_for("retrieve"))
        s.retrieval_queries = ["projectile horizontal range"]
        self.assertTrue(s.is_ready_for("retrieve"))

        self.assertFalse(s.is_ready_for("lock"))
        s.retrieved_formulae = [{"id": "mech_001"}]
        self.assertTrue(s.is_ready_for("lock"))

        self.assertFalse(s.is_ready_for("formula"))
        s.locked_equations = [{"formula_id": "mech_001"}]
        s.sympy_model = {"target_variable": "R"}
        self.assertTrue(s.is_ready_for("formula"))

        self.assertFalse(s.is_ready_for("generate"))
        s.sympy_model["composed_expr"] = "v0**2*sin(2*theta)/g"
        self.assertTrue(s.is_ready_for("generate"))

    def test_increment_retry(self):
        s = new_state()
        self.assertEqual(s.increment_retry("lock"), 1)
        self.assertEqual(s.increment_retry("lock"), 2)
        self.assertEqual(s.retry_count["lock"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
