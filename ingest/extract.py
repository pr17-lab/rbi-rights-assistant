"""Extract RBI PDFs into chunks, one numbered paragraph (or scheme clause) at a time.

Run from the repo root:  python -m ingest.extract [--review FILE]

Steps:
1. pages.read_pdf  - PDF -> per-page lines, table rows, footnotes and footers,
                     with every source character in exactly one bucket
2. read_structure  - lines -> front matter, headings, numbered paragraphs (or
                     clauses with a title line), signature and annexes
3. make_chunks     - paragraphs -> chunks, splitting only the long ones

Two kinds of document share all of this. "directions" (Cards, Conduct, KYC)
number their paragraphs "1." in the body text. "scheme" (the two Ombudsman
schemes and the Internal Ombudsman Directions) start each clause with a bold
title line "1. Short Title", followed by sub-clauses "(1)", "(2)".
"""

import json
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from fastembed import TextEmbedding

from ingest.pages import (
    ACTION_LABEL,
    TRANSACTIONS_LABEL,
    join_lines,
    read_pdf,
    separate_bullets,
    squash,
    table_items,
)

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"


def document(path, doc, status, kind="directions", table_style="rows", **extra):
    """One PDF to extract. The version date comes from the file name."""
    return {
        "pdf": RAW / path,
        "doc": doc,
        "version_date": Path(path).stem.rsplit("_", 1)[1],
        "status": status,
        "kind": kind,
        "table_style": table_style,
        **extra,
    }


CARDS = document("current/cards_2026-10-01.pdf", "cards", "current", table_style="scenarios")
OMBUDSMAN_2026 = document(
    "current/ombudsman-scheme_2026-07-01.pdf",
    "ombudsman-scheme-2026",
    "current",
    kind="scheme",
    keep_part_a=True,
    scheme_fields={
        "complaints_received_from": "2026-07-01",  # clause 1(2)
        "complaints_received_before": None,
        "publication_date": None,
        "applicability_note": None,
    },
)
OMBUDSMAN_2021 = document(
    "ombudsman-scheme-2021_2022-09-01.pdf",
    "ombudsman-scheme-2021",
    "in_force_for_older_cases",
    kind="scheme",
    scheme_fields={
        "complaints_received_from": None,  # not printed in the PDF
        "complaints_received_before": "2026-07-01",
        "publication_date": "2022-08-05",
        "applicability_note": "from RB-IOS 2026 clause 20(2)",  # filled in by extract_all
    },
)
DOCUMENTS = [
    CARDS,
    document("previous/cards_2025-11-28.pdf", "cards", "superseded", table_style="scenarios"),
    document("current/conduct_2026-10-01.pdf", "conduct", "current"),
    document("previous/conduct_2025-11-28.pdf", "conduct", "superseded"),
    document("current/kyc_2026-11-27.pdf", "kyc", "current"),
    document("previous/kyc_2026-10-01.pdf", "kyc", "superseded"),
    OMBUDSMAN_2026,
    OMBUDSMAN_2021,
    document("current/internal-ombudsman_2026-01-14.pdf", "internal-ombudsman", "current", kind="scheme"),
]

# Paragraph numbers with a letter, inserted after the paragraph of the same number.
INSERTED_PARAGRAPHS = {"conduct": {"86A", "86B", "121A", "121B", "121C", "121D"}}
PART_A_SECTION = "Annex > Complaint Form > Part A"

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
MAX_TOKENS = 512  # model limit, special tokens included
PART_TOKENS = 420  # target size of one part of a split paragraph

MARGIN_TOLERANCE = 3  # a paragraph number sits within 3 pt of the page's left text edge
NEW_BLOCK_GAP = 24  # wrapped lines are ~21 pt apart, new blocks ~27 pt

