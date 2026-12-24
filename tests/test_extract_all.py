"""Checks on the chunks extracted from all nine PDFs."""

import csv
import json
import re
from collections import Counter

import pdfplumber
import pytest

from ingest.diff import diff_all, normalise
from ingest.extract import (
    BUCKETS,
    DOCUMENTS,
    MAX_TOKENS,
    ROOT,
    count_tokens,
    extract,
    extract_all,
    output_path,
    paragraph_text,
)
from ingest.pages import CELL_SEPARATOR, COLUMNS_LABEL, find_tables, squash

FIXTURES = ROOT / "tests/fixtures"
STEMS = [config["pdf"].stem for config in DOCUMENTS]
CARDS_FOOTNOTED = ["8", "12", "22", "36", "45", "50", "58", "67", "68", "83"]
VERSION_CHANGES = ROOT / "data/version_changes.csv"
VERSION_COLUMNS = ["doc", "old_version", "new_version", "old_locator", "new_locator", "status"]


def read_jsonl(path):
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


@pytest.fixture(scope="session")
def results():
    return extract_all()


@pytest.fixture(scope="session")
def stored():
    """The chunks as stored on disk, per file stem."""
    return {stem: read_jsonl(output_path(stem)) for stem in STEMS}


@pytest.fixture(scope="session")
def diff(stored):
    return diff_all(stored)


def full_text(chunks, locator):
    """A paragraph's full text: its parts joined."""
    return "\n".join(chunk["text"] for chunk in chunks if chunk["locator"] == locator)


# 0
def test_0_cards_current_equals_the_fixture(stored):
    fixture = read_jsonl(FIXTURES / "cards_2026-10-01.jsonl")
    chunks = stored["cards_2026-10-01"]
    assert len(chunks) == len(fixture)
    for old, new in zip(fixture, chunks):
        assert {key: new[key] for key in old} == old
        # The only new fields, empty for Cards.
        assert set(new) - set(old) == {"title", "other_note"}
        assert new["title"] is None and new["other_note"] is None


# 1
def test_1_every_record_has_locator_part_status_and_ids_are_unique(stored):
    ids = []
    for stem, chunks in stored.items():
        for chunk in chunks:
            assert chunk["locator"], stem
            assert chunk["part"] >= 1, chunk["chunk_id"]
            assert chunk["status"] in ("current", "superseded", "in_force_for_older_cases"), chunk["chunk_id"]
            assert chunk["text"].strip(), chunk["chunk_id"]
            assert "title" in chunk and "other_note" in chunk
            ids.append(chunk["chunk_id"])
    assert len(ids) == len(set(ids))


# 2
def test_2_two_runs_give_identical_ids_and_text(results, stored):
    for stem in STEMS:
        fresh = [(chunk["chunk_id"], chunk["text"]) for chunk in results[stem]["chunks"]]
        assert fresh == [(chunk["chunk_id"], chunk["text"]) for chunk in stored[stem]], stem


# 3
def numbers(first, last, inserted=()):
    locators = []
    for number in range(first, last + 1):
        locators.append(str(number))
        locators.extend(locator for locator in inserted if re.fullmatch(rf"{number}[A-Z]", locator))
    return locators


EXPECTED_LOCATORS = {
    "cards_2026-10-01": numbers(1, 97),
    "cards_2025-11-28": numbers(1, 97),
    "conduct_2026-10-01": numbers(1, 467, ["86A", "86B", "121A", "121B", "121C", "121D"]),
    "conduct_2025-11-28": numbers(1, 467),
    "kyc_2026-11-27": numbers(1, 83),
    "kyc_2026-10-01": numbers(1, 83),
    "ombudsman-scheme_2026-07-01": numbers(1, 20) + [f"annexA-{n}" for n in range(1, 8)],
    "ombudsman-scheme-2021_2022-09-01": numbers(1, 20),
    "internal-ombudsman_2026-01-14": numbers(1, 17),
}


def test_3_paragraph_numbers_are_contiguous_with_no_duplicates(stored):
    assert len(EXPECTED_LOCATORS["conduct_2026-10-01"]) == 473
    for stem, expected in EXPECTED_LOCATORS.items():
        assert [chunk["locator"] for chunk in stored[stem] if chunk["part"] == 1] == expected, stem


