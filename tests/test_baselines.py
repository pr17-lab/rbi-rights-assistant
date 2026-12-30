"""Checks on the three systems the app is compared with.

All but the last test use made-up rows and a fake LLM. The last one needs DATABASE_URL in .env
and a loaded chunks table. It shows counts only, never which paragraphs a question returned.
"""

import json
import os
from types import SimpleNamespace

import pytest
from dotenv import load_dotenv

from app import answer as answer_module
from app import db
from app import search as search_module
from app.instructions import INSTRUCTIONS, INSTRUCTIONS_VERSION
from app.search import CANDIDATES, MEANING_QUERY, QUESTION_PREFIX, search
from evals import baselines
from evals.baselines import ALL_VERSIONS_QUERY, all_versions, ask, current_only, whole_documents
from ingest.extract import ROOT
from ingest.load import read_chunks

load_dotenv(ROOT / ".env")
needs_database = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL is missing from .env, so the database was not tested"
)

STATUS_LINE = "WHERE status IN ('current', 'in_force_for_older_cases')"
OLD, NEW = "2025-01-01", "2026-01-01"
QUESTION = "How long can I keep a library book?"
BASELINE_TEXT = """\
You answer questions from bank customers in India, using only the sources you are given.
If the sources do not answer the question, set status to "refused".
In "sources", list the label of every source you used, such as S2.
Write plain English in under 150 words. Do not write source labels in the answer text.
"""


def chunk(number, version=NEW, part=1, doc="library", **changes):
    row = {
        "chunk_id": f"{doc}_{version}_p{number}_{part}",
        "para_ref": f"{doc}:{number}",
        "part": part,
        "doc": doc,
        "locator": str(number),
        "title": None,
        "section_heading": f"Heading {number}",
        "version_date": version,
        "status": "superseded" if version == OLD else "current",
        "other_note": None,
        "applicability_note": None,
        "complaints_received_from": None,
        "text": f"{doc} rule {number}, version {version}, part {part}.",
    }
    return {**row, **changes}


# In search order, best first.
ROWS = [
    chunk(1, OLD),
    chunk(1, NEW, part=2, other_note="desk@library.example"),
    chunk(1, NEW, part=1),
    chunk(1, OLD, part=2),
    chunk(2, NEW),
    chunk(3, NEW),
    chunk(3, OLD),
    chunk(4, NEW),
    chunk(5, NEW),
    chunk(6, NEW),
]


