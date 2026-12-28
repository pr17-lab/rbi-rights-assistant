"""Checks on the retrieval scoring, with made-up results only. Nothing here runs a real search."""

import json
import re
from contextlib import nullcontext

import pytest

from evals.score_retrieval import (
    count_found,
    count_only_one_found,
    hybrid_gate,
    is_found,
    keep_hybrid,
    keep_prefix,
    main,
    read_questions,
)


def results(*para_refs):
    """Made-up search results, best first."""
    return [
        {
            "rank": rank,
            "chunk_id": f"{para_ref}_2",
            "para_ref": para_ref,
            "status": "current",
            "version_date": "2026-01-01",
            "text": f"Made-up text of {para_ref}.",
            "meaning_rank": rank,
            "keyword_rank": None,
            "other_parts": [f"{para_ref}_1"],
        }
        for rank, para_ref in enumerate(para_refs, start=1)
    ]


def question(number, *expected, category="normal"):
    return {"id": number, "category": category, "question": f"Question {number}?", "expected_paragraphs": list(expected)}


# Scoring


def test_an_expected_paragraph_at_rank_5_is_found():
    assert is_found(["x:5"], results("x:1", "x:2", "x:3", "x:4", "x:5"), 5)


def test_a_missing_expected_paragraph_is_not_found():
    assert not is_found(["x:9"], results("x:1", "x:2", "x:3"), 5)
    assert not is_found(["x:9"], [], 5)


def test_rank_6_is_not_in_the_top_5_but_is_in_the_top_10():
    found = results("x:1", "x:2", "x:3", "x:4", "x:5", "x:6")
    assert not is_found(["x:6"], found, 5)
    assert is_found(["x:6"], found, 10)


def test_rank_11_is_not_in_the_top_10():
    assert not is_found(["x:11"], results(*[f"x:{number}" for number in range(1, 12)]), 10)


def test_two_paragraphs_with_only_one_found_is_not_found():
    pair = question(1, "x:1", "x:9", category="two_paragraphs")
    run = {1: results("x:1", "x:2")}
    assert not is_found(pair["expected_paragraphs"], run[1], 5)
    assert count_found([pair], run, 5) == 0
    assert count_only_one_found([pair], run) == 1


def test_two_paragraphs_both_found_or_both_missed_is_not_only_one():
    pair = question(1, "x:1", "x:2", category="two_paragraphs")
    assert count_found([pair], {1: results("x:2", "x:1")}, 5) == 1
    assert count_only_one_found([pair], {1: results("x:2", "x:1")}) == 0
    assert count_only_one_found([pair], {1: results("x:3")}) == 0


def test_a_refuse_question_is_not_counted():
    questions = [question(1, "x:1"), question(2, category="refuse")]
    run = {1: results("x:1"), 2: results("x:1")}
    assert count_found(questions, run, 5) == 1


# The rules at their edges


def test_the_prefix_is_dropped_only_for_3_more():
    assert keep_prefix(with_prefix=15, without_prefix=17)
    assert not keep_prefix(with_prefix=15, without_prefix=18)


def test_hybrid_is_dropped_only_for_3_more():
    assert keep_hybrid(hybrid=15, meaning=17)
    assert not keep_hybrid(hybrid=15, meaning=18)


@pytest.mark.parametrize(
    "found, verdict", [(15, "stop and discuss"), (16, "one fix, then go"), (19, "one fix, then go"), (20, "go")]
)
def test_the_hybrid_gate(found, verdict):
    assert hybrid_gate(found) == verdict


# The whole script, with a fake search


class FakeSearch:
    """Finds every expected paragraph, except for the question ids listed as missed."""

    def __init__(self, missed_with_prefix=(), missed_without_prefix=(), missed_in_hybrid=(), fails_in=None):
        self.missed = {True: missed_with_prefix, False: missed_without_prefix}
        self.missed_in_hybrid = missed_in_hybrid
        self.fails_in = fails_in
        self.questions = {question["question"]: question for question in read_questions()}
        self.calls = []

    def __call__(self, connection, text, mode="hybrid", use_prefix=True):
        if mode == self.fails_in:
            raise ConnectionError("made-up dropped connection")
        self.calls.append((mode, use_prefix))
        asked = self.questions[text]
        missed = mode != "keyword" and asked["id"] in self.missed[use_prefix]
        missed = missed or (mode == "hybrid" and asked["id"] in self.missed_in_hybrid)
        return results(*([] if missed else asked["expected_paragraphs"]), "made-up:1", "made-up:2")

    def runs(self):
        """The settings of each run, in order, once per run."""
        return list(dict.fromkeys(self.calls))


