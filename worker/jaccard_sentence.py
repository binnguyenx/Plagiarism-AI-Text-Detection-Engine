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
    Returns list of {text, source, jaccard, overlap_sentences}.
    """
    query_sents = _split_sentences(query_text)
    query_sets = [_tokenize(s) for s in query_sents]

    results = []
    for corp_text, source in corpus_texts:
        corp_sents = _split_sentences(corp_text)
        corp_sets = [_tokenize(s) for s in corp_sents]
        max_j = 0.0
        sentence_pairs = []
        for q_idx, qs in enumerate(query_sets):
            for idx, cs in enumerate(corp_sets):
                if not qs and not cs:
                    j = 1.0
                elif not qs or not cs:
                    j = 0.0
                else:
                    j = len(qs & cs) / len(qs | cs)
                max_j = max(max_j, j)
                if j > 0:
                    sentence_pairs.append(
                        {
                            "query_sentence": query_sents[q_idx],
                            "matched_sentence": corp_sents[idx],
                            "jaccard": round(j, 4),
                        }
                    )

        sentence_pairs.sort(key=lambda x: -x["jaccard"])
        overlap_sentences = sentence_pairs[:3]
        results.append(
            {
                "text": corp_text,
                "source": source,
                "jaccard": max_j,
                "overlap_sentences": overlap_sentences,
            }
        )
    return sorted(results, key=lambda x: -x["jaccard"])
