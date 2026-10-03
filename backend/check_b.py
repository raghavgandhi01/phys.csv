"""
Check B — Equation Consistency (pure Python, no LLM)
1. Topological sort — detect circular dependencies
2. Variable coverage — every feature appears in at least one equation
3. Name matching — equation variable names exist in L3 or prior steps
"""

def run(l3: list, l4: dict) -> dict:
    seq      = l4.get("computation_sequence", [])
    features = {v["name"] for v in l3 if v.get("in_dataset")}
    constants= {v["name"] for v in l3 if not v.get("in_dataset")}
    all_known= features | constants

    errors   = []
    defined  = set(all_known)  # grows as we walk steps

    # Walk each step in order
    for step in seq:
        step_var = step.get("variable", "")
        deps     = step.get("depends_on", [])
        eq       = step.get("equation", "")

        # Check all dependencies are already defined
        for d in deps:
            if d not in defined:
                errors.append(
                    f"Step {step['step']}: depends on '{d}' which is not yet defined. "
                    "Circular dependency or wrong order."
                )
        defined.add(step_var)

    # Check every feature is used somewhere
    all_eq_text = " ".join(s.get("equation","") for s in seq)
    unused = [f for f in features if f not in all_eq_text]
    if unused:
        errors.append(
            f"These input features never appear in any equation: {unused}. "
            "Either use them or explain why they're excluded."
        )

    # Target must be produced by final step
    target = l4.get("target_step")
    if target and seq:
        last_step = seq[-1]
        if last_step.get("step") != target:
            errors.append(
                f"target_step={target} but last step is step {last_step.get('step')}."
            )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "retry_prompt": "Fix these equation issues:\n" + "\n".join(errors) if errors else "",
    }
