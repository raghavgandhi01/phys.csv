"""
phys.csv — Stage 3: Retrieval

Loads the FAISS index built by db/build_index.py and retrieves the most
relevant formulae for this problem using the multi-query strategy designed
in the Physics stage.

For each retrieval_query in state.retrieval_queries:
  - Embeds the query with BGE-large (same model as the index)
  - Searches FAISS for top-K nearest formulae
  - Collects all results

Then post-processes using the full physics stage output:
  - Deduplicates by formula ID
  - Rejects formulae whose approximations conflict with invalid_approximations
  - Boosts formulae whose solves_for matches what the user wants to predict
  - Filters by domain_filter
  - Sorts by final score, keeps top results
"""

import json
import os
import sys

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from state import PhysiGenState, sanitize

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDX_PATH  = os.path.join(ROOT, "db", "formulae.index")
META_PATH = os.path.join(ROOT, "db", "formulae_meta.json")

# ── Model (same as build_index.py — MUST match) ───────────────────────────────
MODEL_NAME = "BAAI/bge-large-en-v1.5"

# BGE query prefix — this is how BGE-large was trained for retrieval
# Documents (index) have no prefix; queries (search) have this prefix
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# ── Tuning ────────────────────────────────────────────────────────────────────
TOP_K_PER_QUERY  = 6    # top results per query before union
MAX_FINAL        = 15   # max formulae passed to Lock stage
MIN_SCORE        = 0.20 # minimum cosine similarity to keep a result

# Scoring adjustments
BOOST_SOLVES_FOR    = 0.20  # formula can solve for what user wants to predict
BOOST_EQ_TYPE       = 0.08  # equation type matches hint
PENALTY_INVALID     = -0.20 # formula assumes something not valid here — rank down, NOT hard reject
                             # hard rejection is the lock stage's job

# ── Lazy singletons (load once per process) ───────────────────────────────────
_model: SentenceTransformer | None = None
_index: faiss.Index | None = None
_meta:  list[dict] | None = None


def _load_resources():
    global _model, _index, _meta
    if _model is None:
        print("  [Retrieve] Loading BGE-large model...")
        try:
            _model = SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:
            print("  [Retrieve] Cache miss — downloading model from HuggingFace...")
            _model = SentenceTransformer(MODEL_NAME)
    if _index is None:
        if not os.path.exists(IDX_PATH):
            raise FileNotFoundError(
                f"FAISS index not found at {IDX_PATH}. "
                "Run python db/build_index.py first."
            )
        _index = faiss.read_index(IDX_PATH)
        with open(META_PATH, "r", encoding="utf-8") as fh:
            _meta = json.load(fh)
        print(f"  [Retrieve] Index loaded — {_index.ntotal} vectors.")


# Public alias for startup preload
_load_index = _load_resources



# ── Scoring helpers ────────────────────────────────────────────────────────────

def _contains_any(text: str, terms: list[str]) -> bool:
    """Case-insensitive partial match: does text contain any of the terms?"""
    text_low = text.lower()
    return any(t.lower() in text_low for t in terms)


def _formula_solves_for_names(formula: dict) -> list[str]:
    """Return the full variable names for each symbol in solves_for."""
    variables = formula.get("variables", {})
    names = []
    for sym in formula.get("solves_for", []):
        info = variables.get(sym, {})
        name = info.get("name", sym)
        names.append(name.lower())
        names.append(sym.lower())  # also include the symbol itself
    return names


