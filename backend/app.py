import hashlib
import json
import re
import secrets
import threading
from contextlib import asynccontextmanager, nullcontext
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import brain, worker
from .export import render
from .sources import extract
from .store import HOSTED, Duplicate, cleanup, db, dump, initialize, new_user, now, run_info, uid


@asynccontextmanager
async def lifespan(app):
    if HOSTED:
        yield
        return
    initialize()
    stop = threading.Event()
    thread = threading.Thread(target=worker.loop, args=(stop,), daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        worker.signal.set()
        thread.join(3)
        if not thread.is_alive():
            brain.release_model()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
hasher = PasswordHasher()


def require(value, detail="Not found.", code=404):
    if not value:
        raise HTTPException(code, detail)


@app.middleware("http")
async def protect(req: Request, call_next):
    if req.method not in ("HEAD", "GET") and req.headers.get("x-researchos") != "1":
        return Response(status_code=403)
    if int(req.headers.get("content-length") or 0) > 13_000_000:
        return Response(status_code=413)
    res = await call_next(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith("/api/"):
        res.headers["Cache-Control"] = "no-store"
    return res


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def cookie(req):
    return digest(req.cookies.get("research", ""))


def session(c, owner, req, res, guest):
    token = secrets.token_urlsafe(32)
    age = 86400 if guest else 30 * 86400
    if HOSTED:
        # A login that switches accounts invalidates the previous guest workspace.
        c.execute(
            "DELETE FROM users WHERE id=(SELECT owner FROM sessions WHERE token=?) AND id<>? AND name IS NULL",
            (cookie(req), owner),
        )
    c.execute("DELETE FROM sessions WHERE token=?", (cookie(req),))
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), owner, now() + age))
    res.set_cookie(
        "research",
        token,
        httponly=True,
        samesite="lax",
        max_age=None if guest else age,
        secure=HOSTED or req.url.scheme == "https",
    )


def limit(req: Request, category: str, maximum: int, seconds: int = 60, connection=None):
    if not HOSTED:
        return
    # Vercel supplies this header. Only a short-lived hash is stored.
    client = req.headers.get("x-vercel-forwarded-for") or (req.client.host if req.client else "")
    bucket = digest(f"{category}:{now() // seconds}:{client}")
    with nullcontext(connection) if connection else db(True) as c:
        hits = c.execute(
            """INSERT INTO rate_limits VALUES(?,1,?)
            ON CONFLICT(bucket) DO UPDATE SET hits=rate_limits.hits+1 RETURNING hits""",
            (bucket, now() + seconds),
        ).fetchone()[0]
    require(hits <= maximum, "Too many requests. Please wait a minute and try again.", 429)


def identify(req: Request):
    with db() as c:
        row = c.execute(
            "SELECT owner FROM sessions WHERE token=? AND expires>?", (cookie(req), now())
        ).fetchone()
        require(row, "Session expired. Reload this page.", 401)
        return row[0]


def own(c, owner, key, lock=False):
    sql = "SELECT * FROM runs WHERE id=? AND owner=?"
    if HOSTED and lock:
        sql += " FOR UPDATE"
    row = c.execute(sql, (key, owner)).fetchone()
    require(row)
    return row


def space_ok(c, owner, key):
    require(c.execute("SELECT 1 FROM spaces WHERE id=? AND owner=?", (key, owner)).fetchone())