PARAGRAPH_START = re.compile(r"^(\d+[A-Z]?)\.(?!\d)")
# (1), (10a), (1A), (a), (ff), (i), (via), (viiia). Two letters only when doubled:
# "(nc) of Section 5" is a reference, not a sub-clause.
SUBCLAUSE_START = re.compile(r"^\((\d+[A-Za-z]?|[ivxl]+[a-z]?|([a-z])\2?)\)\s")
NUMBERED_SUBCLAUSE = re.compile(r"^\(\d+[A-Za-z]?\)\s")
LABEL_START = re.compile(r"^(Explanation|Illustration|Example|Note)\b.*?:|^Provided that\b")
SENTENCE_END = re.compile(r"(?<=[.?!])\s+(?=[A-Z“(])")
CHAPTER_HEADING = re.compile(r"^(Chapter|CHAPTER)\s*[–-]?\s*[IVXL]+\b")
LETTER_HEADING = re.compile(r"^[A-Z](?:(?:\.\d+)+\.?|\.)\s")
TABLE_OF_CONTENTS_LEADER = re.compile(r"\.{4}|…")
ANNEX_HEADING = re.compile(r"^(Annex|ANNEX)")
SIGNATURE_NAME = re.compile(r"^\((Dr\. )?[A-Z][A-Za-z.]*( [A-Z][A-Za-z.]*)+\)$")
AMENDMENT_WORDS = ("Inserted", "Substituted", "Deleted", "Replaced", "Amended")


# ---------- 1. Pages -> one list of items ----------


def document_items(pages):
    """All items of all pages in reading order, with table rows written out.

    A table that is the first thing on its page, right after a table that
    ended the previous page, is the same table continued: no header row.
    """
    items = []
    previous_page_ended_with_table = False
    for page in pages:
        content = [item for item in page["items"] if item["kind"] not in ("footer", "footnote")]
        for item in page["items"]:
            if item["kind"] != "table_rows":
                items.append(item)
                continue
            first_on_page = item is content[0]
            items.extend(table_items(item, continued=first_on_page and previous_page_ended_with_table))
        previous_page_ended_with_table = bool(content) and content[-1]["kind"] in ("table", "table_rows")
    return items


def page_margins(items):
    """The left text edge of each page: the smallest x0 of its text lines."""
    margins = {}
    for item in items:
        if item["kind"] == "text":
            margins[item["page"]] = min(margins.get(item["page"], item["x0"]), item["x0"])
    return margins


def read_footnotes(pages):
    """Return {(page, number): footnote text without its number}."""
    footnotes = {}
    for page in pages:
        current = None
        for item in page["items"]:
            if item["kind"] != "footnote":
                continue
            if item["starts_footnote"]:
                current = (page["page"], item["starts_footnote"])
                footnotes[current] = [item["text"].strip().removeprefix(item["starts_footnote"])]
            else:
                footnotes[current].append(item["text"])
            item["footnote"] = current
    return {key: join_lines([line for line in lines if line.strip()]) for key, lines in footnotes.items()}


def read_title(items):
    """The document title: the bold body-size lines on page 1 that start with
    "Reserve Bank", with their wrapped continuation."""
    title_lines = []
    previous = None
    for item in items:
        if item["page"] != 1 or item["kind"] != "text":
            continue
        if not title_lines and item["bold"] and item["text"].upper().startswith("RESERVE BANK") and item["size"] == 12:
            title_lines.append(item["text"])
        elif title_lines and item["bold"] and item["size"] == 12 and item["top"] - previous["top"] < 25:
            title_lines.append(item["text"])
        elif title_lines:
            break
        previous = item
    return join_lines(title_lines)


# ---------- 2. Items -> paragraphs ----------


def is_chapter_heading(item):
    """A bold body-size "Chapter I" line (table of contents lines are smaller or have dot leaders)."""
    return (
        item["bold"]
        and item["size"] >= 11.5
        and CHAPTER_HEADING.match(item["text"])
        and not TABLE_OF_CONTENTS_LEADER.search(item["text"])
    )


def heading_depth(text):
    """0 for a chapter, 1 for "A.", 2 for "A.1", 5 for "E.1.2.2.1"."""
    if CHAPTER_HEADING.match(text):
        return 0
    return len(text.split()[0].rstrip(".").split("."))


