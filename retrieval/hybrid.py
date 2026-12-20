import re


_STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been",
    "before", "between", "does", "from", "have", "into", "more", "most",
    "only", "other", "should", "than", "that",     "the", "their", "there", "these",
    "they", "this", "those", "through", "what", "when", "where", "which",
    "while", "with", "would",
}


def query_terms(query: str, limit: int = 6) -> list[str]:
    terms = re.findall(r"[a-z0-9][a-z0-9-]{2,}", query.lower())
    return list(dict.fromkeys(term for term in terms if term not in _STOP_WORDS))[:limit]


def reciprocal_rank_fusion(rankings: list[list[dict]], limit: int, rank_constant: int = 60) -> list[dict]:
    scores = {}
    candidates = {}
    for ranking in rankings:
        for rank, candidate in enumerate(ranking, 1):
            key = candidate["id"]
            scores[key] = scores.get(key, 0.0) + 1.0 / (rank_constant + rank)
            candidates[key] = {**candidates.get(key, {}), **candidate}
    ordered = sorted(scores, key=scores.get, reverse=True)[:limit]
    return [{**candidates[key], "score": scores[key]} for key in ordered]
