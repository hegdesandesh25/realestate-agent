import glob, os
import requests
from app.config import OLLAMA, EMBED_MODEL, CORPUS_DIR, CHUNK_SIZE, CHUNK_OVERLAP
from app.db import get_connection
from app.extract import read_pdf_text, extract_property

def embed(text):
    r = requests.post(f"{OLLAMA}/api/embeddings",
                      json={"model": EMBED_MODEL, "prompt": text})
    return r.json()["embedding"]

def to_pgvector(v):
    return "[" + ",".join(str(x) for x in v) + "]"

def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    chunks, i = [], 0
    while i < len(text):
        chunks.append(text[i:i+size])
        i += size - overlap
    return chunks

def setup_tables(cur):
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS properties (
            source TEXT PRIMARY KEY,
            beds INT, baths INT, reception INT,
            price BIGINT, postcode TEXT, tenure TEXT,
            epc TEXT, council_tax TEXT
        );""")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS property_chunks (
            id SERIAL PRIMARY KEY,
            source TEXT,
            content TEXT,
            embedding vector(768)
        );""")

def store_property(cur, rec):
    # idempotent insert into `properties`
    cur.execute("DELETE FROM properties WHERE source=%s", (rec["source"],))
    cur.execute("""
        INSERT INTO properties
          (source, beds, baths, reception, price, postcode, tenure, epc, council_tax)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (
        rec["source"],
        int(rec["beds"]) if rec["beds"] else None,
        int(rec["baths"]) if rec["baths"] else None,
        int(rec["reception"]) if rec["reception"] else None,
        rec["price"], rec["postcode"], rec["tenure"], rec["epc"], rec["council_tax"],
    ))

    # idempotent chunk + embed into `property_chunks`
    cur.execute("DELETE FROM property_chunks WHERE source=%s", (rec["source"],))
    for ch in chunk_text(rec["prose"]):
        if not ch.strip():
            continue
        vec = to_pgvector(embed(ch))
        cur.execute(
            "INSERT INTO property_chunks (source, content, embedding) VALUES (%s,%s,%s)",
            (rec["source"], ch, vec),
        )

def ingest_corpus():
    print("connecting...")
    conn = get_connection()
    cur = conn.cursor()
    print("setting tables...")
    setup_tables(cur)
    for path in glob.glob(f"/home/ankisand/aiml/realestate-agent/corpus/*.pdf"):
        text = read_pdf_text(path)
        rec = extract_property(text, os.path.basename(path))
        store_property(cur, rec)
        print(f"stored {rec['source']}")
    conn.commit()
    cur.close(); conn.close()
    print("ingest complete")