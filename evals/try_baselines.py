"""Try the three baselines on dev questions 5, 16 and 28 with the real LLM: 9 calls.

Run with: python -m evals.try_baselines

Each answer is saved as soon as it arrives. If the run stops, run it again: it continues
with what is missing and never asks for or replaces a saved answer.
"""

import json
import sys
import time

from app.answer import LLMError, call_gemini, format_source, label_sources
from evals.baselines import ask, instructions_for
from evals.run_dev import read_rows
from evals.score_retrieval import RESULTS_FOLDER, read_questions

ROWS_NAME = "week3_baselines_try.jsonl"
QUESTION_IDS = (5, 16, 28)
SYSTEMS = ("A", "B", "D")

SECONDS_BETWEEN_CALLS = 5
# D's prompt is large, and the free limit is 250,000 input tokens a minute.
SECONDS_AFTER_D = 60


def row_to_save(system, question, result):
    """One line of the results file."""
    row = {"system": system, **question, **result}
    # The labels, because in A two sources can have the same para_ref.
    by_label = label_sources(row.pop("sources"))
    cited = {citation["chunk_id"] for citation in result["citations"]}
    row["sources_shown"] = [
        {"label": label, **{name: source[name] for name in ("chunk_id", "para_ref", "version_date", "status")}}
        for label, source in by_label.items()
    ]
    row["cited_sources"] = [
        {"label": label, "chunk_id": source["chunk_id"], "as_shown": format_source(label, source)}
        for label, source in by_label.items()
        if source["chunk_id"] in cited
    ]
    if system == "D":
        # Too large to save. It can be rebuilt from the files.
        row["prompt_characters"] = len(row.pop("prompt"))
    return row


def ask_all(calls, path, call_llm, sleep):
    """Make the calls one by one and add each answer to the file at once."""
    previous = None
    for system, question in calls:
        if previous:
            sleep(SECONDS_AFTER_D if previous == "D" else SECONDS_BETWEEN_CALLS)
        previous = system
        try:
            result = ask(system, question, call_llm)
        except (LLMError, ConnectionError) as error:
            sys.exit(
                f"Stopped at system {system}, question {question['id']}: {error}. No answer was saved for it. "
                "Run the script again to continue from here."
            )
        row = row_to_save(system, question, result)
        with open(path, "a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(
            f"{system}, question {row['id']}: {row['status']}, "
            f"{row['input_tokens']} input tokens, {row['seconds']} s"
        )


def main(call_llm=call_gemini, sleep=time.sleep, folder=RESULTS_FOLDER):
    path = folder / ROWS_NAME
    saved = read_rows(path)
    for row in saved:
        if (row["instructions"], row["instructions_version"]) != instructions_for(row["system"]):
            sys.exit(
                f"Stopped: the instructions of system {row['system']} are not the ones used in {path.name}. "
                "Nothing was asked or changed."
            )

    done = {(row["system"], row["id"]) for row in saved}
    questions = [question for question in read_questions() if question["id"] in QUESTION_IDS]
    calls = [(system, question) for question in questions for system in SYSTEMS]
    folder.mkdir(parents=True, exist_ok=True)
    ask_all([call for call in calls if (call[0], call[1]["id"]) not in done], path, call_llm, sleep)


if __name__ == "__main__":
    main()
