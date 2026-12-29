# Architecture Decision Record: Knowledge Placement in PhysiGen

- **Status:** Accepted (documents the architecture implemented in this repository)
- **Scope:** Active v2 pipeline (`pipeline/`, `db/`, `state.py`, `llm_client.py`, `backend/api/routes.py`)
- **Date:** 2026-12-22

---

## Context

PhysiGen generates physics-grounded ML datasets from natural-language scenarios (Class 11–12 / JEE Main scope, `state.py:299-305`). Generating a trustworthy dataset requires four fundamentally different kinds of knowledge:

1. **Curated physics laws and applicability metadata** (equations, units, valid approximations, ODE vs. explicit classification).
2. **Narrative understanding and multi-step planning** (parsing messy user descriptions, writing search queries, planning equation chains, catching semantic mismatches).
3. **Exact algebraic manipulation and numerical guarantees** (symbol normalization, equation solving, unit-domain bounds, partial-derivative sign checks).
4. **Runtime control guards** (scope limits, retries, halt conditions).

Storing all four in a single layer (for example, prompting an LLM to invent formulas and simulate rows directly, or hardcoding hundreds of physics equations in Python branches) fails in predictable ways: LLM-only pipelines hallucinate algebra and units; hardcoded pipelines cannot generalize to free-form problem descriptions.

---

## Decision

PhysiGen splits knowledge across **three distinct layers**, each owning the facts best suited to its failure profile:

### 1. Structured Formula Database + FAISS RAG Index
**Where it lives:**
- Source catalog built via [`db/build_index.py`](../db/build_index.py) (reads `db/formulae_meta.json` at `db/build_index.py:25-26`, outputs `db/formulae.index` at `db/build_index.py:27`, and skips rewriting metadata when input == output at `db/build_index.py:129-136`).
- Runtime retrieval in [`pipeline/retrieve.py`](../pipeline/retrieve.py).

**What lives here:**
- **909** curated formula entries (`db/formulae_meta.json`), distributed across 7 domains:
  - `mechanics`: 398
  - `electromagnetism`: 216
  - `optics`: 121
  - `thermodynamics`: 74
  - `modern_physics`: 66
  - `waves`: 32
  - `mathematics`: 2
- **11 structured fields per entry**: `id`, `formula_latex`, `description`, `keywords`, `domain`, `subdomain`, `variables`, `sympy_form`, `solves_for`, `equation_type` (`explicit`: 887, `ode`: 22), and `approximations` (non-empty on 805 of 909 entries).
- **Natural-language-only embeddings**: `build_embedding_text()` (`db/build_index.py:41-85`) intentionally excludes LaTeX/math symbols and filters formula-like keywords (`is_formula_keyword()`, `db/build_index.py:36-38`). Approximations are phrased as sentences (`"This formula assumes: ..."`, `db/build_index.py:64-68`) so incompatible assumptions naturally push irrelevant formulas away in embedding space.
- **Dense cosine search + metadata reranking**:
  - Embedding model: `BAAI/bge-large-en-v1.5` (`db/build_index.py:30`, `pipeline/retrieve.py:38`), normalized vectors with `faiss.IndexFlatIP` (`db/build_index.py:114-121`).
  - Query-side BGE instruction prefix `BGE_QUERY_PREFIX` (`pipeline/retrieve.py:42`, applied at `pipeline/retrieve.py:161`).
  - Search parameters (`pipeline/retrieve.py:45-53`): `TOP_K_PER_QUERY = 6`, `MAX_FINAL = 15`, `MIN_SCORE = 0.20`.
  - Soft metadata scoring (`_score_formula()`, `pipeline/retrieve.py:107-137`): `BOOST_SOLVES_FOR = 0.20`, `BOOST_EQ_TYPE = 0.08`, and `PENALTY_INVALID = -0.20`. Invalid approximations **down-rank rather than hard-reject**, leaving final rejection to the Lock stage (`pipeline/retrieve.py:52-53`).
  - `domain_filter` narrows candidates but falls back to the unfiltered union if filtering eliminates everything (`pipeline/retrieve.py:191-198`).

**Why here:** Textbook laws and their approximation tags change rarely, can be audited offline, and should be retrieved by exact ID rather than regenerated from LLM weights on every request.

---

### 2. Deterministic Symbolic Code, Constants, and Bounds
**Where it lives:**
- [`state.py`](../state.py) (symbol normalization & unit-domain classification)
- [`pipeline/lock.py`](../pipeline/lock.py) (structural, channel, and ephemeral-formula validation)
- [`pipeline/formula.py`](../pipeline/formula.py) (SymPy parsing, solving, constants, composition, lambdification)
- [`pipeline/validate.py`](../pipeline/validate.py) (domain checks, symbolic gradient verification, ML diagnostics)

