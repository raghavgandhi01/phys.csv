"""
PhysiGen — Stage 1: Conversation
Collects user inputs, runs optional enhancer, extracts structured variables,
and synthesizes a rich problem statement into state.

LLM calls in this stage:
  1. Enhancer      — expands vague idea into full technical scenario (MODEL_HEAVY)
  2. Refiner       — applies user corrections to enhanced text (MODEL_HEAVY)
  3. Extractor     — parses inputs into structured known_variables + miscellaneous (MODEL_HEAVY)
  4. Synthesizer   — produces clean problem_statement sentence (MODEL_LIGHT)
"""

import sys, os, json, re
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from llm_client import chat, MODEL_LIGHT, MODEL_HEAVY
from state import PhysiGenState, sanitize, canonicalize_symbol, canonicalize_variables_dict, GREEK_TO_ASCII


# ══════════════════════════════════════════════════════════════════════════════
# PROMPTS — every prompt is specific, structured, and tells the model exactly
# what context it has and what to do with it.
# ══════════════════════════════════════════════════════════════════════════════

ENHANCER_SYSTEM = """\
You are a physics dataset design consultant.

A user wants to build a machine learning dataset based on a physical scenario.
They have given you a brief or partially described idea. Your job is to expand it
into a complete, technically rich scenario description.

COMPLEXITY LEVEL: {level}
{level_instruction}

You MUST output EXACTLY two sections separated by "---" on its own line:

SECTION 1 — FORMULA DERIVATION (required, will be stripped before use):
  Write 2-4 sentences:
  1. State the closed-form formula that computes the target from inputs.
  2. List every variable that formula requires, by symbol and name.
  3. Flag any variable that the user did NOT mention but the formula needs.
     These MUST be added to the scenario with realistic values or ranges.

  Completeness patterns:
  - COUNT targets ("how many X") → formula always has a log or sum with a THRESHOLD
    that defines "when to stop counting." The threshold is a required variable.
  - Energy problems with loss → every loss channel needs a parameter (e, mu, zeta, etc.)
  - Geometry → every relevant dimension (length, angle, radius, gap, etc.)
  - Ratio-driven answers → BOTH quantities in the ratio must be separate variables.

  Feature relevance: only include variables that appear in the formula.
  Aim for 3–7 features, each with a clear causal effect on the target.

---

SECTION 2 — SCENARIO PARAGRAPH:
  One rich flowing paragraph covering:
  1. The full physical event (what is happening, what system, what conditions)
  2. Every variable from Section 1 — with realistic, domain-specific typical ranges or values
  3. The prediction target, stated precisely and unambiguously
     If discrete (a count, an integer), say so explicitly.

  Rules:
  - If the user gave specific values or ranges, preserve them exactly
  - If the user was vague, infer physically realistic values from domain knowledge
  - No bullet points, no LaTeX, no headers — just the paragraph
  - Do not be generic — every sentence must be specific to this exact scenario
  - Do not open with generic phrases like "is modeled as", "is described as" etc.\
"""

REFINER_SYSTEM = """\
You are a physics dataset design consultant.

The user has reviewed an expanded scenario description and wants specific changes.
Revise the description based on their feedback.

Rules:
  - Apply the user's corrections precisely and completely
  - Preserve all accurate physics details from the previous version that the user did not ask to change
  - Write as one rich flowing paragraph — no bullet points, no LaTeX, no headers
  - Output only the revised description, nothing else\
"""

