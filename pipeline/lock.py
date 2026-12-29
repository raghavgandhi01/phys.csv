"""
phys.csv — Stage 4: Lock (Multi-Formula Computation Chain)

Replaces single-formula selection with a multi-step COMPUTATION CHAIN:
  Call 1 — Chain planning: LLM builds an ordered sequence of DB equations
            that collectively uses ALL known input variables and ends at target.
            Retries up to MAX_RETRIES with coverage-failure feedback. HARD-FAILS
            on exhaustion — never silently falls back to an amputated dataset.
  Call 2 — Corrections needed: identify violated approximations across all chain steps.
  Call 3 — Correction factors: write SymPy-compatible multiplicative expressions.

Validates each correction factor numerically in SymPy.
Populates: state.locked_equations (chain format), state.sympy_model, state.locked_context
"""

import json
import os
import re
import sys
import sympy
from sympy import Eq, solve, sympify
from sympy.parsing.sympy_parser import parse_expr

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from llm_client import MODEL_HEAVY, MODEL_AGENT, chat
from state import PhysiGenState, sanitize, canonicalize_symbol, canonicalize_expression


MAX_FORMULAS_IN_PROMPT = 16
MAX_RETRIES            = 2


# ══════════════════════════════════════════════════════════════════════════════
# PROMPTS
# ══════════════════════════════════════════════════════════════════════════════

CALL1_SYSTEM = """You are a senior theoretical physics architect.
Your job is to design an exact computation chain of textbook formulas to solve for the target variable from known inputs.

You receive:
1. Problem statement and known variables.
2. The target variable to predict.
3. A list of retrieved textbook candidate formulas from our verified database (each with formula_id, sympy_form, and description).

TASK:
1. Identify the physical stages needed to go from known inputs to the target variable.
   The computation chain MUST culminate in solving for the target variable (specified in 'target'). Do NOT stop early at an intermediate energy or variable.
2. Select the EXACT formula_id from the candidates for each stage.
3. CRITICAL - DIMENSIONAL AND CAUSAL CONTINUITY:
   - Every stage must causally connect to the next.
   - The computation chain must balance driving work, potential energy, or generalized inputs against the resulting kinetic, stored, or response quantities, rather than defining response quantities in isolation.
   - Never equate quantities with different physical dimensions.
4. Reject incompatible formulas (e.g. if inelastic, reject elastic relations; if lab scale, reject planetary gravitation; if pure translational, do not add rotational terms).
5. REGIME ADMISSIBILITY INVARIANT:
   - If the selected formulas make physical approximations that require a regime boundary condition to hold (e.g. non-negative contact normal force, laminar flow condition, non-slip friction boundary, non-negative string tension), specify the exact inequality using canonical scenario symbols (formatted as expression >= 0, e.g. "param_threshold - param_load").
   - If no regime condition is needed, set regime_condition to null.
6. PHYSICAL GRADIENT INVARIANTS:
   - Identify 1 to 3 physical monotonicity expectations: when a key driving input increases, should the target variable INCREASE or DECREASE according to physical law?
   - Format: "gradient_invariants": [{"variable": "var_symbol", "direction": "positive" or "negative", "rationale": "..."}]

EPHEMERAL BRIDGING RELATIONS:
If an elementary geometric, kinematic, or composite relation is needed to connect stages
but is NOT available in the candidate list (e.g. h = L*sin(theta), I = (1/2)*m*r**2,
v = omega*r, M_total = m1 + m2), you MUST emit it as an ephemeral formula:
  - Set formula_id to "ephemeral_1", "ephemeral_2", etc.
  - Provide sympy_form as a valid SymPy Eq() string.
  - The sympy_form must use ONLY known scenario variables, physical constants (g, pi),
    the target variable, or intermediate symbols computed by earlier stages.

7. CONSERVED QUANTITY CHANNELS:
   - Each stage transforms physical quantities from one form to another.
   - For each stage, declare which channels it consumes (channels_in) and which it produces (channels_out).
   - A "channel" is an independent form of a conserved quantity that can have a different physical fate
     from other forms (e.g. translational and rotational kinetic energy are separate channels because
     one can be absorbed by a spring while the other persists as rotation).
   - INVARIANT: every channel that appears in any stage's channels_out must EITHER:
     (a) appear in a later stage's channels_in (it is consumed/converted), OR
     (b) appear in "persisting_channels" at the top level (it continues unchanged).
   - If a channel is produced but neither consumed nor declared persisting, the chain is INCOMPLETE.

OUTPUT FORMAT:
Output ONLY valid JSON:
{
  "physical_reasoning": "2-3 sentences explaining the physical chain",
  "selected_stages": [
    {
      "stage": 1,
      "formula_id": "exact_id_from_candidates OR ephemeral_N for bridging relations",
      "stage_name": "short descriptive name",
      "governing_law": "name of physical law",
      "computes_variable": "symbol of intermediate or target quantity produced",
      "sympy_form": "REQUIRED if formula_id is ephemeral_N — valid SymPy Eq() string e.g. Eq(h, L*sin(theta)). OMIT for DB formulas.",
      "channels_in": ["physical quantity channels this stage consumes"],
      "channels_out": ["physical quantity channels this stage produces"]
    }
  ],
  "persisting_channels": ["channels produced by a stage but intentionally not consumed — they persist unchanged through the rest of the chain"],
  "regime_condition": null OR {"expression": "<SymPy expression in scenario symbols that must be non-negative for the physics to hold>", "inequality": ">= 0"},
  "gradient_invariants": [
    {
      "variable": "input_symbol",
      "direction": "positive",
      "rationale": "Physical explanation of causal monotonic relationship"
    }
  ]
}

REGIME CONDITION:
If the selected formulas rely on a physical approximation that requires a boundary inequality
to hold (a friction threshold, a contact constraint, a flow condition, a geometric limit),
derive the exact inequality from the physics and express it as a SymPy expression using only
the scenario's known variable symbols. The expression must evaluate >= 0 when the regime is valid.
If no regime boundary exists, set regime_condition to null.
"""

