"""Checks on the sources that are shown to an LLM.

The database tests need DATABASE_URL in .env and a loaded chunks table.
Failures show counts only, never which paragraphs a question returned.
"""

import json
import os
from collections import defaultdict

import pytest
from dotenv import load_dotenv

from app import sources as sources_module
from app.db import connect
from app.sources import get_sources, paragraph_text
from ingest.extract import ROOT
from ingest.load import read_chunks

load_dotenv(ROOT / ".env")
needs_database = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL is missing from .env, so the database was not tested"
)

SOURCE_FIELDS = {
    "chunk_id", "para_ref", "doc", "locator", "title", "section_heading", "version_date", "status",
    "other_note", "applicability_note", "complaints_received_from", "text", "whole_paragraph",
}


@pytest.fixture(scope="module")
def connection():
    with connect() as open_connection:
        yield open_connection


def part(number, text, para_ref="x:1"):
    return {"chunk_id": f"{para_ref}_{number}", "para_ref": para_ref, "part": number, "text": text}


def searchable_paragraphs():
    """The parts of every searchable paragraph, from the files."""
    paragraphs = defaultdict(list)
    for chunk in read_chunks():
        if chunk["status"] != "superseded":
            paragraphs[chunk["para_ref"]].append(chunk)
    return paragraphs


# Without the database


def test_parts_are_joined_in_part_order():
    # Part 10 must come after part 2, so the order is by number, not by text.
    parts = [part(10, "last"), part(2, "second"), part(1, "first")]
    assert paragraph_text(parts, "x:1_2") == ("first\nsecond\nlast", True)


def test_exactly_10000_characters_gives_the_whole_paragraph():
    parts = [part(1, "a" * 5000), part(2, "b" * 4999)]
    assert paragraph_text(parts, "x:1_2") == ("a" * 5000 + "\n" + "b" * 4999, True)


def test_10001_characters_gives_only_the_matched_part():
    parts = [part(1, "a" * 5000), part(2, "b" * 5000)]
    assert paragraph_text(parts, "x:1_2") == ("b" * 5000, False)


def test_five_sources_in_search_order_from_one_query(monkeypatch):
    found = [{"chunk_id": f"x:{number}_1", "para_ref": f"x:{number}"} for number in (6, 2, 5, 1, 4, 3)]
    monkeypatch.setattr(sources_module, "search", lambda connection, question: found)
    asked = []

    class FakeConnection:
        """Stands in for the connection, its cursor and the query result."""

        def cursor(self, row_factory=None):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *error):
            return False

        def execute(self, query, values):
            asked.append(values)
            return self

        def fetchall(self):
            return [part(1, f"text {number}", f"x:{number}") for number in (1, 2, 4, 5, 6)]

    sources = get_sources(FakeConnection(), "any question")
    assert [source["para_ref"] for source in sources] == ["x:6", "x:2", "x:5", "x:1", "x:4"]
    assert [source["text"] for source in sources] == ["text 6", "text 2", "text 5", "text 1", "text 4"]
    assert asked == [(["x:6", "x:2", "x:5", "x:1", "x:4"],)]


# With the database


@needs_database
def test_split_paragraphs_equal_the_joined_parts_in_the_files(connection, monkeypatch):
    split = {para_ref: parts for para_ref, parts in searchable_paragraphs().items() if len(parts) > 1}
    assert len(split) == 37
    # The last part is the one that matched, so a wrong order or a missing part shows.
    found = [{"chunk_id": parts[-1]["chunk_id"], "para_ref": para_ref} for para_ref, parts in split.items()]

    sources = []
    for start in range(0, len(found), 5):
        monkeypatch.setattr(sources_module, "search", lambda connection, question: found[start : start + 5])
        sources += get_sources(connection, "any question")

    assert len(sources) == 37
    too_long = 0
    for source in sources:
        parts = split[source["para_ref"]]
        joined = "\n".join(chunk["text"] for chunk in sorted(parts, key=lambda chunk: chunk["part"]))
        if len(joined) > 10_000:
            too_long += 1
            assert source["text"] == parts[-1]["text"]
            assert source["whole_paragraph"] is False
        else:
            assert source["text"] == joined
            assert source["whole_paragraph"] is True
        for field in SOURCE_FIELDS - {"text", "whole_paragraph"}:
            assert source[field] == parts[-1].get(field), field
    assert too_long == 1


@needs_database
def test_every_dev_question_gets_five_current_sources(connection):
    with open(ROOT / "evals/dev/questions.jsonl", encoding="utf-8") as file:
        questions = [json.loads(line)["question"] for line in file]
    # The status comes from the files, not from the table.
    status = {chunk["chunk_id"]: chunk["status"] for chunk in read_chunks()}

    # Plain counts, so a failing assert cannot print what a question returned.
    not_five = repeated = superseded = wrong_fields = 0
    for question in questions:
        sources = get_sources(connection, question)
        not_five += len(sources) != 5
        repeated += len({source["para_ref"] for source in sources}) != len(sources)
        superseded += sum(status[source["chunk_id"]] == "superseded" for source in sources)
        wrong_fields += sum(set(source) != SOURCE_FIELDS for source in sources)
        json.dumps(sources)

    print(f"questions: {len(questions)}, not five sources: {not_five}, repeated: {repeated}, superseded: {superseded}")
    assert len(questions) == 30
    assert (not_five, repeated, superseded, wrong_fields) == (0, 0, 0, 0)
