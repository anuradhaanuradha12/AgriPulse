"""
Symptom keyword matching against the crop disease and pest knowledge base.

Used by the consultation AI first pass so a farmer's description ("brown spots with
yellow halos", "white powder on leaves") is matched to a documented problem instead of
being answered with a generic farm report. Matching only ranks entries that already
exist in services.knowledge_base - it never invents a diagnosis or a dose.
"""
import re

from services.knowledge_base import DISEASES, PESTS

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "these", "those", "from", "have", "has",
    "had", "are", "was", "were", "been", "being", "will", "would", "could", "should",
    "can", "not", "but", "its", "our", "their", "they", "them", "you", "your", "his",
    "her", "she", "him", "who", "what", "when", "where", "why", "how", "all", "any",
    "some", "more", "most", "very", "much", "many", "also", "then", "than", "there",
    "here", "now", "after", "before", "over", "under", "into", "onto", "about", "again",
    "leaf", "leaves", "plant", "plants", "crop", "crops", "field", "farm", "problem",
    "spreading", "spread", "fast", "please", "help", "getting", "started", "start",
}


def _tokens(text):
    words = re.findall(r"[a-z]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS}


def match_problems(text, limit=3, min_score=3):
    """
    Rank knowledge-base problems by keyword overlap with the farmer's description.
    Returns a list of dicts, best first. Empty list when nothing matches strongly.
    """
    query = _tokens(text)
    if not query:
        return []

    candidates = []
    for key, info in DISEASES.items():
        candidates.append((key, info, "disease"))
    for key, info in PESTS.items():
        candidates.append((key, info, "pest"))

    scored = []
    for key, info, kind in candidates:
        haystack = _tokens(" ".join(str(info.get(f, "")) for f in
                                    ("name", "symptoms", "conditions", "type", "pathogen")))
        name_words = _tokens(info.get("name", ""))
        score = len(query & haystack) + 2 * len(query & name_words)
        if score >= min_score:
            scored.append((score, key, info, kind))

    scored.sort(key=lambda row: -row[0])
    out = []
    for score, key, info, kind in scored[:limit]:
        out.append({
            "key": key,
            "kind": kind,
            "score": score,
            "name": info.get("name", key),
            "pathogen": info.get("pathogen"),
            "type": info.get("type"),
            "symptoms": info.get("symptoms"),
            "conditions": info.get("conditions"),
            "management": list(info.get("prevention") or info.get("management") or []),
        })
    return out
