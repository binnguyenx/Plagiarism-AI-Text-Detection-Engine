"""API: receive text → preprocess → vectorize → compare → JSON report."""
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from text_processor import tokenize, remove_stop_words, tfidf_vector, idf
from similarity import cosine_sim, jaccard_index

app = FastAPI(title="Document Similarity API")

CORPUS_PATH = Path(__file__).parent / "corpus.json"


def load_corpus():
    with open(CORPUS_PATH, encoding="utf-8") as f:
        return json.load(f)


class CheckRequest(BaseModel):
    text: str


@app.post("/api/check")
def check_similarity(req: CheckRequest):
    """Preprocess + vectorize + compare with corpus."""
    corpus = load_corpus()
    docs = []
    for item in corpus:
        tokens = remove_stop_words(tokenize(item["text"]))
        docs.append(tokens)

    idf_dict = idf(docs)
    query_tokens = remove_stop_words(tokenize(req.text))
    query_vec = tfidf_vector(query_tokens, idf_dict)
    query_set = set(query_tokens)

    matches = []
    max_cosine = 0.0
    for i, item in enumerate(corpus):
        doc_tokens = docs[i]
        doc_vec = tfidf_vector(doc_tokens, idf_dict)
        doc_set = set(doc_tokens)
        cos = cosine_sim(query_vec, doc_vec)
        jacc = jaccard_index(query_set, doc_set)
        score = (cos + jacc) / 2
        if score > 0.1:
            matches.append({
                "text": item["text"],
                "source": item["source"],
                "score": round(score, 4),
                "cosine": round(cos, 4),
                "jaccard": round(jacc, 4),
            })
        max_cosine = max(max_cosine, cos)

    ai_badge = max_cosine > 0.85 and len(matches) >= 2
    return {
        "similarity": round(max_cosine, 4),
        "ai_generated_suspected": ai_badge,
        "matches": sorted(matches, key=lambda x: -x["score"])[:10],
    }


@app.get("/api/mock")
def mock_response():
    """Fake response for UI demo."""
    return {
        "similarity": 0.92,
        "ai_generated_suspected": True,
        "matches": [
            {"text": "Machine learning is a subset of artificial intelligence.", "source": "Paper A", "score": 0.98, "cosine": 0.97, "jaccard": 0.99},
            {"text": "Deep learning uses neural networks with multiple layers.", "source": "Paper C", "score": 0.75, "cosine": 0.74, "jaccard": 0.76},
        ],
    }


FRONTEND = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")