# 3b
def test_3b_no_rejected_paragraph_start_sits_at_the_left_margin(results):
    """A real paragraph rejected because a sub-item took its number would show here."""
    with open(FIXTURES / "allowed_rejected_starts.csv", encoding="utf-8", newline="") as file:
        allowed = {(row["doc"], row["version"], row["page"], row["number"]) for row in csv.DictReader(file)}
    found = []
    for config in DOCUMENTS:
        for start in results[config["pdf"].stem]["rejected"]:
            key = (config["doc"], config["version_date"], str(start["page"]), start["number"])
            if start["at_margin"] and key not in allowed:
                found.append((*key, start["text"]))
    assert found == []


# 4
def test_4_every_embed_text_fits_the_model(stored):
    # Guard: if the tokenizer still cut text at 512, the check below could not fail.
    assert count_tokens("card " * 600) == 602
    for chunks in stored.values():
        for chunk in chunks:
            assert count_tokens(chunk["embed_text"]) <= MAX_TOKENS, chunk["chunk_id"]


# 5
def test_5_split_parts_joined_give_back_the_full_text(results):
    split_count = 0
    for result in results.values():
        for paragraph in result["paragraphs"]:
            parts = [chunk["text"] for chunk in result["chunks"] if chunk["locator"] == paragraph["locator"]]
            split_count += len(parts) > 1
            assert squash(" ".join(parts)) == squash(paragraph_text(paragraph)), paragraph["locator"]
    assert split_count > 0


# 6
def test_6_every_source_character_is_in_exactly_one_bucket(results):
    for config in DOCUMENTS:
        result = results[config["pdf"].stem]
        with pdfplumber.open(config["pdf"]) as pdf:
            source = [Counter(squash("".join(c["text"] for c in page.chars))) for page in pdf.pages]
        assert len(source) == len(result["buckets"])
        total = Counter()
        for number, (buckets, expected) in enumerate(zip(result["buckets"], source), start=1):
            assert set(buckets) <= set(BUCKETS), (config["pdf"].stem, number)
            page_total = sum(buckets.values(), Counter())
            assert page_total == expected, (config["pdf"].stem, f"page {number}")
            total += page_total
        assert total == sum(source, Counter())


def test_6_stored_text_is_body_and_table_characters_plus_what_was_added(results):
    """Added: Cards labels, "Columns:", " | ", "; " for bullets, copied merged cells."""
    for stem, result in results.items():
        buckets = Counter()
        for page in result["buckets"]:
            buckets += page.get("body", Counter()) + page.get("table", Counter())
        added = sum((s["added"] for p in result["paragraphs"] for s in p["segments"]), Counter())
        stored = Counter(squash("".join(chunk["text"] for chunk in result["chunks"])))
        assert stored == buckets + added, stem


# 7
def test_7_no_footnote_footer_or_page_number_in_text(results):
    for stem, result in results.items():
        long_notes = [squash(note) for note in result["footnotes"].values() if len(squash(note)) >= 40]
        footers = {squash(item["text"]) for page in result["pages"] for item in page["items"] if item["kind"] == "footer"}
        assert footers, stem
        for chunk in result["chunks"]:
            for text in (chunk["text"], chunk["embed_text"]):
                assert not any(note in squash(text) for note in long_notes), chunk["chunk_id"]
                assert not any(re.fullmatch(r"\d+", squash(line)) for line in text.split("\n")), chunk["chunk_id"]


# 8
def test_8_every_page_marker_numbers_equal_footnote_numbers(results):
    for stem, result in results.items():
        for page in result["pages"]:
            check = page["footnote_check"]
            assert check["markers"] == check["footnotes"], (stem, page["page"])


# 9
@pytest.mark.parametrize(
    "path, page_numbers",
    [
        ("current/ombudsman-scheme_2026-07-01.pdf", [1, 2]),
        ("current/internal-ombudsman_2026-01-14.pdf", [4]),
    ],
)
def test_9_white_background_boxes_are_not_tables(path, page_numbers):
    with pdfplumber.open(ROOT / "data/raw" / path) as pdf:
        for number in page_numbers:
            assert find_tables(pdf.pages[number - 1]) == [], number


