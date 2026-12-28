"""Score the search on the 30 dev questions, before any LLM is involved.

Run once with: python -m evals.score_retrieval

These rules were fixed before any result was seen:

- FOUND = all expected paragraphs are in the top 5 different paragraphs. The score is
  out of 24; the 6 refuse questions are not scored.
- Prefix rule: keep the question prefix unless "without" finds at least 3 more in the
  top 5.
- Hybrid rule: keep hybrid unless meaning search alone finds at least 3 more in the
  top 5. Then stop and discuss, whatever the gate says.
- Hybrid gate, on the hybrid run's top 5: 20-24 go; 16-19 one fix, then go; 0-15 stop
  and discuss.

Exactly 4 runs, in this order: meaning with prefix, meaning without prefix, keyword,
hybrid. Hybrid uses the prefix setting chosen by the prefix rule from runs 1 and 2, and
is compared with the meaning run that has the same setting.

Both result files are written only after all 4 runs finish, and are never overwritten.
"""

import json
import sys
from collections import Counter

from app.db import connect
from app.search import search
from ingest.extract import ROOT
from ingest.load import read_chunks

QUESTIONS_FILE = ROOT / "evals/dev/questions.jsonl"
RESULTS_FOLDER = ROOT / "evals/results"
ROWS_NAME = "week2_retrieval.jsonl"
REPORT_NAME = "week2_retrieval.md"

TOP = 5
WIDER_TOP = 10
CLEARLY_MORE = 3
SEARCHABLE = ("current", "in_force_for_older_cases")
OMBUDSMAN_SCHEMES = ("ombudsman-scheme-2021", "ombudsman-scheme-2026")
SAVED_FIELDS = (
    "rank", "chunk_id", "para_ref", "version_date", "status", "meaning_rank", "keyword_rank", "other_parts",
)