def allowed_next(previous, inserted):
    """Paragraph numbers that may follow `previous`."""
    if previous is None:
        return {"1"}
    number = int(re.match(r"\d+", previous).group())
    letter = previous[len(str(number)) :]
    allowed = {str(number + 1)}
    next_insert = f"{number}{chr(ord(letter) + 1) if letter else 'A'}"
    if next_insert in inserted:
        allowed.add(next_insert)
    return allowed


def new_paragraph(locator, section_heading, title_line=None):
    return {
        "locator": locator,
        "section_heading": section_heading,
        "title_lines": [title_line] if title_line else [],
        "segments": [],
        "notes": [],
        "pages": set(),
    }


def add_line(paragraph, item, previous):
    paragraph["notes"].extend((item["page"], number) for number in item.get("markers", []))
    if not paragraph["segments"] or starts_segment(item, previous):
        paragraph["segments"].append({"lines": [], "table": item["kind"] == "table", "source": [], "added": Counter()})
    segment = paragraph["segments"][-1]
    # A scenario's title row can be printed on the page before its cells.
    segment.setdefault("page_start", min(item.get("source_by_page", [item["page"]])))
    segment["lines"].append((item["text"], item["page"]))
    segment["source"].append(item["source"])
    segment["added"].update(item.get("added", Counter()))


def starts_segment(line, previous):
    """Does this line start a new block inside the paragraph?"""
    if line["kind"] == "table" or previous["kind"] == "table":
        return True
    if SUBCLAUSE_START.match(line["text"]) or LABEL_START.match(line["text"]):
        return True
    same_page = line["page"] == previous["page"]
    return same_page and line["top"] - previous["top"] > NEW_BLOCK_GAP


