"""Compare the old and current versions of Cards, Conduct and KYC, paragraph by
paragraph (D-008). Works on full, unsplit paragraphs: the parts of each
paragraph joined back together.

Run from the repo root (after ingest.extract):  python -m ingest.diff
This writes data/version_changes.csv. Add --report FILE for a readable report.

Order of matching:
1. exact text after normalising (finds unchanged paragraphs, and renumbered ones)
2. the same paragraph number -> changed, unless the pair is listed in
   data/replaced_paragraphs.csv (a different rule under the same number),
   which makes the old one removed and the new one new
3. anything left: old -> removed, current -> new
"""

import csv
import difflib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

from ingest.extract import DOCUMENTS, ROOT, output_path
from ingest.pages import CELL_SEPARATOR, COLUMNS_LABEL, squash

DIFFED_DOCS = ["cards", "conduct", "kyc"]
REPLACED = ROOT / "data/replaced_paragraphs.csv"
VERSION_CHANGES = ROOT / "data/version_changes.csv"
VERSION_COLUMNS = ["doc", "old_version", "new_version", "old_locator", "new_locator", "status"]
CARDS_FOOTNOTED = ["8", "12", "22", "36", "45", "50", "58", "67", "68", "83"]
SAME_CHARACTER = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"}


def normalise_spacing(text):
    """For comparing only: one space between words, straight quotes, one kind
    of dash, no space after the paragraph number's full stop ("13.The"), and
    no table labels or cell separators (they are not RBI text, and a table row
    can break across a page at a different place in each version)."""
    text = text.replace(COLUMNS_LABEL, "").replace(CELL_SEPARATOR.strip(), " ")
    for character, replacement in SAME_CHARACTER.items():
        text = text.replace(character, replacement)
    text = re.sub(r"^(\d+[A-Z]?)\.\s*", r"\1. ", text)
    return " ".join(text.split())


def normalise(text):
    """For comparing only. Whitespace is removed; hyphens are kept."""
    return squash(normalise_spacing(text))


def without_number(text):
    """Paragraph text without its leading number, to spot renumbered paragraphs."""
    return re.sub(r"^\d+[A-Z]?\.\s*", "", text)


def paragraphs_of(chunks):
    """{locator: {"text", "notes"}} in document order, parts joined back together."""
    paragraphs = {}
    for chunk in chunks:
        paragraph = paragraphs.setdefault(chunk["locator"], {"parts": [], "notes": []})
        paragraph["parts"].append(chunk["text"])
        if chunk["part"] == 1:
            for note in (chunk["amendment_note"], chunk["other_note"]):
                if note:
                    paragraph["notes"].extend(note.split(" / "))
    return {
        locator: {"text": "\n".join(p["parts"]), "notes": p["notes"]} for locator, p in paragraphs.items()
    }


def read_replaced():
    with open(REPLACED, encoding="utf-8", newline="") as file:
        return {(row["doc"], row["locator"], row["old_version"], row["new_version"]) for row in csv.DictReader(file)}


def similarity(old, new):
    return round(difflib.SequenceMatcher(None, normalise_spacing(old), normalise_spacing(new), autojunk=False).ratio(), 3)


def pair(doc, versions, status, old_locator, new_locator, old, new):
    old_notes = old["notes"] if old else []
    new_notes = new["notes"] if new else []
    return {
        "doc": doc,
        "old_version": versions[0],
        "new_version": versions[1],
        "status": status,
        "old_locator": old_locator,
        "new_locator": new_locator,
        "old_text": old["text"] if old else None,
        "new_text": new["text"] if new else None,
        "similarity": similarity(old["text"], new["text"]) if old and new else None,
        # Footnotes are matched by their text: numbers change between versions.
        "notes_added": [note for note in new_notes if note not in old_notes],
        "notes_dropped": [note for note in old_notes if note not in new_notes],
    }


def diff_versions(doc, versions, old, new, replaced):
    """All pairs for one document. old and new are paragraphs_of() results."""
    old_left = dict(old)
    new_left = dict(new)
    pairs = []

    by_text = {}
    for locator, paragraph in new.items():
        by_text.setdefault(normalise(without_number(paragraph["text"])), []).append(locator)
    for locator, paragraph in old.items():
        candidates = [c for c in by_text.get(normalise(without_number(paragraph["text"])), []) if c in new_left]
        if not candidates:
            continue
        match = locator if locator in candidates else candidates[0]
        status = "unchanged" if match == locator else "renumbered"
        pairs.append(pair(doc, versions, status, locator, match, paragraph, new[match]))
        del old_left[locator], new_left[match]

    for locator in list(old_left):
        if locator in new_left and (doc, locator, *versions) not in replaced:
            pairs.append(pair(doc, versions, "changed", locator, locator, old[locator], new[locator]))
            del old_left[locator], new_left[locator]

    pairs += [pair(doc, versions, "removed", locator, None, old[locator], None) for locator in old_left]
    pairs += [pair(doc, versions, "new", None, locator, None, new[locator]) for locator in new_left]
    return pairs


