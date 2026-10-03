"""
Check A — Variable-Mechanism Alignment (pure Python, no LLM)
Every mechanism must have at least one variable governed by it.
Every variable's governed_by must reference a real mechanism.
"""

def run(l2: list, l3: list) -> dict:
    mechanism_names = {m["mechanism"] for m in l2}
    covered = set()
    bad_refs = []

    for v in l3:
        gov = v.get("governed_by", "")
        if gov in mechanism_names:
            covered.add(gov)
        else:
            bad_refs.append(f"Variable '{v['name']}' references unknown mechanism: '{gov}'")

    uncovered = mechanism_names - covered
    errors = []

    if uncovered:
        for m in uncovered:
            errors.append(f"Mechanism '{m}' has no variable assigned to it.")

    if bad_refs:
        errors.extend(bad_refs)

    # Check at least one in_dataset=True variable exists
    features = [v for v in l3 if v.get("in_dataset")]
    if not features:
        errors.append("No variables marked in_dataset=true. At least one feature must vary per row.")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "features": features,
        "constants": [v for v in l3 if not v.get("in_dataset")],
        "retry_prompt": (
            "Fix these issues in the variable list:\n" + "\n".join(errors)
        ) if errors else "",
    }
