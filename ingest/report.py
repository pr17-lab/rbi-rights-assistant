"""Summaries and review lists for the extraction run (python -m ingest.extract)."""

import random
from collections import Counter
from pathlib import Path

from ingest.extract import AMENDMENT_WORDS, BUCKETS, count_tokens, paragraph_text


def bucket_totals(result):
    totals = Counter()
    for page in result["buckets"]:
        for name, characters in page.items():
            totals[name] += characters.total()
    return totals


def split_paragraphs(result):
    """[(locator, [(text tokens, embed_text tokens), ...])] for split paragraphs."""
    found = []
    for paragraph in result["paragraphs"]:
        parts = [c for c in result["chunks"] if c["locator"] == paragraph["locator"]]
        if len(parts) > 1:
            tokens = [(count_tokens(c["text"]), count_tokens(c["embed_text"])) for c in parts]
            found.append((paragraph["locator"], count_tokens(paragraph_text(paragraph)), tokens))
    return found


def risk(chunk, split_locators):
    """How many of: footnote, table, split, page-crossing."""
    return sum(
        [
            bool(chunk["amendment_note"] or chunk["other_note"]),
            chunk["has_table"],
            chunk["locator"] in split_locators,
            chunk["page_start"] != chunk["page_end"],
        ]
    )


def spot_check_picks(results, skip=("cards_2026-10-01",)):
    """Per PDF: one random chunk (seed 42) and the riskiest one."""
    picks = {}
    for stem, result in results.items():
        if stem in skip:
            continue
        chunks = result["chunks"]
        split_locators = {locator for locator, _, _ in split_paragraphs(result)}
        chosen = random.Random(42).choice(chunks)
        riskiest = max(chunks, key=lambda c: (risk(c, split_locators), -chunks.index(c)))
        picks[stem] = [("random", chosen), (f"riskiest ({risk(riskiest, split_locators)} of 4)", riskiest)]
    return picks


def print_summary(results):
    for stem, result in results.items():
        totals = bucket_totals(result)
        source = sum(result["source_chars"], Counter()).total()
        print(f"\n== {stem}")
        print(
            f"pages {len(result['pages'])}, paragraphs {len(result['paragraphs'])}, chunks {len(result['chunks'])}"
        )
        for locator, full, tokens in split_paragraphs(result):
            parts = ", ".join(f"{text}/{embed}" for text, embed in tokens)
            print(f"  split {locator}: full {full}; parts text/embed_text tokens: {parts}")
        print("  conservation: " + ", ".join(f"{name} {totals[name]}" for name in BUCKETS))
        print(f"  sum {sum(totals.values())} = PDF {source}")
        for page in result["pages"]:
            check = page["footnote_check"]
            if check["markers"] != check["footnotes"]:
                print(f"  MISMATCH page {page['page']}: markers {check['markers']} footnotes {check['footnotes']}")
            if check["unexplained_small_lines"]:
                print(f"  SMALL LINES NOT IN A FOOTNOTE page {page['page']}: {check['unexplained_small_lines']}")
        for start in result["rejected"]:
            where = "AT MARGIN" if start["at_margin"] else "indented"
            print(f"  rejected start p.{start['page']} x0 {start['x0']} ({where}), number {start['number']}, expected {start['expected']}: {start['text']!r}")

    print("\nSpot-check picks")
    for stem, picks in spot_check_picks(results).items():
        for label, chunk in picks:
            print(f"  {stem}: {label}: {chunk['chunk_id']} pp.{chunk['page_start']}-{chunk['page_end']}")


