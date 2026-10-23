from dotenv import load_dotenv
import os


load_dotenv() 
# Database (pgvector)
DB = dict(
    host=os.getenv("PG_HOST", "localhost"),
    port=os.getenv("PG_PORT", "5433"),
    user=os.getenv("PG_USER", "postgres"),
    password=os.getenv("PG_PASSWORD", "postgres"),
    dbname=os.getenv("PG_DB", "postgres"),
)

# Models (Ollama)
OLLAMA = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"
GEN_MODEL = "llama3.1:8b"

# Ingestion
CORPUS_DIR = os.getenv("CORPUS_DIR", "corpus")
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100