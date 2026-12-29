"""
phys.csv Formula Database Validator
-------------------------------------
Checks every formula entry in your JSON file for:
  1. Valid SymPy syntax (sympy_form parses without error)
  2. Variable consistency (symbols in sympy_form match "variables" dict keys)
  3. Required fields present
  4. Keyword count (6-10 recommended)
  5. Duplicate IDs

Usage:
    python validate_formulae.py formulae.json
"""

import json
import os
import sys
import re
from sympy import sympify, Eq, Symbol
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application

REQUIRED_FIELDS = [
    "id", "formula_latex", "description", "keywords", "domain",
    "subdomain", "variables", "sympy_form", "solves_for",
    "equation_type", "approximations"
]

# Allow implicit multiplication catch (so we can DETECT the g(1+sin(beta)) bug
# rather than silently accepting it). We do NOT enable implicit multiplication
# transform here on purpose -- we want strict parsing to catch missing '*'.
TRANSFORMATIONS = standard_transformations


def extract_symbols_from_sympy_form(sympy_form_str, declared_vars):
    """Try to parse and detect symbol usage, including catching the
    'function call' bug (e.g. g(1+sin(beta)) instead of g*(1+sin(beta)))."""
    # Build a local dict so declared variables parse as Symbols, not functions
    local_dict = {v: Symbol(v) for v in declared_vars}

    # Add common math functions/constants so they don't get mistaken for undeclared vars
    from sympy import sin, cos, tan, exp, log, sqrt, pi, asin, acos, atan, sinh, cosh, tanh
    known_funcs = {
        "sin": sin, "cos": cos, "tan": tan, "exp": exp, "log": log,
        "sqrt": sqrt, "pi": pi, "asin": asin, "acos": acos, "atan": atan,
        "sinh": sinh, "cosh": cosh, "tanh": tanh, "Eq": Eq
    }

    try:
        expr = parse_expr(
            sympy_form_str,
            local_dict={**local_dict, **known_funcs},
            transformations=TRANSFORMATIONS,
            evaluate=False
        )
    except Exception as e:
        return None, f"PARSE ERROR: {e}"

    # Detect suspicious "function call" patterns: a declared variable
    # immediately followed by '(' with no operator before it -> likely
    # missing '*' bug (e.g. g(1+sin(beta)))
    suspicious = []
    for v in declared_vars:
        pattern = rf"(?<![A-Za-z0-9_]){re.escape(v)}\("
        if re.search(pattern, sympy_form_str):
            suspicious.append(v)

    return expr, suspicious


def validate_entry(entry, seen_ids):
    errors = []
    warnings = []

    # 1. Required fields
    for field in REQUIRED_FIELDS:
        if field not in entry:
            errors.append(f"Missing required field: '{field}'")
    if errors:
        return errors, warnings  # can't continue without fields

    # 2. Duplicate ID check
    if entry["id"] in seen_ids:
        errors.append(f"Duplicate id: '{entry['id']}'")
    seen_ids.add(entry["id"])

    # 3. Keyword count
    kw_count = len(entry.get("keywords", []))
    if kw_count < 6 or kw_count > 10:
        warnings.append(f"keywords count = {kw_count} (recommended 6-10)")

    # 4. Variable symbol consistency + SymPy parse
    declared_vars = list(entry["variables"].keys())
    sympy_form = entry["sympy_form"]

    expr, suspicious_or_err = extract_symbols_from_sympy_form(sympy_form, declared_vars)

    if expr is None:
        errors.append(suspicious_or_err)
    else:
        if suspicious_or_err:  # list of suspicious variable names
            errors.append(
                f"Possible missing '*' (implicit function call) for variable(s): "
                f"{suspicious_or_err} in sympy_form='{sympy_form}'"
            )

        # Check free symbols in parsed expr match declared variables
        try:
            free_syms = {str(s) for s in expr.free_symbols}
            declared_set = set(declared_vars)
            extra_in_formula = free_syms - declared_set
            unused_declared = declared_set - free_syms
            if extra_in_formula:
                errors.append(
                    f"Symbols in sympy_form not declared in 'variables': {extra_in_formula}"
                )
            if unused_declared:
                warnings.append(
                    f"Declared variables not used in sympy_form: {unused_declared}"
                )
        except Exception as e:
            warnings.append(f"Could not extract free symbols: {e}")

    # 5. solves_for sanity check
    for var in entry.get("solves_for", []):
        if var not in declared_vars:
            errors.append(f"'solves_for' references undeclared variable: '{var}'")

    # 6. equation_type sanity
    if entry.get("equation_type") not in ("explicit", "ode"):
        errors.append(f"Invalid equation_type: '{entry.get('equation_type')}'")

    return errors, warnings


def main():
    default_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "formulae_meta.json")
    path = sys.argv[1] if len(sys.argv) > 1 else default_path

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        data = [data]

    seen_ids = set()
    total_errors = 0
    total_warnings = 0

    for i, entry in enumerate(data):
        entry_id = entry.get("id", f"<index {i}>")
        errors, warnings = validate_entry(entry, seen_ids)

        if errors:
            print(f"\n❌ {entry_id}")
            for e in errors:
                print(f"   ERROR: {e}")
            total_errors += len(errors)

        if warnings:
            if not errors:
                print(f"\n⚠️  {entry_id}")
            for w in warnings:
                print(f"   WARNING: {w}")
            total_warnings += len(warnings)

    print("\n" + "=" * 50)
    print(f"Checked {len(data)} entries")
    print(f"Errors: {total_errors} | Warnings: {total_warnings}")
    if total_errors == 0:
        print("✅ All entries passed SymPy/schema validation.")
    else:
        print("❌ Fix the errors above before adding to your database.")
    print("=" * 50)
    if total_errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()