EXTRACTOR_SYSTEM = """\
You are a physics variable extraction engine for a dataset generation system.

You will receive a user's description of a physics scenario: scenario, known variables, and prediction target.
Extract all information into this exact JSON structure:

{
  "known_variables": {
    "<symbol>": {
      "name": "<full descriptive variable name>",
      "unit": "<SI unit — use SI where possible>",
      "value": <number or null if a range is given>,
      "range": [<min>, <max>] or null if an exact value is given
    }
  },
  "predict_target": "<concise phrase describing what the dataset should predict>",
  "predict_symbol": "<single short math symbol for the target variable, e.g. v, R, d, T, P, x, omega — must be a valid SymPy identifier and must NOT collide with any known_variables symbol>",
  "miscellaneous": {
    "<factor_name>": "<description including any values the user mentioned>"
  }
}

Field rules:
  known_variables  : physically measurable quantities with units (mass, angle, velocity, time, etc.)
                     Use the most natural symbol (m, v, theta, t, etc.)
                     Convert non-SI values to SI but note the original in the name field

  For each variable, determine which of these three cases applies:
    CASE A — User gave an exact value (e.g. "g = 9.81 m/s²", "c = 3e8 m/s"):
              set value=<number>, range=null
    CASE B — User gave an explicit range (e.g. "m = 1–5 kg", "theta = 30°–60°"):
              set value=null, range=[min, max] (converted to SI)
    CASE C — User gave NO numerical information (e.g. just "mass m", "angle theta"):
              CRITICAL: You MUST infer a physically realistic [min, max] range.
              Reason from the specific scenario, scale, and domain:
                - What physical scale makes sense? (lab bench, field experiment, industrial?)
                - What values would cause mathematical singularities or physically impossible motion?
                  (e.g. incline angle θ: avoid 0 and π/2 where cot(θ)→∞; use something like [0.1, 1.2] rad)
                - What real-world materials, surfaces, or equipment constrain the value?
                  (e.g. kinetic friction μ is typically 0.05–0.8 for common surfaces)
              Set value=null, range=[physically_valid_min, physically_valid_max].
              NEVER set range: null for a continuous input variable in Case C.

  predict_target   : single short phrase — the dependent variable the dataset predicts
  miscellaneous    : everything else that affects the physics but is not a directly measured variable
                     Examples: wind direction, surface type, spin type, boundary geometry,
                     atmospheric conditions, material properties described qualitatively
                     CRITICAL RULE — MOTION DIRECTION: whenever the scenario involves friction,
                     drag, air resistance, or any dissipative/directional force, you MUST include
                     a "motion_direction" key in miscellaneous. Its value must be a concise phrase
                     describing which direction the object is moving at the moment of interest.
                     Examples: "block sliding DOWN the incline", "projectile moving upward",
                     "car decelerating while moving forward", "pendulum swinging toward equilibrium".
                     This is critical: friction direction (sign) is physically underdetermined
                     without knowing the direction of motion. If the user did not specify, infer
                     the most physically typical case (e.g. block sliding down under gravity).

    CASE D — Symbol is a universal physical constant in this scenario context:
              If a symbol unambiguously refers to a fundamental constant of nature
              (not a material property, not a scenario parameter), set value=<exact SI value>, range=null.
              These are NEVER sampled as random inputs.
              CRITICAL — use the scenario context to determine what a symbol means:
                - "g" in a mechanics/gravity problem = 9.81 m/s² (gravitational acceleration). CONSTANT.
                - "c" in an electromagnetism/optics problem = 3e8 m/s (speed of light). CONSTANT.
                - "c" in a thermodynamics problem = specific heat capacity. NOT a constant — use Case B or C.
                - "k" in a thermodynamics problem = Boltzmann constant = 1.381e-23 J/K. CONSTANT.
                - "k" in a mechanics problem = spring constant. NOT a constant — use Case B or C.
                - "G" alone = gravitational constant = 6.674e-11. CONSTANT.
                - "mu" = friction coefficient or permeability — always scenario-specific. NOT a constant.
              Rule: if the symbol's value depends on the material, object, or experiment, it is NOT a constant.
              If it is a fixed property of the universe with the same value in every experiment, it IS.

Output only valid JSON. No explanation, no markdown code fences, no extra text.\
"""

SYNTHESIZER_SYSTEM = """\
You are a problem statement writer for physics-based machine learning dataset generation.

You will receive the full structured context of a user's physics problem:
  - Known variables with values or ranges
  - The prediction target
  - Additional physics context (miscellaneous factors)
  - The user's original scenario description
  - COMPLEXITY LEVEL — respect this level in the language and concepts you mention

Your job: write ONE precise, self-contained problem statement paragraph (2–4 sentences).

Rules:
  - Include ALL known variable values/ranges with their units — do not omit any
  - Mention all miscellaneous physics context (wind, spin, elevation, etc.)
  - State the prediction target clearly at the end
  - Plain English only — no LaTeX, no symbols, no bullet points
  - Do not invent values or assumptions the user did not provide
  - This statement will drive every subsequent stage of a physics pipeline — be complete\
"""


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def ask(prompt: str) -> str:
    print(f"\n{prompt}")
    return input(">>> ").strip()


