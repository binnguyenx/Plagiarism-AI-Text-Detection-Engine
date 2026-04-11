-- Migration: create IVFFlat index on corpus embeddings for fast cosine similarity.
-- Run AFTER seeding corpus (ivfflat requires existing rows to build lists).
-- lists=100 is tuned for corpus sizes 1K–50K. Increase for larger corpora.

CREATE INDEX IF NOT EXISTS idx_corpus_embedding
    ON corpus USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);

-- Raise ivfflat.probes at query time for accuracy vs speed tradeoff:
-- SET ivfflat.probes = 10;
