"""Pooled storage for the hosted workspace. Each operation owns a transaction."""

import os
import threading
from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool


# Preserve the integer and named column access used by the SQLite API.
class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def row_factory(cursor):
    keys = [field.name for field in cursor.description or ()]
    return lambda values: Row(zip(keys, values, strict=True))


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, name TEXT, password TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS usernames ON users(lower(name));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE, expires BIGINT);
CREATE INDEX IF NOT EXISTS expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS session_owner ON sessions(owner);
CREATE TABLE IF NOT EXISTS spaces(id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE, name TEXT, rowid BIGSERIAL);
CREATE UNIQUE INDEX IF NOT EXISTS workspace_name ON spaces(owner, lower(name));
CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE,
    space TEXT REFERENCES spaces(id) ON DELETE CASCADE, name TEXT, created BIGINT, parts TEXT, vectors BYTEA);
CREATE INDEX IF NOT EXISTS documents ON docs(owner, space);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, owner TEXT REFERENCES users(id) ON DELETE CASCADE,
    space TEXT REFERENCES spaces(id) ON DELETE CASCADE, question TEXT, mode TEXT, channel TEXT,
    created BIGINT, star INTEGER DEFAULT 0, example INTEGER DEFAULT 0,
    status TEXT DEFAULT 'queued', progress INTEGER DEFAULT 0, step TEXT DEFAULT 'Waiting for worker',
    payload TEXT, corpus TEXT, share TEXT UNIQUE, rowid BIGSERIAL, started BIGINT);
CREATE INDEX IF NOT EXISTS user_runs ON runs(owner, created);
CREATE TABLE IF NOT EXISTS rate_limits(bucket TEXT PRIMARY KEY, hits INTEGER, expires BIGINT);
"""

_lock = threading.Lock()
_pool = None


def pool():
    global _pool
    with _lock:
        if _pool is None:
            conninfo = os.environ["DATABASE_URL"]
            with psycopg.connect(conninfo, connect_timeout=10) as conn:
                # A new instance must never reset another instance's running work.
                conn.execute("SELECT pg_advisory_xact_lock(76297576)")
                if not conn.execute("SELECT to_regclass('public.rate_limits')").fetchone()[0]:
                    conn.execute(SCHEMA)
            _pool = ConnectionPool(
                conninfo,
                open=True,
                min_size=0,
                max_size=5,
                timeout=12,
                max_idle=30,
                check=ConnectionPool.check_connection,
                kwargs={
                    "row_factory": row_factory,
                    "prepare_threshold": None,
                    "connect_timeout": 8,
                },
            )
        return _pool


class Transaction:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        # Internal parameterized queries use SQLite's positional placeholders.
        return self.connection.execute(sql.replace("?", "%s"), params)


@contextmanager
def transaction():
    with pool().connection() as connection:
        yield Transaction(connection)