# 10: golden checks G1-G26 from the Part A inspection (section 6), exactly as written,
# and G27-G29 from the inspection of the November 2025 Conduct PDF.
GOLDEN = [
    # G1, p.2
    ("G1", "cards_2025-11-28", "1", "1. These Directions shall be called the Reserve Bank", "and Debit Cards: Issuance and Conduct) Directions, 2025.", [], []),
    # G2, pp.16-18
    ("G2", "cards_2025-11-28", "31", "31. Card-issuers shall seek explicit consent of the cardholder", "mechanism to prevent evergreening of the credit facility.", [], []),
    # G3, p.28
    ("G3", "cards_2025-11-28", "83", "83. Card-issuers shall put in place a Grievance Redressal Mechanism", "the card-issuer with a clearly visible link on the homepage.", [], []),
    # G4, p.35
    ("G4", "cards_2025-11-28", "97", "97. The RBI may, if it considers necessary for avoiding", "such conditions as the RBI may impose.", [], ["Manoranjan Padhy"]),
    # G5, p.3
    ("G5", "conduct_2026-10-01", "1", "1. These Directions shall be called the Reserve Bank", "(Commercial Banks - Responsible Business Conduct) Directions, 2025.", [], []),
    # G6, p.20 (whole text; note checked below)
    ("G6", "conduct_2026-10-01", "39", "39. [Deleted].", "39. [Deleted].", [], []),
    # G7, p.37
    ("G7", "conduct_2026-10-01", "86", "86. The Basic Savings Bank Deposit (BSBD) Account is designed", "National Payments Corporation of India / Government of India, as applicable.", [], ["Replaced (paragraphs 86 to 92) with effect from"]),
    # G8, p.29 (table rows checked below)
    ("G8", "conduct_2026-10-01", "68", "68. A customer shall be liable for the loss occurring", None, [], ["69. Further"]),
    # G9, pp.127-128
    ("G9", "conduct_2026-10-01", "467", "467. For the purpose of giving effect to the provisions", "given by the Reserve Bank shall be final and binding.", [], ["Veena Srivastava", "Annex I"]),
    # G10, p.12
    ("G10", "conduct_2026-10-01", "13", "13.The bank shall constitute a Customer Service Committee", "to formulate policies and assess the compliance thereof internally.", [], []),
    # G11, p.4
    ("G11", "kyc_2026-11-27", "1", "1. These Directions shall be called the Reserve Bank", "(Commercial Banks – Know Your Customer) Directions, 2025.", [], []),
    # G12, pp.64-66
    ("G12", "kyc_2026-11-27", "68", "68. Highly Suspicious Transaction / Account - Standard Operating Procedure", "to log, track and monitor complaints received under this SOP.", ["on the 31st day"], []),
    # G13, pp.50-52
    ("G13", "kyc_2026-11-27", "49", "49. Simplified KYC norms for Foreign Portfolio Investors (FPIs):", "Corporate Bodies, Trusts, Individuals, Family Offices, etc.", [], []),
    # G14, pp.75-76
    ("G14", "kyc_2026-11-27", "83", "83. For the purpose of giving effect to the provisions", "Directions given by the RBI shall be final and binding.", [], ["R Sathish", "Annex – I"]),
    # G15, p.64
    ("G15", "kyc_2026-10-01", "68", "68. Operation of Bank Accounts and Money Mules: The bank", "be deemed that the bank has not complied with these directions.", [], []),
    # G16, pp.1-2 (title checked below)
    ("G16", "ombudsman-scheme_2026-07-01", "1", "(1) The Scheme shall be called the Reserve Bank– Integrated", "Instruments Issuers. (d) Credit Information Companies.", [], []),
    # G17, p.9
    ("G17", "ombudsman-scheme_2026-07-01", "11", "(1) The complaint may be lodged online through the portal", "shall be in such format as specified in Annex.", [], []),
    # G18, p.17
    ("G18", "ombudsman-scheme_2026-07-01", "20", "(1) The Reserve Bank – Integrated Ombudsman Scheme, 2021, shall", "and the instructions of the Reserve Bank issued thereunder.", [], ["*****", "Complaint Form"]),
    # G19, p.1
    ("G19", "ombudsman-scheme-2021_2022-09-01", "1", "(1) This Scheme may be called the Reserve Bank -", "Information Companies (Regulation) Act, 2005 (30 of 2005).", [], []),
    # G20, pp.1-3
    ("G20", "ombudsman-scheme-2021_2022-09-01", "3", "(1) In the Scheme, unless the context otherwise requires:", "shall have the meanings respectively assigned to them.", ["Act, 2005 or the Regulations"], ["Inserted by Notification Ref. CEPD. PRD. No. S544/13.01.001/2022-23"]),
    # G21, p.15
    ("G21", "ombudsman-scheme-2021_2022-09-01", "20", "(1) The Banking Ombudsman Scheme, 2006, the Ombudsman Scheme", "Schemes and instructions of the Reserve Bank issued thereunder.", [], []),
    # G22, p.1
    ("G22", "internal-ombudsman_2026-01-14", "1", "(1) These Directions shall be called the Reserve Bank", "which shall be complied with, latest by June 30, 2026.", [], []),
    # G23, pp.5-6
    ("G23", "internal-ombudsman_2026-01-14", "8", "(1) The appointment of the IO / Dy. IO", "shall not be changed adversely during the tenure of the IO / Dy. IO.", [], []),
    # G24, pp.10-12
    ("G24", "internal-ombudsman_2026-01-14", "14", "(1) A fully automated Complaints Management System shall be put", "shall not handle complaints received directly from the customers.", [], ["crpc@rbi.org.in"]),
    # G25, p.13
    ("G25", "internal-ombudsman_2026-01-14", "16", "(1) The bank shall, within five working days of appointment", "the month following the quarter to which it relates to.", ["8. Date of intimation to the Reserve Bank", "15th day"], []),
    # G26, p.14
    ("G26", "internal-ombudsman_2026-01-14", "17", "(1) With the issue of these Directions, the Master Direction", "shall be deemed to have been made under these Directions.", [], ["Neena Rohit Jain"]),
    # G27, p.37
    ("G27", "conduct_2025-11-28", "86", "86. The Basic Savings Bank Deposit (BSBD) Account is", "ATM withdrawals (5) ATM Card or ATM-cum-Debit Card.", [], []),
    # G28, p.37
    ("G28", "conduct_2025-11-28", "88", "88. A bank is free to provide additional value-added", "prescribed minimum services are provided free of charge.", [], []),
    # G29, p.77
    ("G29", "conduct_2025-11-28", "281", "281. The current instructions in respect of settlement of", "the revised directions are implemented by the bank.", [], []),
]


