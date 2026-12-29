"""Checks on the dev run script, with made-up questions, sources and replies. No network or database."""

import csv
import json

import pytest

from app import answer as answer_module
from app import db
from app.answer import LLMError
from evals import run_dev
from tests.test_answer import make_source

SOURCES = [make_source(1), make_source(2, text="2. Late books cost ₹5 a day.", other_note="desk@library.example")]


def question(number, *expected, category="normal"):
    return {
        "id": number,
        "category": category,
        "question": f"Question {number}?",
        "expected_paragraphs": list(expected),
        "expected_versions": ["2026-01-01"],
        "expected_answer": f"Expected answer {number}.",
    }


QUESTIONS = [
    question(1, "library:2"),
    question(2, "library:1", "library:9", category="two_paragraphs"),
    question(3, "library:1"),
    question(4, category="refuse"),
    question(5, category="refuse"),
]
REPLIES = {
    1: '{"status": "answered", "answer": "Pay ₹5 a day.", "sources": ["S2"]}',
    2: '{"status": "refused", "answer": "", "sources": []}',
    3: "not JSON",
    4: '{"status": "refused", "answer": "", "sources": []}',
    5: '{"status": "answered", "answer": "Yes.", "sources": ["S1"]}',
}


@pytest.fixture(autouse=True)
def made_up_world(monkeypatch):
    monkeypatch.setitem(answer_module.DOCUMENT_NAMES, "library", "Library Rules, 2026")
    monkeypatch.setattr(db, "connect", lambda: type("FakeConnection", (), {"closed": False})())
    monkeypatch.setattr(db, "_shared", None)
    monkeypatch.setattr(answer_module, "get_sources", lambda connection, question: SOURCES)
    monkeypatch.setattr(run_dev, "read_questions", lambda: QUESTIONS)


class FakeLLM:
    """Replies by question number. Raises an LLMError once it reaches the number in fail_at."""

    def __init__(self, fail_at=None):
        self.asked = []
        self.fail_at = fail_at

    def __call__(self, instructions, prompt):
        number = int(prompt.rsplit("Question ", 1)[1].rstrip("?"))
        if number == self.fail_at:
            raise LLMError("Gemini returned an error (HTTP 429)")
        self.asked.append(number)
        return {"text": REPLIES[number], "model": "fake-model", "input_tokens": 100, "output_tokens": 20}


def run(folder, llm, waits=None):
    run_dev.main(call_llm=llm, sleep=(waits if waits is not None else []).append, folder=folder)


def rows_file(folder):
    return folder / f"week3_dev_{run_dev.INSTRUCTIONS_VERSION}.jsonl"


def marks_file(folder):
    return folder / f"week3_dev_{run_dev.INSTRUCTIONS_VERSION}_marks.csv"


def report_file(folder):
    return folder / f"week3_dev_{run_dev.INSTRUCTIONS_VERSION}.md"


def saved_rows(folder):
    return [json.loads(line) for line in rows_file(folder).read_text(encoding="utf-8").splitlines()]