@app.get("/api/home")
def home(request: Request, response: Response):
    with db(True) as c:
        row = c.execute(
            "SELECT owner FROM sessions WHERE token=? AND expires>?", (cookie(request), now())
        ).fetchone()
        if not row or not HOSTED:
            cleanup(c)
        if not row:
            limit(request, "guest", 30, connection=c)
        owner = row[0] if row else new_user(c)
        if not row:
            session(c, owner, request, response, True)
        if HOSTED:
            c.execute(
                "UPDATE runs SET status='error',step='The server timed out. Please retry.' WHERE owner=? AND status='running' AND started<?",
                (owner, now() - 310),
            )
        count_parts = "json_array_length(parts::json)" if HOSTED else "json_array_length(parts)"
        name = c.execute("SELECT name FROM users WHERE id=?", (owner,)).fetchone()[0]
        runs = c.execute(
            "SELECT id,question,mode,channel,space,created,star,example,status,progress,step,payload FROM runs WHERE owner=? ORDER BY example,created DESC,rowid DESC",
            (owner,),
        )
        return dict(
            name=name,
            runs=[run_info(r) for r in runs],
            spaces=[
                dict(r)
                for r in c.execute(
                    "SELECT id,name FROM spaces WHERE owner=? ORDER BY rowid", (owner,)
                )
            ],
            docs=[
                dict(r)
                for r in c.execute(
                    f"SELECT id,space,name,created,{count_parts} as count FROM docs WHERE owner=? ORDER BY created DESC",
                    (owner,),
                )
            ],
            hosted=HOSTED,
            ready=all(
                (brain.MODELS / x).is_file()
                for x in (
                    "model.gguf",
                    "encoder.onnx",
                    "tokenizer.json",
                    "rerank-model_quantized.onnx",
                    "nli-model_quantized.onnx",
                    "rerank-tokenizer.json",
                    "nli-tokenizer.json",
                )
            ),
        )


class Account(BaseModel):
    action: Literal["login", "signup", "logout"]
    name: str = Field("", max_length=32)
    password: str = Field("", max_length=128)


@app.post("/api/account")
def account(body: Account, request: Request, response: Response, owner=Depends(identify)):
    if body.action != "logout":
        limit(request, "account", 10)
    with db() as c:
        name = c.execute("SELECT name FROM users WHERE id=?", (owner,)).fetchone()[0]
        if body.action == "logout":
            c.execute("DELETE FROM sessions WHERE token=?", (cookie(request),))
            response.delete_cookie("research")
            return True
        require(not name, "Sign out first.", 409)
        require(
            re.fullmatch("[a-zA-Z0-9_-]{3,32}", body.name) and len(body.password) >= 8,
            "Use a username of 3–32 letters, digits, dashes or underscores and a password of at least 8 characters.",
            400,
        )
        if body.action == "signup":
            try:
                c.execute(
                    "UPDATE users SET name=?,password=? WHERE id=? AND name IS NULL",
                    (body.name, hasher.hash(body.password), owner),
                )
            except Duplicate:
                raise HTTPException(409, "That username is taken.") from None
        else:
            row = c.execute(
                "SELECT * FROM users WHERE lower(name)=lower(?)", (body.name,)
            ).fetchone()
            try:
                hasher.verify(row["password"] if row else hasher.hash("missing"), body.password)
            except VerificationError:
                raise HTTPException(401, "Check your username and password.") from None
            require(row, "Check your username and password.", 401)
            owner = row["id"]
        session(c, owner, request, response, False)
    return True


class Title(BaseModel):
    name: str = Field(min_length=1, max_length=64)


@app.post("/api/spaces")
def add_space(body: Title, owner=Depends(identify)):
    name = body.name.strip()
    require(name, "Give your workspace a name.", 400)
    with db(True) as c:
        require(
            not c.execute(
                "SELECT 1 FROM spaces WHERE owner=? AND lower(name)=lower(?)", (owner, name)
            ).fetchone(),
            "Workspace already exists.",
            409,
        )
        key = uid()
        c.execute("INSERT INTO spaces(id,owner,name) VALUES(?,?,?)", (key, owner, name))
        return key


@app.delete("/api/spaces/{key}")
def remove_space(key: str, owner=Depends(identify)):
    with db(True) as c:
        space_ok(c, owner, key)
        require(
            c.execute(
                "SELECT id FROM spaces WHERE owner=? ORDER BY rowid LIMIT 1", (owner,)
            ).fetchone()[0]
            != key,
            "Keep your personal workspace.",
            400,
        )
        c.execute("DELETE FROM spaces WHERE owner=? AND id=?", (owner, key))
    return True


