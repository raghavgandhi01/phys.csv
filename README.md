# phys.csv

**Turn natural-language physics scenarios into verified, ML-ready CSV datasets.** *(formerly PhysiGen)*

Instead of asking an LLM to hallucinate spreadsheet rows, `phys.csv` retrieves curated physics equations via dense vector search, composes them symbolically with SymPy, samples valid physical regimes with NumPy, and checks the output with dimensional, domain, and partial-derivative invariants.

---

## Architecture

```text
User Scenario (natural language + known variables + target)
    │
    ▼
1. conversation  ──  Extract canonical variables, ranges, units (state.py)
    │
    ▼
2. physics       ──  Decompose into laws, queries, domain filter, approx tags
    │
    ├── [ODE hint detected?] ──► HALT (scope_exceeded: closed-form only)
    ▼
3. retrieve      ──  BGE-large + FAISS IndexFlatIP (909 curated equations) + metadata rerank
    │
    ▼
4. lock          ──  2-call chain planner + symbol grounder + channel & ephemeral checks
    │
    ▼
5. formula       ──  SymPy simultaneous/sequential solve + Zero-Ghost + LLM dim gate + lambdify
    │
    ▼
5b. review*      ──  2-call pre-generation correctness verdict & diagnosis
    │
    ▼
6. generate      ──  NumPy active regime rejection sampling + EIV targets (_true/_measured/_derived)
    │
    ▼
7. validate      ──  Tiered checks: symbolic, domain/regime bounds, sp.diff gradients + ML diagnostics
```

*\*`pipeline/review.py` is wired into the web API (`backend/api/routes.py`) and the standalone LangGraph wrapper, but not yet into the CLI entry point (`main.py`).*

---

## Key Engineering Highlights

- **Curated Formula RAG (`db/`, `pipeline/retrieve.py`):** **909** formula entries (`mechanics`: 398, `electromagnetism`: 216, `optics`: 121, `thermodynamics`: 74, `modern_physics`: 66, `waves`: 32, `mathematics`: 2; **887** `explicit`, **22** `ode`, **805** with non-empty `approximations`), indexed with normalized `faiss.IndexFlatIP` (`BAAI/bge-large-en-v1.5`) over natural-language-only descriptions (LaTeX excluded) and soft metadata reranking.
- **Deterministic Symbolic Core (`state.py`, `pipeline/formula.py`, `pipeline/lock.py`):**
  - Greek/LaTeX symbol canonicalization (`GREEK_TO_ASCII`) and unit-driven domain bounds (`classify_unit_domain`).
  - 9 SI constants in `pipeline/formula.py` (with an 11-symbol constant whitelist in `pipeline/lock.py` adding `pi` and `e`).
  - Conserved-quantity channel accounting (`_validate_channels`), ephemeral bridging-formula symbol whitelisting (`_validate_ephemeral`), and the Zero-Ghost invariant ensuring intermediate variables are eliminated.
- **Errors-in-Variables Dataset Generation (`pipeline/generate.py`):** Uniform sampling with active physical-regime rejection (`C(x) >= 0`), exporting `<target>_true`, `<target>_measured`, and `<target>_derived`.
- **Calibrated Validation (`pipeline/validate.py`):** Symbolic partial-derivative monotonicity checks (`sp.diff` + `lambdify` across 5 interior points), with Random Forest / Linear Regression R² reported as diagnostics rather than gating physical admissibility.
- **FastAPI + SSE Workbench (`backend/`, `frontend/`):** Real-time stage streaming over Server-Sent Events with a React + TypeScript + Vite UI (KaTeX formula rendering, Recharts histogram, CSV & audit report downloads).
- **Standalone Experiments & Docs:**
  - **Architecture Decision Record:** [`docs/knowledge_placement_adr.md`](docs/knowledge_placement_adr.md) documents what lives in the FAISS catalog vs. deterministic SymPy code vs. LLM prompts, including honest trade-offs and open issues.
  - **Embedding Benchmark:** [`experiments/embedding_eval/`](experiments/embedding_eval/) compares retrieval on 34 natural-language queries across all 7 domains (in-memory FAISS `IndexFlatIP`, production index untouched):

    | Model | Dim | Prefix | Recall@1 | Recall@5 | MRR@10 | Index Size (MB) | Build Time (s) | Query Mean (ms) |
    | :--- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
    | `BAAI/bge-large-en-v1.5` *(baseline)* | 1024 | BGE | 0.9118 | 1.0000 | 0.9510 | 3.55 | 543.09 | 288.04 |
    | `sentence-transformers/all-MiniLM-L6-v2` | 384 | none | 0.9706 | 1.0000 | 0.9853 | 1.33 | 22.78 | 19.48 |

    *`BAAI/bge-base-en-v1.5` was skipped due to a stalled download; because 34 textbook-style queries is a small sanity set, treat this as a baseline rather than proof MiniLM outperforms `bge-large` on harder paraphrased queries.*
  - **LangGraph Wrapper:** [`experiments/langgraph_wrapper/`](experiments/langgraph_wrapper/) wraps the real v2 pipeline functions in a zero-touch `StateGraph` with explicit conditional edges (ODE halt, Lock retry loop, formula guard, Review Gate) and 7 passing offline unit tests.

