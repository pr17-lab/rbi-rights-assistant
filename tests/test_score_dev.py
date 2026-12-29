"""Checks on the dev scoring, with a small made-up set."""

import csv
import json

import pytest

from evals import score_dev
from evals.run_dev import marks_text

VERSION = "v9"


def row(number, category="normal", status="answered", expected=("x:1",), cited=("x:1",), shown=("x:1", "x:2"), tokens=100):
    return {
        "id": number,
        "category": category,
        "expected_paragraphs": [] if category == "refuse" else list(expected),
        "status": status,
        "citations": [{"para_ref": para_ref} for para_ref in cited] if status == "answered" else [],
        "sources_shown": list(shown),
        "input_tokens": tokens,
    }


def make_set(right_refusals=5, refused=0, failed=0):
    """24 answerable questions and 6 refuse questions, like the real dev set."""
    statuses = ["refused"] * refused + ["failed"] * failed
    statuses += ["answered"] * (24 - len(statuses))
    rows = [row(number, status=status) for number, status in enumerate(statuses, start=1)]
    rows += [
        row(24 + number, category="refuse", status="refused" if number <= right_refusals else "answered")
        for number in range(1, 7)
    ]
    return rows


def save(folder, rows, correct=16, changes=None):
    """Save both files. The first `correct` blank answers get yes and the rest get no."""
    (folder / f"week3_dev_{VERSION}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    lines = list(csv.DictReader(marks_text(rows).splitlines()))
    blank = [line for line in lines if not line["correct"]]
    for position, line in enumerate(blank):
        line["correct"] = "yes" if position < correct else "no"
        line["supported"] = "yes"
    for number, change in (changes or {}).items():
        lines[number - 1].update(change)
    with open(folder / f"week3_dev_{VERSION}_marks.csv", "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, ["id", "correct", "supported", "note"])
        writer.writeheader()
        writer.writerows(lines)


@pytest.fixture(autouse=True)
def thirty_questions(monkeypatch):
    monkeypatch.setattr(score_dev, "read_questions", lambda: [{"id": number} for number in range(1, 31)])


def score(folder, capsys):
    score_dev.main(VERSION, folder)
    return capsys.readouterr().out


def test_every_count(tmp_path, capsys):
    rows = make_set(right_refusals=4, refused=2, failed=1)
    # 3 to 24 except the failed one (3) are answered.
    rows[3] = row(4, category="two_paragraphs", expected=("x:1", "x:2"), cited=("x:1", "x:2"), tokens=300)
    rows[4] = row(5, category="two_paragraphs", expected=("x:1", "x:2"), cited=("x:1",), tokens=900)
    rows[5] = row(6, category="rule_changed_trap", expected=("x:8",), cited=("x:2",))
    # A failed answer to a refuse question is not a right refusal.
    rows[28] = row(29, category="refuse", status="failed")
    save(tmp_path, rows, correct=2, changes={7: {"correct": "yes"}, 8: {"supported": "no"}})
    lines = score(tmp_path, capsys).splitlines()
    for expected in (
        "Correct: 3/24",
        "Supported: 20/21",
        "Right refusals: 4/6",
        "Wrong refusals: 2/24",
        "Failed: 2/30",
        "Cites every expected paragraph: 19/24",
        "  normal: 1/21",
        "  two_paragraphs: 2/2",
        "  rule_changed_trap: 0/1",
        "Correct when all expected paragraphs were shown: 3/23",
        "Correct when not all were shown: 0/1",
        "Input tokens: typical 100, highest 900",
    ):
        assert expected in lines
    assert "%" not in "".join(lines)


def test_pass_at_exactly_the_two_limits(tmp_path, capsys):
    save(tmp_path, make_set(right_refusals=5), correct=16)
    assert score(tmp_path, capsys).splitlines()[-1].startswith("PASS")


@pytest.mark.parametrize("right_refusals, correct", [(4, 24), (6, 15)])
def test_one_failed_rule_is_enough_to_stop(tmp_path, capsys, right_refusals, correct):
    save(tmp_path, make_set(right_refusals=right_refusals), correct=correct)
    output = score(tmp_path, capsys)
    assert output.splitlines()[-1].startswith("STOP AND DISCUSS")
    assert "PASS" not in output


# With refused=1, question 1 has an automatic "no". Question 2 was answered. Question 25 is a refuse question.
@pytest.mark.parametrize(
    "number, change",
    [
        pytest.param(2, {"correct": ""}, id="blank correct"),
        pytest.param(2, {"supported": " "}, id="blank supported"),
        pytest.param(2, {"correct": "maybe"}, id="unknown mark"),
        pytest.param(2, {"correct": "n/a"}, id="an answer marked n/a"),
        pytest.param(1, {"correct": "yes"}, id="automatic no changed"),
        pytest.param(1, {"supported": "yes"}, id="automatic n/a changed"),
        pytest.param(25, {"correct": "yes"}, id="refuse question marked correct"),
        pytest.param(25, {"supported": "yes"}, id="refuse question marked supported"),
        pytest.param(2, {"id": "3"}, id="a question twice and one missing"),
    ],
)
def test_a_bad_mark_stops_with_the_question_number_and_no_scores(tmp_path, capsys, number, change):
    save(tmp_path, make_set(refused=1), changes={number: change})
    with pytest.raises(SystemExit) as stop:
        score(tmp_path, capsys)
    assert str(number) in str(stop.value)
    assert capsys.readouterr().out == ""


def test_an_unfinished_run_is_not_scored(tmp_path, capsys):
    save(tmp_path, make_set()[:-1])
    with pytest.raises(SystemExit):
        score(tmp_path, capsys)


def test_marks_saved_again_by_excel_still_work(tmp_path, capsys):
    # Excel can drop the UTF-8 mark, use its own encoding for a note and add empty rows.
    save(tmp_path, make_set(), changes={2: {"correct": "Yes ", "note": "late – see page 4"}})
    path = tmp_path / f"week3_dev_{VERSION}_marks.csv"
    path.write_bytes(path.read_text(encoding="utf-8-sig").encode("cp1252") + b",,,\r\n")
    assert "Correct: 16/24" in score(tmp_path, capsys)
