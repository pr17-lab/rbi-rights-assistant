"""Checks on the chunks table, against the real database.

These tests reload the real table: they need DATABASE_URL in .env.
"""

import os
from collections import Counter

import psycopg
import pytest
from dotenv import load_dotenv

from app.db import connect
from ingest.extract import ROOT
from ingest.load import embed, load, read_chunks, replace_rows

load_dotenv(ROOT / ".env")
needs_database = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL is missing from .env, so the database was not tested"
)


def stored_rows():
    with connect() as connection:
        return connection.execute("SELECT * FROM chunks ORDER BY chunk_id").fetchall()


@pytest.fixture(scope="module")
def loaded():
    """The rows after one full load."""
    load()
    return stored_rows()


@pytest.mark.load
@needs_database
def test_row_counts_by_status(loaded):
    with connect() as connection:
        counts = dict(connection.execute("SELECT status, count(*) FROM chunks GROUP BY status").fetchall())
    assert len(loaded) == 1506
    assert counts == {"current": 775, "in_force_for_older_cases": 26, "superseded": 705}


@pytest.mark.load
@needs_database
def test_stored_text_equals_the_files(loaded):
    columns = ("chunk_id", "text", "embed_text", "status")
    with connect() as connection:
        rows = connection.execute("SELECT chunk_id, text, embed_text, status FROM chunks").fetchall()
    assert sorted(rows) == sorted(tuple(chunk[column] for column in columns) for chunk in read_chunks())


@pytest.mark.load
@needs_database
def test_every_field_is_a_column_and_only_keyword_search_has_an_index(loaded):
    with connect() as connection:
        columns = {
            name
            for (name,) in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema() AND table_name = 'chunks'"
            )
        }
        indexes = Counter(
            method
            for (method,) in connection.execute(
                "SELECT am.amname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid"
                " JOIN pg_am am ON am.oid = c.relam WHERE i.indrelid = 'chunks'::regclass"
            )
        )
    fields = {field for chunk in read_chunks() for field in chunk}
    assert columns == fields | {"embedding", "search_vector"}
    # The primary key is the btree. No vector index.
    assert indexes == {"btree": 1, "gin": 1}


@pytest.mark.load
@needs_database
def test_embeddings_are_made_from_embed_text_with_no_prefix(loaded):
    chunk = read_chunks()[0]
    vector = str(embed([chunk["embed_text"]])[0])
    with connect() as connection:
        distance = connection.execute(
            "SELECT embedding <=> %s::vector FROM chunks WHERE chunk_id = %s", (vector, chunk["chunk_id"])
        ).fetchone()[0]
    assert distance < 0.0001


@pytest.mark.load
@needs_database
def test_loading_twice_gives_the_same_rows(loaded):
    load()
    assert stored_rows() == loaded


@pytest.mark.load
@needs_database
def test_a_failed_load_leaves_the_old_rows(loaded):
    before = stored_rows()
    chunks = read_chunks()
    chunks.append(chunks[0])
    vectors = [[0.5] * 384] * len(chunks)
    with pytest.raises(psycopg.errors.UniqueViolation):
        replace_rows(chunks, vectors)
    after = stored_rows()
    assert len(after) == 1506
    assert after == before


def test_a_failed_connection_does_not_show_the_address(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://some_user:some_password@127.0.0.1:1/some_db")
    with pytest.raises(ConnectionError) as error:
        connect()
    for secret in ("some_user", "some_password", "127.0.0.1", "some_db"):
        assert secret not in str(error.value)
    assert error.value.__suppress_context__
