"""Checks on the 30 dev questions and their answer keys.

One JSON object per line, with: id, category, question, expected_paragraphs
(list of para_refs), expected_versions (list of version dates), expected_answer.
"""

import json
from collections import Counter

import pytest

from ingest.extract import DOCUMENTS, ROOT, output_path

QUESTIONS = ROOT / "evals/dev/questions.jsonl"
SEARCHABLE = ("current", "in_force_for_older_cases")


def read_jsonl(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


@pytest.fixture(scope="module")
def questions():
    return read_jsonl(QUESTIONS)


@pytest.fixture(scope="module")
def searchable_versions():
    """The version of each paragraph that the main system may search."""
    return {
        chunk["para_ref"]: chunk["version_date"]
        for config in DOCUMENTS
        for chunk in read_jsonl(output_path(config["pdf"].stem))
        if chunk["status"] in SEARCHABLE
    }


def test_there_are_30_questions_in_the_agreed_categories(questions):
    assert len(questions) == 30
    assert Counter(question["category"] for question in questions) == {
        "normal": 16,
        "two_paragraphs": 6,
        "refuse": 6,
        "rule_changed_trap": 2,
    }


def test_ids_are_1_to_30_and_the_wording_is_clean(questions):
    assert [question["id"] for question in questions] == list(range(1, 31))
    for question in questions:
        assert question["question"].strip(), question["id"]
        assert question["expected_answer"].strip(), question["id"]
        assert "label corrected" not in question["question"], question["id"]


def test_every_expected_paragraph_exists_in_the_named_version(questions, searchable_versions):
    for question in questions:
        found = set()
        for para_ref in question["expected_paragraphs"]:
            assert para_ref in searchable_versions, (question["id"], para_ref)
            found.add(searchable_versions[para_ref])
        if question["category"] != "refuse":
            assert found == set(question["expected_versions"]), question["id"]


def test_the_number_of_expected_paragraphs_fits_the_category(questions):
    for question in questions:
        count = len(set(question["expected_paragraphs"]))
        assert count == len(question["expected_paragraphs"]), question["id"]
        if question["category"] == "refuse":
            assert count == 0, question["id"]
        elif question["category"] == "two_paragraphs":
            assert count == 2, question["id"]
        else:
            assert count >= 1, question["id"]
