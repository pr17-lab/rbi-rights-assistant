"""The paragraphs that are shown to an LLM for one question."""

from psycopg.rows import dict_row

from app.search import search

TOP = 5
MAX_CHARACTERS = 10_000

# The same fixed status filter as in search, so an old version is never mixed in.
PARTS_QUERY = """
SELECT chunk_id, para_ref, part, doc, locator, title, section_heading, version_date::text, status,
       other_note, applicability_note, complaints_received_from::text, text
FROM chunks
WHERE status IN ('current', 'in_force_for_older_cases')
  AND para_ref = ANY(%s)
"""


def paragraph_text(parts, matched_chunk_id):
    """The text to show, and whether it is the whole paragraph.

    A paragraph over 10,000 characters is too long to show, so only the matched part is used.
    """
    ordered = sorted(parts, key=lambda part: part["part"])
    whole = "\n".join(part["text"] for part in ordered)
    if len(whole) <= MAX_CHARACTERS:
        return whole, True
    matched = next(part for part in ordered if part["chunk_id"] == matched_chunk_id)
    return matched["text"], False


def build_source(parts, matched_chunk_id):
    """One source: the matched part's own fields, with the text to show."""
    matched = next(part for part in parts if part["chunk_id"] == matched_chunk_id)
    text, whole_paragraph = paragraph_text(parts, matched_chunk_id)
    fields = {name: value for name, value in matched.items() if name != "part"}
    return {**fields, "text": text, "whole_paragraph": whole_paragraph}


def get_sources(connection, question):
    """The top 5 paragraphs for a question, best first."""
    results = search(connection, question)[:TOP]
    para_refs = [result["para_ref"] for result in results]
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(PARTS_QUERY, (para_refs,)).fetchall()
    return [
        build_source([row for row in rows if row["para_ref"] == result["para_ref"]], result["chunk_id"])
        for result in results
    ]
