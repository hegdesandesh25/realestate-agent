import psycopg2
from app.config import DB

def get_connection():
    return psycopg2.connect(**DB)