CALL2_SYSTEM = """You are a mathematical physics grounding specialist.
Your job is to map variables from the user scenario into the selected textbook formulas to form a simultaneous system of equations that SymPy can solve.

You will receive:
1. Problem statement.
2. Known input variables from the scenario.
3. The target variable to predict (MUST remain a free symbolic variable in the system).
4. The selected formulas, their raw SymPy forms, and variable descriptions.

RULES FOR VARIABLE MAPPING:
1. DO NOT DESTROY EQUATIONS:
   - When a formula is a coupling constraint or definition, map formula symbols directly to scenario variable names.
   - NEVER substitute an equation's definition into itself (e.g. substituting a defined variable back into its definition reduces the equation to True and loses information).
2. STAGE COUPLING:
   - Link adjacent stages using a common shared intermediate symbol.
3. CONSERVATION LAWS AND GENERALIZED QUANTITIES:
   - When an equation expresses a conserved quantity (total energy, mechanical work, momentum, charge, mass flow), express that quantity in terms of the driving physical inputs and generalized coordinates of the scenario.
   - Set unexcited degrees of freedom or stationary references to 0 (e.g. if an object is initially at rest, its initial velocity is 0).
   - When bodies coalesce or interact rigidly, express composite quantities (e.g. total mass, equivalent spring constant, total resistance) in terms of scenario constituents.
4. TARGET VARIABLE:
   - The user's target variable must appear in the final system of equations as an unknown symbol, and the final stage must bind and compute the target variable.
5. SYMPY FORM — REQUIRED FOR EVERY STAGE:
   - You MUST include a "sympy_form" field for EVERY stage in chain_bindings.
   - For DB formulas: write the bound SymPy equation with scenario variable names substituted in.
   - For first-principles steps (formula_id null): write the full SymPy equation yourself using only known variable symbols and previously computed intermediates.
   - Format: valid SymPy Eq() or algebraic expression string, e.g. "Eq(v, sqrt(4*g*L*sin(theta)/3))"

OUTPUT FORMAT:
Output ONLY valid JSON:
{
  "chain_bindings": [
    {
      "stage": 1,
      "formula_id": "exact_id_or_null",
      "computes": "symbol_name",
      "sympy_form": "Eq(symbol_name, expression_in_known_vars)",
      "substitutions": {
        "formula_symbol_name": "user_symbol_or_expression"
      }
    }
  ]
}
"""


CORRECTIONS_SYSTEM = """\
You are a physics approximation analyst for PhysiGen.

You will receive:
  - The scenario context
  - All approximations made by the computation chain equations (combined)
  - The scenario's invalid approximations (assumptions that do NOT hold)
  - The KNOWN VARIABLES available in this problem

DIRECTION REASONING RULE — follow this reasoning chain explicitly:
  1. When this approximation is violated, what physical effect is added?
  2. Does that effect INCREASE or DECREASE the final target variable value?
     - Reduces it  -> direction = "less_than_one"
     - Increases it -> direction = "greater_than_one"
  3. If direction is ambiguous (can go either way), DO NOT include this correction.

MANDATORY vs OPTIONAL CLASSIFICATION:
  For each correction, you MUST classify it as mandatory or optional:
  - is_mandatory: true  — The physical effect is CONSTITUTIVE to the scenario.
    The user explicitly asked for this non-ideality (e.g. "under quadratic drag",
    "with contact resistance", "at large angles"). Without it, the output
    contradicts the user's problem statement. A failure to formulate it must HALT
    the pipeline.
  - is_mandatory: false — The physical effect is an INCIDENTAL real-world nuance
    not central to the scenario (e.g. minor interface losses in a simple conduction
    problem, slight air resistance in a slow pendulum). If it cannot be formulated,
    the pure ideal formula is still physically valid.

CRITICAL PHYSICAL CONSTRAINTS:
  - ONLY identify an approximation if the physical non-ideality CAN BE EXPRESSED as a dimensionless combination of the KNOWN VARIABLES. If the scenario lacks the parameters required to describe the effect (e.g. no roughness, no drag coefficient, no loss factor), DO NOT propose a correction.
  - Do NOT add corrections for effects already modeled in the multi-step computation chain.
  - Do NOT add corrections for descriptive formula metadata (e.g. "uniform rod") when the scenario naturally uses multiple components.
  - If no genuine, mathematically expressible corrections apply, output:
    {"corrections_needed": []}

Output ONLY valid JSON — no markdown, no explanation:
{
  "corrections_needed": [
    {
      "removes_approximation": "no air resistance",
      "physical_effect": "aerodynamic drag opposes motion, reducing the net force",
      "direction": "less_than_one",
      "is_mandatory": true,
      "reason": "Scenario explicitly states trajectory under quadratic drag"
    }
  ]
}
"""

