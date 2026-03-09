"""Tokenization, stop words removal, TF-IDF (self-coded)."""
import re
from collections import Counter
from typing import List

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "as", "is", "was", "are", "were", "be",
    "been", "being", "have", "has", "had", "do", "does", "did", "will",
    "would", "could", "should", "may", "might", "must", "can", "this",
    "that", "these", "those", "it", "its", "they", "them", "their",
}


def tokenize(text: str) -> List[str]:
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return [w for w in text.split() if len(w) > 1]


def remove_stop_words(tokens: List[str]) -> List[str]:
    return [t for t in tokens if t not in STOP_WORDS]


def tf(tokens: List[str]) -> dict:
    cnt = Counter(tokens)
    n = len(tokens)
    return {w: c / n for w, c in cnt.items()} if n else {}


def idf(docs: List[List[str]]) -> dict:
    n_docs = len(docs)
    df = Counter()
    for doc in docs:
        for w in set(doc):
            df[w] += 1
    return {w: (n_docs / (df[w] + 1)) ** 0.5 for w in df}


def tfidf_vector(tokens: List[str], idf_dict: dict) -> dict:
    tf_dict = tf(tokens)
    return {w: tf_dict[w] * idf_dict.get(w, 1) for w in tf_dict}
