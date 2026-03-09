"""Seed corpus table with sentence-transformers embeddings (384 dim)."""
import json
import os
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from embedding import embed

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
VEC_DIM = 384
CORPUS_PATH = Path(__file__).parent / "corpus.json"


def main():
    import time
    for _ in range(30):
        try:
            with psycopg.connect(DB_URL) as conn:
                conn.close()
            break
        except Exception:
            time.sleep(1)
    else:
        raise RuntimeError("Could not connect to DB")

    with open(CORPUS_PATH, encoding="utf-8") as f:
        items = json.load(f)

    texts = [x["text"] for x in items]
    embs = embed(texts)

    with psycopg.connect(DB_URL) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("DELETE FROM corpus")
            for i, item in enumerate(items):
                emb = embs[i]
                if len(emb) < VEC_DIM:
                    emb = emb + [0.0] * (VEC_DIM - len(emb))
                emb_str = "[" + ",".join(map(str, emb[:VEC_DIM])) + "]"
                cur.execute(
                    "INSERT INTO corpus (text, source, embedding) VALUES (%s, %s, %s::vector)",
                    (item["text"], item.get("source", ""), emb_str),
                )
        conn.commit()
    print("Corpus seeded:", len(items))


if __name__ == "__main__":
    main()
