import json
import logging
import threading
import time

import numpy as np

from .brain import strip_vector
from .store import HOSTED, claim, db, dump
from .workflow import Insufficient, agent

signal = threading.Event()


class Stopped(Exception):
    pass


def documents(c, row, ids):
    passages = []
    for ident in ids:
        doc = c.execute(
            "SELECT * FROM docs WHERE owner=? AND space=? AND id=?",
            (row["owner"], row["space"], ident),
        ).fetchone()
        if not doc:
            raise Insufficient(
                "An attachment is no longer available. Start again with another document."
            )
        for item, v in zip(
            json.loads(doc["parts"]),
            np.frombuffer(doc["vectors"], dtype="float32").reshape(-1, 384),
            strict=True,
        ):
            passages.append(dict(item, doc=ident, vector=v))
    return passages


def process(row):
    payload = json.loads(row["payload"])
    key = row["id"]

    last_check = 0.0

    def cancel():
        # Streaming calls this per token. Avoid a DB round trip for every token.
        nonlocal last_check
        if HOSTED and time.monotonic() - last_check < 1.0:
            return
        last_check = time.monotonic()
        with db() as c:
            if not c.execute(
                "SELECT 1 FROM runs WHERE id=? AND status='running'", (key,)
            ).fetchone():
                raise Stopped()

    def save(step, progress, status="running", corpus=None):
        payload.setdefault("events", []).append(step)
        with db(True) as c:
            if not c.execute(
                "UPDATE runs SET status=?,progress=?,step=?,payload=?,corpus=? WHERE id=? AND status='running'",
                (status, progress, step, dump(payload), corpus, key),
            ).rowcount:
                raise Stopped()

    state = {**row, "log": save, "cancel": cancel, "passages": []}
    try:
        if not payload.get("plan"):
            if row["channel"] == "Files":
                payload["plan"] = [row["question"]]
            else:
                payload["plan"] = agent.invoke(state)["plan"]
                if row["mode"] != "Quick search":
                    save("Review the research plan", 15, "review")
                    return
        with db() as c:
            state["passages"] = documents(c, row, payload["docs"])
        result = agent.invoke(dict(state, plan=payload["plan"]))
        refs = [strip_vector(p) for p in result["ranked"]]
        payload.update(refs=refs, findings=result["findings"], coverage=result["coverage"])
        # Keep public excerpts for follow-up retrieval. Private files stay in docs.
        corpus = dump([strip_vector(p) for p in result["passages"] if not p.get("doc")])
        save("Research complete", 100, "done", corpus)
    except Stopped:
        pass
    except Exception as exc:
        if not isinstance(exc, Insufficient):
            logging.exception("Research failed")
        message = (
            str(exc)
            if isinstance(exc, Insufficient)
            else "Research stopped unexpectedly. Please retry."
        )
        try:
            save(message, 0, "error")
        except Stopped:
            pass


def loop(stop):
    while not stop.is_set():
        try:
            row = claim()
            if row:
                process(row)
                continue
        except Exception:
            logging.exception("Worker error")
        signal.wait(1.5)
        signal.clear()
