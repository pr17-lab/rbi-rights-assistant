"""The three systems the app is compared with.

A: search all versions, old rules included. Shows the matched part.
B: the app's own search. Shows the matched part.
D: no search. Shows the whole of the right documents.

Old rules can be searched only here, never in app/.
"""

import time

from psycopg.rows import dict_row

from app.answer import build_prompt, check_reply
from app.db import with_connection
from app.instructions import INSTRUCTIONS, INSTRUCTIONS_VERSION
from app.search import MEANING_QUERY, embed_question, run_query, search
from app.sources import TOP
from ingest.load import read_chunks

BASELINE_VERSION = "baseline-v1"

BASELINE_INSTRUCTIONS = """\
You answer questions from bank customers in India, using only the sources you are given.
If the sources do not answer the question, set status to "refused".
In "sources", list the label of every source you used, such as S2.
Write plain English in under 150 words. Do not write source labels in the answer text.
"""

# The app's own query without its status filter, so nothing else can differ.
STATUS_LINE = "WHERE status IN ('current', 'in_force_for_older_cases')\n"
ALL_VERSIONS_QUERY = MEANING_QUERY.replace(STATUS_LINE, "")

# No status filter: A needs old chunks here too. B only asks for chunks the app's search returned.
FIELDS_QUERY = """
SELECT chunk_id, para_ref, doc, locator, title, section_heading, version_date::text, status,
       other_note, applicability_note, complaints_received_from::text, text
FROM chunks
WHERE chunk_id = ANY(%s)
"""


# Sources


def matched_parts(connection, results):
    """One source per search result, in the same order, with only the part that matched."""
    chunk_ids = [result["chunk_id"] for result in results]
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = {row["chunk_id"]: row for row in cursor.execute(FIELDS_QUERY, (chunk_ids,)).fetchall()}
    return [rows[chunk_id] for chunk_id in chunk_ids]


def all_versions(connection, question):
    """System A: the top 5. The old and the new copy of a paragraph are two results."""
    best = {}
    for chunk in run_query(connection, ALL_VERSIONS_QUERY, str(embed_question(question))):
        # The first part found is the best one, so later parts of the same version are dropped.
        best.setdefault((chunk["para_ref"], chunk["version_date"]), chunk)
    return matched_parts(connection, list(best.values())[:TOP])


def current_only(connection, question):
    """System B: the top 5 of the app's own search."""
    return matched_parts(connection, search(connection, question)[:TOP])


def whole_documents(expected_paragraphs):
    """System D: every paragraph of the right documents, in file order, without a length limit."""
    if not expected_paragraphs:
        raise ValueError("System D needs expected paragraphs: this question has no right document")
    docs = {para_ref.split(":")[0] for para_ref in expected_paragraphs}
    # A question about the older Ombudsman scheme gets both schemes.
    if "ombudsman-scheme-2021" in docs:
        docs.add("ombudsman-scheme-2026")

    paragraphs = {}
    for chunk in read_chunks():
        if chunk["doc"] in docs and chunk["status"] != "superseded":
            paragraphs.setdefault(chunk["para_ref"], []).append(chunk)

    sources = []
    for parts in paragraphs.values():
        ordered = sorted(parts, key=lambda part: part["part"])
        first = ordered[0]
        sources.append(
            {
                **first,
                "text": "\n".join(part["text"] for part in ordered),
                # The files have these two only for the Ombudsman schemes.
                "applicability_note": first.get("applicability_note"),
                "complaints_received_from": first.get("complaints_received_from"),
            }
        )
    return sources


# Asking


def find_sources(system, question):
    if system == "D":
        return whole_documents(question["expected_paragraphs"])
    find = {"A": all_versions, "B": current_only}[system]
    return with_connection(lambda connection: find(connection, question["question"]))


def instructions_for(system):
    """The instructions a system sends, and their version."""
    if system == "D":
        return INSTRUCTIONS, INSTRUCTIONS_VERSION
    return BASELINE_INSTRUCTIONS, BASELINE_VERSION


def ask(system, question, call_llm):
    """Ask one question, a line of the questions file, with system A, B or D.

    Returns the checked reply, with everything that was sent and received.
    """
    sources = find_sources(system, question)
    instructions, version = instructions_for(system)
    prompt = build_prompt(question["question"], sources)

    # The database lock is free again here.
    start = time.perf_counter()
    reply = call_llm(instructions, prompt)
    seconds = round(time.perf_counter() - start, 1)

    return {
        **check_reply(reply["text"], sources),
        "sources": sources,
        "instructions": instructions,
        "instructions_version": version,
        "prompt": prompt,
        "reply_text": reply["text"],
        "model": reply["model"],
        "input_tokens": reply["input_tokens"],
        "output_tokens": reply["output_tokens"],
        "seconds": seconds,
    }