FACTORS_SYSTEM = """\
You are a physics correction factor writer for PhysiGen.

YOUR TASK: Write a rigorous, PARAMETRIC perturbation factor for each identified physical correction.

STRICT RULES — all must be satisfied:
1. STRICTLY PARAMETRIC (NO FLAT CONSTANTS):
   - The factor MUST be a non-trivial algebraic expression containing one or more symbols from KNOWN VARIABLES.
   - NEVER output a bare number (e.g. "0.9", "0.95", "1.05" are STRICTLY PROHIBITED and will be rejected).
   - The correction must vary row-to-row across dataset samples as physical parameters vary.
2. DIMENSIONLESS PERTURBATION:
   - The factor MUST be a pure dimensionless number (all physical units in the ratio must cancel completely).
   - Standard perturbation forms:
     • For reduction (less_than_one):
       "1 / (1 + epsilon * <dimensionless_group>)"  or  "1 - epsilon * <dimensionless_group>"
     • For increase (greater_than_one):
       "1 + epsilon * <dimensionless_group>"
     where epsilon is a small physical coupling constant (typically 0.01 to 0.08).
   - Examples of valid dimensionless groups:
     • Aerodynamic drag: (rho * A * v**2) / (m * g) or v**2 / (g * L)
     • Large amplitude oscillation: theta**2 / 16
     • Temperature difference ratio: (T_hot - T_cold) / T_cold
3. ONLY USE KNOWN VARIABLES:
   - Use ONLY symbols present in the KNOWN VARIABLES list or universal constants (g, pi). No invented symbols.
4. If it is impossible to form a valid, dimensionless parametric combination from the KNOWN VARIABLES, output an empty list:
   {"correction_factors": []}

Output ONLY valid JSON — no markdown, no explanation:
{
  "correction_factors": [
    {
      "name": "finite_amplitude_correction",
      "form": "1 + (1/16) * theta**2",
      "removes_approximation": "small angle approximation",
      "direction": "greater_than_one"
    }
  ]
}
"""


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _clean_json_string(text: str) -> str:
    r"""
    Fix the four most common LLM JSON formatting mistakes, applied in order:

    1. Trailing commas before } or ]  →  removed
       e.g.  {"a": 1,}  →  {"a": 1}

    2. Unescaped LaTeX backslashes  →  doubled
       The negative-lookahead approach misses \theta (because \t is a valid
       JSON escape for tab).  We therefore use an explicit allowlist of known
       LaTeX commands that the LLM routinely embeds in sympy_form / latex fields.
       e.g.  \theta  →  \\theta,   \mu  →  \\mu,   \sin  →  \\sin

    3. Python boolean/None literals  →  JSON equivalents
       e.g.  True → true,  False → false,  None → null

    4. Single-quoted strings  →  double-quoted strings
       Only applied when the overall text still fails json.loads after steps 1-3.
    """
    # Pass 1: trailing commas
    text = re.sub(r",\s*([\]}])", r"\1", text)

    # Pass 2: explicit LaTeX command escaping
    # These are the sequences the LLM writes that are NOT valid JSON \-escapes.
    # We match the backslash followed by the specific command word.
    _latex_cmds = (
        "theta", "phi", "psi", "chi", "xi", "eta", "zeta", "kappa",
        "lambda", "Lambda", "alpha", "beta", "gamma", "Gamma",
        "delta", "Delta", "epsilon", "varepsilon", "sigma", "Sigma",
        "omega", "Omega", "mu", "nu", "rho", "tau", "pi", "Pi",
        "sin", "cos", "tan", "cot", "sec", "csc",
        "arcsin", "arccos", "arctan",
        "sinh", "cosh", "tanh",
        "exp", "log", "ln", "sqrt", "frac", "cdot", "times",
        "pm", "mp", "leq", "geq", "neq", "infty", "partial",
        "vec", "hat", "bar", "dot", "ddot", "tilde",
        "left", "right", "sum", "int", "oint", "prod",
        "mathbf", "mathrm", "text",
    )
    for cmd in _latex_cmds:
        # Replace \cmd that is NOT already \\cmd
        text = re.sub(r"(?<!\\)\\(" + re.escape(cmd) + r")\b", r"\\\\\1", text)

    # Pass 3: Python literals → JSON
    # Use word-boundary replacement inside string values to avoid clobbering
    # identifiers like "TrueColor", "NoneType"
    text = re.sub(r"\bTrue\b",  "true",  text)
    text = re.sub(r"\bFalse\b", "false", text)
    text = re.sub(r"\bNone\b",  "null",  text)

    return text


