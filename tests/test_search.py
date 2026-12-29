"""Checks on meaning, keyword and hybrid search.

The database tests need DATABASE_URL in .env and a loaded chunks table.
"""

import json
import os

import pytest
from dotenv import load_dotenv

from app import search as search_module
from app.db import connect
from app.search import (
    MEANING_QUERY,
    embed_question,
    fuse,
    keyword_search,
    meaning_search,
    one_per_paragraph,
    run_query,
    search,
)
from ingest.extract import EMBED_MODEL, ROOT
from ingest.load import embed, read_chunks

load_dotenv(ROOT / ".env")
needs_database = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL is missing from .env, so the database was not tested"
)

MODES = ("meaning", "keyword", "hybrid")
RESULT_FIELDS = {
    "rank", "chunk_id", "para_ref", "status", "version_date", "text", "meaning_rank", "keyword_rank", "other_parts",
}
AWKWARD_QUESTIONS = [
    "What's my bank's fee?",
    "fees & charges | late: 5%",
    r"C:\new\path fee",
    "\N{GRINNING FACE} locker",
    """https://example.com/a?b="c"&d='e' charges""",
]


@pytest.fixture(scope="module")
def connection():
    with connect() as open_connection:
        yield open_connection


@pytest.fixture(scope="module")
def dev_questions():
    with open(ROOT / "evals/dev/questions.jsonl", encoding="utf-8") as file:
        return [json.loads(line)["question"] for line in file]


def row(chunk_id, para_ref):
    return {"chunk_id": chunk_id, "para_ref": para_ref}


# Without the database


def test_rrf_scores_match_the_hand_calculation():
    # a: 1/61 + 1/62    c: 1/63 + 1/61    b: 1/62    d: 1/63
    scores = fuse(["a", "b", "c"], ["c", "a", "d"])
    assert [chunk_id for chunk_id, _ in scores] == ["a", "c", "b", "d"]
    assert [score for _, score in scores] == pytest.approx([0.0325225, 0.0322665, 0.0161290, 0.0158730], abs=1e-7)


def test_rrf_ties_are_broken_by_chunk_id():
    assert [chunk_id for chunk_id, _ in fuse(["z"], ["y"])] == ["y", "z"]


def test_one_result_per_paragraph_keeps_the_best_part():
    ranked = [row("p1_2", "x:1"), row("p2_1", "x:2"), row("p1_3", "x:1"), row("p1_1", "x:1"), row("p3_1", "x:3")]
    results = one_per_paragraph(ranked)
    assert [(result["rank"], result["chunk_id"], result["other_parts"]) for result in results] == [
        (1, "p1_2", ["p1_3", "p1_1"]),
        (2, "p2_1", []),
        (3, "p3_1", []),
    ]


def test_the_question_prefix_is_on_by_default_and_can_be_turned_off():
    prefix = "Represent this sentence for searching relevant passages: "
    question = "Can the bank charge me a late fee?"
    with_prefix, without_prefix = embed([prefix + question, question])
    assert embed_question(question) == pytest.approx(with_prefix, abs=1e-5)
    assert embed_question(question, use_prefix=False) == pytest.approx(without_prefix, abs=1e-5)
    assert with_prefix != pytest.approx(without_prefix, abs=1e-3)


def test_questions_and_chunks_use_the_same_model():
    assert search_module.EMBED_MODEL == EMBED_MODEL


def test_an_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        search(None, "late fee", mode="other")


def test_the_model_runs_on_one_thread(monkeypatch):
    calls = []
    monkeypatch.setattr(search_module, "TextEmbedding", lambda *names, **options: calls.append((names, options)))
    # __wrapped__ skips the cache, so the real model stays loaded for the other tests.
    search_module.load_model.__wrapped__()
    assert calls == [((EMBED_MODEL,), {"threads": 1})]


# With the database


