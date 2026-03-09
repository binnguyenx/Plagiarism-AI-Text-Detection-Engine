"""Sentence-level Jaccard Index between query and corpus sentences."""
import re
from typing import List, Tuple


def _tokenize(s: str) -> set:
    s = re.sub(r"[^\w\s]", " ", s.lower())
    return {w for w in s.split() if len(w) > 1}


def _split_sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]


def sentence_jaccard(query_text: str, corpus_texts: List[Tuple[str, str]]) -> List[dict]:
    """
    For each corpus (text, source), compute max sentence-level Jaccard with query.
    Returns list of {text, source, jaccard}.
    """
    query_sents = _split_sentences(query_text)
    query_sets = [_tokenize(s) for s in query_sents]

    results = []
    for corp_text, source in corpus_texts:
        corp_sents = _split_sentences(corp_text)
        corp_sets = [_tokenize(s) for s in corp_sents]
        max_j = 0.0
        for qs in query_sets:
            for cs in corp_sets:
                if not qs and not cs:
                    j = 1.0
                elif not qs or not cs:
                    j = 0.0
                else:
                    j = len(qs & cs) / len(qs | cs)
                max_j = max(max_j, j)
        results.append({"text": corp_text, "source": source, "jaccard": max_j})
    return sorted(results, key=lambda x: -x["jaccard"])