def _extract_json(raw: str) -> dict:
    """
    Parse JSON from LLM output. Robust extraction:
    1. Strips ```json ... ``` fences.
    2. Transliterates Greek symbols to canonical ASCII.
    3. Tries direct json.loads.
    4. Falls back to regex search for first { ... } block.
    Raises ValueError on failure.
    """
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()
    for g, a in GREEK_TO_ASCII.items():
        cleaned = cleaned.replace(g, a)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    raise ValueError(f"No valid JSON found in LLM output:\n{raw[:300]}")


# ══════════════════════════════════════════════════════════════════════════════
# STAGE FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def _make_level_instruction(level: str) -> str:
    # "foundational" and "jee_main" and "high_school" all map to foundational scope
    if level in ("foundational", "high_school", "jee_main"):
        return (
            "Restrict the scenario strictly to foundational physics concepts that have "
            "closed-form algebraic solutions — Newton's laws, kinematics, projectile motion "
            "(ideal, no air resistance), energy and momentum conservation, collisions "
            "(elastic/inelastic, coefficient of restitution), rolling motion, "
            "simple harmonic motion, basic thermodynamics (ideal gas, specific heat), "
            "basic circuits, basic optics, Doppler effect, wave properties, standard electrostatics. "
            "Do NOT add velocity-dependent forces (air drag, viscous damping, magnetic Lorentz) "
            "to trajectory or distance problems — these create differential equations with no "
            "closed-form solution. Do NOT include Magnus effect, lift coefficients, "
            "humidity-dependent air density, seam/swing aerodynamics, boundary layer theory, "
            "relativity, or any graduate-level physics. "
            "If the user mentions air resistance for a trajectory problem, IGNORE it — "
            "model the trajectory as ideal projectile motion under gravity only."
        )
    # "advanced" — future use
    return (
        "This is an advanced scenario. You may include any physically valid concept including "
        "aerodynamics (drag, Magnus effect, Bernoulli), fluid mechanics, thermodynamics beyond "
        "ideal gas, and other university-level physics. Be as technically complete as the scenario demands."
    )


def run_enhancer(level: str) -> str:
    """
    Optional pre-step: user types a rough idea, LLM expands it into a
    technically rich scenario within the chosen complexity level.
    Returns final enhanced text (empty string if user skipped).
    """
    print("\n" + "─" * 54)
    print("  ✦  Idea Enhancer  (optional)")
    print("─" * 54)
    print("  Have a rough idea? Type it and we'll expand it into a")
    print("  detailed physics scenario you can review and adjust.")
    print("  Press Enter with no input to skip.\n")

    raw_idea = input(">>> ").strip()
    if not raw_idea:
        return ""

    level_instruction = _make_level_instruction(level)
    system = ENHANCER_SYSTEM.format(level=level.replace("_", " ").title(), level_instruction=level_instruction)

    print("\n  Expanding your idea...")
    enhanced = sanitize(chat(
        system=system,
        user=raw_idea,
        model=MODEL_HEAVY,
        max_tokens=2000,
        temperature=0.0,
    ))

    # Strip Section 1 (formula derivation), keep only the scenario paragraph
    if "---" in enhanced:
        parts = enhanced.split("---", 1)
        formula_check = parts[0].strip()
        scenario = parts[1].strip()
        # Remove "SECTION 2" header if present
        for prefix in ("SECTION 2", "SCENARIO PARAGRAPH:", "SECTION 2 — SCENARIO PARAGRAPH:"):
            if scenario.upper().startswith(prefix.upper()):
                scenario = scenario[len(prefix):].strip().lstrip(":").lstrip("—").strip()
        print(f"  [Enhancer] Formula check: {formula_check[:200]}...")
        enhanced = scenario
    else:
        print("  [Enhancer] Warning: no '---' separator found, using full output")

    while True:
        print("\n" + "─" * 54)
        print("  Expanded Scenario:\n")
        import textwrap
        for line in textwrap.wrap(enhanced, width=70):
            print(f"  {line}")
        print("\n" + "─" * 54)
        print("  Press Enter to use this as a reference and continue.")
        print("  Or type what you'd like changed:\n")
        feedback = input(">>> ").strip()

        if not feedback:
            return enhanced

        print("\n  Refining...")
        enhanced = sanitize(chat(
            system=REFINER_SYSTEM,
            user=(
                f"Complexity level: {level.replace('_', ' ').title()}\n"
                f"Scope restriction: {level_instruction}\n\n"
                f"Previous description:\n{enhanced}\n\n"
                f"User's requested changes: {feedback}"
            ),
            model=MODEL_HEAVY,
            max_tokens=2000,
            temperature=0.0,
        ))


