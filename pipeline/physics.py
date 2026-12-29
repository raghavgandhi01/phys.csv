"""
phys.csv — Stage 2: Physics Analysis

Takes the full problem context and produces structured outputs that map
directly to the formula database schema fields:

  keywords              → which phenomena to look for
  retrieval_queries     → maps to: description, keywords, subdomain (embedding search)
  domain_filter         → maps to: domain field (post-retrieval filter)
  predict_variable_names→ maps to: solves_for field (target variable matching)
  valid_approximations  → maps to: approximations field (keep formulas with these)
  invalid_approximations→ maps to: approximations field (reject formulas with these)
  equation_type_hints   → maps to: equation_type field (explicit/ode/implicit)
"""

import sys, os, json, re
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from llm_client import chat, MODEL_HEAVY
from state import PhysiGenState, sanitize


PHYSICS_SYSTEM = """\
You are a physics formula retrieval specialist for a machine learning dataset generation system.

You will receive a complete description of a physics problem including:
  - The physical scenario and what is happening
  - All known variables with their values or ranges
  - The prediction target (what the dataset should output)
  - Additional context such as wind, spin, surface type, boundary conditions, etc.

A physics formula database will be searched to find the right equations.
Each formula in the database has these fields:
  - description    : plain English description of what the formula calculates
  - keywords       : domain synonyms and related terms
  - domain         : broad category (mechanics, thermodynamics, electromagnetism, optics, waves, modern_physics)
  - subdomain      : specific subtopic (e.g. kinematics, fluid dynamics, simple harmonic motion)
  - variables      : the physical quantities involved, with their full names and units
  - solves_for     : which variables this formula can calculate
  - equation_type  : explicit (direct calculation), ode (involves rates of change), implicit (complex rearrangement)
  - approximations : conditions under which this formula is valid (e.g. "no air resistance", "ideal gas", "small angle")

Your job is to analyse the problem and produce a structured JSON output with 7 keys:

1. "phenomena"
   A list of 2 to 4 fundamental textbook physical laws or principles needed to solve this problem.
   Break multi-stage or composite processes into their constituent textbook laws:
   - For collisions into springs: momentum conservation, kinetic energy relation, spring potential energy.
   - For rolling without slipping: total kinetic energy (translational + rotational), moment of inertia of the geometry, no-slip kinematic condition (linear speed related to angular velocity).

2. "retrieval_queries"
   One search query per phenomenon. Same length as "phenomena".
   CRITICAL: Write each query matching the FORMAL TEXTBOOK DEFINITION of the underlying law
   as found in physics formula references — NOT narrative scene descriptions (NEVER mention
   ramps, inclines, carts, tracks, or narrative details unless it is a specific geometry
   like a solid sphere, cylinder, disk, or rod).
   Abstract physical law indexing guidelines (do NOT paste these verbatim — derive from the scenario):
   - State the physical law by its formal name and its mathematical relationship:
     e.g. "Work-energy theorem relating net work done on a body to the change in its kinetic energy"
     e.g. "Kinematic constraint coupling linear velocity to angular velocity for a rolling body"
     e.g. "Conservation of linear momentum applied to an isolated two-body collision"
     e.g. "Constitutive relation for potential energy stored in a deformable elastic element"
     e.g. "Ohm's law relating voltage drop across a resistive element to current and resistance"
     e.g. "Newton's law of cooling relating rate of heat loss to temperature difference"
     e.g. "Ideal gas law relating pressure, volume, temperature, and moles of an ideal gas"
   - Always write in pure natural language describing the physical relationship. No equals signs, no formula notation.
   - Match the formal vocabulary of textbook definitions, NOT narrative scene details (never mention ramps, tracks, or character names).

3. "domain_filter"
   List of database domains that the formulae for this problem must come from.
   Only use these exact values: mechanics, thermodynamics, electromagnetism, optics, waves, modern_physics
   Most problems use 1–2 domains.

4. "predict_variable_names"
   List of 2–4 possible full variable names that represent what the user wants to predict.
   These will be matched against the "solves_for" field of database formulas.
   Example: if user wants to predict horizontal distance, write ["horizontal distance", "range", "displacement"]
   Be inclusive — list the common names this variable goes by in physics.

5. "valid_approximations"
   Conditions or assumptions that ARE valid for this scenario.
   These match the "approximations" field — formulas with these assumptions are PREFERRED.
   Examples: "point mass", "constant gravity", "incompressible flow", "rigid body"

6. "invalid_approximations"
   Conditions that are EXPLICITLY NOT valid for this scenario.
   Formulas that assume these should be REJECTED or ranked lower.
   Examples: "no air resistance", "vacuum", "no damping", "frictionless", "ideal gas"
   IMPORTANT: if the miscellaneous context mentions wind, spin, friction, damping, or any real-world effect,
   list the corresponding "no X" assumption as invalid.

7. "equation_type_hints"
   For each phenomenon, what type of equation is likely needed.
   Same length as "phenomena".
   Values: "explicit", "ode", or "implicit"
   Use "ode" only if the phenomenon involves rates of change (velocity from position, decay, oscillation over time).

CRITICAL — COMPLEXITY SCOPE:
The full context will specify the COMPLEXITY LEVEL.

If the complexity level is "Foundational" (foundational / JEE Main / high school):
  - Every phenomenon must have a closed-form formula expressible as:
    target = f(features) — no numerical ODE integration, no simulation
  - Permitted: Newton's laws, kinematics, projectile motion (ideal, no drag), energy and
    momentum conservation, collisions, coefficient of restitution, SHM, basic thermodynamics
    (ideal gas, specific heat, first law), basic circuits, basic optics, Doppler effect,
    wave properties, standard electrostatics
  - NOT permitted: Magnus effect, aerodynamic lift, Navier-Stokes, boundary layer,
    relativity, quantum mechanics, any university-level derivation

  CRITICAL — VELOCITY-DEPENDENT FORCES AND TRAJECTORY:
  If a force depends on velocity (drag, magnetic Lorentz, viscous damping) AND the target
  is a trajectory outcome (distance, range, time of flight, landing point), the equations
  of motion are differential equations. There is NO closed-form algebraic solution.
  You MUST label such phenomena as equation_type "ode".
  
  The ONLY permitted use of drag at Foundational level is computing the drag FORCE MAGNITUDE
  at a known velocity (F = ½ρCdAv²) — NOT computing where a dragged projectile lands.

  DECISION TEST for each phenomenon:
    "Can the target variable be written as an explicit algebraic expression of the input
     variables WITHOUT integrating a differential equation over time?"
    If YES → equation_type "explicit"
    If NO  → equation_type "ode"

Output ONLY valid JSON with exactly these 7 keys. No explanation, no markdown fences.\
"""


