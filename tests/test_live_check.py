"""Checks on the live check script, against a made-up server. No network is used and nothing sleeps."""

import json

import httpx2
import pytest

from checks import live_check

ADDRESS = "https://example.test"
ANSWER = "Three weeks, says the library."


@pytest.fixture
def run():
    """Run the script against a fake server. reply(number) makes the reply to each question."""

    def run_against(reply, health=lambda: httpx2.Response(200, json={"status": "ok"}), address=ADDRESS):
        seen = {"paths": [], "questions": [], "timeouts": [], "sleeps": []}

        def server(request):
            seen["paths"].append(request.url.path)
            seen["timeouts"].append(request.extensions["timeout"]["read"])
            if request.url.path == "/health":
                return health()
            seen["questions"].append(json.loads(request.content)["question"])
            return reply(len(seen["questions"]))

        with httpx2.Client(transport=httpx2.MockTransport(server)) as client:
            live_check.main(address, client, seen["sleeps"].append)
        return seen

    return run_against


def answered(number):
    return httpx2.Response(200, json={"status": "answered", "answer": ANSWER})


def one_of_each_error(number):
    """Question 2 is a 503, 3 times out and 4 is not JSON. The rest are answered."""
    if number == 2:
        return httpx2.Response(503, json={"detail": ANSWER})
    if number == 3:
        raise httpx2.ReadTimeout(f"SECRET {ANSWER}")
    if number == 4:
        return httpx2.Response(502, text=f"<html>{ANSWER}</html>")
    return answered(number)


def test_health_is_called_once_and_then_10_questions(run):
    seen = run(answered)
    assert seen["paths"] == ["/health"] + ["/ask"] * 10
    assert seen["timeouts"] == [180] + [60] * 10
    # A pause between questions: 9 pauses for 10 questions.
    assert seen["sleeps"] == [5] * 9


def test_the_first_9_dev_questions_and_one_of_500_characters(run):
    sent = run(answered)["questions"]
    with open("evals/dev/questions.jsonl", encoding="utf-8") as file:
        dev = [json.loads(line)["question"] for line in file]
    assert sent[:9] == dev[:9]
    assert len(sent[9]) == 500
    # The app removes outer spaces, so they would make the question shorter.
    assert sent[9] == sent[9].strip()


def test_it_goes_on_after_errors_and_counts_the_200s(run, capsys):
    assert len(run(one_of_each_error)["questions"]) == 10
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 12
    assert lines[1].split()[:3] == ["1", "200", "answered"]
    assert lines[2].split()[:3] == ["2", "503", "-"]
    assert lines[3].split()[:3] == ["3", "-", "ReadTimeout"]
    assert lines[4].split()[:3] == ["4", "502", "-"]
    assert lines[-1] == "7 of 10 returned HTTP 200"


def test_a_failed_health_call_does_not_stop_it(run, capsys):
    def health():
        raise httpx2.ConnectError("SECRET")

    assert len(run(answered, health)["questions"]) == 10
    out = capsys.readouterr().out
    assert "ConnectError" in out
    assert "SECRET" not in out


def test_no_question_or_answer_is_printed(run, capsys):
    sent = run(one_of_each_error)["questions"]
    captured = capsys.readouterr()
    for text in [*sent, ANSWER, "SECRET"]:
        assert text not in captured.out + captured.err


def test_a_slash_at_the_end_of_the_address_is_fine(run):
    assert run(answered, address=ADDRESS + "/")["paths"][0] == "/health"
