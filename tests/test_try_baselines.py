"""Checks on the baseline try-out script, with made-up questions, sources and replies. No network."""

import json

import pytest

from app import answer as answer_module
from app.answer import LLMError
from evals import baselines, try_baselines
from tests.test_answer import make_source

# In A the old and the new copy share a para_ref.
OLD_COPY = make_source(1, chunk_id="library_old_p1_1", status="superseded", text="1. Late books cost ₹2 a day.")
NEW_COPY = make_source(1, chunk_id="library_new_p1_1", text="1. Late books cost ₹5 a day.", other_note="desk@x.example")
SOURCES = {"A": [OLD_COPY, NEW_COPY], "B": [NEW_COPY], "D": [NEW_COPY, make_source(2)]}

QUESTIONS = [
    {
        "id": number,
        "category": "normal",
        "question": f"Question {number}?",
        "expected_paragraphs": ["library:1"],
        "expected_versions": ["2026-01-01"],
        "expected_answer": f"Expected answer {number}.",
    }
    for number in (4, 5, 16, 28, 29)
]
ORDER = [(system, number) for number in (5, 16, 28) for system in ("A", "B", "D")]
LAST_LABEL = {"A": "S2", "B": "S1", "D": "S2"}


@pytest.fixture(autouse=True)
def made_up_world(monkeypatch):
    monkeypatch.setitem(answer_module.DOCUMENT_NAMES, "library", "Library Rules, 2026")
    monkeypatch.setattr(try_baselines, "read_questions", lambda: QUESTIONS)


class FakeLLM:
    """Cites the last source. Raises the error, if any, at call number fail_at (from 1)."""

    def __init__(self, monkeypatch, fail_at=None, error=None):
        self.asked = []
        self.sent = []
        self.fail_at = fail_at
        self.error = error or LLMError("Gemini returned an error (HTTP 429)")
        monkeypatch.setattr(baselines, "find_sources", self.find_sources)

    def find_sources(self, system, question):
        self.system = system
        self.number = question["id"]
        return SOURCES[system]

    def __call__(self, instructions, prompt):
        if len(self.asked) + 1 == self.fail_at:
            raise self.error
        self.asked.append((self.system, self.number))
        self.sent.append((instructions, prompt))
        text = json.dumps({"status": "answered", "answer": "Pay ₹5.", "sources": [LAST_LABEL[self.system]]})
        return {"text": text, "model": "fake-model", "input_tokens": 100, "output_tokens": 20}


def run(folder, llm, waits=None):
    try_baselines.main(call_llm=llm, sleep=(waits if waits is not None else []).append, folder=folder)


def rows_file(folder):
    return folder / "week3_baselines_try.jsonl"


def saved_rows(folder):
    return [json.loads(line) for line in rows_file(folder).read_text(encoding="utf-8").splitlines()]


def test_it_asks_three_questions_with_three_systems_and_saves_one_line_each(tmp_path, monkeypatch):
    llm = FakeLLM(monkeypatch)
    run(tmp_path, llm)
    assert llm.asked == ORDER
    assert [(row["system"], row["id"]) for row in saved_rows(tmp_path)] == ORDER
    assert [path.name for path in tmp_path.iterdir()] == ["week3_baselines_try.jsonl"]


def test_each_line_has_the_question_the_result_and_what_was_sent(tmp_path, monkeypatch):
    llm = FakeLLM(monkeypatch)
    run(tmp_path, llm)
    questions = {question["id"]: question for question in QUESTIONS}
    for row, (instructions, prompt) in zip(saved_rows(tmp_path), llm.sent, strict=True):
        asked = questions[row["id"]]
        system = row["system"]
        assert {name: row[name] for name in asked} == asked
        assert (row["status"], row["answer"], row["fail_reason"]) == ("answered", "Pay ₹5.", None)
        assert row["instructions"] == instructions
        assert row["instructions_version"] == baselines.instructions_for(system)[1]
        assert (row["model"], row["input_tokens"], row["output_tokens"]) == ("fake-model", 100, 20)
        assert row["seconds"] >= 0
        assert json.loads(row["reply_text"])["sources"] == [LAST_LABEL[system]]
        assert row["sources_shown"] == [
            {"label": f"S{number}"}
            | {name: source[name] for name in ("chunk_id", "para_ref", "version_date", "status")}
            for number, source in enumerate(SOURCES[system], start=1)
        ]
        if system == "D":
            assert row["prompt_characters"] == len(prompt)
            assert "prompt" not in row
        else:
            assert row["prompt"] == prompt


def test_only_the_cited_source_is_saved_in_full_even_if_two_share_a_para_ref(tmp_path, monkeypatch):
    llm = FakeLLM(monkeypatch)
    run(tmp_path, llm)
    row = saved_rows(tmp_path)[0]
    (cited,) = row["cited_sources"]
    assert (cited["label"], cited["chunk_id"]) == ("S2", "library_new_p1_1")
    # Exactly as in the prompt, with the date and the note.
    assert cited["as_shown"] in row["prompt"]
    assert cited["as_shown"].startswith("[S2]\n")
    assert cited["as_shown"].endswith("Text:\n1. Late books cost ₹5 a day.\nNote: desk@x.example")


def test_it_waits_5_seconds_and_60_after_a_whole_document(tmp_path, monkeypatch):
    waits = []
    run(tmp_path, FakeLLM(monkeypatch), waits)
    assert waits == [5, 5, 60, 5, 5, 60, 5, 5]


@pytest.mark.parametrize("error", [LLMError("Gemini error (HTTP 429)"), ConnectionError("Lost the database")])
def test_an_error_saves_nothing_and_the_next_run_continues(tmp_path, monkeypatch, error):
    with pytest.raises(SystemExit) as stop:
        run(tmp_path, FakeLLM(monkeypatch, fail_at=5, error=error))
    assert str(error) in str(stop.value)
    assert "system B, question 16" in str(stop.value)
    assert [(row["system"], row["id"]) for row in saved_rows(tmp_path)] == ORDER[:4]
    before = rows_file(tmp_path).read_bytes()

    second = FakeLLM(monkeypatch)
    run(tmp_path, second)
    assert second.asked == ORDER[4:]
    assert rows_file(tmp_path).read_bytes().startswith(before)
    assert len(saved_rows(tmp_path)) == 9


def test_a_finished_run_asks_nothing_and_changes_nothing(tmp_path, monkeypatch):
    run(tmp_path, FakeLLM(monkeypatch))
    before = rows_file(tmp_path).read_bytes()
    llm = FakeLLM(monkeypatch)
    run(tmp_path, llm)
    assert llm.asked == []
    assert rows_file(tmp_path).read_bytes() == before


@pytest.mark.parametrize("name", ["BASELINE_INSTRUCTIONS", "INSTRUCTIONS"])
def test_changed_instructions_stop_the_run_before_any_call(tmp_path, monkeypatch, name):
    with pytest.raises(SystemExit):
        run(tmp_path, FakeLLM(monkeypatch, fail_at=5))
    before = rows_file(tmp_path).read_bytes()

    monkeypatch.setattr(baselines, name, "Other instructions")
    llm = FakeLLM(monkeypatch)
    with pytest.raises(SystemExit) as stop:
        run(tmp_path, llm)
    assert "instructions" in str(stop.value)
    assert llm.asked == []
    assert rows_file(tmp_path).read_bytes() == before


def test_it_prints_one_line_per_call(tmp_path, monkeypatch, capsys):
    run(tmp_path, FakeLLM(monkeypatch))
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 9
    assert lines[0].startswith("A, question 5: answered, 100 input tokens, ")
    assert lines[0].endswith(" s")
