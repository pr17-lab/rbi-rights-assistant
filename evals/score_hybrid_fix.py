"""Run hybrid search once more on the 30 dev questions, after the one keyword ranking fix.

Run once with: python -m evals.score_hybrid_fix

This rule was fixed before the result was seen:

- Hybrid stays only if it finds 20/24 or more in the top 5. Otherwise Week 3 uses meaning
  search alone. There is no third try.

FOUND means the same as in the first runs: all expected paragraphs are in the top 5
different paragraphs. Hybrid runs with the question prefix, as it did the first time. The
first results are read from the saved file, not run again.

Both result files are written only after the run finishes, and are never overwritten.
"""

import json
import sys

from app.db import connect
from app.search import search
from evals.score_retrieval import (
    RESULTS_FOLDER,
    TOP,
    WIDER_TOP,
    count_found,
    is_found,
    miss_section,
    part_counts,
    read_questions,
    rows_text,
    scheme_section,
    scored,
    split_section,
    two_paragraph,
)

FIRST_RESULTS = RESULTS_FOLDER / "week2_retrieval.jsonl"
ROWS_NAME = "week2_hybrid_fix.jsonl"
REPORT_NAME = "week2_hybrid_fix.md"
NEEDED_TO_KEEP_HYBRID = 20


def verdict(found):
    return "keep hybrid" if found >= NEEDED_TO_KEEP_HYBRID else "meaning search alone"


def read_first_runs(path, questions):
    """The first meaning run (with prefix) and the first hybrid run, from the saved file."""
    runs = {"meaning_with_prefix": {}, "hybrid": {}}
    with open(path, encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            if row["run"] in runs:
                runs[row["run"]].setdefault(row["question"], []).append(row)
    for name, run in runs.items():
        if set(run) != {question["id"] for question in questions}:
            sys.exit(f"Stopped: the {name} run in {path.name} is incomplete.")
    return runs["meaning_with_prefix"], runs["hybrid"]


def gained_and_lost(questions, before, after):
    """Question numbers found only in the new run, and found only in the old run."""
    gained, lost = [], []
    for question in scored(questions):
        found_before = is_found(question["expected_paragraphs"], before[question["id"]], TOP)
        found_after = is_found(question["expected_paragraphs"], after[question["id"]], TOP)
        if found_after and not found_before:
            gained.append(question["id"])
        if found_before and not found_after:
            lost.append(question["id"])
    return gained, lost


def score_section(questions, first_meaning, first_hybrid, new_hybrid):
    total = len(scored(questions))
    pairs = two_paragraph(questions)
    lines = [
        "## 1. Scores",
        "",
        "Found = all expected paragraphs are in the top 5 different paragraphs.",
        "The two-paragraph column is also for the top 5.",
        "",
        "| Run | Top 5 | Top 10 | Two-paragraph: both found |",
        "|---|---|---|---|",
    ]
    for name, run in (
        ("First meaning run (with prefix)", first_meaning),
        ("First hybrid run", first_hybrid),
        ("New hybrid run", new_hybrid),
    ):
        lines.append(
            f"| {name} | {count_found(questions, run, TOP)}/{total} | {count_found(questions, run, WIDER_TOP)}/{total} "
            f"| {count_found(pairs, run, TOP)}/{len(pairs)} |"
        )

    found = count_found(questions, new_hybrid, TOP)
    gained, lost = gained_and_lost(questions, first_hybrid, new_hybrid)
    lines += [
        "",
        f"- Rule: hybrid stays only if it finds {NEEDED_TO_KEEP_HYBRID}/{total} or more in the top 5",
        f"- Verdict: new hybrid run {found}/{total}: {verdict(found)}",
        f"- Gained against the first hybrid run: {', '.join(map(str, gained)) or 'none'}",
        f"- Lost against the first hybrid run: {', '.join(map(str, lost)) or 'none'}",
        "",
        "In sections 2 to 4, hybrid means the new hybrid run.",
    ]
    return lines


def report_text(questions, first_meaning, first_hybrid, new_hybrid, parts):
    # split_section shows the winning text of the run named "hybrid".
    runs = {"meaning_with_prefix": first_meaning, "first_hybrid": first_hybrid, "hybrid": new_hybrid}
    sections = [
        ["# Week 2 hybrid search after the keyword ranking fix (dev questions)"],
        score_section(questions, first_meaning, first_hybrid, new_hybrid),
        miss_section(questions, new_hybrid),
        split_section(questions, runs, parts),
        scheme_section(questions, new_hybrid),
    ]
    return "\n\n".join("\n".join(lines) for lines in sections) + "\n"


def main(search_function=search, open_connection=connect, folder=RESULTS_FOLDER, first_results=FIRST_RESULTS):
    rows_file = folder / ROWS_NAME
    report_file = folder / REPORT_NAME
    for path in (rows_file, report_file):
        if path.exists():
            sys.exit(f"Stopped: {path.name} already exists and will not be overwritten.")

    questions = read_questions()
    first_meaning, first_hybrid = read_first_runs(first_results, questions)
    parts = part_counts()
    print("Running hybrid search")
    with open_connection() as connection:
        new_hybrid = {
            question["id"]: search_function(connection, question["question"], mode="hybrid", use_prefix=True)
            for question in questions
        }

    # Build both texts before writing either file.
    rows = rows_text({"hybrid_fix": new_hybrid})
    report = report_text(questions, first_meaning, first_hybrid, new_hybrid, parts)
    folder.mkdir(parents=True, exist_ok=True)
    rows_file.write_text(rows, encoding="utf-8", newline="\n")
    report_file.write_text(report, encoding="utf-8", newline="\n")
    print(f"Saved {ROWS_NAME} and {REPORT_NAME}")


if __name__ == "__main__":
    main()
