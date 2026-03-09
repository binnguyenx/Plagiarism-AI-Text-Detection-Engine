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

-- Create index after seeding: CREATE INDEX idx_corpus_embedding ON corpus USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