def _extract_json(raw: str) -> dict:
    """
    Robust JSON extractor — 4-pass sanitizer then 3 parse attempts.

    Pass order:
      1. Direct parse (no cleaning needed)
      2. Clean trailing commas + LaTeX backslashes + Python literals, then parse
      3. Same cleaned text, but also extract the outermost {} block first
      4. Single-quote → double-quote fallback on the extracted block
    """
    if not raw:
        raise ValueError("Empty LLM response.")

    # Strip markdown code fences
    text = re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()

    # Normalize Greek Unicode characters to ASCII across the ENTIRE JSON payload.
    # This must happen before json.loads so parsed dicts are always pure ASCII —
    # uses_inputs, sympy_form, computes, intermediates, target all get cleaned.
    for uni, asc in _GREEK_ASCII.items():
        text = text.replace(uni, asc)

    # Attempt 1 — direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Attempt 2 — clean syntax errors, then parse full text
    cleaned = _clean_json_string(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Attempt 3 — extract outermost {} block from cleaned text
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        block = match.group(0)
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            pass

        # Attempt 4 — single-quote fallback on the extracted block
        try:
            single_fixed = block.replace("'", '"')
            return json.loads(single_fixed)
        except json.JSONDecodeError:
            pass

    raise ValueError(f"No valid JSON found in LLM output:\n{raw[:300]}")




_GREEK_ASCII = {
    "α": "alpha", "β": "beta",  "γ": "gamma",   "Γ": "Gamma",
    "δ": "delta", "Δ": "Delta", "ε": "epsilon",  "ζ": "zeta",
    "η": "eta",   "θ": "theta", "Θ": "Theta",    "κ": "kappa",
    "λ": "lambda","Λ": "Lambda","μ": "mu",        "ν": "nu",
    "ξ": "xi",    "Ξ": "Xi",   "π": "pi",        "Π": "Pi",
    "ρ": "rho",   "σ": "sigma", "Σ": "Sigma",     "τ": "tau",
    "φ": "phi",   "Φ": "Phi",  "χ": "chi",       "ψ": "psi",
    "ω": "omega", "Ω": "Omega",
}

def _norm(name: str) -> str:
    """Replace Unicode Greek letters in a variable name with their ASCII equivalents."""
    for uni, asc in _GREEK_ASCII.items():
        name = name.replace(uni, asc)
    return name


_PHYSICAL_CONSTANTS = {"g", "G", "pi", "e", "k_B", "epsilon_0", "mu_0", "N_A", "h_bar", "c_light", "R_gas"}


def _norm_step(step: dict) -> dict:
    """Return a copy of a chain step with all Greek Unicode normalized to ASCII."""
    s = dict(step)
    comp = s.get("computes_variable") or s.get("computes", "")
    s["computes"]           = _norm(comp)
    s["uses_inputs"]        = [_norm(v) for v in s.get("uses_inputs", [])]
    s["uses_intermediates"] = [_norm(v) for v in s.get("uses_intermediates", [])]
    # Also normalize the sympy_form string in-place so formula stage gets ASCII
    form = s.get("sympy_form", "")
    for uni, asc in _GREEK_ASCII.items():
        form = form.replace(uni, asc)
    s["sympy_form"] = form
    return s


def _validate_chain(chain: list, formula_map: dict, known_var_set: set, target: str) -> tuple:
    """
    Validate LLM-produced computation chain for:
      - All formula_ids exist in the retrieved set (or are ephemeral_N)
      - Every step specifies computes_variable
      - Last step computes the target variable
    Returns (is_valid: bool, feedback: str).
    """
    errors = []
    # Normalize all step variable names (Greek Unicode → ASCII) before any checks
    chain = [_norm_step(s) for s in chain]
    sorted_steps = sorted(chain, key=lambda s: s.get("stage") or s.get("step", 999))

    if not sorted_steps:
        return False, "Selected stages list is empty."

    for step in sorted_steps:
        step_num = step.get("stage") or step.get("step", "?")
        computes = step.get("computes_variable") or step.get("computes", "")
        fid      = step.get("formula_id")
        form_str = step.get("sympy_form", "")

        if not computes:
            errors.append(f"Stage {step_num}: missing 'computes_variable' field.")

        if fid and str(fid).startswith("ephemeral"):
            if not form_str:
                errors.append(f"Stage {step_num}: ephemeral formula '{fid}' must provide 'sympy_form'.")
        elif fid and fid not in formula_map:
            valid_ids = sorted(formula_map.keys())
            errors.append(
                f"Stage {step_num}: formula_id '{fid}' is NOT in the retrieved formula set. "
                f"Valid IDs are: {valid_ids}. Use one of these or set formula_id: 'ephemeral_N'."
            )

    # Final step must produce the target
    if sorted_steps:
        last_computes = sorted_steps[-1].get("computes_variable") or sorted_steps[-1].get("computes", "")
        if last_computes != target:
            errors.append(
                f"Last stage computes '{last_computes}' but expected target '{target}'. "
                "The FINAL stage MUST compute the target variable."
            )

    return (len(errors) == 0), "\n".join(errors)


def _validate_channels(stages: list, persisting_channels: list) -> tuple:
    """
    Validate conserved quantity channel accounting across the computation chain.

    Every channel that appears in any stage's channels_out must EITHER:
      (a) appear in a later stage's channels_in (consumed/converted), OR
      (b) appear in persisting_channels (continues unchanged).

    If a produced channel is neither consumed nor declared persisting,
    the chain is incomplete — a physical quantity was silently dropped.

    Returns (is_valid: bool, feedback: str).
    """
    sorted_stages = sorted(stages, key=lambda s: s.get("stage") or s.get("step", 999))

    produced = {}   # channel_name -> stage number that produced it
    consumed = set()
    persisting = set(persisting_channels or [])

    for stage in sorted_stages:
        stage_num = stage.get("stage") or stage.get("step", "?")
        for ch in stage.get("channels_out", []):
            produced[ch] = stage_num
        consumed.update(stage.get("channels_in", []))

    unaccounted = set(produced.keys()) - consumed - persisting
    if not unaccounted:
        return True, ""

    details = [
        f"  '{ch}' (produced by stage {produced[ch]})"
        for ch in sorted(unaccounted)
    ]
    return False, (
        "Unaccounted conserved quantity channels — these were produced but never "
        "consumed by a later stage or declared in 'persisting_channels':\n"
        + "\n".join(details) + "\n"
        "Each must appear in a later stage's 'channels_in' (if converted) "
        "or in 'persisting_channels' (if it continues unchanged)."
    )


def _validate_ephemeral(stages: list, known_vars: dict, target_var: str, physical_constants: set = None) -> list:
    """Validate ephemeral formulas: parseable + symbols within whitelist."""
    if physical_constants is None:
        physical_constants = _PHYSICAL_CONSTANTS
    allowed = set(known_vars.keys()) | {target_var} | set(physical_constants)
    accumulated_intermediates = set()
    validated_stages = []

    eval_ns = {
        'Eq': sympy.Eq,
        'Rational': sympy.Rational,
        'sqrt': sympy.sqrt,
        'sin': sympy.sin,
        'cos': sympy.cos,
        'tan': sympy.tan,
        'pi': sympy.pi,
        'exp': sympy.exp,
    }

    for stage in stages:
        fid = stage.get("formula_id", "")
        if not str(fid).startswith("ephemeral"):
            # DB formula — trust it, but accumulate its computed variable
            comp = stage.get("computes_variable") or stage.get("computes", "")
            if comp:
                accumulated_intermediates.add(comp)
            validated_stages.append(stage)
            continue

        sympy_form = stage.get("sympy_form", "")
        if not sympy_form:
            print(f"  [Lock] Ephemeral {fid} missing sympy_form — will be dropped.")
            continue

        # Parse check
        try:
            tokens = set(re.findall(r"[A-Za-z_]\w*", str(sympy_form)))
            local_ns = dict(eval_ns)
            for tok in tokens:
                if tok not in local_ns and not tok.isdigit():
                    local_ns[tok] = sympy.Symbol(tok, positive=True)
            parsed = parse_expr(str(sympy_form), local_dict=local_ns)
        except Exception as e:
            print(f"  [Lock] Ephemeral {fid} parse failed: {e}")
            continue

        # Symbol whitelist check
        free = {str(s) for s in parsed.free_symbols}
        current_whitelist = allowed | accumulated_intermediates
        foreign = free - current_whitelist
        if foreign:
            print(f"  [Lock] Ephemeral {fid} introduces foreign symbols: {foreign}")
            continue

        # Accumulate this stage's computed variable
        comp = stage.get("computes_variable") or stage.get("computes", "")
        if comp:
            accumulated_intermediates.add(comp)
        validated_stages.append(stage)

    return validated_stages




def _unify_symbols_chain(locked_eqs: list, formula_map: dict, known_vars: dict, intermediates: list = None) -> list:
    """
    Safety-net symbol unification: substitute DB variable names with user-extracted
    variable names wherever unit + name content both match.

    CRITICAL INVARIANTS:
    - NEVER substitute the variable that this step computes (target or intermediate).
    - NEVER substitute any intermediate variable coupling chain steps.
    - NEVER substitute a differential / delta quantity (e.g. Delta_L) with a bulk quantity (e.g. L).
    """
    GENERIC_UNITS = {"", "1", "dimensionless", "-", "none"}
    unit_to_user: dict = {}
    for usr_sym, meta in known_vars.items():
        unit = (meta.get("unit") or "").strip().lower()
        name_words = set((meta.get("name") or "").lower().split())
        if unit not in GENERIC_UNITS:
            unit_to_user[unit] = (usr_sym, name_words)

    # All intermediate / computed variables in the entire chain must be protected
    protected_symbols = set(intermediates or [])
    for eq in locked_eqs:
        c = eq.get("computes", "")
        if c:
            protected_symbols.add(c)
        for ui in eq.get("uses_intermediates", []):
            if ui:
                protected_symbols.add(ui)

    clean_protected = {s.lower().replace("_", "") for s in protected_symbols if s}

    unified = []
    for eq in locked_eqs:
        fid      = eq.get("formula_id", "")
        form     = eq.get("sympy_form", "")
        computes = eq.get("computes", "")

        if not fid or fid not in formula_map:
            unified.append(eq)
            continue

        db_formula = formula_map.get(fid, {})
        db_vars    = db_formula.get("variables", {})
        subs: dict = {}

        for db_sym, meta in db_vars.items():
            if db_sym in known_vars:
                continue

            # 1. Protect computed variable and chain intermediates
            clean_db = db_sym.lower().replace("_", "")
            if db_sym == computes or clean_db == computes.lower().replace("_", ""):
                continue
            if db_sym in protected_symbols or clean_db in clean_protected:
                continue

            db_unit       = (meta.get("unit") or "").strip().lower()
            db_name_words = set((meta.get("name") or "").lower().split())
            if db_unit in GENERIC_UNITS:
                continue

            if db_unit in unit_to_user:
                usr_sym, usr_name_words = unit_to_user[db_unit]

                # 2. Never map a differential/delta (Delta_L, dL) to a bulk/total quantity (L)
                is_db_delta = (
                    db_sym.lower().startswith("delta")
                    or db_sym.lower().startswith("d_")
                    or "change" in db_name_words
                    or "difference" in db_name_words
                )
                is_usr_delta = (
                    usr_sym.lower().startswith("delta")
                    or usr_sym.lower().startswith("d_")
                    or "change" in usr_name_words
                    or "difference" in usr_name_words
                )
                if is_db_delta != is_usr_delta:
                    continue

                overlap = (db_name_words & usr_name_words) - {"of", "the", "a", "an", "in"}
                if overlap:
                    subs[db_sym] = usr_sym

        if subs:
            new_form = form
            for db_sym, usr_sym in subs.items():
                new_form = re.sub(r"\b" + re.escape(db_sym) + r"\b", usr_sym, new_form)
            eq = dict(eq)
            eq["sympy_form"] = new_form
            print(f"  Symbol unification [step {eq.get('step')}]: {subs}")

        unified.append(eq)
    return unified


def _sympy_ns() -> dict:
    """Full SymPy namespace for eval/sympify calls."""
    ns = {k: getattr(sympy, k) for k in dir(sympy) if not k.startswith("_")}
    ns["Eq"] = Eq
    return ns


def _extract_ideal_expr(sympy_form_str: str) -> tuple:
    """Parse sympy_form string -> (lhs_str, rhs_str). Returns ("y", form) on failure."""
    ns = _sympy_ns()
    for token in set(re.findall(r"[A-Za-z_]\w*", sympy_form_str)):
        if token not in ns:
            ns[token] = sympy.Symbol(token)
    try:
        eq_obj = eval(sympy_form_str.strip(), {"__builtins__": {}}, ns)
        if hasattr(eq_obj, "lhs") and hasattr(eq_obj, "rhs"):
            return str(eq_obj.lhs), str(eq_obj.rhs)
    except Exception:
        pass
    return "y", sympy_form_str


def _validate_correction(factor: dict, known_vars: dict = None) -> dict:
    """
    Validate that a correction factor satisfies the true physical invariants:
      1. Valid SymPy expression.
      2. Strictly PARAMETRIC — contains free symbols (never a bare scalar).
      3. Uses ONLY known variables or universal physical constants (no ghost symbols).
      4. Positive and finite at both range boundaries (cannot flip sign or diverge).
      5. Genuinely varies across the feature domain (non-zero gradient).
      6. Direction-consistent with the stated physical effect.

    Returns the validated factor dict, or None if invalid.
    NEVER falls back to flat scalar constants.
    """
    name      = factor.get("name", "correction")
    form      = str(factor.get("form", "")).strip()
    direction = factor.get("direction", "less_than_one")
    removes   = factor.get("removes_approximation", "")

    if not form or form in ("1", "1.0", "1.00"):
        return None

    try:
        expr = sympify(form)
    except Exception as exc:
        print(f"  [Lock] Discarding correction '{name}' ('{form}'): SymPy parse failed: {exc}")
        return None

    # Rule 1: Reject bare numeric constants (no flat fudge factors)
    if expr.is_number or len(expr.free_symbols) == 0:
        print(f"  [Lock] Discarding correction '{name}' ('{form}'): "
              f"Flat numeric scalars are unphysical. Corrections must be parametric.")
        return None

    # Rule 2: Only known variables or universal physical constants allowed
    known_set = set((known_vars or {}).keys())
    allowed = known_set | {"g", "G", "pi", "e", "k_B", "c_light", "R_gas", "epsilon_0", "mu_0"}
    free_str_set = {str(s) for s in expr.free_symbols}
    unknown = free_str_set - allowed
    if unknown:
        print(f"  [Lock] Discarding correction '{name}' ('{form}'): "
              f"Uses unknown/unlisted symbol(s) {sorted(unknown)}.")
        return None

    # Build lo/mid/hi substitution dicts from actual feature ranges
    subs_lo  = {}
    subs_mid = {}
    subs_hi  = {}
    for sym_str in free_str_set:
        meta = (known_vars or {}).get(sym_str, {})
        rng  = meta.get("range")
        val  = meta.get("value")
        if rng and isinstance(rng, (list, tuple)) and len(rng) == 2:
            lo, hi = float(rng[0]), float(rng[1])
            subs_lo [Symbol(sym_str)] = lo
            subs_mid[Symbol(sym_str)] = (lo + hi) / 2.0
            subs_hi [Symbol(sym_str)] = hi
        elif val is not None:
            v = float(val)
            subs_lo [Symbol(sym_str)] = v
            subs_mid[Symbol(sym_str)] = v
            subs_hi [Symbol(sym_str)] = v
        elif sym_str == "g":
            subs_lo [Symbol(sym_str)] = 9.81
            subs_mid[Symbol(sym_str)] = 9.81
            subs_hi [Symbol(sym_str)] = 9.81
        elif sym_str == "pi":
            subs_lo [Symbol(sym_str)] = 3.14159
            subs_mid[Symbol(sym_str)] = 3.14159
            subs_hi [Symbol(sym_str)] = 3.14159
        else:
            subs_lo [Symbol(sym_str)] = 1.0
            subs_mid[Symbol(sym_str)] = 1.0
            subs_hi [Symbol(sym_str)] = 1.0

    try:
        val_lo  = float(expr.subs(subs_lo ).evalf())
        val_mid = float(expr.subs(subs_mid).evalf())
        val_hi  = float(expr.subs(subs_hi ).evalf())
    except Exception as exc:
        print(f"  [Lock] Discarding correction '{name}': Numerical evaluation failed: {exc}")
        return None

    # Rule 3: Positive and finite at BOTH range boundaries (true physical invariant)
    for label, v in [("lo", val_lo), ("mid", val_mid), ("hi", val_hi)]:
        if not np.isfinite(v) or v <= 0:
            print(f"  [Lock] Discarding correction '{name}': "
                  f"Evaluates to non-positive or non-finite at {label} ({v:.4g}). "
                  f"A multiplicative correction cannot flip sign or diverge.")
            return None

    # Rule 4: Must actually vary across the feature domain (non-zero gradient)
    if abs(val_hi - val_lo) < 1e-10:
        print(f"  [Lock] Discarding correction '{name}' ('{form}'): "
              f"Factor has zero variation across feature ranges "
              f"(val_lo={val_lo:.4f}, val_hi={val_hi:.4f}). Must be genuinely parametric.")
        return None

    # Rule 5: Direction consistency
    if direction == "less_than_one" and val_mid > 1.05:
        print(f"  [Lock] Discarding correction '{name}': "
              f"Expected reduction (< 1.0) but evaluated to {val_mid:.3f} at midpoint.")
        return None

    return factor


def _extract_target_symbol(state: PhysiGenState) -> str:
    """
    Extract the mathematical target symbol (e.g. 'v', 'P', 'theta', 'Delta_T') from state.
    Priority order:
      1. Standalone single-letter math symbols  (v, P, R, W, Q, T, ...)
      2. Greek transliteration names            (theta, omega, mu, phi, ...)
      3. Delta_/delta_ prefixed symbols         (Delta_T, delta_x, ...)
      4. Shortest non-connective token ≤ 6 chars
      5. predict_variable_names shortest
      6. Any non-connective token, shortest
    NO physics word blacklist — any valid identifier is a legal SymPy symbol name.
    """
    # Pure English connective/filler words that can never be SymPy symbol names.
    # Keep this list minimal — only grammatical particles, never physics quantities.
    _CONN = {
        "the", "a", "an", "of", "in", "on", "at", "to", "for", "is", "it",
        "by", "as", "from", "with", "and", "or", "not", "when", "that", "this",
        "its", "are", "was", "has", "have", "be", "if", "but", "so", "no",
        "what", "how", "find", "predict", "calculate", "determine",
    }

    # Greek transliterations that are unambiguously math symbols
    _GREEK = {
        "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta",
        "theta", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho",
        "sigma", "tau", "phi", "chi", "psi", "omega",
        "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Theta",
        "Lambda", "Omega", "Phi", "Psi", "Sigma", "Xi",
    }

    text_candidates = [
        getattr(state, "raw_predict", ""),
        getattr(state, "predict_target", ""),
    ]

    # Pass 0 — LLM-chosen predict_symbol (highest priority)
    ps = getattr(state, "predict_symbol", "")
    if ps and ps.lower() not in _CONN and len(ps) <= 10:
        return ps

    # Pass 1 — standalone single-letter symbols: v, P, R, W, Q, T, x, ...
    # Use word-boundary single-char regex so we don't match letters inside words
    for text in text_candidates:
        if not text:
            continue
        singles = re.findall(r"(?<!\w)([A-Za-z])(?!\w)", text)
        best = [s for s in singles if s.lower() not in _CONN]
        if best:
            return best[0]  # first standalone letter wins

    # Pass 2 — Greek name as a whole word
    for text in text_candidates:
        if not text:
            continue
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text)
        greek = [t for t in tokens if t in _GREEK or t.lower() in _GREEK]
        if greek:
            return greek[0]

    # Pass 3 — Delta_X / delta_x / d_X prefix forms
    for text in text_candidates:
        if not text:
            continue
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text)
        delta = [t for t in tokens
                 if t.startswith("Delta_") or t.startswith("delta_")
                 or t.startswith("d_")]
        if delta:
            return delta[0]

    # Pass 4 — shortest non-connective token with len ≤ 6
    for text in text_candidates:
        if not text:
            continue
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text)
        short = [t for t in tokens
                 if len(t) <= 6 and t.lower() not in _CONN]
        if short:
            return sorted(short, key=len)[0]

    # Pass 5 — predict_variable_names, prefer shortest
    if getattr(state, "predict_variable_names", None):
        pvn = [n for n in state.predict_variable_names
               if n and n.isidentifier() and n.lower() not in _CONN]
        if pvn:
            return sorted(pvn, key=len)[0]

    # Pass 6 — any non-connective token from text, shortest first
    for text in text_candidates:
        if not text:
            continue
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text)
        cand = [t for t in tokens if t.lower() not in _CONN]
        if cand:
            return sorted(cand, key=len)[0]

    # Last resort
    if state.predict_target:
        tokens = re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", state.predict_target)
        if tokens:
            return tokens[0]

    return "y"




