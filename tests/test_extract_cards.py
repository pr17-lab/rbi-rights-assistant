"""Checks on the chunks extracted from the current Cards Directions."""

import json
from collections import Counter

import pdfplumber
import pytest

from ingest.extract import (
    ACTION_LABEL,
    CARDS,
    MAX_TOKENS,
    TRANSACTIONS_LABEL,
    count_tokens,
    extract,
    output_path,
    paragraph_text,
    split_paragraph,
    squash,
)

AMENDED = {"8", "12", "22", "36", "45", "50", "58", "67", "68", "83"}


@pytest.fixture(scope="module")
def result():
    return extract(**CARDS)


@pytest.fixture(scope="module")
def chunks():
    """The chunks as stored on disk."""
    path = output_path(CARDS["doc"], CARDS["version_date"])
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def without_labels(text):
    return text.replace(TRANSACTIONS_LABEL, "").replace(ACTION_LABEL, "")


# 1
def test_every_chunk_has_locator_part_status_and_unique_id(chunks):
    for chunk in chunks:
        assert chunk["locator"]
        assert chunk["part"] >= 1
        assert chunk["status"] == "current"
        assert chunk["chunk_id"] == f"cards_2026-10-01_p{chunk['locator']}_{chunk['part']}"
    ids = [chunk["chunk_id"] for chunk in chunks]
    assert len(ids) == len(set(ids))


# 2
def test_extraction_is_repeatable_and_matches_the_stored_file(result, chunks):
    assert extract(**CARDS)["chunks"] == result["chunks"]
    assert result["chunks"] == chunks


# 3
def test_paragraphs_1_to_97_present_once_and_in_order(result, chunks):
    expected = [str(number) for number in range(1, 98)]
    assert [paragraph["locator"] for paragraph in result["paragraphs"]] == expected
    assert [chunk["locator"] for chunk in chunks if chunk["part"] == 1] == expected


# 4
def test_every_embed_text_fits_the_model(chunks):
    # Guard: if the tokenizer still cut text at 512, the check below could not fail.
    assert count_tokens("card " * 600) == 602
    for chunk in chunks:
        assert count_tokens(chunk["embed_text"]) <= MAX_TOKENS, chunk["chunk_id"]


# 5
def test_joined_parts_give_back_the_full_paragraph(result, chunks):
    split_count = 0
    for paragraph in result["paragraphs"]:
        parts = [chunk["text"] for chunk in chunks if chunk["locator"] == paragraph["locator"]]
        split_count += len(parts) > 1
        assert " ".join(" ".join(parts).split()) == " ".join(paragraph_text(paragraph).split())
    assert split_count > 0


# 6
def test_every_source_character_is_in_exactly_one_bucket(result):
    with pdfplumber.open(CARDS["pdf"]) as pdf:
        source = [Counter(squash("".join(c["text"] for c in page.chars))) for page in pdf.pages]
    assert len(source) == len(result["buckets"]) == 34
    for number, (buckets, expected) in enumerate(zip(result["buckets"], source), start=1):
        assert sum(buckets.values(), Counter()) == expected, f"page {number}"


# 6, continued: the buckets match what was actually stored
def test_stored_text_holds_every_body_table_and_footnote_character(result, chunks):
    buckets = sum_by_name(result["buckets"])
    stored = Counter(squash("".join(without_labels(chunk["text"]) for chunk in chunks)))
    # 9 bullets became "; ", except the first one in each of the 3 scenarios.
    separators = Counter({";": len(result["bullets"]) - 3})
    assert stored == buckets["body"] + buckets["table"] + separators

    # Each footnote also has its own printed number, which is not in the note.
    notes = "".join(chunk["amendment_note"] or "" for chunk in chunks if chunk["part"] == 1)
    numbers = "".join(marker["number"] for marker in result["markers"])
    assert Counter(squash(notes + numbers)) == buckets["footnote"]


def sum_by_name(pages):
    totals = {}
    for page in pages:
        for name, characters in page.items():
            totals[name] = totals.get(name, Counter()) + characters
    return totals


# 7
def test_only_the_amended_paragraphs_have_a_note(chunks):
    assert {chunk["locator"] for chunk in chunks if chunk["amendment_note"]} == AMENDED
    for chunk in chunks:
        assert "Substituted w.e.f." not in chunk["text"]
        assert "Substituted w.e.f." not in chunk["embed_text"]
        if chunk["locator"] in AMENDED:
            assert chunk["amendment_note"].startswith("Substituted w.e.f. October 1, 2026")


# 8
def test_paragraph_31_scenarios_are_not_interleaved(chunks):
    text = "\n".join(chunk["text"] for chunk in chunks if chunk["locator"] == "31")
    scenarios = [line for line in text.split("\n") if line.startswith("Scenario ")]
    rule_starts = ["As bill is yet", "The bill is generated", "As the cardholder has already"]
    assert len(scenarios) == 3
    for line, rule_start in zip(scenarios, rule_starts):
        transactions, action = line.split(ACTION_LABEL)
        assert "Purchase transaction date" in transactions
        assert "Purchase transaction date" not in action
        assert action.startswith(rule_start)
        assert rule_start not in transactions


def test_only_the_table_bullets_are_replaced(result, chunks):
    assert Counter((b["page"], b["glyph"]) for b in result["bullets"]) == {
        (16, "o"): 4,
        (17, "o"): 3,
        (17, "\uf0d8"): 2,
    }
    for chunk in chunks:
        for text in (chunk["text"], chunk["embed_text"]):
            assert "\uf0d8" not in text and "\ue000" not in text
            assert " o " not in text
    text = "\n".join(chunk["text"] for chunk in chunks if chunk["locator"] == "31")
    assert text.count(TRANSACTIONS_LABEL + "Purchase transaction date") == 3
    assert "October 15, 2023; Refund on October 19, 2023" in text
    assert "October 29, 2023; Refund on November 04, 2023" in text
    assert "October 30, 2023; Payment towards dues – November 06, 2023" in text
    assert "November 06, 2023; Refund on November 07, 2023" in text
    assert "of the MD.; Case I - " in text
    assert "shall be adjusted.; Case II - " in text


def test_one_overlong_subclause_is_split_between_sentences():
    sentence = "The card-issuer shall inform the cardholder in writing. "
    lines = [(("(1) " + sentence * 60).strip(), 1)]
    paragraph = {"locator": "1", "segments": [{"lines": lines, "table": False}]}
    parts = split_paragraph(paragraph, header="Title")
    assert len(parts) > 1
    for part in parts:
        assert all(piece["text"].endswith("in writing.") for piece in part)
        assert count_tokens("\n".join(piece["text"] for piece in part)) <= 420