def diff_all(stored):
    """stored: {file stem: chunks}. Returns pairs, counts and the Cards footnote check."""
    replaced = read_replaced()
    pairs = []
    for doc in DIFFED_DOCS:
        configs = {config["status"]: config for config in DOCUMENTS if config["doc"] == doc}
        old_config, new_config = configs["superseded"], configs["current"]
        versions = (old_config["version_date"], new_config["version_date"])
        old = paragraphs_of(stored[old_config["pdf"].stem])
        new = paragraphs_of(stored[new_config["pdf"].stem])
        pairs += diff_versions(doc, versions, old, new, replaced)

    counts = {doc: Counter(p["status"] for p in pairs if p["doc"] == doc) for doc in DIFFED_DOCS}
    cards_check = []
    for locator in CARDS_FOOTNOTED:
        found = next(p for p in pairs if p["doc"] == "cards" and p["new_locator"] == locator)
        reason = ""
        if found["status"] == "unchanged":
            reason = "text identical to the previous version after normalising"
        elif found["status"] != "changed":
            reason = f"matched as {found['status']}"
        cards_check.append({"locator": locator, "status": found["status"], "reason": reason, "pair": found})
    return {"pairs": pairs, "counts": counts, "cards_footnote_check": cards_check}


def write_version_changes(pairs):
    """One row per pair, in order. A missing locator (None) is written as an empty field."""
    with open(VERSION_CHANGES, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, VERSION_COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(pairs)


# ---------- Report ----------


def word_diff(old, new, context=8):
    """Changed words as [-old-]{+new+}, with a few words of context around each change."""
    old_words = normalise_spacing(old).split()
    new_words = normalise_spacing(new).split()
    matcher = difflib.SequenceMatcher(None, old_words, new_words, autojunk=False)
    pieces = []
    for group in matcher.get_grouped_opcodes(context):
        text = []
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                text.append(" ".join(old_words[i1:i2]))
                continue
            if i2 > i1:
                text.append("[-" + " ".join(old_words[i1:i2]) + "-]")
            if j2 > j1:
                text.append("{+" + " ".join(new_words[j1:j2]) + "+}")
        pieces.append(" ".join(text))
    return "\n> ...\n> ".join(pieces)


def write_report(diff, path):
    lines = ["# D-008 diff report", "", "Generated by `python -m ingest.diff`. Normalised for comparison only:"]
    lines += [
        "whitespace, curly quotes, dashes (hyphens are kept), space after the paragraph number,",
        "table labels (\"Columns:\") and cell separators (\" | \").",
        "Paragraphs in data/replaced_paragraphs.csv are never compared.",
        "",
        "## Counts",
        "",
        "| doc | old -> current | new | changed | removed | unchanged | renumbered |",
        "|---|---|---|---|---|---|---|",
    ]
    for doc, counts in diff["counts"].items():
        versions = next(f"{p['old_version']} -> {p['new_version']}" for p in diff["pairs"] if p["doc"] == doc)
        lines.append(
            f"| {doc} | {versions} | {counts['new']} | {counts['changed']} | {counts['removed']} "
            f"| {counts['unchanged']} | {counts['renumbered']} |"
        )

    lines += ["", "## Changed pairs, least similar first", "", "Similarity is for sorting only; no cut-off decides anything.", ""]
    changed = sorted((p for p in diff["pairs"] if p["status"] == "changed"), key=lambda p: (p["similarity"], p["doc"]))
    for p in changed:
        lines.append(f"### {p['doc']}:{p['old_locator']} (similarity {p['similarity']})")
        for note in p["notes_added"]:
            lines.append(f"- footnote only in current: {note}")
        for note in p["notes_dropped"]:
            lines.append(f"- footnote only in old: {note}")
        lines += ["", "> " + word_diff(p["old_text"], p["new_text"]), ""]

    for status in ("renumbered", "removed", "new"):
        found = [p for p in diff["pairs"] if p["status"] == status]
        lines += ["", f"## {status.capitalize()} ({len(found)})", ""]
        for p in found:
            text = p["new_text"] or p["old_text"]
            lines.append(f"- {p['doc']}: old {p['old_locator']} -> current {p['new_locator']}: {text[:160]}")

    lines += ["", "## Unchanged paragraphs whose footnotes differ", ""]
    for p in diff["pairs"]:
        if p["status"] == "unchanged" and (p["notes_added"] or p["notes_dropped"]):
            lines.append(f"- {p['doc']}:{p['old_locator']}: added {p['notes_added']}; dropped {p['notes_dropped']}")

    lines += ["", "## Cards footnote cross-check (10 footnoted paragraphs)", "", "| para | status | reason | footnote |"]
    lines.append("|---|---|---|---|")
    for row in diff["cards_footnote_check"]:
        note = "; ".join(row["pair"]["notes_added"]) or "(same footnote text in both versions)"
        lines.append(f"| {row['locator']} | {row['status']} | {row['reason']} | {note} |")

    lines += ["", "## 10 random unchanged pairs (seed 42)", ""]
    unchanged = [p for p in diff["pairs"] if p["status"] == "unchanged"]
    for p in random.Random(42).sample(unchanged, 10):
        lines += [
            f"### {p['doc']}:{p['old_locator']}",
            "",
            "| old | current |",
            "|---|---|",
            f"| {cell(p['old_text'])} | {cell(p['new_text'])} |",
            "",
        ]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def cell(text):
    return text.replace("|", "\\|").replace("\n", "<br>")


def read_stored():
    stored = {}
    for config in DOCUMENTS:
        with open(output_path(config["pdf"].stem), encoding="utf-8") as file:
            stored[config["pdf"].stem] = [json.loads(line) for line in file]
    return stored


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    result = diff_all(read_stored())
    for doc, counts in result["counts"].items():
        print(doc, dict(counts))
    write_version_changes(result["pairs"])
    if "--report" in sys.argv:
        write_report(result, sys.argv[sys.argv.index("--report") + 1])