**What lives here:**
- **Symbol canonicalization**: `GREEK_TO_ASCII` (`state.py:15-40`), `canonicalize_symbol()` (`state.py:43-58`), `canonicalize_expression()` (`state.py:61-71`), and `canonicalize_variables_dict()` (`state.py:74-101`) prevent Unicode/LaTeX symbol splitting (e.g., `θ` vs. `theta`).
- **Unit-based physical domain bounds**: `classify_unit_domain()` (`state.py:104-149`) maps units (`deg`, `rad`, `K`, `%`/fraction, general) to `default_range` and `hard_bounds` with no variable-name keyword heuristics. Used both as fallback ranges (`pipeline/formula.py:609-625`) and for target admissibility verification (`pipeline/validate.py:346-372`).
- **9 numerical SI constants** (`_PHYSICAL_CONSTANTS` in `pipeline/formula.py:45-55`): `g`, `G`, `k_B`, `N_A`, `h_bar`, `epsilon_0`, `mu_0`, `c_light`, `R_gas`. (Note: `pipeline/lock.py:383` maintains a separate 11-symbol whitelist set adding `pi` and `e` for ephemeral-formula checking.)
- **Chain and ephemeral guardrails** in `pipeline/lock.py`:
  - `_validate_chain()` (`pipeline/lock.py:401-445`): checks `computes_variable` presence, DB ID existence (or `ephemeral_N` with `sympy_form`), and target-stage termination.
  - `_validate_channels()` (`pipeline/lock.py:448-487`): verifies every produced conserved-quantity channel is either consumed by a later stage or listed in `persisting_channels`.
  - `_validate_ephemeral()` (`pipeline/lock.py:490-550`): parses ephemeral `sympy_form` with SymPy and rejects symbols outside `known_vars | {target_var} | _PHYSICAL_CONSTANTS | accumulated_intermediates`.
- **Safe symbolic execution & solving** in `pipeline/formula.py`:
  - `_SYMPY_SAFE` allowlist (`pipeline/formula.py:26-38`).
  - `_select_physical_solution()` (`pipeline/formula.py:70-111`): drops complex roots and prefers non-negative real branches for non-negative physical quantities.
  - `_solve_simultaneous_system()` (`pipeline/formula.py:142-221`+) and `_solve_chain_sequential()` tail (`pipeline/formula.py:340-390`), including the Zero-Ghost invariant (`pipeline/formula.py:363-388`) rejecting unresolved intermediate symbols.
  - Parametric-only correction gate (`pipeline/formula.py:553-572`): rejects flat scalar multiplicative corrections.
- **Symbolic calculus checks** in `pipeline/validate.py`:
  - Computes exact partial derivatives `sp.diff(sym_expr, ns_syms[var])` (`pipeline/validate.py:410`), lambdifies them (`pipeline/validate.py:412`), and verifies gradient sign consistency at 5 interior test points (`pipeline/validate.py:415-441`).
  - RF R² is explicitly kept diagnostic rather than gating `level3_passed` (`pipeline/validate.py:379, 387-391`), though stale wording remains in `tier_desc` (`pipeline/validate.py:454, 460`).
- **Scope halt guards** in `backend/api/routes.py`:
  - Halts on `ode` hints before retrieval (`backend/api/routes.py:85-105`), empty `locked_equations` (`backend/api/routes.py:127-132`), missing `composed_expr`/`_compute_fn` (`backend/api/routes.py:148-157`), failed Review Gate (`backend/api/routes.py:196-207`), and empty generated CSV (`backend/api/routes.py:217-223`).

**Why here:** Algebra, symbol hygiene, constant values, and derivative signs have exact right answers; delegating them to an LLM adds cost, variance, and silent numerical corruption.

---

### 3. LLM Prompts (Reasoning, Grounding, and Semantic Sanity Checks)
**Where it lives:**
- Client & model tiers in [`llm_client.py`](../llm_client.py): `MODEL_HEAVY = "openai/gpt-oss-120b"` (`llm_client.py:12`) and `MODEL_AGENT = "qwen/qwen3.8-27b"` (`llm_client.py:13`), called via Groq's OpenAI-compatible API (`llm_client.py:23-34`) with `temperature=0.0` defaults in pipeline stages.
- Stage prompts in `pipeline/physics.py`, `pipeline/lock.py`, `pipeline/formula.py`, and `pipeline/review.py` (plus narrative extraction in `pipeline/conversation.py`).

**What lives here:**
- **Physics decomposition & multi-query formulation** (`PHYSICS_SYSTEM`, `pipeline/physics.py:23-127`): maps free-form scenarios into 7 schema-aligned keys (`phenomena`, `retrieval_queries`, `domain_filter`, `predict_variable_names`, `valid_approximations`, `invalid_approximations`, `equation_type_hints`). Queries are explicitly phrased as textbook law definitions without narrative fluff (`pipeline/physics.py:51-67`). Retries once on JSON/length mismatch (`pipeline/physics.py:169-196`).
- **Lock chain planning & symbol grounding** (`pipeline/lock.py`):
  - `CALL1_SYSTEM` (`pipeline/lock.py:38-115`): selects candidate DB IDs (up to `MAX_FORMULAS_IN_PROMPT = 16`, `pipeline/lock.py:30`), emits ephemeral bridging relations when elementary geometry/kinematics are absent (`pipeline/lock.py:62-69`), declares conserved channels (`pipeline/lock.py:71-80`), and proposes `regime_condition` (`pipeline/lock.py:109-114`) and `gradient_invariants` (`pipeline/lock.py:58-60`). Retries up to `MAX_RETRIES = 2` (`pipeline/lock.py:31, 1041-1074`) with validation/channel feedback. Both Lock calls run `MODEL_AGENT` at `temperature=0.0` (`pipeline/lock.py:1043, 1116`).
  - `CALL2_SYSTEM` (`pipeline/lock.py:117+`): maps scenario variables into the selected formulas for SymPy solving.