def write_review(results, path):
    """Every removed, replaced, copied, dropped or cut thing, per PDF."""
    lines = ["# Review lists: all PDFs", ""]
    for stem, result in results.items():
        lines += [f"## {stem}", ""]

        lines += ["### Removed footnote markers (page, 20 characters around)", ""]
        lines += [f"- p.{m['page']} [{m['number']}]: `{m['context']}`" for m in result["markers"]] or ["- none"]

        lines += ["", "### Kept ordinals", ""]
        lines += [f"- p.{page['page']}: `{text}`" for page in result["pages"] for text in page["ordinals"]] or ["- none"]

        lines += ["", "### Footnotes by kind", ""]
        owners = {}
        for paragraph in result["paragraphs"]:
            for key in paragraph["notes"]:
                owners.setdefault(key, paragraph["locator"])
        for (page, number), text in result["footnotes"].items():
            kind = "amendment_note" if text.startswith(AMENDMENT_WORDS) else "other_note"
            owner = owners.get((page, number), "NO PARAGRAPH (front matter, heading or annex)")
            lines.append(f"- p.{page} no.{number} -> {owner}, {kind}: {text}")
        if not result["footnotes"]:
            lines.append("- none")

        lines += ["", "### Replaced bullets", ""]
        lines += [f"- p.{b['page']} {b['glyph']!a}: `{b['context']}`" for b in result["bullets"]] or ["- none"]

        lines += ["", "### Copied merged cells", ""]
        copies = [c for page in result["pages"] for c in page["copies"]]
        lines += [f"- p.{c['page']} row {c['row']} column {c['column']}: {c['value']}" for c in copies] or ["- none"]

        lines += ["", "### Tables inside another table (only the outer one is read)", ""]
        nested = [(page["page"], box) for page in result["pages"] for box in page["nested_tables"]]
        lines += [f"- p.{number}: bbox {tuple(round(v) for v in box)}" for number, box in nested] or ["- none"]

        lines += ["", "### Dropped footers", ""]
        footers = [i for page in result["pages"] for i in page["items"] if i["kind"] == "footer"]
        lines.append("- " + ", ".join(f"p.{i['page']} '{i['text']}'" for i in footers) if footers else "- none")
        no_footer = [page["page"] for page in result["pages"] if not any(i["kind"] == "footer" for i in page["items"])]
        lines.append(f"- pages with no footer: {no_footer or 'none'}")

        for kind, label in [("front_matter", "Cut front matter"), ("signature", "Cut signature and *****")]:
            lines += ["", f"### {label}", ""]
            cut = [i for i in result["items"] if i["kind"] == kind]
            lines += [f"- p.{i['page']}: {i['text']}" for i in cut] or ["- none"]

        lines += ["", "### Cut annexes (first line of each page; whole pages are cut)", ""]
        annex = [i for i in result["items"] if i["kind"] == "annex"]
        pages = sorted({i["page"] for i in annex})
        for number in pages:
            first = next(i for i in annex if i["page"] == number)
            count = sum(len(i["text"]) for i in annex if i["page"] == number)
            lines.append(f"- p.{number} ({count} characters cut): {first['text'][:120]}")
        if not pages:
            lines.append("- none")

        notes = result["structure_notes"]
        lines += ["", "### Unknown heading forms: whole-bold lines kept as paragraph text", ""]
        lines += [f"- {text}" for text in notes["bold_body"]] or ["- none"]
        lines += ["", "### Bold lines joined to the heading above (wrapped headings, chapter titles)", ""]
        lines += [f"- {text}" for text in notes["continued_headings"]] or ["- none"]
        lines += ["", "### Body text with no paragraph (stored nowhere, counted as front matter)", ""]
        lines += [f"- p.{i['page']}: {i['text']}" for i in notes["unassigned"]] or ["- none"]

        lines += ["", "### Rejected paragraph starts", ""]
        for start in result["rejected"]:
            where = "AT MARGIN" if start["at_margin"] else "indented"
            lines.append(
                f"- p.{start['page']} x0 {start['x0']} (margin {start['margin']}, {where}): "
                f"number {start['number']}, expected {start['expected']}: `{start['text']}`"
            )
        if not result["rejected"]:
            lines.append("- none")

        lines += ["", "### Small lines above the footer that do not start a footnote", ""]
        small = [(page["page"], page["footnote_check"]["unexplained_small_lines"]) for page in result["pages"]]
        lines += [f"- p.{number}: {texts}" for number, texts in small if texts] or ["- none"]
        lines.append("")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
