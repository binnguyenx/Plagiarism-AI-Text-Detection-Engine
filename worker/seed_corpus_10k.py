"""Generate and seed 10K+ synthetic corpus entries for benchmarking.

Each entry is a unique sentence built from domain vocabulary so embeddings
are meaningful (not random noise). Embeddings are computed in batches.
"""
import os
import random

import psycopg
from pgvector.psycopg import register_vector

from embedding import embed

DB_URL = os.getenv("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/similarity")
VEC_DIM = 384
TARGET_ROWS = 10_000
BATCH_SIZE = 256

SUBJECTS = [
    "Machine learning", "Deep learning", "Neural networks", "Natural language processing",
    "Computer vision", "Reinforcement learning", "Transfer learning", "Generative AI",
    "Data mining", "Bayesian inference", "Graph algorithms", "Attention mechanisms",
    "Transformer models", "Recurrent networks", "Convolutional networks", "Autoencoders",
    "Gradient descent", "Feature engineering", "Dimensionality reduction", "Clustering",
]
VERBS = [
    "enables", "improves", "automates", "transforms", "accelerates",
    "optimizes", "simplifies", "enhances", "supports", "facilitates",
]
OBJECTS = [
    "classification tasks", "pattern recognition", "text generation",
    "image segmentation", "anomaly detection", "recommendation systems",
    "speech recognition", "sentiment analysis", "language translation",
    "knowledge extraction", "data augmentation", "model interpretability",
]
CONTEXTS = [
    "in production systems", "across large datasets", "for real-time inference",
    "with limited labeled data", "on edge devices", "in distributed environments",
    "using cloud infrastructure", "for scientific research", "in healthcare applications",
    "within autonomous vehicles",
]


def generate_sentence(i: int) -> str:
    random.seed(i)
    return (
        f"{random.choice(SUBJECTS)} {random.choice(VERBS)} "
        f"{random.choice(OBJECTS)} {random.choice(CONTEXTS)}."
    )


def main():
    sentences = [generate_sentence(i) for i in range(TARGET_ROWS)]
    sources = [f"Synthetic-{i:05d}" for i in range(TARGET_ROWS)]

    print(f"Embedding {TARGET_ROWS} sentences in batches of {BATCH_SIZE}...")
    all_embs = []
    for start in range(0, TARGET_ROWS, BATCH_SIZE):
        batch = sentences[start : start + BATCH_SIZE]
        embs = embed(batch)
        all_embs.extend(embs)
        if (start // BATCH_SIZE) % 10 == 0:
            print(f"  batch {start // BATCH_SIZE + 1}/{(TARGET_ROWS + BATCH_SIZE - 1) // BATCH_SIZE}")

    print("Inserting into corpus table...")
    with psycopg.connect(DB_URL) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("DELETE FROM corpus")
            for i in range(TARGET_ROWS):
                emb = all_embs[i]
                if len(emb) < VEC_DIM:
                    emb = emb + [0.0] * (VEC_DIM - len(emb))
                emb_str = "[" + ",".join(map(str, emb[:VEC_DIM])) + "]"
                cur.execute(
                    "INSERT INTO corpus (text, source, embedding) VALUES (%s, %s, %s::vector)",
                    (sentences[i], sources[i], emb_str),
                )
        conn.commit()
    print(f"Seeded {TARGET_ROWS} corpus entries.")


if __name__ == "__main__":
    main()