- **Post-composition dimensional consistency gate** (`_verify_dimensional_consistency()`, `pipeline/formula.py:395-470`): because SymPy is pure algebra with no unit system, a lightweight `MODEL_HEAVY` call (`pipeline/formula.py:452`) checks whether the composed formula's output dimensions match `target_var`. Hard-fails on explicit `{"ok": false}` (`pipeline/formula.py:457-469`), fails open on parse/network issues.
- **Pre-generation formula review gate** (`pipeline/review.py:27-165`): two-call `MODEL_HEAVY` gate (`temperature=0.0`) invoked in `backend/api/routes.py:191-209`. `VERDICT_SYSTEM` (`pipeline/review.py:27-60`) checks for wrong physics/quantity/dropped central variables; `DIAGNOSIS_SYSTEM` (`pipeline/review.py:63-78`) fires only on rejection to give a 1–2 sentence fix. Fails open on exception (`pipeline/review.py:133-138`).

**Why here:** Free-form scenario comprehension, choosing which physical laws apply, mapping narrative words to textbook symbols, and detecting semantic errors (e.g., returning energy when speed was requested) resist static rule engines.

---

## Summary Matrix & Trade-offs

| Dimension | Formula DB + FAISS Index | Deterministic Symbolic Code | LLM Prompts |
| :--- | :--- | :--- | :--- |
| **Hallucination risk** | **Low** — returns curated entries only (risk is *wrong-entry* retrieval, not invented math) | **None** for algebra/constants (risk is upstream bad inputs or unhandled root branches) | **High** — mitigated by DB grounding, `_validate_ephemeral`, SymPy solving, and Review Gate |
| **Update cost** | **Medium** — edit JSON catalog and re-run `db/build_index.py` (CPU embedding rebuild) | **High** — code change + verification across callers | **Low** — edit prompt text; no re-indexing or migration |
| **Latency** | **Low** — in-memory FAISS dot product + single query-batch encode once model is loaded (`pipeline/retrieve.py:61-79`) | **Very low** — milliseconds in SymPy/NumPy (except large simultaneous solves) | **High** — network round-trips, thinking tokens (`MODEL_AGENT`), and 429 backoff (`llm_client.py:88-94`) |
| **Determinism** | **High** — exact `IndexFlatIP` with normalized vectors and fixed scoring constants | **Exact** — deterministic for identical symbolic inputs | **Low–medium** — `temperature=0.0` helps, but API model updates and sampling are not bitwise deterministic |
| **Strength** | Auditable, fast recall over 909 vetted equations | Exact proofs, unit bounds, gradient signs, safe execution | Flexible language-to-physics reasoning and error diagnosis |

---

## Open Questions & Honest Future Improvements

1. **No ontology or dependency graph between formulas.** `db/formulae_meta.json` stores flat entries with string keywords and `solves_for` symbols. Multi-step chains (e.g., connecting rotational inertia, no-slip kinematics, and energy conservation) rely entirely on the LLM (`CALL1_SYSTEM`) plus ephemeral formulas (`pipeline/lock.py:62-69`). A lightweight typed bipartite graph (formulas ↔ canonical physical quantities + dimensional signatures) would allow deterministic reachability checks before invoking Call 2.
2. **LLM-backed dimensional analysis instead of symbolic unit checking.** `_verify_dimensional_consistency()` (`pipeline/formula.py:395-470`) uses an LLM because SymPy has no unit tags attached to symbols, and it fails open on parse/network errors. Attaching SI base-exponent vectors `(M, L, T, I, Θ, N, J)` to formula metadata and extracted variables would turn dimensional verification into an exact, zero-latency deterministic check (catching the `LEVEL_0_FAILED` dimensional mistakes without API spend).
3. **Duplicated constant definitions and subtle drift.** `pipeline/formula.py:45-55` defines 9 SI constants with numerical values while `pipeline/lock.py:383` separately maintains an 11-symbol whitelist set (adding `pi` and `e`). Similarly, `pipeline/validate.py:454, 460` still mentions `R² ≥ 0.85` in human-readable `tier_desc` strings even though `level3_passed` (`pipeline/validate.py:379`) no longer gates on RF R². Centralizing constants and metadata contracts into one module prevents silent drift.
4. **Fail-open semantic gates and CLI/API parity.** Both `_verify_dimensional_consistency()` (`pipeline/formula.py:467-470`) and `run_review()` (`pipeline/review.py:133-138`) approve by default when the LLM call throws/malforms JSON, trading false rejections for silent bad outputs. In addition, `pipeline/review.py` is wired in `backend/api/routes.py:191-209` but absent from the CLI entry point `main.py`, so CLI and web runs enforce different validation bars.
