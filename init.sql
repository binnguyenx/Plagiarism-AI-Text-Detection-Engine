CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY,
    text TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'processing',
    embedding vector(384),
    similarity FLOAT,
    matches JSONB,
    ai_generated_suspected BOOLEAN,
    ai_confidence FLOAT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS corpus (
    id SERIAL PRIMARY KEY,
    text TEXT NOT NULL,
    source VARCHAR(255),
    embedding vector(384) NOT NULL
);

-- Migration: add AI detection columns if missing (for existing DBs)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='documents' AND column_name='ai_generated_suspected') THEN
    ALTER TABLE documents ADD COLUMN ai_generated_suspected BOOLEAN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='documents' AND column_name='ai_confidence') THEN
    ALTER TABLE documents ADD COLUMN ai_confidence FLOAT;
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS failed_jobs (
    id SERIAL PRIMARY KEY,
    doc_id UUID NOT NULL REFERENCES documents(id),
    error TEXT,
    retries INT DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'pending_retry',
    retry_count INT NOT NULL DEFAULT 0,
    last_retry_at TIMESTAMPTZ,
    retried_by VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_failed_jobs_doc ON failed_jobs(doc_id);
CREATE INDEX IF NOT EXISTS idx_failed_jobs_status_created ON failed_jobs(status, created_at DESC);

CREATE TABLE IF NOT EXISTS admin_actions (
    id SERIAL PRIMARY KEY,
    action VARCHAR(50) NOT NULL,
    target_type VARCHAR(30) NOT NULL,
    target_id VARCHAR(100) NOT NULL,
    actor VARCHAR(100) NOT NULL,
    payload_json JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- IVFFlat index — run after seeding >=1000 rows for optimal performance
-- CREATE INDEX idx_corpus_embedding ON corpus USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
