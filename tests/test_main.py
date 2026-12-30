"""Checks on the web app, with a fake answer step. No network, database or model is used."""

import logging

import pytest
from fastapi.testclient import TestClient

from app import answer as answer_module
from app import db, main
from app.answer import LLMError
from app.complaint import COMPLAINT_PATH

QUESTION = "How long can I keep a library book?"
CITATION = {
    "para_ref": "library:1",
    "chunk_id": "library_2026-01-01_p1_1",
    "doc": "library",
    "locator": "1",
    "version_date": "2026-01-01",
}
ANSWERED = {
    "status": "answered",
    "answer": "Three weeks.",
    "citations": [CITATION],
    "fail_reason": None,
    "sources_shown": ["library:1", "library:2"],
    "model": "fake-model",
    "instructions_version": "v7",
    "input_tokens": 1234,
    "output_tokens": 56,
}
REFUSED = {**ANSWERED, "status": "refused", "answer": None, "citations": []}
FAILED = {**REFUSED, "status": "failed", "fail_reason": "unknown source label"}


@pytest.fixture
def asked():
    """Every question that reached the answer step, in order."""
    return []


@pytest.fixture
def client(monkeypatch, asked):
    """The started app. answer_with(result) sets what the answer step returns or raises."""
    monkeypatch.setattr(main, "embed_question", lambda text: [0.0])
    monkeypatch.setattr(main, "peak_mb", lambda: 301.5)
    with TestClient(main.app) as test_client:

        def answer_with(result):
            def fake_answer(question):
                asked.append(question)
                if isinstance(result, Exception):
                    raise result
                return result

            monkeypatch.setattr(main, "answer_question", fake_answer)

        test_client.answer_with = answer_with
        answer_with(ANSWERED)
        yield test_client


def ask(client, question):
    return client.post("/ask", json={"question": question})


# Startup and health


def test_the_app_starts_and_is_healthy_without_a_database_or_key(monkeypatch):
    def not_allowed(*args, **kwargs):
        raise AssertionError("The database and Gemini must not be used")

    embedded = []
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(db, "connect", not_allowed)
    monkeypatch.setattr(answer_module, "gemini_client", not_allowed)
    monkeypatch.setattr(main, "answer_question", not_allowed)
    monkeypatch.setattr(main, "embed_question", embedded.append)
    with TestClient(main.app) as test_client:
        # The model is ready before the first request, and is not loaded again by a request.
        assert len(embedded) == 1
        for _ in range(2):
            response = test_client.get("/health")
            assert (response.status_code, response.json()) == (200, {"status": "ok"})
    assert len(embedded) == 1


def test_the_startup_line_is_logged_once_after_the_model_is_loaded(monkeypatch, caplog):
    events = []
    monkeypatch.setattr(main, "embed_question", lambda text: events.append("model loaded"))
    monkeypatch.setattr(main, "peak_mb", lambda: events.append("peak read") or 301.5)
    with caplog.at_level(logging.INFO), TestClient(main.app) as test_client:
        test_client.get("/health")
        test_client.get("/health")
    assert log_lines(caplog) == ["started peak_mb=301.5"]
    assert events == ["model loaded", "peak read"]


# The question


def test_500_characters_are_accepted_and_outer_spaces_are_removed_first(client, asked):
    assert ask(client, "  " + "a" * 500 + " \n").status_code == 200
    assert asked == ["a" * 500]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"question": "a" * 501}, id="501 characters"),
        pytest.param({"question": ""}, id="empty"),
        pytest.param({"question": " \t\n "}, id="spaces only"),
        pytest.param({"question": None}, id="null"),
        pytest.param({"question": 5}, id="a number"),
        pytest.param({}, id="no question"),
    ],
)
def test_a_bad_question_is_refused_before_any_search(client, asked, body):
    assert client.post("/ask", json=body).status_code == 422
    assert asked == []


def test_a_broken_character_is_a_422_not_a_crash(client, asked):
    # Half of an emoji: valid JSON, but not text that can be stored or sent.
    response = client.post(
        "/ask", content=b'{"question": "\\ud83d"}', headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert asked == []


# The reply


@pytest.mark.parametrize(
    "result, status, answer, citations",
    [
        pytest.param(ANSWERED, "answered", "Three weeks.", [CITATION], id="answered"),
        pytest.param(REFUSED, "refused", None, [], id="refused"),
        pytest.param(FAILED, "refused", None, [], id="failed"),
    ],
)
def test_the_reply_has_exactly_four_fields(client, result, status, answer, citations):
    client.answer_with(result)
    response = ask(client, QUESTION)
    assert response.status_code == 200
    assert response.json() == {
        "status": status,
        "answer": answer,
        "citations": citations,
        "complaint_path": COMPLAINT_PATH,
    }


@pytest.mark.parametrize("error", [LLMError("SECRET HTTP 429"), ConnectionError("SECRET host")])
def test_a_503_shows_only_the_fixed_message(client, error):
    client.answer_with(error)
    response = ask(client, QUESTION)
    assert response.status_code == 503
    assert response.json() == {"detail": main.BUSY_MESSAGE}
    assert "SECRET" not in response.text


# The log


def log_lines(caplog):
    return [record.getMessage() for record in caplog.records if record.name == main.logger.name]


@pytest.mark.parametrize("result", [ANSWERED, REFUSED, FAILED], ids=["answered", "refused", "failed"])
def test_one_log_line_without_the_question_or_answer(client, caplog, result):
    client.answer_with(result)
    with caplog.at_level(logging.INFO):
        ask(client, QUESTION)
    [line] = log_lines(caplog)
    assert f"status={result['status']}" in line
    assert f"fail_reason={result['fail_reason']}" in line
    assert "instructions=v7" in line
    assert "input_tokens=1234" in line
    assert "output_tokens=56" in line
    assert "seconds=" in line
    assert "peak_mb=301.5" in line
    assert QUESTION not in caplog.text
    assert "Three weeks" not in caplog.text


@pytest.mark.parametrize("error", [LLMError("Gemini returned an error (HTTP 429)"), ConnectionError("SECRET host")])
def test_an_error_is_logged_in_one_line_without_the_question(client, caplog, error):
    client.answer_with(error)
    with caplog.at_level(logging.INFO):
        ask(client, QUESTION)
    [line] = log_lines(caplog)
    assert "status=error" in line
    assert type(error).__name__ in line
    assert "peak_mb=301.5" in line
    assert QUESTION not in caplog.text
    assert "SECRET" not in caplog.text