---

## Quickstart

### Prerequisites
- Python **3.10+** (3.11 used in Codespaces and CI)
- Node.js **20+** (for building or running the frontend)
- A Groq API key (`GROQ_API_KEY`) — used via Groq's OpenAI-compatible endpoint in [`llm_client.py`](llm_client.py)

### Local Setup

```bash
# 1. Install unified Python dependencies
python -m pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env and set GROQ_API_KEY=...

# 3. Build frontend (optional if using Vite dev server)
cd frontend && npm ci && npm run build && cd ..

# 4. Run the web API (also serves frontend/dist at http://localhost:8765/)
python -m uvicorn backend.app:app --host 0.0.0.0 --port 8765 --reload
```

For frontend hot-reload during development, run `cd frontend && npm run dev` (proxies `/api` and `/health` to port `8765`).

To run the interactive CLI instead:

```bash
python main.py
```

### GitHub Codespaces

Open the repository in Codespaces — `.devcontainer/devcontainer.json` installs `requirements.txt`, caches `BAAI/bge-large-en-v1.5`, and forwards port `8765`. Add `GROQ_API_KEY` as a Codespace secret (or `.env`), then start `uvicorn backend.app:app --host 0.0.0.0 --port 8765`.

*(Note: The active frontend calls relative `/api/...` paths. It works cleanly under single-origin serving from FastAPI or via the Vite dev proxy; hosting `frontend/dist` separately requires adding an API base URL or rewrite rule.)*

---

## Testing & Validation

### Offline (no API key required)

```bash
# Deterministic state/canonicalization unit tests
python -m unittest discover -s tests -v

# Formula DB schema & SymPy syntax check (909 entries)
python db/validate_formulae.py

# Standalone LangGraph wrapper tests (requires langgraph + full runtime deps)
pip install -r experiments/langgraph_wrapper/requirements-langgraph.txt
python experiments/langgraph_wrapper/test_graph.py
```

### Live-LLM manual checks (`GROQ_API_KEY` required)

Scripts in [`scripts/manual_checks/`](scripts/manual_checks/) (`test_formula.py`, `test_groq.py`, `test_lock.py`, `test_stopping.py`, `test_tough.py`) invoke Groq directly (`test_formula.py` triggers `_verify_dimensional_consistency()` inside `run_formula()`). They are manual diagnostic scripts, not part of CI.

---

## Repository Structure

```text
.
├── .devcontainer/           # GitHub Codespaces config
├── .github/workflows/       # Two-job offline CI (core + langgraph-wrapper)
├── backend/                 # FastAPI app, SSE emitter, in-memory job queue
├── db/                      # FAISS index, 909-entry metadata, builder & validator
├── docs/                    # Knowledge Placement ADR & formula curation prompt
├── experiments/
│   ├── embedding_eval/      # 34-query FAISS embedding comparison
│   └── langgraph_wrapper/   # Zero-touch LangGraph StateGraph wrapper + tests
├── frontend/                # React + TypeScript + Vite workbench
├── pipeline/                # 8-stage pipeline (conversation → validate)
├── scripts/manual_checks/   # Live-LLM diagnostic scripts (manual only)
├── tests/                   # Fast offline unittest suite
├── llm_client.py            # Groq OpenAI-compatible client
├── main.py                  # CLI entry point
├── requirements.txt         # Unified runtime dependencies
└── state.py                 # Shared PhysiGenState, Greek normalization, unit bounds
```

---

## Scope, Limitations & Security Note

- **Scope:** Foundational (Class 11–12 / JEE Main) closed-form algebraic physics. Scenarios flagged as requiring ODE integration are halted by the ODE guard before retrieval.
- **In-memory job store:** `backend/api/job_store.py` tracks jobs in memory and writes CSVs/reports to local `outputs/`.
- **Semantic gates fail open:** Both `_verify_dimensional_consistency()` (`pipeline/formula.py`) and `run_review()` (`pipeline/review.py`) default to passing if the LLM call throws or returns malformed JSON.
- **Trusted/local execution only:** Active symbolic stages evaluate LLM-generated expressions with `eval()`, `sympy.sympify()`, and `parse_expr()` (`pipeline/formula.py`, `pipeline/lock.py`, `pipeline/validate.py`, `backend/api/routes.py`). Even though namespaces are restricted, **run `phys.csv` in a trusted/local or sandboxed environment** rather than exposing it as an unauthenticated public service.
- **Minor known drift:** `EnhanceRequest` (`backend/api/routes.py`) only defines `idea: str` while the handler reads `getattr(body, "level", "foundational")`; `tier_desc` strings in `pipeline/validate.py` still mention `R² ≥ 0.85` even though `level3_passed` treats RF R² as diagnostic.

---

## License

MIT — see [`LICENSE`](LICENSE).
