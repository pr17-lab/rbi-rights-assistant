"""Checks on the hybrid re-run script, with made-up results only. Nothing here runs a real search."""

import json
from contextlib import nullcontext

import pytest
from test_score_retrieval import FakeSearch

from evals.score_hybrid_fix import FIRST_RESULTS, gained_and_lost, main, read_first_runs, verdict
from evals.score_retrieval import SAVED_FIELDS, count_found, read_questions, rows_text, scored

SCORED_IDS = [question["id"] for question in scored(read_questions())]
ROWS_NAME = "week2_hybrid_fix.jsonl"
REPORT_NAME = "week2_hybrid_fix.md"


def write_first_results(path, missed_in_meaning=(), missed_in_hybrid=()):
    """A made-up file of first results, in the same format as the real one."""
    fake = FakeSearch(missed_with_prefix=missed_in_meaning)
    hybrid = FakeSearch(missed_in_hybrid=missed_in_hybrid)
    questions = read_questions()
    runs = {
        "meaning_with_prefix": {q["id"]: fake(None, q["question"], mode="meaning") for q in questions},
        "hybrid": {q["id"]: hybrid(None, q["question"], mode="hybrid") for q in questions},
    }
    path.write_text(rows_text(runs), encoding="utf-8")


def run_main(tmp_path, fake, **first_misses):
    first_results = tmp_path / "first.jsonl"
    write_first_results(first_results, **first_misses)
    folder = tmp_path / "results"
    main(search_function=fake, open_connection=nullcontext, folder=folder, first_results=first_results)
    return folder


def test_19_means_meaning_search_alone_and_20_keeps_hybrid():
    assert verdict(19) == "meaning search alone"
    assert verdict(20) == "keep hybrid"


@pytest.mark.parametrize("missed, expected", [(5, "19/24: meaning search alone"), (4, "20/24: keep hybrid")])
def test_the_report_gives_the_verdict_from_the_new_run(tmp_path, missed, expected):
    # The first hybrid run found all 24, so a verdict taken from it would be wrong in the first case.
    folder = run_main(tmp_path, FakeSearch(missed_in_hybrid=SCORED_IDS[:missed]))
    assert f"- Verdict: new hybrid run {expected}\n" in (folder / REPORT_NAME).read_text(encoding="utf-8")


def test_gained_and_lost_question_numbers(tmp_path):
    a, b, c, d = SCORED_IDS[:4]
    # a and b were missed before, b and c are missed now, d is found both times.
    folder = run_main(tmp_path, FakeSearch(missed_in_hybrid=(b, c)), missed_in_hybrid=(a, b))
    report = (folder / REPORT_NAME).read_text(encoding="utf-8")
    assert f"- Gained against the first hybrid run: {a}\n" in report
    assert f"- Lost against the first hybrid run: {c}\n" in report


def test_no_change_gives_no_gained_or_lost_questions():
    questions = read_questions()
    fake = FakeSearch()
    run = {q["id"]: fake(None, q["question"], mode="hybrid") for q in questions}
    assert gained_and_lost(questions, run, run) == ([], [])


def test_hybrid_runs_once_per_question_with_the_prefix(tmp_path):
    fake = FakeSearch()
    asked = []

    def recording_search(connection, text, **settings):
        asked.append(text)
        return fake(connection, text, **settings)

    run_main(tmp_path, recording_search)
    assert fake.calls == [("hybrid", True)] * 30
    assert asked == [question["question"] for question in read_questions()]


def test_both_files_are_written_and_a_second_start_refuses(tmp_path):
    fake = FakeSearch(missed_in_hybrid=(1, 16))
    folder = run_main(tmp_path, fake, missed_in_meaning=(1,), missed_in_hybrid=(1, 2, 16))
    rows_file, report_file = folder / ROWS_NAME, folder / REPORT_NAME
    assert sorted(folder.iterdir()) == [rows_file, report_file]

    rows = [json.loads(line) for line in rows_file.read_text(encoding="utf-8").splitlines()]
    assert {row["question"] for row in rows} == set(range(1, 31))
    assert {row["run"] for row in rows} == {"hybrid_fix"}
    assert all(list(row) == ["run", "question", *SAVED_FIELDS] for row in rows)

    report = report_file.read_text(encoding="utf-8")
    assert "| First meaning run (with prefix) | 23/24 | 23/24 | 6/6 |" in report
    assert "| First hybrid run | 21/24 | 21/24 | 5/6 |" in report
    assert "| New hybrid run | 22/24 | 22/24 | 5/6 |" in report
    misses, split, schemes = report.split("\n## ")[2:]
    assert misses.count("Reason:") == 2
    assert split.count("\n### ") == 8
    assert schemes.count("\n### ") == 3

    before = rows_file.read_bytes(), report_file.read_bytes()
    second = FakeSearch()
    with pytest.raises(SystemExit, match="already exists"):
        run_main(tmp_path, second)
    assert second.calls == []
    assert (rows_file.read_bytes(), report_file.read_bytes()) == before


@pytest.mark.parametrize("name", [ROWS_NAME, REPORT_NAME])
def test_one_existing_file_is_enough_to_stop(tmp_path, name):
    folder = tmp_path / "results"
    folder.mkdir()
    (folder / name).write_text("kept", encoding="utf-8")
    fake = FakeSearch()
    with pytest.raises(SystemExit, match="already exists"):
        run_main(tmp_path, fake)
    assert fake.calls == []
    assert [path.name for path in folder.iterdir()] == [name]
    assert (folder / name).read_text(encoding="utf-8") == "kept"


def test_a_dropped_connection_leaves_nothing_behind(tmp_path):
    with pytest.raises(ConnectionError):
        run_main(tmp_path, FakeSearch(fails_in="hybrid"))
    assert not (tmp_path / "results").exists()


def test_incomplete_first_results_stop_the_script_before_any_search(tmp_path):
    first_results = tmp_path / "first.jsonl"
    write_first_results(first_results)
    lines = first_results.read_text(encoding="utf-8").splitlines(keepends=True)
    first_results.write_text("".join(line for line in lines if json.loads(line)["question"] != 7), encoding="utf-8")
    fake = FakeSearch()
    with pytest.raises(SystemExit, match="incomplete"):
        main(search_function=fake, open_connection=nullcontext, folder=tmp_path / "results", first_results=first_results)
    assert fake.calls == []


def test_the_real_first_results_give_the_scores_already_reported():
    questions = read_questions()
    meaning, hybrid = read_first_runs(FIRST_RESULTS, questions)
    assert [count_found(questions, meaning, top) for top in (5, 10)] == [20, 20]
    assert [count_found(questions, hybrid, top) for top in (5, 10)] == [17, 22]