@app.post("/api/files")
def upload(
    request: Request, space: str = Form(), file: UploadFile = File(), owner=Depends(identify)
):
    with db() as c:
        space_ok(c, owner, space)
    name = (file.filename or "notes.txt").split("/")[-1][:160]
    limit(request, "upload", 12)
    size = 4 if HOSTED else 12
    raw = file.file.read(size * 1_000_000 + 1)
    require(len(raw) <= size * 1_000_000, f"Maximum file size is {size} MB.", 413)
    try:
        parts = extract(name, raw)
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(400, str(exc)[:150]) from exc
    except Exception:
        raise HTTPException(
            400, "Could not read this file. Check its format and try again."
        ) from None
    vectors = brain.encode([p["text"] for p in parts]).tobytes()
    key = uid()
    with db(True) as c:
        space_ok(c, owner, space)
        c.execute(
            "INSERT INTO docs VALUES(?,?,?,?,?,?,?)",
            (key, owner, space, name, now(), dump(parts), vectors),
        )
    return key


@app.delete("/api/files/{key}")
def forget(key: str, owner=Depends(identify)):
    with db(True) as c:
        require(c.execute("DELETE FROM docs WHERE id=? AND owner=?", (key, owner)).rowcount)
    return True


class Research(BaseModel):
    question: str = Field(min_length=2, max_length=420)
    mode: Literal["Quick search", "Deep research", "Academic", "Documents", "Compare"]
    space: str
    channel: Literal["All", "Web", "Papers", "Files"] = "All"
    docs: list[str] = Field(default_factory=list, max_length=6)


@app.post("/api/runs")
def begin(body: Research, request: Request, owner=Depends(identify)):
    limit(request, "inference", 8)
    key = uid()
    require(len(body.question.strip()) >= 2, "Enter a research question.", 400)
    if body.mode == "Academic":
        body.channel = "Papers"
    if body.docs or body.mode == "Documents" or body.channel == "Files":
        require(body.docs, "Attach a document first.", 400)
        body.channel = "Files"
        if body.mode != "Compare":
            body.mode = "Documents"
    with db(True) as c:
        space_ok(c, owner, body.space)
        for did in body.docs:
            require(
                c.execute(
                    "SELECT 1 FROM docs WHERE owner=? AND space=? AND id=?",
                    (owner, body.space, did),
                ).fetchone()
            )
        require(
            c.execute(
                "SELECT count(*) FROM runs WHERE owner=? AND status IN ('queued','running')",
                (owner,),
            ).fetchone()[0]
            < 5,
            "Wait for a current run to finish.",
            429,
        )
        c.execute(
            "INSERT INTO runs(id,owner,space,question,mode,channel,created,payload) VALUES(?,?,?,?,?,?,?,?)",
            (
                key,
                owner,
                body.space,
                body.question.strip(),
                body.mode,
                body.channel,
                now(),
                dump({"docs": body.docs}),
            ),
        )
    if not HOSTED:
        worker.signal.set()
    return key


@app.post("/api/runs/{key}/process")
def process_run(key: str, owner=Depends(identify)):
    """Keep the function alive until a checkpoint. Only one request can claim a run."""
    require(HOSTED)
    with db(True) as c:
        row = c.execute(
            """UPDATE runs SET status='running', started=?
               WHERE id=? AND owner=? AND status='queued' RETURNING *""",
            (now(), key, owner),
        ).fetchone()
    if row:
        worker.process(dict(row))
    return bool(row)


@app.get("/api/runs/{key}")
def detail(key: str, owner=Depends(identify)):
    with db() as c:
        r = own(c, owner, key)
        return {**run_info(r), **json.loads(r["payload"]), "share": r["share"]}


class Action(BaseModel):
    action: Literal["approve", "star", "stop", "share", "unshare", "move"]
    plan: list[str] = Field(default_factory=list, max_length=4)
    space: str = ""