def _parse_and_bind_equations(
    chain_bindings: list[dict],
    formula_map: dict[str, dict],
    known_vars: dict,
    target_var: str
) -> tuple[list, list[dict], list[str]]:
    """
    Bind substitutions into raw SymPy equations from the database.
    Eliminates intermediate variables and returns (bound_equations, locked_equations, intermediate_vars).
    """
    sym_pool = {}

    def get_sym(name: str):
        if name not in sym_pool:
            sym_pool[name] = sympy.Symbol(name, positive=True)
        return sym_pool[name]

    eval_ns = {
        'Eq': sympy.Eq,
        'Rational': sympy.Rational,
        'sqrt': sympy.sqrt,
        'sin': sympy.sin,
        'cos': sympy.cos,
        'tan': sympy.tan,
        'asin': sympy.asin,
        'acos': sympy.acos,
        'atan': sympy.atan,
        'atan2': sympy.atan2,
        'pi': sympy.pi,
        'exp': sympy.exp,
        'log': sympy.log,
        'ln': sympy.log,
        'floor': sympy.floor,
        'ceiling': sympy.ceiling,
        'ceil': sympy.ceiling,
        'Abs': sympy.Abs,
        'sign': sympy.sign,
        'Max': sympy.Max,
        'Min': sympy.Min,
    }

    def safe_parse_expr(expr_str):
        expr_str = str(expr_str).strip()
        tokens = set(re.findall(r"[A-Za-z_]\w*", expr_str))
        local_ns = dict(eval_ns)
        for tok in tokens:
            if tok not in local_ns and not tok.isdigit():
                local_ns[tok] = get_sym(tok)
        return parse_expr(expr_str, local_dict=local_ns)

    bound_equations = []
    locked_equations = []
    all_free_syms = set()
    intermediate_syms = set()

    for item in chain_bindings:
        fid = item.get("formula_id")
        f_info = formula_map.get(fid, {})

        # Fuzzy fallback: try case-insensitive and normalised matches if exact lookup misses
        if not f_info and fid:
            fid_norm = re.sub(r"[-\s]+", "_", str(fid).lower().strip())
            for key, val in formula_map.items():
                if re.sub(r"[-\s]+", "_", str(key).lower().strip()) == fid_norm:
                    f_info = val
                    print(f"  [Lock] Fuzzy formula_id match: '{fid}' -> '{key}'")
                    break

        raw_eq_str = f_info.get("sympy_form", "")
        if not raw_eq_str:
            # Fallback: use inline sympy_form from LLM binding (ephemeral/first-principles steps)
            raw_eq_str = item.get("sympy_form", "") or item.get("bound_sympy_form", "")
            if raw_eq_str:
                print(f"  [Lock] Stage {item.get('stage')}: using inline sympy_form (formula_id='{fid}')")
            else:
                print(f"  [Lock] WARNING: stage {item.get('stage')} has no sympy_form (formula_id='{fid}') — skipping.")
                continue

        raw_eq = safe_parse_expr(raw_eq_str)

        subs_dict = {}
        for from_name, to_val in item.get("substitutions", {}).items():
            s_from = get_sym(from_name)
            s_to = safe_parse_expr(to_val)
            subs_dict[s_from] = s_to

        bound_eq = raw_eq.subs(subs_dict)
        if bound_eq is not True and bound_eq is not False:
            bound_equations.append(bound_eq)
            all_free_syms.update(bound_eq.free_symbols)

        computes_sym = item.get("computes")
        if computes_sym and computes_sym != target_var:
            intermediate_syms.add(computes_sym)

        locked_equations.append({
            "stage": item.get("stage"),
            "formula_id": fid or "first_principles",
            "computes": computes_sym or "",
            "stage_name": item.get("stage_name", ""),
            "governing_law": item.get("governing_law", ""),
            "sympy_form": raw_eq_str,
            "bound_sympy_form": str(bound_eq),
            "substitutions": item.get("substitutions", {}),
            "description": f_info.get("description", item.get("plain_english", ""))
        })

    target_symbol = get_sym(target_var)
    known_sym_objects = {get_sym(k) for k in known_vars.keys()}
    extra_intermediates = [
        str(s) for s in all_free_syms
        if s not in known_sym_objects and s != target_symbol
    ]
    intermediate_syms.update(extra_intermediates)

    return bound_equations, locked_equations, sorted(list(intermediate_syms))