def extract_structured(scenario: str, known: str, predict: str) -> dict:
    """
    Call LLM to parse user inputs into structured known_variables,
    predict_target, and miscellaneous dict.
    Retries once on parse failure or missing known_variables.
    Returns parsed dict or raises ValueError.
    """
    user_msg = (
        f"Scenario: {scenario}\n"
        f"Known variables: {known}\n"
        f"Prediction target: {predict}"
    )
    last_err = ""
    for attempt in range(1, 3):
        prompt = user_msg
        if last_err:
            prompt += f"\n\nPREVIOUS ATTEMPT FAILED: {last_err}\nReturn only valid JSON with key 'known_variables'."
        try:
            raw    = chat(system=EXTRACTOR_SYSTEM, user=prompt,
                          model=MODEL_HEAVY, max_tokens=3000, temperature=0.0)
            parsed = _extract_json(raw)
            if "known_variables" in parsed:
                parsed["known_variables"] = canonicalize_variables_dict(parsed["known_variables"])
                return parsed
            last_err = f"Response missing 'known_variables'. Keys found: {list(parsed.keys())}"
        except Exception as e:
            last_err = str(e)
            if attempt == 2:
                raise ValueError(f"Extraction failed after 2 attempts: {last_err}")
    raise ValueError(f"Extraction failed to return structured data: {last_err}")


def synthesize_problem_statement(state: PhysiGenState) -> str:
    """
    Uses state.full_context() — the complete structured picture —
    to produce a rich, complete problem statement paragraph.
    """
    return sanitize(chat(
        system=SYNTHESIZER_SYSTEM,
        user=state.full_context(),
        model=MODEL_HEAVY,
        max_tokens=2000,
        temperature=0.0,
    ))


# ══════════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def run_conversation(state: PhysiGenState) -> PhysiGenState:
    """
    Full conversation flow:
      0. Optional idea enhancer
      1–4. Structured 4-question input
      5. Structured variable extraction → known_variables, miscellaneous, predict_target
      6. Problem statement synthesis using full context
    """
    print("\n" + "═" * 54)
    print("  PhysiGen — Problem Setup")
    print("═" * 54)

    # complexity_level defaults to "foundational" in state — selection added later when DB is ready

    # ── Step 1: Enhancer (optional, scope-aware) ───────────────────────────────
    enhanced = run_enhancer(state.complexity_level)
    state.raw_enhanced = enhanced
    if enhanced:
        print("\n  ↑ Use this as a reference while answering below.")

    # ── Steps 1–4: Structured inputs ──────────────────────────────────────────
    print("\n" + "─" * 54)
    print("  Describe your dataset problem:")
    print("─" * 54)

    _is_interactive = sys.stdin.isatty()  # False when stdin is piped

    def flush_stdin():
        """Discard buffered keyboard input — ONLY in interactive (tty) mode.
        In piped mode msvcrt.kbhit() returns True for piped data and getch()
        would eat the next question's answer from the pipe buffer."""
        if not _is_interactive:
            return
        try:
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getch()
        except Exception:
            pass

    def ask_multiline(prompt: str) -> str:
        """Accepts pasted or typed multi-line input. Press Enter twice to finish."""
        print(f"\n{prompt}")
        print("  (Paste or type — press Enter twice when done)\n")
        lines = []
        while True:
            try:
                line = input("    ")
            except EOFError:
                break
            lines.append(line)
            if len(lines) >= 2 and lines[-1] == "" and lines[-2] == "":
                break
        return " ".join(l for l in lines if l.strip())

    state.raw_scenario = ask_multiline("[1/4] Describe the physical scenario (what is happening?):")
    flush_stdin()
    state.raw_known    = ask_multiline("[2/4] What do you know? List variables and values:")
    flush_stdin()
    state.raw_predict  = ask_multiline("[3/4] What do you want to predict or find?:")
    flush_stdin()

    while True:
        raw_n = ask("[4/4] How many dataset examples to generate? (e.g. 500, 1000, 5000):")
        try:
            n = int(raw_n)
            if n > 0:
                state.num_samples = n
                break
            print("  Please enter a number greater than 0.")
        except ValueError:
            print("  Please enter a valid integer.")

    # ── Step 5: Structured extraction ─────────────────────────────────────────
    print("\n  Extracting variables and context...")
    try:
        extracted = extract_structured(
            state.raw_scenario, state.raw_known, state.raw_predict
        )
        state.known_variables = canonicalize_variables_dict(extracted.get("known_variables", {}))
        state.predict_target  = sanitize(extracted.get("predict_target", state.raw_predict))
        state.predict_symbol  = canonicalize_symbol(extracted.get("predict_symbol", ""))
        state.miscellaneous   = extracted.get("miscellaneous", {})
    except Exception as e:
        state.log_fallback("conversation:extractor", f"Structured extraction failed: {e}")
        state.predict_target = state.raw_predict

    # ── Step 6: Problem statement synthesis ───────────────────────────────────
    print("  Generating problem statement...")
    try:
        state.problem_statement = synthesize_problem_statement(state)
    except Exception as e:
        state.log_fallback("conversation:synthesizer", f"Problem statement synthesis failed: {e}")

    # Fallback: build a plain statement from raw answers if synthesis gave nothing
    if not state.problem_statement.strip():
        parts = [p for p in [state.raw_scenario, state.raw_known, state.raw_predict] if p.strip()]
        state.problem_statement = " ".join(parts) if parts else (
            f"Predict {state.predict_target} given known variables: "
            f"{', '.join(state.known_variables.keys())}."
        )


    # ── Display ───────────────────────────────────────────────────────────────
    print("\n" + "═" * 54)
    print("  Problem Statement:\n")
    print(f"  {state.problem_statement}")
    if state.known_variables:
        print(f"\n  Variables extracted : {list(state.known_variables.keys())}")
    if state.miscellaneous:
        print(f"  Additional context  : {list(state.miscellaneous.keys())}")
    print("═" * 54)

    return state


