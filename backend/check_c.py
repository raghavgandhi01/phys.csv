"""
Check C — Numeric Execution Test (pure Python, executes generated code)
Runs calculate_target at 7 test points and validates output range.
"""
import math, re, textwrap


def _strip_fences(code: str) -> str:
    code = re.sub(r"^```python\s*", "", code.strip())
    code = re.sub(r"^```\s*",       "", code.strip())
    code = re.sub(r"\s*```$",       "", code.strip())
    return code


def _sample_inputs(features: list, quantile: float) -> dict:
    """Build input dict at a given quantile (0=min, 0.5=mid, 1=max) of each range."""
    out = {}
    for f in features:
        lo, hi = f["range"][0], f["range"][1]
        out[f["name"]] = lo + quantile * (hi - lo)
    return out


def run(code: str, features: list, expected_range: list) -> dict:
    code = _strip_fences(code)

    # Execute the code
    namespace = {}
    try:
        exec(compile(code, "<generated>", "exec"), namespace)
    except Exception as e:
        return {
            "passed": False,
            "error": f"Code failed to execute: {e}",
            "retry_prompt": f"The generated code has a syntax or runtime error: {e}\nFix it.",
            "results": {},
        }

    fn = namespace.get("calculate_target")
    if not fn:
        return {
            "passed": False,
            "error": "Function 'calculate_target' not found in generated code.",
            "retry_prompt": "The function must be named exactly 'calculate_target'.",
            "results": {},
        }

    lo, hi = expected_range[0], expected_range[1]
    # 7 test points: min, 10%, 25%, mid, 75%, 90%, max
    quantiles = [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0]
    labels    = ["min", "10%", "25%", "mid", "75%", "90%", "max"]

    results  = {}
    failures = []

    for q, label in zip(quantiles, labels):
        inputs = _sample_inputs(features, q)
        try:
            val = float(fn(**inputs))
        except Exception as e:
            failures.append(f"{label} inputs {inputs} → exception: {e}")
            results[label] = None
            continue

        results[label] = round(val, 4)

        if math.isnan(val) or math.isinf(val):
            failures.append(f"{label}: got {val} (NaN/Inf) — fix edge case handling")
            continue

        # Mid must be tightly in range
        if label == "mid":
            if not (lo * 0.7 <= val <= hi * 1.3):
                failures.append(
                    f"mid-range output {val:.2f} is outside [{lo*0.7:.1f}, {hi*1.3:.1f}]. "
                    f"Expected approx {(lo+hi)/2:.1f}. "
                    f"{'Too low — check collision/transfer velocity formula.' if val < lo*0.7 else 'Too high — check dissipation/drag term.'}"
                )
        else:
            # Other points: wider tolerance
            if not (lo * 0.3 <= val <= hi * 2.0):
                failures.append(
                    f"{label}: output {val:.2f} outside wide bounds [{lo*0.3:.1f}, {hi*2.0:.1f}]"
                )

    passed = len(failures) == 0
    retry  = (
        f"calculate_target produced wrong values. Fix the physics:\n"
        + "\n".join(failures)
        + f"\n\nFull test results: {results}"
        + f"\nExpected range: [{lo}, {hi}]"
    ) if failures else ""

    return {
        "passed": passed,
        "results": results,
        "failures": failures,
        "retry_prompt": retry,
    }
