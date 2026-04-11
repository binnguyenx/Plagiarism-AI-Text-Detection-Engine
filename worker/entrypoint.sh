#!/bin/sh
python seed_corpus.py 2>/dev/null || true
python -c "
import os, psycopg
db = os.getenv('DATABASE_URL', 'postgres://postgres:postgres@localhost:5432/similarity')
with psycopg.connect(db) as conn:
    with conn.cursor() as cur:
        cur.execute('''CREATE INDEX IF NOT EXISTS idx_corpus_embedding
            ON corpus USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)''')
    conn.commit()
    print('IVFFlat index ensured.')
" 2>/dev/null || true
exec "$@"