def files(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_each_line_has_the_question_the_result_and_the_exact_call(tmp_path):
    sent = []
    llm = FakeLLM()

    def recording_llm(instructions, prompt):
        sent.append((instructions, prompt))
        return llm(instructions, prompt)

    run(tmp_path, recording_llm)
    rows = saved_rows(tmp_path)
    assert [row["id"] for row in rows] == [1, 2, 3, 4, 5]
    assert [row["status"] for row in rows] == ["answered", "refused", "failed", "refused", "answered"]
    for row, asked, (instructions, prompt) in zip(rows, QUESTIONS, sent, strict=True):
        assert {name: row[name] for name in asked} == asked
        assert (row["instructions"], row["prompt"]) == (instructions, prompt)
        assert row["reply_text"] == REPLIES[row["id"]]
        assert row["sources_shown"] == ["library:1", "library:2"]
        assert row["instructions_version"] == run_dev.INSTRUCTIONS_VERSION
        assert row["input_tokens"] == 100


def test_it_waits_5_seconds_between_calls(tmp_path):
    waits = []
    run(tmp_path, FakeLLM(), waits)
    assert waits == [5, 5, 5, 5]


def test_an_llm_error_saves_nothing_and_the_next_run_continues(tmp_path):
    first = FakeLLM(fail_at=3)
    with pytest.raises(SystemExit) as stop:
        run(tmp_path, first)
    assert "HTTP 429" in str(stop.value)
    # Questions 1 and 2 were already saved when question 3 failed.
    assert [row["id"] for row in saved_rows(tmp_path)] == [1, 2]
    assert not marks_file(tmp_path).exists() and not report_file(tmp_path).exists()
    before = rows_file(tmp_path).read_bytes()

    second = FakeLLM()
    run(tmp_path, second)
    assert second.asked == [3, 4, 5]
    assert rows_file(tmp_path).read_bytes().startswith(before)
    assert marks_file(tmp_path).exists() and report_file(tmp_path).exists()


def test_a_finished_run_asks_nothing_and_never_overwrites_the_marks(tmp_path):
    run(tmp_path, FakeLLM())
    marks_file(tmp_path).write_text("my marks", encoding="utf-8")
    before = files(tmp_path)
    llm = FakeLLM()
    run(tmp_path, llm)
    assert llm.asked == []
    assert files(tmp_path) == before


@pytest.mark.parametrize("finished", [False, True])
def test_changed_instructions_with_the_same_version_stop_the_run(tmp_path, monkeypatch, finished):
    if finished:
        run(tmp_path, FakeLLM())
    else:
        with pytest.raises(SystemExit):
            run(tmp_path, FakeLLM(fail_at=3))
    before = files(tmp_path)

    monkeypatch.setattr(run_dev, "INSTRUCTIONS", "Other instructions")
    llm = FakeLLM()
    with pytest.raises(SystemExit) as stop:
        run(tmp_path, llm)
    assert "INSTRUCTIONS_VERSION" in str(stop.value)
    assert llm.asked == []
    assert files(tmp_path) == before


def test_a_half_written_line_stops_the_run(tmp_path):
    rows_file(tmp_path).write_text('{"id": 1, "instr', encoding="utf-8")
    before = files(tmp_path)
    llm = FakeLLM()
    with pytest.raises(SystemExit):
        run(tmp_path, llm)
    assert llm.asked == []
    assert files(tmp_path) == before


def test_the_marks_file_is_filled_in_only_where_no_reading_is_needed(tmp_path):
    run(tmp_path, FakeLLM())
    # Excel needs this mark at the start to read the file as UTF-8.
    assert marks_file(tmp_path).read_bytes().startswith(b"\xef\xbb\xbf")
    with open(marks_file(tmp_path), encoding="utf-8-sig", newline="") as file:
        assert list(csv.reader(file)) == [
            ["id", "correct", "supported", "note"],
            ["1", "", "", ""],
            ["2", "no", "n/a", ""],
            ["3", "no", "n/a", ""],
            ["4", "n/a", "n/a", ""],
            ["5", "n/a", "n/a", ""],
        ]


def test_the_report_shows_what_is_needed_for_marking(tmp_path):
    run(tmp_path, FakeLLM())
    sections = report_file(tmp_path).read_text(encoding="utf-8").split("\n## Question ")[1:]
    assert len(sections) == 5
    first, second, third, fourth, _ = sections
    for text in ("normal", "Question 1?", "Expected answer 1.", "library:2", "answered", "Pay ₹5 a day."):
        assert text in first
    assert "All expected paragraphs shown: yes" in first
    # The cited source as the LLM saw it, with its note, and no source that was not cited.
    assert "2. Late books cost ₹5 a day." in first
    assert "Note: desk@library.example" in first
    assert "Made-up rule 1" not in first
    assert "All expected paragraphs shown: no" in second
    assert "refused" in second
    assert "failed" in third and "not valid JSON" in third
    assert "All expected paragraphs shown: none expected" in fourth
