"""
phys.csv — Index Builder (run once)

Reads formulae.json, builds an embedding text per formula using all
semantically useful schema fields, embeds with BGE-large, and saves:
  db/formulae.index     — FAISS index (the searchable vectors)
  db/formulae_meta.json — formula list in the same order as the index
                          (used to map FAISS result positions back to formulas)

Run from the repo root folder:
  python db/build_index.py
"""

import json
import os
import re
import sys

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
META_PATH = os.path.join(ROOT, "db", "formulae_meta.json")
JSON_PATH = META_PATH
IDX_PATH  = os.path.join(ROOT, "db", "formulae.index")

# ── Embedding model ────────────────────────────────────────────────────────────
MODEL_NAME = "BAAI/bge-large-en-v1.5"
BATCH_SIZE = 32   # safe for CPU + 16 GB RAM


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_formula_keyword(kw: str) -> bool:
    """Return True if a keyword is a math/formula string — noise for embedding."""
    return bool(re.search(r"[=^()\\]|\d", kw))


def build_embedding_text(f: dict) -> str:
    """
    Constructs a single natural-language document from a formula entry.
    Uses every semantically meaningful field:
      - description  : what the formula calculates (primary signal)
      - subdomain    : specific physics subtopic
      - domain       : broad physics category
      - variables    : full names of physical quantities (not symbols)
      - keywords     : domain synonyms (formula strings filtered out)
      - approximations: conditions the formula assumes, phrased as constraints

    Formula symbols and LaTeX are excluded — the embedding model
    understands natural language, not math notation.
    """
    # Filter out formula-string keywords like "1/2 m v^2" or "T = 2pi sqrt(m/k)"
    clean_kw = [kw for kw in f.get("keywords", []) if not is_formula_keyword(kw)]

    # Full variable names (not symbols) — semantically rich
    var_names = [info.get("name", sym) for sym, info in f.get("variables", {}).items()]

    # Approximations phrased as conditions (not tags)
    # "no damping" in the embedding naturally distances this formula
    # from queries about damped systems
    approx = f.get("approximations", [])
    approx_text = (
        f"This formula assumes: {', '.join(approx)}."
        if approx else ""
    )

    raw = (
        f"{f.get('description', '')} "
        f"This is a {f.get('subdomain', '')} formula in {f.get('domain', '')}. "
        f"Physical quantities involved: {', '.join(var_names)}. "
        f"Key concepts: {', '.join(clean_kw)}. "
        f"{approx_text}"
    )

    # Normalize unicode (non-breaking hyphens, typographic dashes, etc.)
    import unicodedata
    raw = unicodedata.normalize("NFC", raw)
    for ch in ["\u00a0", "\u202f", "\u2009", "\u2007", "\u2060"]:
        raw = raw.replace(ch, " ")
    raw = raw.replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-")

    return raw.strip()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # 1. Load formula database
    print(f"Loading formulae from:\n  {JSON_PATH}")
    with open(JSON_PATH, "r", encoding="utf-8") as fh:
        formulae = json.load(fh)
    print(f"  {len(formulae)} formulae loaded.")

    # 2. Build embedding texts
    print("\nBuilding embedding texts...")
    texts = [build_embedding_text(f) for f in formulae]
    print(f"  Done. Sample (first entry):")
    print(f"  {texts[0][:200]}...")

    # 3. Load BGE-large and embed
    print(f"\nLoading embedding model: {MODEL_NAME}")
    print("  (Downloads ~1.34 GB on first run — cached after that)")
    model = SentenceTransformer(MODEL_NAME)

    print(f"\nEmbedding {len(texts)} formulae in batches of {BATCH_SIZE}...")
    print("  This takes 5-15 minutes on CPU. Go get a chai.")
    embeddings = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        normalize_embeddings=True,   # cosine similarity via dot product
    )
    embeddings = np.array(embeddings, dtype="float32")
    print(f"  Embeddings shape: {embeddings.shape}")

    # 4. Build FAISS index (inner product = cosine similarity, since vectors normalized)
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    print(f"\n  FAISS index built — {index.ntotal} vectors, {dim} dimensions.")

    # 5. Save index and metadata (skip overwriting metadata when input == output)
    faiss.write_index(index, IDX_PATH)
    print(f"  Index saved to: {IDX_PATH}")

    if os.path.abspath(JSON_PATH) != os.path.abspath(META_PATH):
        tmp_meta = f"{META_PATH}.tmp"
        with open(tmp_meta, "w", encoding="utf-8") as fh:
            json.dump(formulae, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_meta, META_PATH)
        print(f"  Metadata saved to: {META_PATH}")
    else:
        print(f"  Metadata unchanged (input == output): {META_PATH}")

    print("\n✅ Index build complete. Run the pipeline.")


if __name__ == "__main__":
    main()
