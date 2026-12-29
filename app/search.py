"""Meaning, keyword and hybrid search over the chunks table."""

from functools import lru_cache

from fastembed import TextEmbedding
from psycopg.rows import dict_row

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUESTION_PREFIX = "Represent this sentence for searching relevant passages: "
CANDIDATES = 20
RRF_K = 60

# Both queries contain the same fixed status filter, so an old version is never a candidate.
MEANING_QUERY = """
SELECT chunk_id, para_ref, status, version_date::text, text
FROM chunks
WHERE status IN ('current', 'in_force_for_older_cases')
ORDER BY embedding <=> %s::vector, chunk_id
LIMIT %s
"""

# The question's own stemmed words, joined with OR. With no words left the query is
# NULL, which matches nothing.
# The 2 divides the score by the text's length, so long paragraphs don't win just by being long.
KEYWORD_QUERY = """
WITH question AS (
    SELECT string_agg(quote_literal(word), ' | ')::tsquery AS query
    FROM unnest(tsvector_to_array(to_tsvector('english', %s))) AS word
)
SELECT chunk_id, para_ref, status, version_date::text, text
FROM chunks, question
WHERE status IN ('current', 'in_force_for_older_cases')
  AND search_vector @@ query
ORDER BY ts_rank_cd(search_vector, query, 2) DESC, chunk_id
LIMIT %s
"""


@lru_cache(maxsize=1)
def load_model():
    """The embedding model, loaded once. One thread keeps memory low on the small live server."""
    return TextEmbedding(EMBED_MODEL, threads=1)


def embed_question(question, use_prefix=True):
    """The question as a vector. The prefix is for questions only, never for chunks."""
    text = QUESTION_PREFIX + question if use_prefix else question
    return next(iter(load_model().embed([text]))).tolist()


def run_query(connection, query, value):
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(query, (value, CANDIDATES)).fetchall()


def meaning_search(connection, question, use_prefix=True):
    """The 20 chunks closest in meaning, best first."""
    return run_query(connection, MEANING_QUERY, str(embed_question(question, use_prefix)))


def keyword_search(connection, question):
    """Up to 20 chunks that share words with the question, best first."""
    return run_query(connection, KEYWORD_QUERY, question)


def fuse(*ranked_lists):
    """Reciprocal Rank Fusion: (chunk_id, score) pairs, best first."""
    scores = {}
    for ranked in ranked_lists:
        for rank, chunk_id in enumerate(ranked, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def one_per_paragraph(ranked_chunks):
    """Keep the best-ranked chunk of each paragraph and list its dropped parts, best first."""
    results = {}
    for chunk in ranked_chunks:
        kept = results.get(chunk["para_ref"])
        if kept:
            kept["other_parts"].append(chunk["chunk_id"])
        else:
            results[chunk["para_ref"]] = {"rank": len(results) + 1, **chunk, "other_parts": []}
    return list(results.values())


def search(connection, question, mode="meaning", use_prefix=True):
    """Ranked results, one per paragraph. The mode is meaning, keyword or hybrid."""
    if mode not in ("meaning", "keyword", "hybrid"):
        raise ValueError(f"Unknown search mode: {mode}")
    meaning = meaning_search(connection, question, use_prefix) if mode != "keyword" else []
    keyword = keyword_search(connection, question) if mode != "meaning" else []

    chunks = {chunk["chunk_id"]: chunk for chunk in meaning + keyword}
    meaning_ids = [chunk["chunk_id"] for chunk in meaning]
    keyword_ids = [chunk["chunk_id"] for chunk in keyword]
    meaning_ranks = {chunk_id: rank for rank, chunk_id in enumerate(meaning_ids, start=1)}
    keyword_ranks = {chunk_id: rank for rank, chunk_id in enumerate(keyword_ids, start=1)}

    # With only one list, fusing keeps that list's own order.
    ranked = [
        {
            **chunks[chunk_id],
            "meaning_rank": meaning_ranks.get(chunk_id),
            "keyword_rank": keyword_ranks.get(chunk_id),
        }
        for chunk_id, _ in fuse(meaning_ids, keyword_ids)
    ]
    return one_per_paragraph(ranked)