def read_questions():
    with open(QUESTIONS_FILE, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def part_counts():
    """How many parts each searchable paragraph has."""
    return Counter(chunk["para_ref"] for chunk in read_chunks() if chunk["status"] in SEARCHABLE)


# Scoring


def expected_in_top(expected, results, top):
    """How many of the expected paragraphs are in the top results."""
    returned = {result["para_ref"] for result in results if result["rank"] <= top}
    return len(set(expected) & returned)


def is_found(expected, results, top):
    """True only if every expected paragraph is in the top results."""
    return expected_in_top(expected, results, top) == len(expected)


def scored(questions):
    return [question for question in questions if question["category"] != "refuse"]


def two_paragraph(questions):
    return [question for question in questions if question["category"] == "two_paragraphs"]


def count_found(questions, run, top):
    """Scored questions that are found. A run maps question id to its results."""
    return sum(is_found(question["expected_paragraphs"], run[question["id"]], top) for question in scored(questions))


def count_only_one_found(questions, run):
    """Two-paragraph questions with exactly one of the two in the top 5."""
    return sum(
        expected_in_top(question["expected_paragraphs"], run[question["id"]], TOP) == 1
        for question in two_paragraph(questions)
    )


# The rules


def keep_prefix(with_prefix, without_prefix):
    return without_prefix - with_prefix < CLEARLY_MORE


def keep_hybrid(hybrid, meaning):
    return meaning - hybrid < CLEARLY_MORE


def hybrid_gate(found):
    if found >= 20:
        return "go"
    if found >= 16:
        return "one fix, then go"
    return "stop and discuss"


# The 4 runs


def run_all(questions, search_function, connection):
    """The 4 runs in their fixed order, and whether hybrid used the prefix."""

    def one_run(mode, use_prefix=True):
        print(f"Running {mode} search")
        return {
            question["id"]: search_function(connection, question["question"], mode=mode, use_prefix=use_prefix)
            for question in questions
        }

    runs = {}
    runs["meaning_with_prefix"] = one_run("meaning", use_prefix=True)
    runs["meaning_without_prefix"] = one_run("meaning", use_prefix=False)
    runs["keyword"] = one_run("keyword")
    use_prefix = keep_prefix(
        with_prefix=count_found(questions, runs["meaning_with_prefix"], TOP),
        without_prefix=count_found(questions, runs["meaning_without_prefix"], TOP),
    )
    runs["hybrid"] = one_run("hybrid", use_prefix=use_prefix)
    return runs, use_prefix


# The two files


def rows_text(runs):
    """One JSON line for every returned result of every question in every run."""
    rows = [
        {"run": name, "question": number, **{field: result[field] for field in SAVED_FIELDS}}
        for name, run in runs.items()
        for number, results in run.items()
        for result in results
    ]
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def heading(question):
    return f"### Question {question['id']}: {question['question']}"


def score_section(questions, runs, use_prefix):
    total = len(scored(questions))
    pairs = two_paragraph(questions)
    lines = [
        "## 1. Scores",
        "",
        "Found = all expected paragraphs are in the top 5 different paragraphs.",
        "The two-paragraph columns are also for the top 5.",
        "",
        "| Run | Top 5 | Top 10 | Two-paragraph: both found | Two-paragraph: only one found |",
        "|---|---|---|---|---|",
    ]
    for name, run in runs.items():
        lines.append(
            f"| {name} | {count_found(questions, run, TOP)}/{total} | {count_found(questions, run, WIDER_TOP)}/{total} "
            f"| {count_found(pairs, run, TOP)}/{len(pairs)} | {count_only_one_found(questions, run)}/{len(pairs)} |"
        )

    with_prefix = count_found(questions, runs["meaning_with_prefix"], TOP)
    without_prefix = count_found(questions, runs["meaning_without_prefix"], TOP)
    meaning_name = "meaning_with_prefix" if use_prefix else "meaning_without_prefix"
    meaning = count_found(questions, runs[meaning_name], TOP)
    hybrid = count_found(questions, runs["hybrid"], TOP)
    hybrid_kept = keep_hybrid(hybrid, meaning)
    lines += [
        "",
        f"- Prefix setting used in the hybrid run: {'with' if use_prefix else 'without'} prefix",
        f"- Prefix rule: with {with_prefix}, without {without_prefix}: {'keep' if use_prefix else 'drop'} the prefix",
        f"- Hybrid rule: hybrid {hybrid}, {meaning_name} {meaning}: "
        f"{'keep hybrid' if hybrid_kept else 'stop and discuss'}",
        f"- Hybrid gate: {hybrid}/{total}: "
        f"{hybrid_gate(hybrid) if hybrid_kept else 'not used, the hybrid rule failed'}",
    ]
    return lines


def miss_section(questions, hybrid):
    misses = [
        question
        for question in scored(questions)
        if not is_found(question["expected_paragraphs"], hybrid[question["id"]], TOP)
    ]
    lines = ["## 2. Misses in the hybrid run", "", f"Questions missed: {len(misses)}"]
    for question in misses:
        lines += ["", heading(question), "", f"Expected: {', '.join(question['expected_paragraphs'])}", ""]
        lines += [f"{result['rank']}. {result['chunk_id']}" for result in hybrid[question["id"]][:TOP]]
        lines += ["", "Reason:"]
    return lines


def winner(results, para_ref):
    """The returned result of this paragraph, or None."""
    return next((result for result in results if result["para_ref"] == para_ref), None)


def split_section(questions, runs, parts):
    split = [
        question
        for question in scored(questions)
        if any(parts[para_ref] > 1 for para_ref in question["expected_paragraphs"])
    ]
    lines = ["## 3. Split paragraphs", "", f"Questions with a split expected paragraph: {len(split)}"]
    for question in split:
        lines += ["", heading(question)]
        for para_ref in question["expected_paragraphs"]:
            if parts[para_ref] > 1:
                lines += split_paragraph(para_ref, parts[para_ref], question["id"], runs)
    return lines


def split_paragraph(para_ref, part_count, number, runs):
    lines = [
        "",
        f"Expected: {para_ref} ({part_count} parts)",
        "",
        "| Run | Winning chunk_id | Rank | other_parts |",
        "|---|---|---|---|",
    ]
    for name, run in runs.items():
        result = winner(run[number], para_ref)
        if result:
            others = ", ".join(result["other_parts"]) or "none"
            lines.append(f"| {name} | {result['chunk_id']} | {result['rank']} | {others} |")
        else:
            lines.append(f"| {name} | not returned | - | - |")

    result = winner(runs["hybrid"][number], para_ref)
    if result:
        lines += ["", f"Hybrid winner, {result['chunk_id']}:", "", "```text", result["text"], "```"]
        lines += ["", "Right part? yes / no"]
    else:
        lines += ["", "The hybrid run did not return this paragraph, so there is no part to check."]
    return lines


def scheme_section(questions, hybrid):
    lines = ["## 4. Ombudsman scheme check", "", "Hybrid top 5."]
    for question in questions:
        documents = {para_ref.split(":")[0] for para_ref in question["expected_paragraphs"]}
        if documents.isdisjoint(OMBUDSMAN_SCHEMES):
            continue
        lines += ["", heading(question), "", f"Expected: {', '.join(question['expected_paragraphs'])}", ""]
        lines += ["| Rank | chunk_id | Status |", "|---|---|---|"]
        lines += [
            f"| {result['rank']} | {result['chunk_id']} | {result['status']} |"
            for result in hybrid[question["id"]][:TOP]
        ]
    return lines


def report_text(questions, runs, use_prefix, parts):
    sections = [
        ["# Week 2 retrieval results (dev questions)"],
        score_section(questions, runs, use_prefix),
        miss_section(questions, runs["hybrid"]),
        split_section(questions, runs, parts),
        scheme_section(questions, runs["hybrid"]),
    ]
    return "\n\n".join("\n".join(lines) for lines in sections) + "\n"


def main(search_function=search, open_connection=connect, folder=RESULTS_FOLDER):
    rows_file = folder / ROWS_NAME
    report_file = folder / REPORT_NAME
    for path in (rows_file, report_file):
        if path.exists():
            sys.exit(f"Stopped: {path.name} already exists and will not be overwritten.")

    questions = read_questions()
    parts = part_counts()
    with open_connection() as connection:
        runs, use_prefix = run_all(questions, search_function, connection)

    # Build both texts before writing either file.
    rows = rows_text(runs)
    report = report_text(questions, runs, use_prefix, parts)
    folder.mkdir(parents=True, exist_ok=True)
    rows_file.write_text(rows, encoding="utf-8", newline="\n")
    report_file.write_text(report, encoding="utf-8", newline="\n")
    print(f"Saved {ROWS_NAME} and {REPORT_NAME}")


if __name__ == "__main__":
    main()
