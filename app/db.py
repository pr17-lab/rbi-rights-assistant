"""Connection to the Postgres database."""

import os
from pathlib import Path
from threading import Lock

import psycopg
from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# The live app's one open connection. Opened on first use.
_shared = None

# Held for the whole of with_connection, so one request can't close another's new connection.
_lock = Lock()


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


def shared_connection():
    """The one open connection. Autocommit is on, so a read never leaves a transaction open."""
    global _shared
    if _shared is None:
        connection = connect()
        connection.autocommit = True
        _shared = connection
    return _shared


def close_shared_connection():
    global _shared
    if _shared is not None:
        _shared.close()
        _shared = None


def is_dropped(connection, error):
    """True if the connection is gone, not for errors such as bad SQL or a cancelled query."""
    # The server's shutdown message can arrive before psycopg marks the connection as closed.
    return connection.closed or isinstance(error, psycopg.errors.AdminShutdown)


def with_connection(work):
    """Run work(connection) on the shared connection. Try once more if the connection was dropped.

    The work can run twice, so it must only read. One request at a time: the work must
    not call with_connection itself.
    """
    with _lock:
        connection = shared_connection()
        try:
            return work(connection)
        except psycopg.OperationalError as error:
            if not is_dropped(connection, error):
                raise

        close_shared_connection()
        connection = shared_connection()
        try:
            return work(connection)
        except psycopg.OperationalError as error:
            if not is_dropped(connection, error):
                raise
            close_shared_connection()
            # The same rule as in connect(): psycopg's own message is not shown.
            raise ConnectionError(f"Lost the database connection ({type(error).__name__})") from None