class FakeConnection:
    """Stands in for the connection, its cursor and the query result. Obeys the status line."""

    closed = False

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def cursor(self, row_factory=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return False

    def execute(self, query, values):
        self.calls.append((query, values))
        if "ANY(%s)" in query:
            # Not in the order asked for, as a real table may do.
            self.found = [row for row in reversed(self.rows) if row["chunk_id"] in values[0]]
        else:
            filtered = STATUS_LINE in query
            self.found = [row for row in self.rows if not filtered or row["status"] != "superseded"][: values[1]]
        return self

    def fetchall(self):
        return [dict(row) for row in self.found]


@pytest.fixture
def embedded(monkeypatch):
    """The texts sent to a fake embedding model."""
    texts = []

    class FakeModel:
        def embed(self, batch):
            texts.extend(batch)
            return [SimpleNamespace(tolist=lambda: [0.5]) for _ in batch]

    monkeypatch.setattr(search_module, "load_model", FakeModel)
    return texts


@pytest.fixture
def connection(embedded):
    return FakeConnection(ROWS)


@pytest.fixture
def shared(monkeypatch, connection):
    """The real with_connection and its lock, with the fake connection and made-up documents."""
    for doc in ("library", "museum"):
        monkeypatch.setitem(answer_module.DOCUMENT_NAMES, doc, f"{doc} rules")
    monkeypatch.setattr(db, "connect", lambda: connection)
    monkeypatch.setattr(db, "_shared", None)
    monkeypatch.setattr(baselines, "read_chunks", lambda: ROWS)
    return connection


def ids(sources):
    return [source["chunk_id"] for source in sources]


# A and B


def test_a_keeps_the_old_and_the_new_copy_and_the_best_part_of_each(connection):
    assert ids(all_versions(connection, QUESTION)) == [
        "library_2025-01-01_p1_1",
        "library_2026-01-01_p1_2",
        "library_2026-01-01_p2_1",
        "library_2026-01-01_p3_1",
        "library_2025-01-01_p3_1",
    ]


def test_the_query_of_a_is_the_apps_query_without_its_status_line():
    lines = MEANING_QUERY.splitlines()
    assert lines.count(STATUS_LINE) == 1
    lines.remove(STATUS_LINE)
    assert ALL_VERSIONS_QUERY.splitlines() == lines


def test_a_searches_with_the_same_prefix_vector_and_limit_as_the_app(connection, embedded):
    all_versions(connection, QUESTION)
    search(connection, QUESTION)
    assert embedded == [QUESTION_PREFIX + QUESTION] * 2
    searches = [call for call in connection.calls if "ANY(%s)" not in call[0]]
    assert searches == [(ALL_VERSIONS_QUERY, ("[0.5]", CANDIDATES)), (MEANING_QUERY, ("[0.5]", CANDIDATES))]


def test_on_the_same_rows_a_can_return_an_old_rule_and_the_app_cannot(connection):
    assert "superseded" in {source["status"] for source in all_versions(connection, QUESTION)}
    assert STATUS_LINE in MEANING_QUERY
    assert {result["status"] for result in search(connection, QUESTION)} == {"current"}
    assert {source["status"] for source in current_only(connection, QUESTION)} == {"current"}


def test_b_is_the_top_5_of_the_apps_search(connection):
    sources = current_only(connection, QUESTION)
    assert ids(sources) == ids(search(connection, QUESTION)[:5])
    assert len(sources) == 5


def test_a_and_b_show_only_the_matched_part_with_its_own_fields(connection):
    for find in (all_versions, current_only):
        source = next(found for found in find(connection, QUESTION) if found["chunk_id"] == "library_2026-01-01_p1_2")
        assert source["text"] == "library rule 1, version 2026-01-01, part 2."
        assert source["other_note"] == "desk@library.example"
    fields_queries = {query for query, _ in connection.calls if "ANY(%s)" in query}
    assert len(fields_queries) == 1


# D

DOCUMENT_ROWS = [
    chunk(1, part=1, text="a" * 9000),
    chunk(1, part=2, text="b" * 9000),
    chunk(10),
    chunk(2),
    chunk(1, OLD),
    chunk(7, OLD),
    chunk(1, doc="museum", status="in_force_for_older_cases"),
    chunk(1, doc="zoo"),
]


def test_d_gives_every_paragraph_in_file_order_with_no_length_limit(monkeypatch):
    monkeypatch.setattr(baselines, "read_chunks", lambda: DOCUMENT_ROWS)
    sources = whole_documents(["library:2"])
    assert [source["para_ref"] for source in sources] == ["library:1", "library:10", "library:2"]
    assert sources[0]["text"] == "a" * 9000 + "\n" + "b" * 9000
    assert {source["status"] for source in sources} == {"current"}


def test_d_handles_two_documents(monkeypatch):
    monkeypatch.setattr(baselines, "read_chunks", lambda: DOCUMENT_ROWS)
    sources = whole_documents(["museum:1", "library:2"])
    assert [source["para_ref"] for source in sources] == ["library:1", "library:10", "library:2", "museum:1"]


def test_d_raises_an_error_for_a_question_with_no_right_document(shared):
    with pytest.raises(ValueError):
        whole_documents([])
    asked = []
    with pytest.raises(ValueError):
        ask("D", {"question": QUESTION, "expected_paragraphs": []}, lambda *sent: asked.append(sent))
    assert asked == []


SCHEME_ROWS = [
    chunk(1, doc="ombudsman-scheme-2021", status="in_force_for_older_cases"),
    chunk(1, doc="ombudsman-scheme-2026"),
    chunk(1),
]


def test_d_gives_both_schemes_when_the_key_has_only_the_older_one(monkeypatch):
    monkeypatch.setattr(baselines, "read_chunks", lambda: SCHEME_ROWS)
    sources = whole_documents(["ombudsman-scheme-2021:1"])
    assert [source["para_ref"] for source in sources] == ["ombudsman-scheme-2021:1", "ombudsman-scheme-2026:1"]


def test_d_gives_only_the_2026_scheme_when_the_key_has_only_that_one(monkeypatch):
    monkeypatch.setattr(baselines, "read_chunks", lambda: SCHEME_ROWS)
    sources = whole_documents(["ombudsman-scheme-2026:1"])
    assert [source["para_ref"] for source in sources] == ["ombudsman-scheme-2026:1"]


def test_d_matches_the_real_files():
    """Every searchable part of the right documents is in the sources once, in file order."""
    right_documents = {doc: {doc} for doc in ("cards", "conduct", "kyc", "internal-ombudsman", "ombudsman-scheme-2026")}
    right_documents["ombudsman-scheme-2021"] = {"ombudsman-scheme-2021", "ombudsman-scheme-2026"}
    for doc, docs in right_documents.items():
        expected = [row for row in read_chunks() if row["doc"] in docs and row["status"] != "superseded"]
        sources = whole_documents([f"{doc}:1"])
        assert {source["doc"] for source in sources} == docs
        assert "\n".join(source["text"] for source in sources) == "\n".join(row["text"] for row in expected)
        assert len(sources) == len({row["para_ref"] for row in expected})
        assert len(set(ids(sources))) == len(sources)


# Asking


def ask_with(system, reply):
    """The result, and what the fake LLM was sent."""
    sent = []

    def call_llm(instructions, prompt):
        # A slow LLM call must not block the database.
        assert not db._lock.locked()
        sent.append((instructions, prompt))
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return {"text": text, "model": "fake-model", "input_tokens": 100, "output_tokens": 20}

    result = ask(system, {"question": QUESTION, "expected_paragraphs": ["library:1"]}, call_llm)
    assert len(sent) == 1
    return result, *sent[0]


REFUSAL = {"status": "refused", "answer": "Not covered.", "sources": ["S1"]}


@pytest.mark.parametrize(
    "system, text, version",
    [
        ("A", BASELINE_TEXT, "baseline-v1"),
        ("B", BASELINE_TEXT, "baseline-v1"),
        ("D", INSTRUCTIONS, INSTRUCTIONS_VERSION),
    ],
)
def test_each_system_sends_its_own_instructions(shared, system, text, version):
    result, instructions, prompt = ask_with(system, REFUSAL)
    assert instructions == text
    assert (result["instructions"], result["instructions_version"]) == (text, version)
    assert result["prompt"] == prompt == answer_module.build_prompt(QUESTION, result["sources"])


def test_the_llm_sees_the_dates_but_not_the_system_or_the_status(shared):
    _, instructions, prompt = ask_with("A", REFUSAL)
    assert f"Updated as on: {OLD}" in prompt and f"Updated as on: {NEW}" in prompt
    for word in ("superseded", "baseline", "all versions", "system a"):
        assert word not in (instructions + prompt).lower()


@pytest.mark.parametrize("system", ["A", "B", "D"])
@pytest.mark.parametrize(
    "reply, status, reason",
    [
        (REFUSAL, "refused", None),
        ("not JSON", "failed", "reply is not valid JSON"),
        ({"status": "answered", "answer": "Yes.", "sources": ["S999"]}, "failed", "unknown source label"),
    ],
    ids=["refusal", "broken reply", "unknown label"],
)
def test_bad_replies_and_refusals_are_handled_as_in_the_app(shared, system, reply, status, reason):
    result, _, _ = ask_with(system, reply)
    assert (result["status"], result["fail_reason"]) == (status, reason)
    assert (result["answer"], result["citations"]) == (None, [])


def test_a_citation_points_to_the_version_the_label_stands_for(shared):
    result, _, _ = ask_with("A", {"status": "answered", "answer": "Three weeks.", "sources": ["S2"]})
    assert result["status"] == "answered"
    assert [citation["chunk_id"] for citation in result["citations"]] == ["library_2026-01-01_p1_2"]
    assert (result["model"], result["input_tokens"], result["output_tokens"]) == ("fake-model", 100, 20)
    assert result["seconds"] >= 0


# With the database


@needs_database
def test_a_and_b_give_five_sources_for_every_dev_question():
    with open(ROOT / "evals/dev/questions.jsonl", encoding="utf-8") as file:
        questions = [json.loads(line)["question"] for line in file]
    # The status comes from the files, not from the table.
    status = {row["chunk_id"]: row["status"] for row in read_chunks()}

    # Plain counts, so a failing assert cannot print what a question returned.
    not_five = {"A": 0, "B": 0}
    superseded = {"A": 0, "B": 0}
    with db.connect() as real_connection:
        for question in questions:
            for system, find in (("A", all_versions), ("B", current_only)):
                found = ids(find(real_connection, question))
                not_five[system] += len(set(found)) != 5
                superseded[system] += sum(status[chunk_id] == "superseded" for chunk_id in found)

    print(f"questions: {len(questions)}, not five sources: {not_five}, superseded sources: {superseded}")
    assert len(questions) == 30
    assert not_five == {"A": 0, "B": 0}
    assert superseded["B"] == 0
    assert superseded["A"] > 0
