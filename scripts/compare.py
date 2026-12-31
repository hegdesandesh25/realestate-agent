import sys
from app.search import search_documents, keyword_search, hybrid_search

q = " ".join(sys.argv[1:])
print(f"Q: {q}\n")
for name, fn in [("vector", search_documents), ("keyword", keyword_search), ("hybrid", hybrid_search)]:
    refs = [src.split("_")[0] for src, _ in fn(q, k=5)]   # 'P001_1_Hurtwood_Road.pdf' -> 'P001'
    print(f"{name:8s} {refs}")