def read_structure(items, config, body_size):
    """Assign every item a kind and group the body into paragraphs.

    Kinds: front_matter, heading, title, body, table, signature, annex.
    """
    scheme = config["kind"] == "scheme"
    inserted = INSERTED_PARAGRAPHS.get(config["doc"], set())
    margins = page_margins(items)
    paragraphs = []
    rejected = []  # lines that look like a paragraph start but were not taken
    unassigned = []  # body lines with no paragraph to go to
    bold_body = []  # whole-bold lines kept as body text: possible unknown heading forms
    continued_headings = []  # bold lines joined to the heading above them
    path = []  # current headings as (depth, text)
    region = "front"
    previous = None
    last_locator = None
    title_open = False
    in_part_a = False
    last_point = 0

    for item in items:
        kind = item["kind"]
        if kind in ("footer", "footnote"):
            continue
        text = item["text"].strip()
        is_text = kind == "text"

        if region == "front":
            if not (is_text and is_chapter_heading(item)):
                item["kind"] = "front_matter"
                continue
            region = "body"
        if is_text and item["bold"] and item["size"] >= 11.5 and ANNEX_HEADING.match(text):
            region = "annex"

        if region == "annex":
            if config.get("keep_part_a") and is_text and item["bold"]:
                in_part_a = text.startswith("Part A") or (in_part_a and not text.startswith("Part B"))
            at_margin = is_text and abs(item["x0"] - margins[item["page"]]) <= MARGIN_TOLERANCE
            start = PARAGRAPH_START.match(text) if is_text else None
            if in_part_a and start and at_margin and start.group(1) == str(last_point + 1):
                last_point += 1
                paragraphs.append(new_paragraph(f"annexA-{last_point}", PART_A_SECTION))
                item["kind"] = "body"
                item["starts_paragraph"] = paragraphs[-1]["locator"]
                add_line(paragraphs[-1], item, previous)
                previous = item
            elif in_part_a and last_point and is_text and not item["bold"]:
                item["kind"] = "body"
                add_line(paragraphs[-1], item, previous)
                previous = item
            else:
                item["kind"] = "annex"
            continue

        if region == "signature":
            item["kind"] = "signature"
            continue
        if is_text and re.fullmatch(r"\*+", squash(text)):
            item["kind"] = "signature"
            continue
        if is_text and SIGNATURE_NAME.match(text):
            region = "signature"
            item["kind"] = "signature"
            continue

        if kind == "table":
            if paragraphs:
                add_line(paragraphs[-1], item, previous)
            else:
                unassigned.append(item)
                item["kind"] = "front_matter"
            previous = item
            continue

        start = PARAGRAPH_START.match(text)
        accepted = False
        if start and item["size"] >= body_size - 0.5:
            at_margin = abs(item["x0"] - margins[item["page"]]) <= MARGIN_TOLERANCE
            expected = allowed_next(last_locator, inserted)
            accepted = at_margin and start.group(1) in expected and (not scheme or item["letters_bold"])
            if not accepted:
                rejected.append(
                    {
                        "page": item["page"],
                        "x0": round(item["x0"], 1),
                        "margin": round(margins[item["page"]], 1),
                        "number": start.group(1),
                        "expected": " or ".join(sorted(expected)),
                        "at_margin": at_margin,
                        "text": text[:70],
                    }
                )

        if item["bold"] and (is_chapter_heading(item) or LETTER_HEADING.match(text)):
            path = [entry for entry in path if entry[0] < heading_depth(text)] + [(heading_depth(text), text)]
            item["kind"] = "heading"
            title_open = False
        elif accepted:
            last_locator = start.group(1)
            item["starts_paragraph"] = last_locator
            section_heading = " > ".join(entry[1] for entry in path)
            if scheme:
                paragraphs.append(new_paragraph(last_locator, section_heading, title_line=item["text"]))
                paragraphs[-1]["notes"].extend((item["page"], number) for number in item["markers"])
                item["kind"] = "title"
                title_open = True
            else:
                paragraphs.append(new_paragraph(last_locator, section_heading))
                item["kind"] = "body"
                add_line(paragraphs[-1], item, previous)
        elif title_open and item["bold"]:
            paragraphs[-1]["title_lines"].append(item["text"])
            paragraphs[-1]["notes"].extend((item["page"], number) for number in item["markers"])
            item["kind"] = "title"
        elif item["bold"] and previous is not None and previous["kind"] == "heading":
            depth, heading = path[-1]
            path[-1] = (depth, heading + " " + text)
            item["kind"] = "heading"
            continued_headings.append(f"p.{item['page']}: {heading} + {text}")
        elif paragraphs:
            item["kind"] = "body"
            title_open = False
            add_line(paragraphs[-1], item, previous)
            if item["bold"] and not accepted:
                bold_body.append(f"p.{item['page']} (in {paragraphs[-1]['locator']}): {text}")
        else:
            item["kind"] = "front_matter"
            unassigned.append(item)
        previous = item

    for paragraph in paragraphs:
        paragraph["title"] = join_lines(paragraph["title_lines"]) or None
    notes = {"unassigned": unassigned, "bold_body": bold_body, "continued_headings": continued_headings}
    return paragraphs, rejected, notes


# ---------- 3. Paragraphs -> chunks ----------


def to_piece(segment):
    """A piece is a unit of text that is never cut again."""
    pages = [page for _, page in segment["lines"]]
    return {
        "text": separate_bullets(join_lines([text for text, _ in segment["lines"]])),
        "page_start": segment.get("page_start", pages[0]),
        "page_end": pages[-1],
        "table": segment["table"],
    }


def paragraph_text(paragraph):
    return "\n".join(to_piece(segment)["text"] for segment in paragraph["segments"])


@lru_cache
def bge_tokenizer():
    """The tokenizer fastembed itself uses, with its silent 512-token cut-off off."""
    tokenizer = TextEmbedding(EMBED_MODEL).model.tokenizer
    tokenizer.no_truncation()
    return tokenizer


def count_tokens(text):
    """Number of tokens including the special [CLS] and [SEP]."""
    return len(bge_tokenizer().encode(text).ids)


def join_pieces(pieces):
    return "\n".join(piece["text"] for piece in pieces)


