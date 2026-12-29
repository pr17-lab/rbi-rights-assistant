"""Checks on the shared connection, with fakes. No database is used."""

import psycopg
import pytest

from app import db
from app.db import with_connection


class FakeConnection:
    def __init__(self):
        self.closed = False
        self.autocommit = False

    def close(self):
        self.closed = True


@pytest.fixture
def opened(monkeypatch):
    """Every connection opened during the test, in order."""
    connections = []

    def fake_connect():
        connections.append(FakeConnection())
        return connections[-1]

    monkeypatch.setattr(db, "connect", fake_connect)
    monkeypatch.setattr(db, "_shared", None)
    return connections


def drop(connection):
    """What psycopg does when the server has gone away."""
    connection.closed = True
    raise psycopg.OperationalError("connection to server at some_host failed")


def test_two_calls_share_one_connection_with_autocommit_on(opened):
    first = with_connection(lambda connection: connection)
    second = with_connection(lambda connection: connection)
    assert first is second
    assert len(opened) == 1
    assert first.autocommit is True


def test_a_dropped_connection_is_retried_once_and_works(opened):
    def work(connection):
        if connection is opened[0]:
            drop(connection)
        return "answer"

    assert with_connection(work) == "answer"
    assert len(opened) == 2
    assert opened[1].autocommit is True
    # The new connection is the shared one now.
    assert with_connection(lambda connection: connection) is opened[1]


def test_a_shutdown_message_from_the_server_is_also_retried(opened):
    # The server's own message can arrive before the connection is marked closed.
    def work(connection):
        if connection is opened[0]:
            raise psycopg.errors.AdminShutdown("terminating connection")
        return "answer"

    assert with_connection(work) == "answer"
    assert len(opened) == 2
    assert opened[0].closed


def test_two_failures_raise_an_error_without_the_address(opened):
    calls = []

    def work(connection):
        calls.append(connection)
        drop(connection)

    with pytest.raises(ConnectionError) as error:
        with_connection(work)
    assert len(calls) == 2
    assert "some_host" not in str(error.value)
    assert error.value.__suppress_context__
    # The dead connection is not kept for the next call.
    assert with_connection(lambda connection: connection) is opened[2]


@pytest.mark.parametrize("kind", [psycopg.errors.SyntaxError, psycopg.errors.QueryCanceled, ValueError])
def test_other_errors_are_not_retried(opened, kind):
    # QueryCanceled is an OperationalError too, but the connection is still fine.
    calls = []

    def work(connection):
        calls.append(connection)
        raise kind("other error")

    with pytest.raises(kind):
        with_connection(work)
    assert len(calls) == 1
    assert len(opened) == 1
    assert with_connection(lambda connection: connection) is opened[0]
