"""Retrieval eval harness.

Runs every question in eval_set.json through a retriever and scores it:
  - recall@k (chunk-level):    expected property appears in the top-k chunks
  - recall@k (property-level): same, after collapsing duplicate chunks per property
  - MRR:                       mean of 1/rank of the first correct hit (0 on a miss)
Each run is saved to runs/<name>.json, so Week 2 (hybrid + rerank) is compared
against the same questions and metrics.

    python3 -m app.evaluate                 # baseline, saved to runs/baseline.json
    python3 -m app.evaluate --name hybrid   # later runs
"""
import argparse, json, os, time
from app.config import EMBED_MODEL, CHUNK_SIZE, CHUNK_OVERLAP
from app.search import search_documents
from app.search import search_documents, RERANK_MODEL

K = 5
FETCH = 20                      # fetch more than K, so property-level dedup has room
EVAL_PATH = os.path.join(os.path.dirname(__file__), "eval_set.json")


def first_rank(sources, expect):
    """1-based position of the first source containing `expect`, or None."""
    return next((i for i, src in enumerate(sources, start=1) if expect in src), None)


def dedupe(sources):
    """Keep the first occurrence of each source, preserving order."""
    seen = set()
    return [s for s in sources if not (s in seen or seen.add(s))]


def run(name, retriever=search_documents):
    with open(EVAL_PATH) as f:
        cases = json.load(f)

    rows = []
    for case in cases:
        t0 = time.perf_counter()
        results = retriever(case["q"], k=FETCH)          # [(source, content), ...]
        latency_ms = (time.perf_counter() - t0) * 1000

        chunk_srcs = [src for src, _ in results][:K]
        prop_srcs = dedupe(src for src, _ in results)[:K]

        r_chunk = first_rank(chunk_srcs, case["expect"])
        r_prop = first_rank(prop_srcs, case["expect"])

        rows.append({**case, "rank_chunk": r_chunk, "rank_prop": r_prop,
                     "top_chunks": chunk_srcs, "latency_ms": round(latency_ms, 1)})

        mark = "HIT " if r_chunk else "MISS"
        print(f"{mark} chunk_r={r_chunk}  prop_r={r_prop}  {case['expect']}  {case['q']}")
        if not r_chunk:
            print(f"     got: {chunk_srcs}")

    n = len(rows)
    summary = {
        f"recall@{K}_chunk": sum(r["rank_chunk"] is not None for r in rows) / n,
        f"recall@{K}_property": sum(r["rank_prop"] is not None for r in rows) / n,
        "mrr_chunk": sum(1 / r["rank_chunk"] for r in rows if r["rank_chunk"]) / n,
        "p50_latency_ms": sorted(r["latency_ms"] for r in rows)[n // 2],
    }
    for tag in sorted({r["tag"] for r in rows}):           # {"exact", "lookalike", "semantic"}
        group = [r for r in rows if r["tag"] == tag]        # only this tag's questions
        hits = sum(r["rank_chunk"] is not None for r in group)
        summary[f"recall@{K}_{tag}"] = hits / len(group)    # same formula, smaller n    

    print("\n" + "\n".join(f"{k:22s} {v:.2f}" for k, v in summary.items()))

    os.makedirs("runs", exist_ok=True)
    out = {"name": name, "k": K, "n": n,
                      "config": {"embed_model": EMBED_MODEL, "chunk_size": CHUNK_SIZE,
                      "chunk_overlap": CHUNK_OVERLAP, "retriever": retriever.__name__,
                      "rerank_model": RERANK_MODEL if retriever.__name__ == "rerank_search" else None},
           "summary": summary, "cases": rows}
    with open(f"runs/{name}.json", "w") as f:
        json.dump(out, f, indent=2)
    print(f"\nsaved runs/{name}.json")


if __name__ == "__main__":
    from app.search import keyword_search, hybrid_search, rerank_search
    RETRIEVERS = {"vector": search_documents, "keyword": keyword_search,
                  "hybrid": hybrid_search, "rerank": rerank_search}
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="baseline")
    ap.add_argument("--retriever", default="vector", choices=RETRIEVERS)
    args = ap.parse_args()
    run(args.name, RETRIEVERS[args.retriever])