def group_by_subclause(pieces):
    """Group pieces so that each group is one whole numbered sub-clause.

    A paragraph without numbered sub-clauses is split between its blocks.
    """
    has_subclauses = any(NUMBERED_SUBCLAUSE.match(piece["text"]) for piece in pieces)
    groups = []
    for piece in pieces:
        if not groups or not has_subclauses or NUMBERED_SUBCLAUSE.match(piece["text"]):
            groups.append([])
        groups[-1].append(piece)
    return groups


def opening_line(paragraph):
    """The paragraph's first sentence, number included."""
    first = to_piece(paragraph["segments"][0])["text"]
    number, _, rest = first.partition(" ")
    return number + " " + SENTENCE_END.split(rest)[0]


def split_sentences(piece):
    """Cut a piece into sentences. Each one keeps the piece's page range."""
    return [{**piece, "text": sentence} for sentence in SENTENCE_END.split(piece["text"])]


def split_paragraph(paragraph, header):
    """Fill parts with whole sub-clauses, up to PART_TOKENS each.

    A sub-clause that is too long on its own is cut at its next-level items
    ((a), (i), (via), table rows ...); an item still too long is cut between
    sentences.
    """
    # The header shares the 512-token limit with the text that follows it.
    limit = min(PART_TOKENS, MAX_TOKENS - count_tokens(header))
    units = []
    for group in group_by_subclause([to_piece(segment) for segment in paragraph["segments"]]):
        if count_tokens(join_pieces(group)) <= limit:
            units.append(group)
            continue
        for piece in group:
            if count_tokens(piece["text"]) <= limit:
                units.append([piece])
            else:
                units.extend([sentence] for sentence in split_sentences(piece))

    parts = []
    for unit in units:
        if parts and count_tokens(join_pieces(parts[-1] + unit)) <= limit:
            parts[-1].extend(unit)
        else:
            parts.append(list(unit))
    return parts


def notes_of(paragraph, footnotes):
    """(amendment_note, other_note) for a paragraph, several joined with " / "."""
    texts = [footnotes[key] for key in dict.fromkeys(paragraph["notes"])]
    amendments = [text for text in texts if text.startswith(AMENDMENT_WORDS)]
    others = [text for text in texts if not text.startswith(AMENDMENT_WORDS)]
    return " / ".join(amendments) or None, " / ".join(others) or None


def make_chunks(paragraphs, footnotes, title, config):
    doc = config["doc"]
    version_date = config["version_date"]
    chunks = []
    for paragraph in paragraphs:
        locator = paragraph["locator"]
        pieces = [to_piece(segment) for segment in paragraph["segments"]]
        # A clause's title line starts every part's embed_text.
        prefix = paragraph["title"] + "\n" if paragraph["title"] else ""
        header = prefix + "\n".join([title, paragraph["section_heading"], opening_line(paragraph)]) + "\n"
        if count_tokens(prefix + join_pieces(pieces)) <= MAX_TOKENS:
            parts = [pieces]
        else:
            parts = split_paragraph(paragraph, header)
        amendment_note, other_note = notes_of(paragraph, footnotes)
        for number, part in enumerate(parts, start=1):
            text = join_pieces(part)
            chunk = {
                "chunk_id": f"{doc}_{version_date}_p{locator}_{number}",
                "para_ref": f"{doc}:{locator}",
                "doc": doc,
                "version_date": version_date,
                "status": config["status"],
                "locator": locator,
                "part": number,
                "section_heading": paragraph["section_heading"],
                "page_start": part[0]["page_start"],
                "page_end": part[-1]["page_end"],
                "text": text,
                "embed_text": (prefix + text) if number == 1 else (header + text),
                "amendment_note": amendment_note,
                "has_table": any(piece["table"] for piece in part),
                "title": paragraph["title"],
                "other_note": other_note,
            }
            chunk.update(config.get("scheme_fields", {}))
            chunks.append(chunk)
    return chunks


# ---------- Buckets for the conservation check ----------

