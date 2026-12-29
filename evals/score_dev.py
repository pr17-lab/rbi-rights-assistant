"""Count the results of one dev run, from the saved answers and my marks.

Run with: python -m evals.score_dev        (the current instructions)
      or: python -m evals.score_dev v1     (an earlier version)

These rules were fixed before any answer was generated:

- PASS only if right refusals are 5/6 or more AND Correct is 16/24 or more. Otherwise stop
  and discuss.
- A right refusal is a refuse question with the status "refused". "failed" never counts.
"""

import csv
import sys
from statistics import median

from app.instructions import INSTRUCTIONS_VERSION
from evals.run_dev import MARKS_COLUMNS, all_expected_shown, automatic_marks, read_rows, result_files
from evals.score_retrieval import RESULTS_FOLDER, read_questions

NEEDED_RIGHT_REFUSALS = 5
NEEDED_CORRECT = 16


# Reading the marks


def read_marks(path):
    """The rows of the marks file. Capitals and outer spaces in a mark don't matter."""
    if not path.exists():
        sys.exit(f"Stopped: {path.name} does not exist.")
    # Excel may save a note in another encoding. Notes are not scored, so odd characters are fine.
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != MARKS_COLUMNS:
            sys.exit(f"Stopped: the columns in {path.name} must be {', '.join(MARKS_COLUMNS)}.")
        lines = [{name: (line[name] or "").strip() for name in MARKS_COLUMNS} for line in reader]
    # Excel can add empty rows at the end.
    lines = [line for line in lines if any(line.values())]
    return [{**line, "correct": line["correct"].lower(), "supported": line["supported"].lower()} for line in lines]


def mark_problem(row, line):
    """What is wrong with the marks of one question, or None."""
    marks = (line["correct"], line["supported"])
    if "" in marks:
        return "a mark is blank"
    if not set(marks) <= {"yes", "no", "n/a"}:
        return "a mark is not yes, no or n/a"
    automatic = automatic_marks(row)
    if automatic and marks != automatic:
        return f"the filled-in marks were changed (they must be {automatic[0]} and {automatic[1]})"
    if not automatic and "n/a" in marks:
        return "this answer needs yes or no, not n/a"
    return None


def add_marks(rows, lines):
    """The rows with their marks. Stops if any mark is missing or not allowed."""
    ids = [line["id"] for line in lines]
    wanted = [str(row["id"]) for row in rows]
    wrong_ids = [number for number in dict.fromkeys(wanted + ids) if ids.count(number) != 1 or number not in wanted]
    if wrong_ids:
        sys.exit(f"Stopped: missing, repeated or unknown questions in the marks file: {', '.join(wrong_ids)}")

    by_id = {line["id"]: line for line in lines}
    problems = [(row["id"], mark_problem(row, by_id[str(row["id"])])) for row in rows]
    messages = [f"Question {number}: {problem}" for number, problem in problems if problem]
    if messages:
        sys.exit("Stopped, nothing was scored.\n" + "\n".join(messages))
    return [
        {**row, "correct": by_id[str(row["id"])]["correct"], "supported": by_id[str(row["id"])]["supported"]}
        for row in rows
    ]


# Counting


def count(rows, field, value):
    return sum(row[field] == value for row in rows)


def cites_all_expected(row):
    # Refused and failed answers have no citations.
    return set(row["expected_paragraphs"]) <= {citation["para_ref"] for citation in row["citations"]}


def score_lines(rows):
    answerable = [row for row in rows if row["category"] != "refuse"]
    refuse = [row for row in rows if row["category"] == "refuse"]
    answered = [row for row in answerable if row["status"] == "answered"]
    shown = [row for row in answerable if all_expected_shown(row)]
    not_shown = [row for row in answerable if not all_expected_shown(row)]
    tokens = [row["input_tokens"] for row in rows if row["input_tokens"] is not None]
    correct = count(answerable, "correct", "yes")
    right_refusals = count(refuse, "status", "refused")

    lines = [
        f"Correct: {correct}/{len(answerable)}",
        f"Supported: {count(answered, 'supported', 'yes')}/{len(answered)}",
        f"Right refusals: {right_refusals}/{len(refuse)}",
        f"Wrong refusals: {count(answerable, 'status', 'refused')}/{len(answerable)}",
        f"Failed: {count(rows, 'status', 'failed')}/{len(rows)}",
        f"Cites every expected paragraph: {sum(map(cites_all_expected, answerable))}/{len(answerable)}",
        "",
        "Correct by category:",
    ]
    for category in dict.fromkeys(row["category"] for row in answerable):
        group = [row for row in answerable if row["category"] == category]
        lines.append(f"  {category}: {count(group, 'correct', 'yes')}/{len(group)}")
    lines += [
        "",
        f"Correct when all expected paragraphs were shown: {count(shown, 'correct', 'yes')}/{len(shown)}",
        f"Correct when not all were shown: {count(not_shown, 'correct', 'yes')}/{len(not_shown)}",
        "",
        f"Input tokens: typical {median(tokens):.0f}, highest {max(tokens)}" if tokens else "Input tokens: not known",
        "",
    ]
    passed = right_refusals >= NEEDED_RIGHT_REFUSALS and correct >= NEEDED_CORRECT
    lines.append(
        f"{'PASS' if passed else 'STOP AND DISCUSS'}: needs right refusals {NEEDED_RIGHT_REFUSALS}/{len(refuse)} "
        f"and Correct {NEEDED_CORRECT}/{len(answerable)} or more"
    )
    return lines


def main(version=INSTRUCTIONS_VERSION, folder=RESULTS_FOLDER):
    rows_file, _, marks_file = result_files(version, folder)
    rows = read_rows(rows_file)
    if [row["id"] for row in rows] != [question["id"] for question in read_questions()]:
        sys.exit(f"Stopped: {rows_file.name} does not hold every dev question once. Finish the run first.")
    lines = score_lines(add_marks(rows, read_marks(marks_file)))
    print("\n".join([f"Dev results, instructions {version}", "", *lines]))


if __name__ == "__main__":
    main(*sys.argv[1:2])
