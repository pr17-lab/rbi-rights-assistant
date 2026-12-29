"""Ask the 30 dev questions with the real LLM and save every answer.

Run with: python -m evals.run_dev

Each answer is saved as soon as it arrives. If the run stops, run it again: it continues
after the last saved answer and never asks a saved question again.

One results file holds the answers from one set of instructions only. When all answers are
saved, two files are written next to it: a report to read and a marks file to fill in.
Neither is ever overwritten.
"""

import csv
import io
import json
import sys
import time

from app.answer import LLMError, answer_question, call_gemini
from app.instructions import INSTRUCTIONS, INSTRUCTIONS_VERSION
from evals.score_retrieval import RESULTS_FOLDER, read_questions

# The free limit is 15 calls a minute. This makes at most 12.
SECONDS_BETWEEN_CALLS = 5
MARKS_COLUMNS = ["id", "correct", "supported", "note"]


def result_files(version, folder):
    """The paths of the answers, the report and the marks for one version of the instructions."""
    name = f"week3_dev_{version}"
    return folder / f"{name}.jsonl", folder / f"{name}.md", folder / f"{name}_marks.csv"


def read_rows(path):
    """The saved answers, or an empty list if there are none yet."""
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as file:
        lines = file.read().split("\n")
    # Every saved line ends with a line break, so the last item is empty in a good file.
    try:
        if lines[-1]:
            raise ValueError("the last line is not finished")
        return [json.loads(line) for line in lines[:-1]]
    except ValueError as error:
        sys.exit(f"Stopped: {path.name} is damaged ({error}). Nothing was asked or changed.")


# Asking


def ask_one(question, call_llm):
    """One line to save: the question, the result, and exactly what was sent and received."""
    call = {}

    def recorded_call(instructions, prompt):
        reply = call_llm(instructions, prompt)
        call.update(instructions=instructions, prompt=prompt, reply_text=reply["text"])
        return reply

    result = answer_question(question["question"], recorded_call)
    return {**question, **result, **call}


def ask_all(questions, path, call_llm, sleep):
    """Ask the questions one by one and add each answer to the file at once."""
    for position, question in enumerate(questions):
        if position:
            sleep(SECONDS_BETWEEN_CALLS)
        try:
            row = ask_one(question, call_llm)
        except (LLMError, ConnectionError) as error:
            sys.exit(
                f"Stopped at question {question['id']}: {error}. No answer was saved for it. "
                "Run the script again to continue from here."
            )
        with open(path, "a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Question {question['id']}: {row['status']}")


# The two files


def all_expected_shown(row):
    return set(row["expected_paragraphs"]) <= set(row["sources_shown"])


def automatic_marks(row):
    """The (correct, supported) marks that need no reading, or None if I must mark this answer."""
    if row["category"] == "refuse":
        return "n/a", "n/a"
    if row["status"] != "answered":
        return "no", "n/a"
    return None


def marks_text(rows):
    file = io.StringIO()
    writer = csv.writer(file)
    writer.writerow(MARKS_COLUMNS)
    for row in rows:
        writer.writerow([row["id"], *(automatic_marks(row) or ("", "")), ""])
    return file.getvalue()


def source_as_shown(row, para_ref):
    """One source, cut out of the saved prompt, so it is exactly what the LLM saw."""
    number = row["sources_shown"].index(para_ref) + 1
    after = row["prompt"].split(f"[S{number}]\n", 1)[1]
    is_last = number == len(row["sources_shown"])
    next_part = "\n\n=== CUSTOMER'S QUESTION ===" if is_last else f"\n\n[S{number + 1}]\n"
    return after.split(next_part, 1)[0]


def question_section(row):
    expected = row["expected_paragraphs"]
    shown = ("yes" if all_expected_shown(row) else "no") if expected else "none expected"
    lines = [
        f"## Question {row['id']} ({row['category']})",
        "",
        row["question"],
        "",
        f"**Expected answer:** {row['expected_answer']}",
        "",
        f"- Expected paragraphs: {', '.join(expected) or 'none'}",
        f"- All expected paragraphs shown: {shown}",
        f"- Status: {row['status']}" + (f" ({row['fail_reason']})" if row["fail_reason"] else ""),
        "",
        f"**Answer:** {row['answer'] or 'none'}",
    ]
    for citation in row["citations"]:
        para_ref = citation["para_ref"]
        lines += ["", f"Cited source {para_ref}:", "", "```text", source_as_shown(row, para_ref), "```"]
    return "\n".join(lines)


def report_text(rows):
    title = f"# Week 3 dev answers, instructions {rows[0]['instructions_version']}"
    return "\n\n".join([title, *(question_section(row) for row in rows)]) + "\n"


def write_if_missing(path, text, encoding):
    if path.exists():
        print(f"Kept {path.name}: it already exists")
        return
    # newline="" keeps the line endings as they are in the text.
    path.write_text(text, encoding=encoding, newline="")
    print(f"Saved {path.name}")


def main(call_llm=call_gemini, sleep=time.sleep, folder=RESULTS_FOLDER):
    rows_file, report_file, marks_file = result_files(INSTRUCTIONS_VERSION, folder)
    saved = read_rows(rows_file)
    if any(row["instructions"] != INSTRUCTIONS for row in saved):
        sys.exit(
            f"Stopped: the instructions are not the ones used in {rows_file.name}. "
            "Raise INSTRUCTIONS_VERSION in app/instructions.py first. Nothing was asked or changed."
        )

    saved_ids = {row["id"] for row in saved}
    folder.mkdir(parents=True, exist_ok=True)
    ask_all([question for question in read_questions() if question["id"] not in saved_ids], rows_file, call_llm, sleep)

    rows = read_rows(rows_file)
    write_if_missing(report_file, report_text(rows), "utf-8")
    # utf-8-sig adds the mark that tells Excel the file is UTF-8.
    write_if_missing(marks_file, marks_text(rows), "utf-8-sig")


if __name__ == "__main__":
    main()
