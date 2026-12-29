# PhysiGen — Embedding Model Comparison

Strictly isolated in-memory FAISS (`IndexFlatIP`, normalized vectors) benchmark
over all **909** entries in `db/formulae_meta.json` using
`build_embedding_text()` from `db/build_index.py`.

The existing production index (`db/formulae.index`) and all files in `db/`,
`pipeline/`, `backend/`, `frontend/`, and root `requirements.txt` were left untouched.

## Benchmark Setup

- **Corpus:** 909 curated formula entries (exact same order as `db/formulae_meta.json`)
- **Queries:** 34 natural-language queries in `golden_queries.json` spanning all 7 DB domains
- **Index type:** Normalized `faiss.IndexFlatIP` built purely in memory
- **Query prefix:** BGE models use `BGE_QUERY_PREFIX` from `pipeline/retrieve.py`; `all-MiniLM-L6-v2` uses no prefix
- **MRR note:** Computed over top-10 retrieved results (0 if expected ID is outside top-10)

## Results Comparison

| Model | Role | Dim | Prefix | Recall@1 | Recall@5 | MRR@10 | Index Size (MB) | Build Time (s) | Query Mean (ms) | Query P95 (ms) |
| :--- | :--- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `BAAI/bge-large-en-v1.5` | baseline | 1024 | BGE | 0.9118 | 1.0000 | 0.9510 | 3.55 | 543.09 | 288.04 | 438.11 |
| `sentence-transformers/all-MiniLM-L6-v2` | candidate | 384 | none | 0.9706 | 1.0000 | 0.9853 | 1.33 | 22.78 | 19.48 | 23.02 |

## Skipped Models (Not Cached Locally)

- `BAAI/bge-base-en-v1.5`: Model 'BAAI/bge-base-en-v1.5' is not in the local HuggingFace cache. Re-run with --allow-download after confirming download size & RAM. Cache error: 'NoneType' object has no attribute 'endswith'

## Recall@5 by Domain

| Domain | `bge-large-en-v1.5` | `all-MiniLM-L6-v2` |
| :--- | ---: | ---: |
| electromagnetism | 1.00 | 1.00 |
| mathematics | 1.00 | 1.00 |
| mechanics | 1.00 | 1.00 |
| modern_physics | 1.00 | 1.00 |
| optics | 1.00 | 1.00 |
| thermodynamics | 1.00 | 1.00 |
| waves | 1.00 | 1.00 |

## How to Re-Run

```powershell
python experiments/embedding_eval/eval_embeddings.py --allow-download
```

Full per-query rankings and scores are stored in `results.json`.