BUCKETS = [
    "body",
    "table",
    "heading",
    "title",
    "front_matter_signature",
    "annex",
    "footnote",
    "footer",
    "marker",
    "bullet",
]
KIND_TO_BUCKET = {"front_matter": "front_matter_signature", "signature": "front_matter_signature"}


def count_buckets(pages, items):
    """Per page: {bucket: Counter of non-whitespace source characters}."""
    marker_kind = {}
    for item in items:
        for number in item.get("markers", []):
            marker_kind[(item["page"], number)] = item["kind"]
    buckets = [defaultdict(Counter) for _ in pages]
    for page, bucket in zip(pages, buckets):
        bucket["marker"].update("".join(m["number"] for m in page["markers"]))
        bucket["bullet"].update("".join(b["glyph"] for b in page["bullets"]))
    page_items = [item for page in pages for item in page["items"] if item["kind"] != "table_rows"]
    table_rows = [item for item in items if "header" in item]  # written out after the pages were read
    for item in page_items + table_rows:
        if item["kind"] == "footnote" and marker_kind.get(item.get("footnote")) == "annex":
            name = "annex"  # footnotes of cut annex pages
        else:
            name = KIND_TO_BUCKET.get(item["kind"], item["kind"])
        for page_number, text in item.get("source_by_page", {item["page"]: item["source"]}).items():
            buckets[page_number - 1][name].update(squash(text))
    return buckets


# ---------- Run ----------


def extract(pdf, doc, version_date, status, kind="directions", table_style="rows", **extra):
    """Run all steps on one PDF. Returns the chunks plus what checks and reports need."""
    config = {"doc": doc, "version_date": version_date, "status": status, "kind": kind, **extra}
    pages, body_size = read_pdf(pdf, table_style)
    items = document_items(pages)
    footnotes = read_footnotes(pages)
    title = read_title(items)
    paragraphs, rejected, structure_notes = read_structure(items, config, body_size)
    chunks = make_chunks(paragraphs, footnotes, title, config)
    return {
        "chunks": chunks,
        "paragraphs": paragraphs,
        "items": items,
        "pages": pages,
        "footnotes": footnotes,
        "rejected": rejected,
        "structure_notes": structure_notes,
        "markers": [marker for page in pages for marker in page["markers"]],
        "bullets": [bullet for page in pages for bullet in page["bullets"]],
        "buckets": count_buckets(pages, items),
        "source_chars": [page["source"] for page in pages],
    }


def applicability_note(ombudsman_2026):
    """Clause 20(2) of RB-IOS 2026, quoted exactly, with its source."""
    clause = next(p for p in ombudsman_2026["paragraphs"] if p["locator"] == "20")
    text = next(to_piece(s)["text"] for s in clause["segments"] if to_piece(s)["text"].startswith("(2) "))
    return text.removeprefix("(2) ") + " (RB-IOS 2026, clause 20(2))"


def extract_all():
    """Extract every PDF in DOCUMENTS. Returns {file stem: result}."""
    results = {}
    for config in DOCUMENTS:
        if config is OMBUDSMAN_2021:
            note = applicability_note(results[OMBUDSMAN_2026["pdf"].stem])
            config = {**config, "scheme_fields": {**config["scheme_fields"], "applicability_note": note}}
        results[config["pdf"].stem] = extract(**config)
    return results


def output_path(doc, version_date=None):
    """data/processed/<file stem>.jsonl. Accepts a file stem, or doc and version date."""
    stem = doc if version_date is None else f"{doc}_{version_date}"
    return ROOT / "data/processed" / f"{stem}.jsonl"


def write_jsonl(chunks, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        for chunk in chunks:
            file.write(json.dumps(chunk, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    from ingest.report import print_summary, write_review

    all_results = extract_all()
    for stem, result in all_results.items():
        write_jsonl(result["chunks"], output_path(stem))
    print_summary(all_results)
    if "--review" in sys.argv:
        write_review(all_results, Path(sys.argv[sys.argv.index("--review") + 1]))
