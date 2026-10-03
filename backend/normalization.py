import re
from sympy import sympify, symbols
from sympy.core.sympify import SympifyError

# Whitelist: alphanumeric, whitespace, math operators, parens, dot, comma, underscore, =
# Quotes and semicolons are explicitly excluded to block injection
SAFE_CHARS = re.compile(r'[^a-zA-Z0-9\s\+\-\*/\(\)\.\,\*\*\_\=]')

SYNTAX_FIXES = [
    (r'\^', '**'),                          # caret -> power
    (r'(\d)(sin|cos|sqrt|exp|log)', r'\1*\2'),  # implicit mult before functions
    (r'(\d)([a-zA-Z_])', r'\1*\2'),         # implicit mult: 2v -> 2*v
    (r'\s*=\s*0\s*$', ''),                  # strip trailing "= 0" (SymPy expression form)
    (r'\s*==\s*0\s*$', ''),                 # strip trailing "== 0"
]


def sanitize_equation(eq_string: str) -> str:
    """Strip any character not on the math whitelist. Blocks quotes, semicolons, etc."""
    return SAFE_CHARS.sub('', eq_string)


def fix_syntax(eq_string: str) -> str:
    """Fix common LLM equation syntax errors."""
    for pattern, replacement in SYNTAX_FIXES:
        eq_string = re.sub(pattern, replacement, eq_string)
    return eq_string


def canonicalize_variables(eq_string: str, alias_map: dict) -> str:
    """Replace variable aliases with canonical names using word boundaries."""
    for alias, canonical in alias_map.items():
        eq_string = re.sub(r'\b' + re.escape(alias) + r'\b', canonical, eq_string)
    return eq_string


def check_determinism(equations: list, solve_for: str, free_variables: list, constants: dict) -> dict:
    """
    Check if the system has enough equations to solve for the target.
    Returns {'status': 'ok'} or {'status': 'underdetermined', 'missing_count': n, 'unknowns': [...]}
    """
    all_known = set(free_variables) | set(constants.keys())
    all_unknowns = set()

    for eq in equations:
        try:
            expr = sympify(eq)
            for sym in expr.free_symbols:
                name = str(sym)
                if name not in all_known:
                    all_unknowns.add(name)
        except SympifyError:
            return {'status': 'parse_error', 'equation': eq}

    needed = len(all_unknowns)
    have = len(equations)

    if have < needed:
        return {
            'status': 'underdetermined',
            'missing_count': needed - have,
            'unknowns': list(all_unknowns)
        }
    return {'status': 'ok'}


def normalize_layer2_output(layer2_json: dict) -> dict:
    """
    Full normalization pipeline.
    Input:  raw Layer 2 JSON dict
    Output: {'status': 'ok', 'data': cleaned_json} or error dict
    """
    equations = layer2_json.get('equations', [])
    cleaned = []

    for eq in equations:
        eq = sanitize_equation(eq)
        eq = fix_syntax(eq)

        # Verify SymPy can parse it
        try:
            sympify(eq)
            cleaned.append(eq)
        except SympifyError as e:
            return {'status': 'parse_error', 'equation': eq, 'error': str(e)}

    layer2_json = dict(layer2_json)  # don't mutate caller's dict
    layer2_json['equations'] = cleaned

    # Determinism check
    det = check_determinism(
        cleaned,
        layer2_json.get('solve_for', ''),
        layer2_json.get('free_variables', []),
        layer2_json.get('constants', {})
    )

    if det['status'] != 'ok':
        return det

    return {'status': 'ok', 'data': layer2_json}