def _score_formula(
    formula: dict,
    base_score: float,
    predict_variable_names: list[str],
    invalid_approximations: list[str],
    equation_type_hints: list[str],
) -> float:
    score = base_score

    # Rank DOWN if formula assumes something not valid here
    # Do NOT return early — still apply boosts so ranking is accurate
    approx_text = " ".join(formula.get("approximations", [])).lower()
    for inv in invalid_approximations:
        if inv.lower() in approx_text:
            score += PENALTY_INVALID
            break  # one penalty per formula max

    # Boost if this formula can solve for what the user wants to predict
    solves_names = _formula_solves_for_names(formula)
    if any(
        pv.lower() in " ".join(solves_names)
        for pv in predict_variable_names
    ):
        score += BOOST_SOLVES_FOR

    # Boost if equation type matches one of the hints
    eq_type = formula.get("equation_type", "")
    if eq_type in equation_type_hints:
        score += BOOST_EQ_TYPE

    return score


# ── Main entry point ──────────────────────────────────────────────────────────

def run_retrieve(state: PhysiGenState) -> PhysiGenState:
    """
    Searches the FAISS index using all retrieval queries from the Physics stage.
    Applies domain filtering, approximation rejection, and score boosting.
    Stores final formula list in state.retrieved_formulae.
    """
    if not state.retrieval_queries:
        state.log_fallback("retrieve", "No retrieval_queries in state — skipping.")
        return state

    try:
        _load_resources()
    except FileNotFoundError as e:
        state.log_fallback("retrieve", str(e))
        return state

    print(f"\n  [Retrieve] Running {len(state.retrieval_queries)} search queries...")

    # ── Step 1: Embed all queries ─────────────────────────────────────────────
    prefixed_queries = [BGE_QUERY_PREFIX + q for q in state.retrieval_queries]
    query_embeddings = _model.encode(
        prefixed_queries,
        normalize_embeddings=True,
        show_progress_bar=False,
    ).astype("float32")

    # ── Step 2: Search FAISS for each query ──────────────────────────────────
    # Collect {formula_id: (formula_dict, best_score)}
    candidates: dict[str, tuple[dict, float]] = {}

    for i, (query, q_emb) in enumerate(zip(state.retrieval_queries, query_embeddings)):
        scores, indices = _index.search(q_emb.reshape(1, -1), TOP_K_PER_QUERY)
        scores, indices = scores[0], indices[0]

        for score, idx in zip(scores, indices):
            if idx < 0 or score < MIN_SCORE:
                continue
            formula = _meta[idx]
            fid = formula["id"]
            # Keep the best score if this formula appears in multiple queries
            if fid not in candidates or score > candidates[fid][1]:
                candidates[fid] = (formula, float(score))

        hit_count = sum(1 for s in scores if s >= MIN_SCORE)
        print(f"    Query {i+1}: '{query[:70]}...' — {hit_count} hits")

    print(f"  Candidates after union + dedup: {len(candidates)}")

    # ── Step 3: Domain filter ─────────────────────────────────────────────────
    if state.domain_filter:
        filtered = {
            fid: (f, s)
            for fid, (f, s) in candidates.items()
            if f.get("domain", "") in state.domain_filter
        }
        print(f"  After domain filter {state.domain_filter}: {len(filtered)} remaining")
        candidates = filtered if filtered else candidates  # fallback: keep all if filter removes everything

    # ── Step 4: Score + reject ────────────────────────────────────────────────
    scored: list[tuple[dict, float]] = []
    for fid, (formula, base_score) in candidates.items():
        final_score = _score_formula(
            formula,
            base_score,
            state.predict_variable_names,
            state.invalid_approximations,
            state.equation_type_hints,
        )
        if final_score >= 0:  # only truly negative-scoring formulas are excluded
            scored.append((formula, final_score))

    # ── Step 5: Sort and cap ──────────────────────────────────────────────────
    scored.sort(key=lambda x: x[1], reverse=True)
    top = scored[:MAX_FINAL]

    state.retrieved_formulae = [f for f, _ in top]

    # ── Display ───────────────────────────────────────────────────────────────
    print(f"\n  Retrieved {len(state.retrieved_formulae)} formulae:")
    for formula, score in top:
        print(
            f"    [{score:.3f}] {formula['id']:12s} | {formula['subdomain']:28s} | {formula['description'][:60]}..."
        )

    return state
