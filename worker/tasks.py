"""Celery task: embedding (sentence-transformers), pgvector, sentence Jaccard, AI detection."""
import json
import os

import psycopg
from pgvector.psycopg import register_vector
from celery_app import app

from embedding import embed
from jaccard_sentence import sentence_jaccard
from ai_detector import detect_ai

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
VEC_DIM = 384


@app.task
def process_document(doc_id: str):
    with psycopg.connect(DB_URL) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT text FROM documents WHERE id = %s", (doc_id,))
            row = cur.fetchone()
            if not row:
                return
            text = row[0]

            # 1. Sentence-transformers embedding (384 dim)
            emb_list = embed([text])[0]
            if len(emb_list) != VEC_DIM:
                emb_list = emb_list + [0.0] * (VEC_DIM - len(emb_list))
            emb_str = "[" + ",".join(map(str, emb_list[:VEC_DIM])) + "]"

            # 2. pgvector cosine similarity
            cur.execute(
                """SELECT c.id, c.text, c.source, 1 - (c.embedding <=> %s::vector) as sim
                   FROM corpus c
                   ORDER BY c.embedding <=> %s::vector
                   LIMIT 10""",
                (emb_str, emb_str),
            )
            cosine_rows = cur.fetchall()

            # 3. Sentence-level Jaccard
            cur.execute("SELECT text, source FROM corpus")
            corpus_rows = cur.fetchall()
            jaccard_results = sentence_jaccard(text, [(r[0], r[1]) for r in corpus_rows])

            # Merge: combine cosine + jaccard scores, take top 10
            jaccard_map = {(r["text"], r["source"]): r["jaccard"] for r in jaccard_results}
            merged = []
            seen = set()
            for r in cosine_rows:
                c_text, c_source, cos_sim = r[1], r[2], float(r[3])
                jacc = jaccard_map.get((c_text, c_source), 0.0)
                score = (cos_sim + jacc) / 2
                merged.append({
                    "text": c_text,
                    "source": c_source,
                    "score": round(score, 4),
                    "cosine": round(cos_sim, 4),
                    "jaccard": round(jacc, 4),
                })
                seen.add((c_text, c_source))
            for r in jaccard_results[:5]:
                if (r["text"], r["source"]) not in seen and r["jaccard"] > 0.1:
                    merged.append({
                        "text": r["text"],
                        "source": r["source"],
                        "score": round(r["jaccard"], 4),
                        "cosine": 0.0,
                        "jaccard": round(r["jaccard"], 4),
                    })
            merged = sorted(merged, key=lambda x: -x["score"])[:10]

            max_sim = float(cosine_rows[0][3]) if cosine_rows else 0.0

            # 4. AI-generated detection
            is_ai, ai_conf = detect_ai(text)
            ai_badge = is_ai and ai_conf >= 0.5

            cur.execute(
                """UPDATE documents SET status = 'completed', embedding = %s::vector,
                   similarity = %s, matches = %s, ai_generated_suspected = %s, ai_confidence = %s
                   WHERE id = %s""",
                (emb_str, max_sim, json.dumps(merged), ai_badge, ai_conf, doc_id),
            )
        conn.commit()