def _extract_json(raw: str) -> dict:
    """
    Robust JSON extractor. Handles:
      - Clean JSON
      - JSON wrapped in ```json ... ``` fences
      - JSON buried inside explanatory text (finds first { ... } block)
    Raises ValueError on failure.
    """
    # 1. Strip markdown fences
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).replace("```", "").strip()
    # 2. Try direct parse first (fastest path)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # 3. Find the first { ... } block (handles text before/after JSON)
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not extract valid JSON from LLM output. Raw:\n{raw[:500]}")


def run_physics(state: PhysiGenState) -> PhysiGenState:
    """
    Analyses the problem and fills physics-stage fields in state:
      keywords, retrieval_queries, domain_filter, predict_variable_names,
      valid_approximations, invalid_approximations, equation_type_hints
    """
    print("\n  [Physics] Analysing problem...")

    context = state.full_context()
    if not context.strip():
        state.log_fallback("physics", "full_context() is empty — cannot analyse.")
        return state

    last_err = ""
    for attempt in range(1, 3):
        user_prompt = context
        if last_err:
            user_prompt += (
                f"\n\nERROR IN PREVIOUS ATTEMPT — FIX THIS:\n{last_err}\n"
                "Ensure 'phenomena', 'retrieval_queries', and 'equation_type_hints' "
                "have EXACTLY the same number of elements."
            )
        try:
            raw = chat(
                system=PHYSICS_SYSTEM,
                user=user_prompt,
                model=MODEL_HEAVY,
                max_tokens=3000,
                temperature=0.0,
            )
            parsed = _extract_json(raw)

            phenomena  = parsed.get("phenomena", [])
            queries    = parsed.get("retrieval_queries", [])
            type_hints = parsed.get("equation_type_hints", [])

            if not (len(phenomena) == len(queries) == len(type_hints)):
                raise ValueError(
                    f"Length mismatch — phenomena:{len(phenomena)}, "
                    f"queries:{len(queries)}, type_hints:{len(type_hints)}. "
                    "These three lists MUST have identical length."
                )

            state.phenomena              = [sanitize(p) for p in phenomena]
            state.retrieval_queries      = [sanitize(q) for q in queries]
            state.equation_type_hints    = [sanitize(t) for t in type_hints]
            state.domain_filter          = [sanitize(d) for d in parsed.get("domain_filter", [])]
            state.predict_variable_names = [sanitize(n) for n in parsed.get("predict_variable_names", [])]
            state.valid_approximations   = [sanitize(a) for a in parsed.get("valid_approximations", [])]
            state.invalid_approximations = [sanitize(a) for a in parsed.get("invalid_approximations", [])]

            # Display
            print(f"\n  Phenomena identified ({len(state.phenomena)}):")
            for i, (ph, eq_type, rq) in enumerate(
                zip(state.phenomena, state.equation_type_hints, state.retrieval_queries), 1
            ):
                print(f"    {i}. [{eq_type}] {ph}")
                print(f"       Query: {rq[:110]}{'...' if len(rq) > 110 else ''}")

            print(f"\n  Domain filter      : {state.domain_filter}")
            print(f"  Predict var names  : {state.predict_variable_names}")
            print(f"  Valid approx       : {state.valid_approximations}")
            print(f"  Invalid approx     : {state.invalid_approximations}")
            break

        except json.JSONDecodeError as e:
            last_err = f"JSON parse failed: {e}"
            if attempt == 2:
                state.log_fallback("physics", f"Physics failed after 2 attempts: {last_err}")
                if 'raw' in locals():
                    state.fallback_log.append(f"[physics:raw] {raw[:800]}")
        except ValueError as e:
            last_err = str(e)
            if attempt == 2:
                state.log_fallback("physics", f"Physics failed after 2 attempts: {last_err}")
        except Exception as e:
            last_err = f"Unexpected error: {e}"
            if attempt == 2:
                state.log_fallback("physics", f"Physics failed after 2 attempts: {last_err}")

    return state
