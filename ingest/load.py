"""Load the chunks of all nine documents into the database.

Run with: python -m ingest.load
"""

import json
import time
from collections import Counter

from fastembed import TextEmbedding

from app.db import connect
from ingest.extract import DOCUMENTS, EMBED_MODEL, output_path

BATCH_SIZE = 4

# Every field of the JSONL files, in file order.
FIELDS = {
    "chunk_id": "text PRIMARY KEY",
    "para_ref": "text NOT NULL",
    "doc": "text NOT NULL",
    "version_date": "date NOT NULL",
    "status": "text NOT NULL",
    "locator": "text NOT NULL",
    "part": "integer NOT NULL",
    "section_heading": "text NOT NULL",
    "page_start": "integer NOT NULL",
    "page_end": "integer NOT NULL",
    "text": "text NOT NULL",
    "embed_text": "text NOT NULL",
    "amendment_note": "text",
    "has_table": "boolean NOT NULL",
    "title": "text",
    "other_note": "text",
    # Only the two Ombudsman schemes have these four.
    "complaints_received_from": "date",
    "complaints_received_before": "date",
    "publication_date": "date",
    "applicability_note": "text",
}

CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS chunks (
    {", ".join(f"{name} {kind}" for name, kind in FIELDS.items())},
    embedding vector(384) NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', embed_text)) STORED
)
"""
CREATE_INDEX = "CREATE INDEX IF NOT EXISTS chunks_search_vector ON chunks USING gin (search_vector)"

INSERT = f"""
INSERT INTO chunks ({", ".join(FIELDS)}, embedding)
VALUES ({", ".join(["%s"] * len(FIELDS))}, %s::vector)
"""


def read_chunks():
    """All chunks of all nine files."""
    chunks = []
    for config in DOCUMENTS:
        with open(output_path(config["pdf"].stem), encoding="utf-8") as file:
            chunks.extend(json.loads(line) for line in file)
    return chunks


def embed(texts):
    """One vector per text. No query prefix: that is for questions only."""
    model = TextEmbedding(EMBED_MODEL)
    return [vector.tolist() for vector in model.embed(texts, batch_size=BATCH_SIZE)]


def replace_rows(chunks, vectors):
    """Replace all rows in one transaction. If anything fails, the old rows stay."""
    rows = [
        [chunk.get(field) for field in FIELDS] + [str(vector)]
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    # The connection block is the transaction: commit at the end, roll back on an error.
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cursor.execute(CREATE_TABLE)
        cursor.execute(CREATE_INDEX)
        cursor.execute("DELETE FROM chunks")
        cursor.executemany(INSERT, rows)


def load():
    """Make every embedding first, then replace the rows."""
    chunks = read_chunks()
    vectors = embed([chunk["embed_text"] for chunk in chunks])
    replace_rows(chunks, vectors)
    return chunks


def main():
    start = time.perf_counter()
    load()
    with connect() as connection:
        counts = connection.execute("SELECT status, count(*) FROM chunks GROUP BY status ORDER BY status").fetchall()
        size = connection.execute("SELECT pg_size_pretty(pg_total_relation_size('chunks'))").fetchone()[0]
    for status, count in counts:
        print(f"{status}: {count}")
    print(f"total: {sum(count for _, count in counts)}")
    print(f"load time: {time.perf_counter() - start:.1f} s, table size with indexes: {size}")


if __name__ == "__main__":
    main()
