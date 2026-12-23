"""Print how many paragraph (or clause) starts the extractor finds on one page.

Run from the repo root:  python -m ingest.count_starts <file stem> <page>
For example:             python -m ingest.count_starts kyc_2026-11-27 37
"""

import sys

from ingest.extract import DOCUMENTS, extract


def starts_on_page(stem, page):
    """Locators of the paragraphs whose first line is on this page."""
    config = next(config for config in DOCUMENTS if config["pdf"].stem == stem)
    result = extract(**config)
    return [item["starts_paragraph"] for item in result["items"] if item["page"] == page and item.get("starts_paragraph")]


if __name__ == "__main__":
    stem, page = sys.argv[1], int(sys.argv[2])
    print(len(starts_on_page(stem, page)))
