"""Celery task: embedding (sentence-transformers), pgvector, sentence Jaccard, AI detection."""
import json
import os
import traceback

import psycopg
from pgvector.psycopg import register_vector
from celery_app import app

from embedding import embed
from jaccard_sentence import sentence_jaccard
from ai_detector import detect_ai

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
VEC_DIM = 384

MAX_RETRIES = 3
RETRY_BACKOFF = 10  # seconds, doubles each retry


def _match_reasons(cosine: float, jaccard: float):
    reasons = []
    if cosine >= 0.75:
        reasons.append("high_semantic")
    elif cosine >= 0.55:
        reasons.append("moderate_semantic")

    if jaccard >= 0.5:
        reasons.append("high_lexical_overlap")
    elif jaccard >= 0.3:
        reasons.append("lexical_overlap")

    if not reasons:
        reasons.append("weak_signal")
    return reasons


def _build_explanation(final_score: float, semantic: float, lexical: float, ai_conf):
    top_factors = []
    if semantic >= 0.8:
        top_factors.append("High semantic similarity with corpus candidates")
    elif semantic >= 0.6:
        top_factors.append("Moderate semantic similarity detected")

    if lexical >= 0.5:
        top_factors.append("Strong sentence-level lexical overlap found")
    elif lexical >= 0.3:
        top_factors.append("Some lexical overlap detected")

    if ai_conf is None:
        top_factors.append("AI signal unavailable")
    elif ai_conf >= 0.7:
        top_factors.append("AI-generated text signal is high")
    elif ai_conf >= 0.5:
        top_factors.append("AI-generated text signal is moderate")

    if not top_factors:
        top_factors.append("Low evidence of overlap")

    return {
        "final_score": round(final_score, 4),
        "score_breakdown": {
            "semantic": round(semantic, 4),
            "lexical": round(lexical, 4),
            "ai_risk": round(float(ai_conf), 4) if ai_conf is not None else None,
        },
        "top_factors": top_factors[:4],
        "disclaimer": "AI signal is supportive, not a plagiarism verdict.",
    }


def _record_failure(doc_id: str, error: str, retries: int):
    """Insert into failed_jobs and mark document as failed."""
    try:
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO failed_jobs (doc_id, error, retries) VALUES (%s, %s, %s)",
                    (doc_id, error[:2000], retries),
                )
                cur.execute(
                    "UPDATE documents SET status = 'failed' WHERE id = %s",
                    (doc_id,),
                )
            conn.commit()
    except Exception:
        pass


@app.task(bind=True, max_retries=MAX_RETRIES, default_retry_delay=RETRY_BACKOFF)
def process_document(self, doc_id: str):
    try:
        _do_process(doc_id)
    except Exception as exc:
        retries = self.request.retries
        if retries < MAX_RETRIES:
            raise self.retry(exc=exc, countdown=RETRY_BACKOFF * (2 ** retries))
        _record_failure(doc_id, traceback.format_exc(), retries)


def _do_process(doc_id: str):
    with psycopg.connect(DB_URL) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT text FROM documents WHERE id = %s", (doc_id,))
            row = cur.fetchone()
            if not row:
                return
            text = row[0]

            emb_list = embed([text])[0]
            if len(emb_list) != VEC_DIM:
                emb_list = emb_list + [0.0] * (VEC_DIM - len(emb_list))
            emb_str = "[" + ",".join(map(str, emb_list[:VEC_DIM])) + "]"

            cur.execute(
                """SELECT c.id, c.text, c.source, 1 - (c.embedding <=> %s::vector) as sim
                   FROM corpus c
                   ORDER BY c.embedding <=> %s::vector
                   LIMIT 10""",
                (emb_str, emb_str),
            )
            cosine_rows = cur.fetchall()

            cur.execute("SELECT text, source FROM corpus")
            corpus_rows = cur.fetchall()
            jaccard_results = sentence_jaccard(text, [(r[0], r[1]) for r in corpus_rows])

            jaccard_map = {(r["text"], r["source"]): r["jaccard"] for r in jaccard_results}
            overlap_map = {
                (r["text"], r["source"]): r.get("overlap_sentences", [])
                for r in jaccard_results
            }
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
                    "reasons": _match_reasons(cos_sim, jacc),
                    "overlap_sentences": overlap_map.get((c_text, c_source), [])[:3],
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
                        "reasons": _match_reasons(0.0, float(r["jaccard"])),
                        "overlap_sentences": r.get("overlap_sentences", [])[:3],
                    })
            merged = sorted(merged, key=lambda x: -x["score"])[:10]

            max_sim = float(cosine_rows[0][3]) if cosine_rows else 0.0
            max_jaccard = float(jaccard_results[0]["jaccard"]) if jaccard_results else 0.0

            is_ai, ai_conf = detect_ai(text)
            ai_badge = bool(is_ai and ai_conf is not None and ai_conf >= 0.5)
            explanation = _build_explanation(max_sim, max_sim, max_jaccard, ai_conf)
            matches_payload = {"items": merged, "explanation": explanation}

            cur.execute(
                """UPDATE documents SET status = 'completed', embedding = %s::vector,
                   similarity = %s, matches = %s, ai_generated_suspected = %s, ai_confidence = %s
                   WHERE id = %s""",
                (emb_str, max_sim, json.dumps(matches_payload), ai_badge, ai_conf, doc_id),
            )
        conn.commit()
