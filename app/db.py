"""Connection to the Postgres database."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def connect():
    """Open a connection using DATABASE_URL from .env. Errors never show the address."""
    load_dotenv(ENV_FILE)
    address = os.getenv("DATABASE_URL")
    if not address:
        raise RuntimeError("DATABASE_URL is missing from .env")
    try:
        return psycopg.connect(address)
    except psycopg.Error as error:
        # psycopg's own message contains the host and user name.
        raise ConnectionError(f"Could not connect to the database ({type(error).__name__})") from None
