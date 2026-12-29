"""Isolated embedding model benchmark for PhysiGen's 909-entry formula DB.

Compares retrieval quality (Recall@1, Recall@5, MRR), latency, and in-memory
FAISS index size across:
  - BAAI/bge-large-en-v1.5 (current production baseline)
  - BAAI/bge-base-en-v1.5
  - sentence-transformers/all-MiniLM-L6-v2

All comparison indexes are built in memory via normalized faiss.IndexFlatIP on
the exact same db/formulae_meta.json entries using build_embedding_text() from
db/build_index.py. No existing file in db/, pipeline/, backend/, frontend/, or
root requirements.txt is modified.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from typing import Any

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(EVAL_DIR, "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from db.build_index import build_embedding_text  # noqa: E402
from pipeline.retrieve import BGE_QUERY_PREFIX  # noqa: E402

META_PATH = os.path.join(REPO_ROOT, "db", "formulae_meta.json")
GOLDEN_PATH = os.path.join(EVAL_DIR, "golden_queries.json")
RESULTS_PATH = os.path.join(EVAL_DIR, "results.json")
README_PATH = os.path.join(EVAL_DIR, "README.md")

MODELS = [
    {
        "name": "BAAI/bge-large-en-v1.5",
        "query_prefix": BGE_QUERY_PREFIX,
        "role": "baseline",
    },
    {
        "name": "BAAI/bge-base-en-v1.5",
        "query_prefix": BGE_QUERY_PREFIX,
        "role": "candidate",
    },
    {
        "name": "sentence-transformers/all-MiniLM-L6-v2",
        "query_prefix": "",
        "role": "candidate",
    },
]

BATCH_SIZE = 32
TOP_K = 5


def _load_model(model_name: str, allow_download: bool) -> SentenceTransformer:
    try:
        return SentenceTransformer(model_name, local_files_only=True)
    except Exception as cache_err:
        if not allow_download:
            raise RuntimeError(
                f"Model '{model_name}' is not in the local HuggingFace cache. "
                f"Re-run with --allow-download after confirming download size & RAM. "
                f"Cache error: {cache_err}"
            ) from cache_err
        print(f"  [Eval] Downloading '{model_name}' (not cached locally)...")
        return SentenceTransformer(model_name)


def _evaluate_model(
    cfg: dict[str, str],
    formulae: list[dict[str, Any]],
    texts: list[str],
    queries: list[dict[str, Any]],
    allow_download: bool,
) -> dict[str, Any]:
    name = cfg["name"]
    prefix = cfg["query_prefix"]
    print(f"\n=== Evaluating: {name} ===")

    t0 = time.perf_counter()
    model = _load_model(name, allow_download=allow_download)
    load_time_s = time.perf_counter() - t0

    # Build normalized FAISS IndexFlatIP in memory (db/formulae.index untouched)
    t_enc0 = time.perf_counter()
    doc_emb = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=False,
        normalize_embeddings=True,
    )
    doc_emb = np.asarray(doc_emb, dtype="float32")
    index_build_s = time.perf_counter() - t_enc0

    dim = int(doc_emb.shape[1])
    index = faiss.IndexFlatIP(dim)
    index.add(doc_emb)

    # Measure serialized FAISS index footprint in memory (no disk write)
    serialized = faiss.serialize_index(index)
    index_size_bytes = int(serialized.nbytes)
    index_size_mb = index_size_bytes / (1024 * 1024)

    # Warm-up query so first-query overhead does not skew per-query latency
    _ = model.encode(
        [prefix + queries[0]["query"]],
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    recall1_hits = 0
    recall5_hits = 0
    mrr_sum = 0.0
    latencies_ms: list[float] = []
    domain_hits5: dict[str, list[int]] = defaultdict(list)
    misses: list[dict[str, Any]] = []
    per_query: list[dict[str, Any]] = []

    for q in queries:
        expected = set(q["expected_ids"])
        q_text = prefix + q["query"]

        qt0 = time.perf_counter()
        q_emb = model.encode(
            [q_text],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        q_emb = np.asarray(q_emb, dtype="float32")
        scores, indices = index.search(q_emb, max(TOP_K, 10))
        elapsed_ms = (time.perf_counter() - qt0) * 1000.0
        latencies_ms.append(elapsed_ms)

        ranked_ids = [formulae[int(idx)]["id"] for idx in indices[0] if idx >= 0]
        top5 = ranked_ids[:5]
        hit1 = int(ranked_ids[0] in expected) if ranked_ids else 0
        hit5 = int(any(fid in expected for fid in top5))

        rr = 0.0
        rank_found = None
        for rank_idx, fid in enumerate(ranked_ids, start=1):
            if fid in expected:
                rr = 1.0 / rank_idx
                rank_found = rank_idx
                break

        recall1_hits += hit1
        recall5_hits += hit5
        mrr_sum += rr
        domain_hits5[q["domain"]].append(hit5)

        entry = {
            "id": q["id"],
            "domain": q["domain"],
            "expected_ids": q["expected_ids"],
            "top5": top5,
            "top5_scores": [round(float(s), 4) for s in scores[0][:5]],
            "rank_in_top10": rank_found,
            "hit_at_1": bool(hit1),
            "hit_at_5": bool(hit5),
            "reciprocal_rank": round(rr, 4),
            "latency_ms": round(elapsed_ms, 2),
        }
        per_query.append(entry)
        if not hit5:
            misses.append(entry)

    n = len(queries)
    lat_arr = np.array(latencies_ms, dtype="float64")
    by_domain_r5 = {
        dom: round(sum(vals) / len(vals), 4)
        for dom, vals in sorted(domain_hits5.items())
    }

    summary = {
        "model": name,
        "role": cfg["role"],
        "query_prefix_used": bool(prefix),
        "embedding_dim": dim,
        "num_formulas": int(index.ntotal),
        "num_queries": n,
        "recall_at_1": round(recall1_hits / n, 4),
        "recall_at_5": round(recall5_hits / n, 4),
        "mrr": round(mrr_sum / n, 4),
        "mrr_note": "Computed over top-10 retrieved candidates (0 if outside top-10).",
        "load_time_s": round(load_time_s, 2),
        "index_build_s": round(index_build_s, 2),
        "index_size_mb": round(index_size_mb, 2),
        "query_latency_mean_ms": round(float(lat_arr.mean()), 2),
        "query_latency_p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
        "recall_at_5_by_domain": by_domain_r5,
        "misses_at_5": misses,
        "per_query": per_query,
    }

    print(
        f"  dim={dim} | R@1={summary['recall_at_1']:.3f} | "
        f"R@5={summary['recall_at_5']:.3f} | MRR@10={summary['mrr']:.3f} | "
        f"index={summary['index_size_mb']:.2f} MB | build={summary['index_build_s']:.2f}s | "
        f"q_mean={summary['query_latency_mean_ms']:.1f}ms | misses@5={len(misses)}"
    )
    return summary


def _write_readme(results: dict[str, Any]) -> None:
    lines = [
        "# PhysiGen — Embedding Model Comparison",
        "",
        "Strictly isolated in-memory FAISS (`IndexFlatIP`, normalized vectors) benchmark",
        f"over all **{results['num_formulas']}** entries in `db/formulae_meta.json` using",
        "`build_embedding_text()` from `db/build_index.py`.",
        "",
        "The existing production index (`db/formulae.index`) and all files in `db/`,",
        "`pipeline/`, `backend/`, `frontend/`, and root `requirements.txt` were left untouched.",
        "",
        "## Benchmark Setup",
        "",
        f"- **Corpus:** {results['num_formulas']} curated formula entries (exact same order as `db/formulae_meta.json`)",
        f"- **Queries:** {results['num_queries']} natural-language queries in `golden_queries.json` spanning all 7 DB domains",
        "- **Index type:** Normalized `faiss.IndexFlatIP` built purely in memory",
        "- **Query prefix:** BGE models use `BGE_QUERY_PREFIX` from `pipeline/retrieve.py`; `all-MiniLM-L6-v2` uses no prefix",
        "- **MRR note:** Computed over top-10 retrieved results (0 if expected ID is outside top-10)",
        "",
        "## Results Comparison",
        "",
        "| Model | Role | Dim | Prefix | Recall@1 | Recall@5 | MRR@10 | Index Size (MB) | Build Time (s) | Query Mean (ms) | Query P95 (ms) |",
        "| :--- | :--- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in results["models"]:
        lines.append(
            f"| `{r['model']}` | {r['role']} | {r['embedding_dim']} | "
            f"{'BGE' if r['query_prefix_used'] else 'none'} | "
            f"{r['recall_at_1']:.4f} | {r['recall_at_5']:.4f} | {r['mrr']:.4f} | "
            f"{r['index_size_mb']:.2f} | {r['index_build_s']:.2f} | "
            f"{r['query_latency_mean_ms']:.2f} | {r['query_latency_p95_ms']:.2f} |"
        )

    if results.get("skipped_models"):
        lines += ["", "## Skipped Models (Not Cached Locally)", ""]
        for s in results["skipped_models"]:
            lines.append(f"- `{s['model']}`: {s['reason']}")

    lines += [
        "",
        "## Recall@5 by Domain",
        "",
        "| Domain | " + " | ".join(f"`{r['model'].split('/')[-1]}`" for r in results["models"]) + " |",
        "| :--- | " + " | ".join("---:" for _ in results["models"]) + " |",
    ]
    all_domains = sorted(results["models"][0]["recall_at_5_by_domain"].keys())
    for dom in all_domains:
        vals = " | ".join(
            f"{r['recall_at_5_by_domain'].get(dom, 0.0):.2f}" for r in results["models"]
        )
        lines.append(f"| {dom} | {vals} |")

    lines += [
        "",
        "## How to Re-Run",
        "",
        "```powershell",
        "python experiments/embedding_eval/eval_embeddings.py --allow-download",
        "```",
        "",
        "Full per-query rankings and scores are stored in `results.json`.",
        "",
    ]
    with open(README_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Allow downloading embedding models that are not already in the local HF cache.",
    )
    parser.add_argument(
        "--skip-uncached",
        action="store_true",
        help="Skip models missing from the local HF cache instead of failing or downloading.",
    )
    args = parser.parse_args()

    with open(META_PATH, "r", encoding="utf-8") as fh:
        formulae = json.load(fh)
    with open(GOLDEN_PATH, "r", encoding="utf-8") as fh:
        queries = json.load(fh)

    valid_ids = {f["id"] for f in formulae}
    for q in queries:
        bad = [eid for eid in q["expected_ids"] if eid not in valid_ids]
        if bad:
            raise ValueError(f"Query {q['id']} references unknown formula ID(s): {bad}")

    print(f"Loaded {len(formulae)} formulas and {len(queries)} verified golden queries.")
    texts = [build_embedding_text(f) for f in formulae]

    model_results = []
    skipped_models = []
    for cfg in MODELS:
        try:
            res = _evaluate_model(
                cfg, formulae, texts, queries, allow_download=args.allow_download
            )
            model_results.append(res)
        except RuntimeError as exc:
            if args.skip_uncached:
                print(f"  [Eval] Skipping '{cfg['name']}': not cached locally.")
                skipped_models.append({"model": cfg["name"], "reason": str(exc)})
            else:
                raise

    if not model_results:
        raise RuntimeError("No models were evaluated.")

    output = {
        "num_formulas": len(formulae),
        "num_queries": len(queries),
        "batch_size": BATCH_SIZE,
        "index_type": "faiss.IndexFlatIP (normalized, in-memory)",
        "models": model_results,
        "skipped_models": skipped_models,
    }
    with open(RESULTS_PATH, "w", encoding="utf-8") as fh:
        json.dump(output, fh, indent=2)
    _write_readme(output)
    print(f"\nSaved:\n  {RESULTS_PATH}\n  {README_PATH}")


if __name__ == "__main__":
    main()
