"""Send 10 questions to the live app and print how it did.

Run with: python -m checks.live_check https://the-address

Calls /health once, which shows the cold start time, then asks 10 questions one after
another. It does not stop at an error, and never prints a question or an answer.
"""

import json
import sys
import time
from pathlib import Path

import httpx2

QUESTIONS_FILE = Path(__file__).resolve().parent.parent / "evals/dev/questions.jsonl"
DEV_QUESTIONS = 9
LONGEST_QUESTION = 500
HEALTH_TIMEOUT = 180
QUESTION_TIMEOUT = 60
SECONDS_BETWEEN_QUESTIONS = 5


def long_question():
    """A made-up question of exactly 500 characters, the longest the app accepts."""
    text = "My bank charged a fee on my savings account and has not replied to my emails about it. " * 10
    return text[: LONGEST_QUESTION - 1] + "?"


def read_questions():
    with open(QUESTIONS_FILE, encoding="utf-8") as file:
        dev = [json.loads(line)["question"] for line in file]
    return dev[:DEV_QUESTIONS] + [long_question()]


def reply_status(response):
    """The status field of the reply, or "-" if there is none, as in an error page."""
    try:
        return response.json()["status"]
    except (ValueError, KeyError, TypeError):
        return "-"


def timed_call(client, method, url, **options):
    """(HTTP code, status, seconds). Without a reply, the code is "-" and the status is the error's name."""
    started = time.perf_counter()
    try:
        response = client.request(method, url, **options)
        code, status = response.status_code, reply_status(response)
    except httpx2.HTTPError as error:
        code, status = "-", type(error).__name__
    return code, status, time.perf_counter() - started


def main(address, client, sleep=time.sleep):
    address = address.rstrip("/")
    code, status, seconds = timed_call(client, "GET", f"{address}/health", timeout=HEALTH_TIMEOUT)
    print(f"Cold start: {seconds:.1f} seconds (/health: {code} {status})", flush=True)

    questions = read_questions()
    ok = 0
    for number, question in enumerate(questions, start=1):
        if number > 1:
            sleep(SECONDS_BETWEEN_QUESTIONS)
        code, status, seconds = timed_call(
            client, "POST", f"{address}/ask", json={"question": question}, timeout=QUESTION_TIMEOUT
        )
        ok += code == 200
        print(f"{number:>2}  {code}  {status}  {seconds:.1f}s", flush=True)
    print(f"{ok} of {len(questions)} returned HTTP 200")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Run with: python -m checks.live_check https://the-address")
    with httpx2.Client() as http_client:
        main(sys.argv[1], http_client)