@needs_database
def test_no_superseded_chunk_is_ever_returned(connection, dev_questions):
    # The status comes from the files, not from the search results.
    status = {chunk["chunk_id"]: chunk["status"] for chunk in read_chunks()}
    assert len(dev_questions) == 30
    for number, question in enumerate(dev_questions, start=1):
        for mode in MODES:
            results = search(connection, question, mode=mode)
            assert results, (number, mode)
            returned = [result["chunk_id"] for result in results]
            returned += [chunk_id for result in results for chunk_id in result["other_parts"]]
            superseded = sum(status[chunk_id] == "superseded" for chunk_id in returned)
            assert superseded == 0, (number, mode)


@needs_database
def test_results_have_every_field_and_one_row_per_paragraph(connection, dev_questions):
    for mode in MODES:
        results = search(connection, dev_questions[0], mode=mode)
        assert all(set(result) == RESULT_FIELDS for result in results), mode
        assert all(isinstance(result["version_date"], str) for result in results), mode
        assert json.dumps(results), mode
        assert [result["rank"] for result in results] == list(range(1, len(results) + 1)), mode
        para_refs = [result["para_ref"] for result in results]
        assert len(para_refs) == len(set(para_refs)), mode


@needs_database
def test_ranks_come_from_the_two_lists(connection, dev_questions):
    question = dev_questions[0]
    meaning = [found["chunk_id"] for found in meaning_search(connection, question)]
    keyword = [found["chunk_id"] for found in keyword_search(connection, question)]
    assert len(meaning) == 20
    assert len(keyword) <= 20
    for result in search(connection, question, mode="hybrid"):
        for ids, name in ((meaning, "meaning_rank"), (keyword, "keyword_rank")):
            chunk_id = result["chunk_id"]
            expected = ids.index(chunk_id) + 1 if chunk_id in ids else None
            assert result[name] == expected, name


@needs_database
def test_the_default_is_meaning_search_with_no_keyword_query(connection, dev_questions, monkeypatch):
    queries = []

    def recorded_query(connection, query, value):
        queries.append(query)
        return run_query(connection, query, value)

    monkeypatch.setattr(search_module, "run_query", recorded_query)
    for question in dev_questions[:5]:
        queries.clear()
        default = search(connection, question)
        assert queries == [MEANING_QUERY]
        same = default == search(connection, question, mode="meaning")
        assert same


@needs_database
def test_a_long_question_gets_a_keyword_hit(connection, dev_questions):
    assert keyword_search(connection, max(dev_questions, key=len))


@needs_database
@pytest.mark.parametrize("question", AWKWARD_QUESTIONS, ids=["quotes", "operators", "backslashes", "emoji", "web"])
def test_awkward_questions_do_not_crash(connection, question):
    for mode in MODES:
        assert search(connection, question, mode=mode), mode


@needs_database
def test_a_question_of_only_common_words_still_gets_meaning_results(connection):
    assert keyword_search(connection, "is it the") == []
    assert search(connection, "is it the", mode="keyword") == []
    assert search(connection, "is it the", mode="meaning")
    assert search(connection, "is it the", mode="hybrid")


@needs_database
def test_the_same_question_gives_the_same_order(connection, dev_questions):
    for question in dev_questions[:5]:
        for mode in MODES:
            first = [result["chunk_id"] for result in search(connection, question, mode=mode)]
            second = [result["chunk_id"] for result in search(connection, question, mode=mode)]
            assert first == second, mode


@needs_database
def test_a_short_relevant_text_beats_a_long_repetitive_one():
    short = "The bank must refund a late fee."
    long = "The fee schedule of the branch lists many other unrelated items for general reading. " * 40
    # Its own connection: the temporary table hides the real one here, and is dropped at the end.
    with connect() as own_connection:
        own_connection.execute(
            """
            CREATE TEMP TABLE chunks (
                chunk_id text, para_ref text, status text, version_date date, text text,
                search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
            ) ON COMMIT DROP
            """
        )
        for chunk_id, text in (("a_long", long), ("b_short", short)):
            own_connection.execute(
                "INSERT INTO pg_temp.chunks VALUES (%s, %s, 'current', '2026-01-01', %s)", (chunk_id, chunk_id, text)
            )
        found = keyword_search(own_connection, "Can I get a refund of a late fee?")
    assert [result["chunk_id"] for result in found] == ["b_short", "a_long"]
