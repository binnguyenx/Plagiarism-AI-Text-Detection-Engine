"""AI-generated text detection: classify AI vs human (followsci/bert-ai-text-detector)."""
from typing import Tuple

_detector = None


def _get_detector():
    global _detector
    if _detector is None:
        from transformers import pipeline
        _detector = pipeline(
            "text-classification",
            model="followsci/bert-ai-text-detector",
            top_k=None,
        )
    return _detector


def detect_ai(text: str) -> Tuple[bool, float]:
    """Returns (is_ai: bool, confidence: float). Label 0=Human, 1=AI."""
    if not text or len(text.strip()) < 20:
        return False, 0.0
    try:
        pipe = _get_detector()
        truncated = text[:2000] if len(text) > 2000 else text
        out = pipe(truncated, truncation=True, max_length=512)[0]
        ai_score = 0.0
        for item in out:
            label = str(item["label"]).upper()
            score = float(item["score"])
            if "1" in label or "AI" in label or "LABEL_1" in label:
                ai_score = score
                break
        return ai_score >= 0.5, ai_score
    except Exception:
        return False, 0.0