# ══════════════════════════════════════════════════════════════════════════════
# NON-INTERACTIVE ENTRY POINT (Web API / programmatic use)
# ══════════════════════════════════════════════════════════════════════════════

def run_conversation_from_inputs(
    state: "PhysiGenState",
    scenario: str,
    known: str,
    predict: str,
    samples: int = 1000,
) -> "PhysiGenState":
    """
    Non-interactive version of run_conversation for the web API.
    Accepts pre-collected inputs and runs LLM extraction + problem statement
    synthesis without any input() calls.
    """
    state.raw_scenario = scenario.strip()
    state.raw_known    = known.strip()
    state.raw_predict  = predict.strip()
    state.num_samples  = max(10, int(samples))

    # ── Structured extraction ──────────────────────────────────────────────────
    print("\n  [Conversation/API] Extracting variables and context...")
    try:
        extracted = extract_structured(state.raw_scenario, state.raw_known, state.raw_predict)
        state.known_variables = canonicalize_variables_dict(extracted.get("known_variables", {}))
        state.predict_target  = sanitize(extracted.get("predict_target", state.raw_predict))
        state.predict_symbol  = canonicalize_symbol(extracted.get("predict_symbol", ""))
        state.miscellaneous   = extracted.get("miscellaneous", {})
    except Exception as e:
        state.log_fallback("conversation:extractor", f"Extraction failed: {e}")
        state.predict_target = state.raw_predict

    # ── Problem statement synthesis ────────────────────────────────────────────
    print("  [Conversation/API] Generating problem statement...")
    try:
        state.problem_statement = synthesize_problem_statement(state)
    except Exception as e:
        state.log_fallback("conversation:synthesizer", f"Synthesis failed: {e}")

    if not state.problem_statement.strip():
        parts = [p for p in [state.raw_scenario, state.raw_known, state.raw_predict] if p.strip()]
        state.problem_statement = " ".join(parts) if parts else (
            f"Predict {state.predict_target} given: "
            f"{', '.join(state.known_variables.keys()) or 'unknown variables'}."
        )

    print(f"  problem_statement : {state.problem_statement[:80]}...")
    print(f"  known_variables   : {list(state.known_variables.keys())}")
    print(f"  predict_target    : {state.predict_target}")
    return state
