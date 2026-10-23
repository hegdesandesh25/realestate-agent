import requests
from app.config import OLLAMA, EMBED_MODEL
from app.db import get_connection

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
    