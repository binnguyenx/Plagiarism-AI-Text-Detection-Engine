"""Cosine Similarity & Jaccard Index."""
from typing import Dict


def cosine_sim(v1: Dict[str, float], v2: Dict[str, float]) -> float:
    keys = set(v1) | set(v2)
    dot = sum(v1.get(k, 0) * v2.get(k, 0) for k in keys)
    norm1 = sum(x * x for x in v1.values()) ** 0.5
    norm2 = sum(x * x for x in v2.values()) ** 0.5
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


def jaccard_index(set1: set, set2: set) -> float:
    if not set1 and not set2:
        return 1.0
    inter = len(set1 & set2)
    union = len(set1 | set2)
    return inter / union if union else 0.0
