# Retrieval quality: results and decisions

Corpus: 12 property brochures, 25 chunks (500 chars, 100 overlap), `nomic-embed-text` embeddings in pgvector.
Eval set: 24 questions in `app/eval_set.json`, tagged `semantic` (12), `exact` (6), `lookalike` (6).
Harness: `python3 -m app.evaluate --name <run> --retriever <vector|keyword|hybrid|rerank>`; runs saved in `runs/`.

## Results

| Run | Retriever | recall@5 (property) | MRR | exact | lookalike | semantic | p50 latency |
|---|---|---|---|---|---|---|---|
| baseline_v2 | vector (pgvector cosine) | 0.88 | 0.79 | 0.83 | 0.83 | 0.92 | 41 ms |
| keyword | Postgres full-text (`tsvector` + GIN, OR query) | 0.96 | 0.77 | 1.00 | 0.83 | 1.00 | 17 ms |
| hybrid | vector + keyword, Reciprocal Rank Fusion (k=60) | 0.96 | 0.79 | 0.83 | 0.83 | 1.00 | 53 ms |
| rerank_minilm | hybrid top 20, re-scored by `cross-encoder/ms-marco-MiniLM-L-6-v2` | 1.00 | **0.91** | 1.00 | 1.00 | 1.00 | 397 ms |

## Findings

1. **Hybrid did not beat its parts on ranking.** MRR stayed at 0.79: three questions improved (e.g. postcode KT12 3QP, rank 5 to 1) and three regressed. Equal-weight RRF rewards chunks that appear in both lists, so it drowned decisive single-list hits: keyword search had the "guided at 210,000" answer at rank 1, and hybrid lost it.
2. **Keyword search was a strong, cheap baseline** (recall 0.96 at 17 ms), partly because many eval questions reuse brochure wording.
3. **The reranker fixed ordering:** MRR 0.79 to 0.91 and recall 1.00 in every category, at 7.5x the latency. A single toy test suggested MiniLM would fail on UK property jargon ("no onward chain"), and the full eval showed a large net gain: one example is not an eval.

## Decision

Rule set before running: ship the reranker only if MRR improves by at least 0.05 over hybrid **and** p50 stays under 200 ms.
Result: quality passes (+0.12), latency fails (397 ms). **Not shipped as-is.**
The budget will be re-set against end-to-end latency once LLM generation is measured, not relaxed because the result looked good.

## Parked / next experiments

- Rerank a smaller pool (top 10 instead of 20): expected ~half the latency.
- Weighted RRF, or routing price/postcode questions to the SQL `properties` table.
- A larger, harder eval set: recall@5 is saturated on a 12-document corpus; MRR is the more honest metric here.
`searches`
Good catch on the naming, because the word "semantic" is doing two different jobs here.

## "Semantic" means two different things in this project

1. **Semantic search = vector search.** Same thing, two names. "Semantic" means "by meaning", and that's what the embedding vectors do.
2. **The `semantic` tag** in `eval_set.json` is just a **label for a group of questions** (the paraphrased ones), alongside `exact` and `lookalike`. It's not a retriever.

So you've built **three retrievers and one add-on**, not five things.

## What each step does

```
                    ┌─► vector search  (meaning)      ─► list A ─┐
question ───────────┤                                            ├─► RRF merge ─► top 20 ─► cross-encoder ─► top 5
                    └─► keyword search (exact words)  ─► list B ─┘                          re-scores each
                    \______________________ hybrid ______________________/                  \____ reranker ____/
```

| Step | What it does | Ranks by |
|---|---|---|
| Vector (semantic) search | Compares the question's vector with pre-computed chunk vectors | distance between vectors |
| Keyword search | Finds chunks sharing the question's words | word-match score (`ts_rank`) |
| **Hybrid** | Runs **both** of the above and merges their lists with RRF | RRF points |
| **Reranker** | Takes hybrid's top 20 and re-scores each with the cross-encoder | cross-encoder score |

So hybrid isn't vector search. It's vector **plus** keyword, merged. And the reranker isn't a fourth search. It re-orders what hybrid already found.

## Does the cross-encoder match meaning, or just compare words?

**It matches meaning.** It doesn't compare words literally the way keyword search does.

It's a neural network (a small transformer, the same family as the LLMs). You give it the question and the chunk **together** as one input, and inside the model every word in the question can "look at" every word in the chunk (that's what *attention* means). Then it outputs one relevance score. So it learns things like:
- "bought" relates to "sold"
- "flat" relates to "apartment"
- **"no tenant" is the opposite of "tenant in situ"**. Negation is something vector search is famously bad at.

That last one explains your result. **Lookalike recall went from 0.83 to 1.00.** Questions like *"buy-to-let flat with **no** tenant"* need the model to see the "no" in the context of the chunk.

## Why vector search can't do that, and why the reranker is slower

| | Vector search (bi-encoder) | Reranker (cross-encoder) |
|---|---|---|
| How it reads | question and chunk **separately**, each squashed into one vector | question and chunk **together**, word against word |
| Chunk work done | **at ingest**, once, stored in pgvector | **at query time**, every query, can't be pre-computed |
| Detail kept | coarse: one vector per chunk loses specifics like "no" | fine: sees every word in context |
| Speed | fast: one embedding call + a DB lookup | slow: one full model pass **per pair** (20 per query) |

That table is the whole story of your 41 ms vs 397 ms. Vector search did its heavy work at ingest. The cross-encoder has to do all of it live, 20 times per question. That's why it only re-scores the top 20, never all chunks.

**Its limit:** it only knows meanings it learned in training, from web searches. That's why the toy test with UK jargon ("no onward chain") fooled it. It understands context in general, but not every domain's vocabulary.
