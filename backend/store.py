"""Durable queue and account-owned research records."""

import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .brain import ROOT

HOSTED = os.getenv("ROS_HOSTED") == "1"
if HOSTED:
    from psycopg.errors import UniqueViolation as Duplicate

    from .postgres import transaction
else:
    Duplicate = sqlite3.IntegrityError

DB = Path(os.getenv("ROS_DB", ROOT / "data" / "research.sqlite3"))


def uid():
    return uuid.uuid4().hex


def now():
    return int(time.time())


def dump(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def db(write=False):
    if HOSTED:
        with transaction() as c:
            yield c
        return
    c = sqlite3.connect(DB, timeout=12)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    finally:
        c.close()


def initialize():
    DB.parent.mkdir(exist_ok=True, parents=True)
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE,password TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT REFERENCES users(id) ON DELETE CASCADE,expires INTEGER);
        CREATE TABLE IF NOT EXISTS spaces(id TEXT PRIMARY KEY,owner TEXT REFERENCES users(id) ON DELETE CASCADE,name TEXT);
        CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,owner TEXT REFERENCES users(id) ON DELETE CASCADE,space TEXT REFERENCES spaces(id) ON DELETE CASCADE,name TEXT,created INTEGER,parts TEXT,vectors BLOB);
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,owner TEXT REFERENCES users(id) ON DELETE CASCADE,space TEXT REFERENCES spaces(id) ON DELETE CASCADE,
        question TEXT,mode TEXT,channel TEXT,created INTEGER,star INTEGER DEFAULT 0,example INTEGER DEFAULT 0,
        status TEXT DEFAULT 'queued',progress INTEGER DEFAULT 0,step TEXT DEFAULT 'Waiting for worker', payload TEXT, corpus TEXT, share TEXT UNIQUE);
        CREATE INDEX IF NOT EXISTS user_runs ON runs(owner,created);
        CREATE INDEX IF NOT EXISTS run_queue ON runs(status,created);
        UPDATE runs SET status='queued',step='Restarting after interruption' WHERE status='running';
        """)


def new_user(c):
    owner = uid()
    space = uid()
    c.execute("INSERT INTO users(id) VALUES(?)", (owner,))
    c.execute("INSERT INTO spaces(id,owner,name) VALUES(?,?,?)", (space, owner, "Personal"))
    path = ROOT / "backend/examples.json"
    for i, item in enumerate(json.loads(path.read_text(encoding="utf-8")) if path.exists() else []):
        c.execute(
            """INSERT INTO runs(id,owner,space,question,mode,channel,created,example,status,progress,step,payload)
        VALUES(?,?,?,?,?,?,?,1,'done',100,'Example report',?)""",
            (uid(), owner, space, item["question"], item["mode"], "All", now() - i, dump(item)),
        )
    return owner


def run_info(row):
    fields = [
        "id",
        "question",
        "space",
        "mode",
        "channel",
        "status",
        "progress",
        "step",
        "created",
        "star",
        "example",
    ]
    return {**{x: row[x] for x in fields}, "count": len(json.loads(row["payload"]).get("refs", []))}


def cleanup(c):
    if HOSTED:
        # Reap only guests whose last session expired. Avoid scanning all guests on each poll.
        c.execute("DELETE FROM rate_limits WHERE expires<=?", (now(),))
        expired = c.execute("DELETE FROM sessions WHERE expires<=? RETURNING owner", (now(),))
        for row in expired:
            c.execute(
                "DELETE FROM users WHERE id=? AND name IS NULL AND NOT EXISTS (SELECT 1 FROM sessions WHERE users.id=owner)",
                (row["owner"],),
            )
        return
    c.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
    c.execute(
        "DELETE FROM users WHERE name IS NULL AND NOT EXISTS (SELECT 1 FROM sessions WHERE users.id=owner)"
    )


def claim():
    with db(True) as c:
        row = c.execute(
            "SELECT * FROM runs WHERE status='queued' ORDER BY created LIMIT 1"
        ).fetchone()
        if row:
            c.execute("UPDATE runs SET status='running' WHERE id=?", (row["id"],))
            return dict(row)