def golden_normalise(text):
    """Remove all whitespace, table cell separators and the "Columns:" label
    (as the diff does); curly quotes to straight; – and — to -."""
    text = text.replace(COLUMNS_LABEL, "").replace(CELL_SEPARATOR.strip(), " ")
    for curly, straight in {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}.items():
        text = text.replace(curly, straight)
    return squash(text)


@pytest.mark.parametrize("check, stem, locator, first, last, must, must_not", GOLDEN, ids=[g[0] for g in GOLDEN])
def test_10_golden_checks(stored, check, stem, locator, first, last, must, must_not):
    chunks = [chunk for chunk in stored[stem] if chunk["locator"] == locator]
    assert chunks, check
    text = full_text(chunks, locator)
    is_clause = chunks[0]["title"] is not None
    if not is_clause and not text.startswith(f"{locator}."):
        text = f"{locator}. {text}"
    text = golden_normalise(text)
    assert text.startswith(golden_normalise(first)), check
    if last is not None:
        assert text.endswith(golden_normalise(last)), check
    for words in must:
        assert golden_normalise(words) in text, (check, words)
    for words in must_not:
        assert golden_normalise(words) not in text, (check, words)


def test_10_golden_g6_note_g8_rows_g16_title(stored):
    g6 = [chunk for chunk in stored["conduct_2026-10-01"] if chunk["locator"] == "39"]
    assert g6[0]["amendment_note"].startswith("Deleted with effect from October 1, 2026")

    g8 = full_text(stored["conduct_2026-10-01"], "68").split("\n")
    for row_label, amount in [
        ("BSBD accounts", "5,000"),
        ("Credit cards with limit up to ₹5 lakh", "10,000"),
        ("Credit cards with limit above ₹5 lakh", "25,000"),
    ]:
        assert any(row_label in line and amount in line for line in g8), row_label

    g16 = [chunk for chunk in stored["ombudsman-scheme_2026-07-01"] if chunk["locator"] == "1"]
    assert g16[0]["title"] == "1. Short Title, Commencement, Extent and Application"