def run_main(folder, fake):
    main(search_function=fake, open_connection=nullcontext, folder=folder)


@pytest.mark.parametrize(
    "missed_without_prefix, hybrid_uses_prefix", [((1, 2), True), ((1,), False)], ids=["2 more", "3 more"]
)
def test_hybrid_runs_last_with_the_chosen_prefix_setting(tmp_path, missed_without_prefix, hybrid_uses_prefix):
    fake = FakeSearch(missed_with_prefix=(1, 2, 3, 4), missed_without_prefix=missed_without_prefix)
    run_main(tmp_path, fake)
    assert len(fake.calls) == 4 * 30
    assert [mode for mode, _ in fake.calls[::30]] == ["meaning", "meaning", "keyword", "hybrid"]
    assert [fake.calls[0][1], fake.calls[30][1]] == [True, False]
    assert {use_prefix for _, use_prefix in fake.calls[90:]} == {hybrid_uses_prefix}


def test_both_files_are_written_and_a_second_start_refuses(tmp_path):
    run_main(tmp_path, FakeSearch(missed_with_prefix=(1, 16)))
    rows_file = tmp_path / "week2_retrieval.jsonl"
    report_file = tmp_path / "week2_retrieval.md"
    assert sorted(tmp_path.iterdir()) == [rows_file, report_file]

    rows = [json.loads(line) for line in rows_file.read_text(encoding="utf-8").splitlines()]
    assert list(dict.fromkeys(row["run"] for row in rows)) == [
        "meaning_with_prefix", "meaning_without_prefix", "keyword", "hybrid",
    ]
    for run in {row["run"] for row in rows}:
        assert {row["question"] for row in rows if row["run"] == run} == set(range(1, 31))
    assert all(
        list(row) == [
            "run", "question", "rank", "chunk_id", "para_ref", "version_date",
            "status", "meaning_rank", "keyword_rank", "other_parts",
        ]
        for row in rows
    )

    report = report_file.read_text(encoding="utf-8")
    assert "| meaning_with_prefix | 22/24 | 22/24 | 5/6 | 0/6 |" in report
    assert "| meaning_without_prefix | 24/24 | 24/24 | 6/6 | 0/6 |" in report
    assert "| hybrid | 22/24 | 22/24 | 5/6 | 0/6 |" in report
    misses, split, schemes = report.split("\n## ")[2:]
    assert misses.count("Reason:") == 2
    assert split.count("\n### ") == 8
    # Question 1 is split and missed by this fake hybrid run, so 7 are left to judge.
    assert split.count("Right part? yes / no") == 7
    assert "Made-up text of cards:23." in split
    assert schemes.count("\n### ") == 3

    before = rows_file.read_bytes(), report_file.read_bytes()
    second = FakeSearch()
    with pytest.raises(SystemExit, match="already exists"):
        run_main(tmp_path, second)
    assert second.calls == []
    assert (rows_file.read_bytes(), report_file.read_bytes()) == before


def test_a_failed_hybrid_rule_overrides_the_gate(tmp_path):
    run_main(tmp_path, FakeSearch(missed_with_prefix=(1,), missed_in_hybrid=(2, 3, 4)))
    report = (tmp_path / "week2_retrieval.md").read_text(encoding="utf-8")
    scores = report.split("\n## ")[1]
    assert "| meaning_with_prefix | 23/24 |" in scores
    assert "| hybrid | 20/24 |" in scores
    assert "- Hybrid rule: hybrid 20, meaning_with_prefix 23: stop and discuss\n" in scores
    assert "- Hybrid gate: 20/24: not used, the hybrid rule failed" in scores
    assert not re.search(r"\bgo\b", scores)


@pytest.mark.parametrize("name", ["week2_retrieval.jsonl", "week2_retrieval.md"])
def test_one_existing_file_is_enough_to_stop(tmp_path, name):
    (tmp_path / name).write_text("kept", encoding="utf-8")
    fake = FakeSearch()
    with pytest.raises(SystemExit, match="already exists"):
        run_main(tmp_path, fake)
    assert fake.calls == []
    assert [path.name for path in tmp_path.iterdir()] == [name]


def test_a_dropped_connection_leaves_nothing_behind(tmp_path):
    with pytest.raises(ConnectionError):
        run_main(tmp_path, FakeSearch(fails_in="hybrid"))
    assert list(tmp_path.iterdir()) == []
