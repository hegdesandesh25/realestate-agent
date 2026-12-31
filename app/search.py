import requests
from app.config import OLLAMA, EMBED_MODEL
from app.db import get_connection

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
_reranker = None

def get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(RERANK_MODEL)
    return _reranker

def rerank_search(question, k=5, pool=20):
    candidates = hybrid_search(question, k=pool)                       # [(source, content), ...] x 20
    scores = get_reranker().predict([(question, content) for _, content in candidates])
    # scores[i] is the relevance of candidates[i]: higher = more relevant

    # YOU WRITE (2 lines):
    #   1. pair each candidate with its score, sort the pairs by score, highest first
    #   2. return just the candidates (not the scores) of the top k
    pairs = list(zip(candidates, scores))
# [(("P011.pdf", ...), -2.9),
#  (("P005.pdf", ...), -10.9),
#  (("P003.pdf", ...), -5.1)]
# each pair = (candidate, score)

    pairs = sorted(pairs, key=lambda pair: pair[1], reverse=True)
    # lambda pair: pair[1]  =  "sort each pair by its 2nd item, the score"
    top = [pair[0] for pair in pairs[:k]]
    # pair[0] = the candidate, so the scores get dropped
    return top

def embed(text):
    r = requests.post(f"{OLLAMA}/api/embeddings",
                      json={"model": EMBED_MODEL, "prompt": text})
    return r.json()["embedding"]

def to_pgvector(v):
    return "[" + ",".join(str(x) for x in v) + "]"


# ---- STRUCTURED search: SQL filter over the properties table ----
def filter_properties(beds=None, max_price=None, min_price=None, postcode=None):
    """Exact/numeric filtering. Returns matching property rows."""
    conn = get_connection(); cur = conn.cursor()

    # Build the WHERE clause dynamically from whichever filters were given.
    clauses, params = [], []
    if beds is not None:
        clauses.append("beds >= %s");        params.append(beds)
    if max_price is not None:
        clauses.append("price <= %s");       params.append(max_price)
    if min_price is not None:
        clauses.append("price >= %s");       params.append(min_price)
    if postcode is not None:
        clauses.append("postcode ILIKE %s"); params.append(postcode + "%")

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"SELECT source, beds, price, postcode, tenure FROM properties{where} ORDER BY price"
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows

def keyword_search(question, k=5):
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""
        SELECT source, content
        FROM property_chunks,
             to_tsquery('english',
                 replace(plainto_tsquery('english', %s)::text, '&', '|')) AS q
        WHERE tsv @@ q
        ORDER BY ts_rank_cd(tsv, q) DESC
        LIMIT %s
    """, (question, k))
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows

def rrf(result_lists, k=60):
    """Merge several ranked lists of (source, content) into one, by RRF score."""
    scores = {}
    for results in result_lists:
        for rank, item in enumerate(results, start=1):
            # TODO (1 line): add 1/(k + rank) to scores[item], starting from 0 if item is new
            scores[item] = scores.get(item, 0) + 1 / (k + rank)
            pass
    # TODO (1 line): return the items sorted by score, highest first
    return sorted(scores, key=scores.get, reverse=True)


def hybrid_search(question, k=5):
    return rrf([search_documents(question, k=20),
                keyword_search(question, k=20)])[:k]

def search_documents(question, k=5):
    conn = get_connection(); cur = conn.cursor()
    qvec = to_pgvector(embed(question))
    cur.execute("""
        SELECT source, content
        FROM property_chunks
        ORDER BY embedding <=> %s
        LIMIT %s
    """, (qvec, k))              # pass the two params
    rows = cur.fetchall()        # fetch BEFORE closing
    cur.close(); conn.close()
    return rows


if __name__ == "__main__":
    print("=== FILTER: 3+ beds under £650k ===")
    for row in filter_properties(beds=3, max_price=650000):
        print(row)

    print("\n=== FILTER: anything in KT13 ===")
    for row in filter_properties(postcode="KT13"):
        print(row)

    print("\n=== SEMANTIC: which property can be extended? ===")
    for src, content in search_documents("which property has potential to extend?"):
        print(f"[{src}] {content[:100]}...")
    