# 11
def test_11_unchanged_pairs_are_identical_after_normalisation(diff):
    unchanged = [pair for pair in diff["pairs"] if pair["status"] == "unchanged"]
    assert unchanged
    for pair in unchanged:
        assert normalise(pair["old_text"]) == normalise(pair["new_text"]), (pair["doc"], pair["old_locator"])


# 12
def test_12_each_footnoted_cards_paragraph_is_changed_or_explained(diff):
    for locator in CARDS_FOOTNOTED:
        row = next(row for row in diff["cards_footnote_check"] if row["locator"] == locator)
        assert row["status"] == "changed" or row["reason"], locator


# 13
def test_13_kyc_68_is_removed_and_new_never_changed(diff):
    kyc_68 = [pair for pair in diff["pairs"] if pair["doc"] == "kyc" and "68" in (pair["old_locator"], pair["new_locator"])]
    assert sorted(pair["status"] for pair in kyc_68) == ["new", "removed"]


# 14
def test_14_a_scenario_starts_on_the_page_of_its_title_row(stored):
    """In the previous Cards PDF the "Scenario 2" title row is at the bottom of
    page 16 and the rest of the scenario is on page 17."""
    config = next(config for config in DOCUMENTS if config["pdf"].stem == "cards_2025-11-28")
    with pdfplumber.open(config["pdf"]) as pdf:
        assert "Scenario2" in squash(pdf.pages[15].extract_text())
        assert "Scenario2" not in squash(pdf.pages[16].extract_text())
    for chunks in (extract(**config)["chunks"], stored["cards_2025-11-28"]):
        pages = {chunk["chunk_id"]: (chunk["page_start"], chunk["page_end"]) for chunk in chunks}
        assert pages["cards_2025-11-28_p31_1"] == (16, 16)
        assert pages["cards_2025-11-28_p31_2"] == (16, 18)


# 15
def test_15_table_labels_are_ignored_but_amounts_are_not():
    plain = "68. Maximum liability\nType of account Amount\nBSBD accounts 5,000"
    labelled = "68. Maximum liability\nColumns: Type of account | Amount\nBSBD accounts | 5,000"
    assert normalise(labelled) == normalise(plain)
    assert normalise(labelled.replace("5,000", "10,000")) != normalise(labelled)


def read_version_changes():
    with open(VERSION_CHANGES, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


# 16
def test_16_stored_version_changes_equal_a_fresh_diff(diff):
    expected = [{column: pair[column] or "" for column in VERSION_COLUMNS} for pair in diff["pairs"]]
    assert read_version_changes() == expected
    content = VERSION_CHANGES.read_bytes()
    assert content.startswith((",".join(VERSION_COLUMNS) + "\n").encode())
    assert b"\r" not in content


# 17
def test_17_every_superseded_paragraph_has_exactly_one_version_row(stored):
    superseded = {
        (chunk["doc"], chunk["version_date"], chunk["locator"])
        for chunks in stored.values()
        for chunk in chunks
        if chunk["status"] == "superseded"
    }
    assert superseded
    rows = Counter(
        (row["doc"], row["old_version"], row["old_locator"]) for row in read_version_changes() if row["old_locator"]
    )
    assert rows == Counter(superseded)


# 18
def test_18_old_kyc_68_is_outdated_and_current_kyc_68_is_new():
    rows = [row for row in read_version_changes() if row["doc"] == "kyc"]
    old = [row for row in rows if row["old_locator"] == "68"]
    current = [row for row in rows if row["new_locator"] == "68"]
    assert [(row["status"], row["new_locator"]) for row in old] == [("removed", "")]
    assert [(row["status"], row["old_locator"]) for row in current] == [("new", "")]
    outdated = [row for row in rows if row["status"] in ("changed", "removed")]
    assert old[0] in outdated


# 19
def test_19_old_conduct_86_to_92_are_all_outdated():
    """Footnote 13 in the current Conduct PDF (page 37): RBI replaced
    paragraphs 86 to 92 with effect from April 1, 2026."""
    old = {
        row["old_locator"]: row["status"]
        for row in read_version_changes()
        if row["doc"] == "conduct" and row["old_version"] == "2025-11-28"
    }
    for number in range(86, 93):
        assert old.get(str(number)) in ("changed", "removed"), number