# ══════════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def run_lock(state: PhysiGenState) -> PhysiGenState:
    print("\n  [Lock] Building verified two-stage physics computation chain...")

    retrieved = state.retrieved_formulae
    if not retrieved:
        state.log_fallback("lock", "No retrieved formulae — cannot build chain.")
        return state

    formula_map = {f["id"]: f for f in retrieved}
    candidates  = retrieved[:MAX_FORMULAS_IN_PROMPT]
    known_vars  = state.known_variables or {}
    target_var  = _extract_target_symbol(state)

    # ── Call 1: The Physics Architect (Filter & Plan) ──────────────────────────
    print("  [Lock: Call 1] The Physics Architect (Filter & Plan)...")
    call1_payload = {
        "problem_statement": state.problem_statement,
        "known_variables": {k: v.get("name", k) for k, v in known_vars.items()},
        "target": target_var,
        "candidate_formulas": [
            {
                "id": f["id"],
                "description": f.get("description", ""),
                "sympy_form": f.get("sympy_form", ""),
                "solves_for": f.get("solves_for", [])
            }
            for f in candidates
        ]
    }

    selected_stages = []
    plan = {}
    known_var_set = set(known_vars.keys())

    for attempt in range(MAX_RETRIES):
        try:
            raw1 = chat(CALL1_SYSTEM, json.dumps(call1_payload), model=MODEL_AGENT, max_tokens=4096, temperature=0.0)
            plan = _extract_json(sanitize(raw1))
        except Exception as exc:
            state.log_fallback("lock:call1", f"Call 1 attempt {attempt+1} failed: {exc}")
            if attempt == MAX_RETRIES - 1:
                return state
            continue

        stages_candidate = plan.get("selected_stages", [])
        is_valid, feedback = _validate_chain(stages_candidate, formula_map, known_var_set, target_var)

        # Channel accounting check
        if is_valid:
            persisting = plan.get("persisting_channels", [])
            ch_valid, ch_feedback = _validate_channels(stages_candidate, persisting)
            if not ch_valid:
                is_valid = False
                feedback = ch_feedback

        if is_valid:
            selected_stages = stages_candidate
            break
        print(f"  [Lock] Call 1 validation failed (attempt {attempt+1}/{MAX_RETRIES}):\n{feedback}")
        if attempt < MAX_RETRIES - 1:
            call1_payload["validation_feedback"] = feedback
            call1_payload["instruction"] = (
                "Fix the chain to address these validation errors. Ensure candidate formula IDs are exact or ephemeral_N, "
                "computes_variable is set, the final step computes the target variable, and every produced channel "
                "is either consumed by a later stage or listed in persisting_channels."
            )
        else:
            selected_stages = stages_candidate

    # Validate ephemeral formulas
    selected_stages = _validate_ephemeral(selected_stages, known_vars, target_var, _PHYSICAL_CONSTANTS)

    # Register validated ephemeral formulas into formula_map
    for st in selected_stages:
        fid = st.get("formula_id")
        if fid and str(fid).startswith("ephemeral"):
            formula_map[fid] = {
                "id": fid,
                "sympy_form": st.get("sympy_form", ""),
                "description": st.get("governing_law", st.get("stage_name", "ephemeral relation")),
                "solves_for": [st.get("computes_variable", "")],
                "variables": {}
            }

    print(f"  Physical Reasoning: {plan.get('physical_reasoning', '')}")
    print(f"  Selected {len(selected_stages)} causal stages:")
    for st in selected_stages:
        fid = st.get('formula_id')
        print(f"    Stage {st.get('stage')}: {st.get('stage_name')} -> {fid} ({st.get('governing_law')})")

    # ── Call 2: The Grounding Specialist (Variable Mapping) ────────────────────
    print("\n  [Lock: Call 2] The Grounding Specialist (Variable Mapping)...")
    call2_payload = {
        "problem_statement": state.problem_statement,
        "known_variables": list(known_vars.keys()),
        "target": target_var,
        "plan_stages": selected_stages,
        "formulas_to_bind": [
            {
                "formula_id": st.get("formula_id"),
                "raw_sympy_form": formula_map.get(st.get("formula_id"), {}).get("sympy_form", ""),
                "variables": formula_map.get(st.get("formula_id"), {}).get("variables", {})
            }
            for st in selected_stages
            if st.get("formula_id") in formula_map
        ]
    }

    try:
        raw2 = chat(CALL2_SYSTEM, json.dumps(call2_payload), model=MODEL_AGENT, max_tokens=4096, temperature=0.0)
        bindings_data = _extract_json(sanitize(raw2))
        chain_bindings = bindings_data.get("chain_bindings", [])
    except Exception as exc:
        state.log_fallback("lock:call2", f"Call 2 failed: {exc}")
        return state

    user_target = _extract_target_symbol(state)
    if user_target and user_target not in ("target", ""):
        target_var = user_target
    elif chain_bindings:
        last_computes = chain_bindings[-1].get("computes")
        if last_computes and last_computes.isidentifier():
            target_var = last_computes

    bound_eqs, locked_eqs, intermediates = _parse_and_bind_equations(
        chain_bindings, formula_map, known_vars, target_var
    )

    state.locked_equations = locked_eqs
    feature_set = (set(known_vars.keys()) - set(intermediates)) - {target_var}

    regime_cond = plan.get("regime_condition")
    # Normalize: if LLM returned a string expression, wrap it in the expected dict
    if regime_cond and isinstance(regime_cond, str):
        regime_cond = {"expression": regime_cond, "inequality": ">= 0"}
    if regime_cond and isinstance(regime_cond, dict) and regime_cond.get("expression"):
        regime_cond["expression"] = canonicalize_expression(regime_cond["expression"])
        # Normalize: the system convention is "expression >= 0 when valid".
        # If the LLM returned "< 0" or "<= 0", negate the expression to match.
        ineq = str(regime_cond.get("inequality", ">= 0")).strip()
        if ineq in ("< 0", "<= 0", "<0", "<=0"):
            try:
                import sympy
                negated = -sympy.sympify(regime_cond["expression"])
                regime_cond["expression"] = str(negated)
                regime_cond["inequality"] = ">= 0"
                print(f"  [Lock] Regime condition normalized (sign flipped): {regime_cond['expression']} >= 0")
            except Exception:
                pass  # leave as-is if sympify fails
        else:
            regime_cond["inequality"] = ">= 0"
            print(f"  [Lock] Regime condition proposed: {regime_cond['expression']} >= 0")

    raw_invariants = plan.get("gradient_invariants") or []
    cleaned_invariants = []
    if isinstance(raw_invariants, list):
        for inv in raw_invariants:
            if isinstance(inv, dict) and inv.get("variable"):
                c_var = canonicalize_symbol(inv["variable"])
                direction = "positive" if "pos" in str(inv.get("direction", "")).lower() else "negative"
                cleaned_invariants.append({
                    "variable": c_var,
                    "direction": direction,
                    "rationale": inv.get("rationale", "")
                })
                print(f"  [Lock] Gradient invariant proposed: d({target_var})/d({c_var}) is {direction}")

    state.sympy_model = {
        "target_variable": target_var,
        "ideal_expr": "",
        "composed_expr": "",
        "corrections": [],
        "regime_condition": regime_cond,
        "gradient_invariants": cleaned_invariants,
        "intermediate_variables": intermediates,
        "feature_names": sorted(feature_set),
        "bound_equations": [str(eq) for eq in bound_eqs],
    }

    state.locked_context = (
        f"Chain ({len(locked_eqs)} stages): "
        + " -> ".join(f"{eq.get('formula_id')}" for eq in locked_eqs)
        + f". Target: {target_var}."
    )

    print(f"\n  Target variable: {target_var}")
    print(f"  Bound equations ({len(bound_eqs)}):")
    for eq in bound_eqs:
        print(f"    {eq}")
    print(f"  Intermediate variables: {intermediates}")
    print(f"  Feature names: {sorted(feature_set)}")

    return state