@app.post("/api/runs/{key}")
def act(key: str, body: Action, owner=Depends(identify)):
    with db(True) as c:
        r = own(c, owner, key, lock=True)
        data = json.loads(r["payload"])
        match body.action:
            case "approve":
                require(r["status"] == "review", "Plan already processed.", 409)
                plan = [s.strip() for s in body.plan if s.strip()]
                require(
                    plan and all(len(s) <= 180 for s in plan),
                    "Enter 1–4 searches of up to 180 characters.",
                    400,
                )
                data["plan"] = plan
                c.execute(
                    "UPDATE runs SET payload=?,status='queued',step='Plan approved' WHERE id=?",
                    (dump(data), key),
                )
                if not HOSTED:
                    worker.signal.set()
            case "star":
                c.execute("UPDATE runs SET star=1-star WHERE id=?", (key,))
            case "stop":
                require(
                    c.execute(
                        "UPDATE runs SET status='stopped',step='Research stopped' WHERE id=? AND status IN ('running','queued','review')",
                        (key,),
                    ).rowcount,
                    "Run already finished.",
                    409,
                )
            case "share" | "unshare":
                require(r["status"] == "done", "Wait for a completed report.", 409)
                data["shared_count"] = len(data["refs"])
                c.execute(
                    "UPDATE runs SET share=?,payload=? WHERE id=?",
                    (
                        secrets.token_urlsafe(24) if body.action == "share" else None,
                        dump(data),
                        key,
                    ),
                )
            case "move":
                space_ok(c, owner, body.space)
                require(
                    not data.get("docs"),
                    "Reports with attachments stay in their original workspace.",
                    409,
                )
                c.execute("UPDATE runs SET space=? WHERE id=?", (body.space, key))
    return True


@app.get("/api/shared/{token}")
def shared(token: str):
    with db() as c:
        r = c.execute("SELECT * FROM runs WHERE share=? AND status='done'", (token,)).fetchone()
        require(r)
        data = json.loads(r["payload"])
        data["refs"] = [
            {k: v for k, v in p.items() if k != "doc"}
            for p in data["refs"][: data.get("shared_count")]
        ]
        return {
            k: v
            for k, v in {**run_info(r), **data}.items()
            if k
            in ("question", "mode", "created", "status", "findings", "coverage", "refs", "example")
        }


@app.delete("/api/runs/{key}")
def remove(key: str, owner=Depends(identify)):
    with db(True) as c:
        require(c.execute("DELETE FROM runs WHERE owner=? AND id=?", (owner, key)).rowcount)
    return True


class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=400)


@app.post("/api/runs/{key}/ask")
def ask(key: str, body: Ask, request: Request, owner=Depends(identify)):
    limit(request, "inference", 8)
    with db() as c:
        row = own(c, owner, key)
        require(row["status"] == "done", "Research is not complete.", 409)
        data = json.loads(row["payload"])
        corpus = json.loads(row["corpus"] or "[]") or data["refs"]
        if data.get("docs"):
            try:
                corpus = worker.documents(c, row, data["docs"])
            except worker.Insufficient:
                corpus = data["refs"]
    q = body.question.strip()
    require(len(q) > 1, "Ask a follow-up question.", 400)
    previous = next(
        (turn["question"] for turn in reversed(data.get("chat", [])) if turn["lines"]),
        row["question"],
    )
    ranked, context = brain.follow_up(q, previous, corpus)
    lines = brain.write(q, ranked, lambda: None, True, context) if ranked else []
    with db(True) as c:
        data = json.loads(own(c, owner, key, lock=True)["payload"])
        # Keep private follow-up passages out of report links and every export.
        chat_refs = data.setdefault("chat_refs", [])
        refs = data["refs"] + chat_refs
        for line in lines:
            ids = []
            for i in line["refs"]:
                p = brain.strip_vector(ranked[i - 1])
                found = next(
                    (
                        k + 1
                        for k, v in enumerate(refs)
                        if all(
                            v.get(key) == p.get(key)
                            for key in ("doc", "page", "url", "title", "text")
                        )
                    ),
                    None,
                )
                if not found:
                    refs.append(p)
                    chat_refs.append(p)
                    found = len(refs)
                ids.append(found)
            line["refs"] = ids
        data.setdefault("chat", []).append(dict(question=q, lines=lines))
        c.execute("UPDATE runs SET payload=? WHERE id=?", (dump(data), key))
    return True


@app.get("/api/runs/{key}/export/{fmt}")
def export(key: str, fmt: Literal["md", "pdf", "docx", "csv", "bib"], owner=Depends(identify)):
    with db() as c:
        row = own(c, owner, key)
        require(row["status"] == "done")
        content, mime = render(row["question"], json.loads(row["payload"]), fmt)
        return Response(
            content,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="ResearchOS-{key[:8]}.{fmt}"'},
        )


if not HOSTED:
    app.mount(
        "/", StaticFiles(directory=brain.ROOT / "out", html=True, check_dir=False), name="client"
    )
