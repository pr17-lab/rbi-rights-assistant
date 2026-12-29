"""Check on the complaint date of the 2026 scheme, against the real chunks table.

Needs DATABASE_URL in .env and a loaded chunks table. No LLM is called.
"""

import os

import pytest
from dotenv import load_dotenv

from app import sources as sources_module
from app.db import connect
from app.sources import get_sources
from ingest.extract import ROOT
from ingest.load import read_chunks

load_dotenv(ROOT / ".env")


@pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL is missing from .env, so the database was not tested"
)
def test_the_2026_scheme_has_a_complaint_date_and_cards_has_none(monkeypatch):
    current = [chunk for chunk in read_chunks() if chunk["status"] == "current"]
    scheme = next(chunk for chunk in current if chunk["para_ref"] == "ombudsman-scheme-2026:20")
    cards = next(chunk for chunk in current if chunk["doc"] == "cards")
    monkeypatch.setattr(sources_module, "search", lambda connection, question: [scheme, cards])

    with connect() as connection:
        scheme_source, cards_source = get_sources(connection, "any question")
    assert (scheme_source["doc"], scheme_source["complaints_received_from"]) == ("ombudsman-scheme-2026", "2026-07-01")
    assert (cards_source["doc"], cards_source["complaints_received_from"]) == ("cards", None)
