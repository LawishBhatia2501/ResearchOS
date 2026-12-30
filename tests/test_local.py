"""Integration tests with real SQLite, local encoders and no third-party queries."""

import io
import time
from unittest.mock import patch

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend import brain, sources, store
from backend.app import app
from backend.workflow import Insufficient, agent


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "test.sqlite")
    with TestClient(app, headers={"X-ResearchOS": "1"}) as c:
        c.home = c.get("/api/home").json()
        c.space = c.home["spaces"][0]["id"]
        c.report = c.home["runs"][0]["id"]
        yield c


def wait(c, key, status):
    for _ in range(400):
        r = c.get("/api/runs/" + key).json()
        if r["status"] == status:
            return r
        if r["status"] == "error":
            raise AssertionError(r)
        time.sleep(0.05)
    raise AssertionError(r)


def test_home_and_security(client):
    assert client.get("/api/home").headers["cache-control"] == "no-store"
    assert "research" in client.cookies
    assert len(client.home["runs"]) == 3
    assert (
        client.post("/api/spaces", json={"name": "ABC"}, headers={"X-ResearchOS": "0"}).status_code
        == 403
    )
    assert client.delete("/api/spaces/" + client.space).status_code == 400


def test_workspace_isolation_and_accounts(client):
    a = {"name": "user_one", "password": "safe-example-password"}
    path = "/api/runs/" + client.report
    assert client.post(path, json={"action": "star"}).is_success
    assert client.post("/api/account", json={"action": "signup", **a}).is_success
    assert client.get(path).json()["star"] == 1
    assert client.post("/api/account", json={"action": "logout"}).is_success
    assert client.get(path).status_code == 401
    client.get("/api/home")
    assert client.get(path).status_code == 404
    assert client.delete(path).status_code == 404
    assert client.post("/api/account", json={"action": "signup", **a}).status_code == 409
    assert (
        client.post(
            "/api/account", json={"action": "login", **a, "password": "an incorrect pass"}
        ).status_code
        == 401
    )
    assert client.post("/api/account", json={"action": "login", **a}).is_success
    assert client.get(path).json()["star"] == 1


def test_workspace_move_delete(client):
    key = client.post("/api/spaces", json={"name": "physics"}).json()
    path = "/api/runs/" + client.report
    assert client.post(path, json={"action": "move", "space": key}).is_success
    assert client.get(path).json()["space"] == key
    assert client.delete("/api/spaces/" + key).is_success
    assert client.get(path).status_code == 404


def test_sharing_revocation_and_no_chat(client):
    path = "/api/runs/" + client.report
    assert client.post(path, json={"action": "share"}).is_success
    row = client.get(path).json()
    url = "/api/shared/" + row["share"]
    other = TestClient(app)
    assert other.get(url).json()["findings"] == row["findings"]
    assert not {"docs", "chat", "share", "id", "space"}.intersection(other.get(url).json())
    client.post(path, json={"action": "unshare"})
    assert other.get(url).status_code == 404


@pytest.mark.parametrize("fmt", ["csv", "md", "bib", "pdf", "docx"])
def test_download(client, fmt):
    r = client.get(f"/api/runs/{client.report}/export/{fmt}")
    assert r.is_success and "attachment" in r.headers["content-disposition"]
    if fmt == "pdf":
        assert "Evidence" in PdfReader(io.BytesIO(r.content)).pages[0].extract_text()
    elif fmt == "docx":
        assert "forests" in Document(io.BytesIO(r.content)).paragraphs[0].text
    else:
        assert "Carbon sequestration" in r.text


def test_bad_upload_and_own_file(client):
    def send(name, data):
        return client.post("/api/files", data={"space": client.space}, files={"file": (name, data)})

    assert send("bad.pdf", b"not PDF").status_code == 400
    assert send("empty.md", b" ").status_code == 400
    assert send("notes.exe", b"bad").status_code == 400
    key = send("page.txt", b"Sunlight converts to electricity using photovoltaics.").json()
    assert client.get("/api/home").json()["docs"][0]["count"] == 1
    second = client.post("/api/spaces", json={"name": "Another"}).json()
    assert (
        client.post(
            "/api/runs",
            json={
                "space": second,
                "mode": "Documents",
                "docs": [key],
                "question": "Describe sunlight.",
            },
        ).status_code
        == 404
    )
    assert client.delete("/api/files/" + key).is_success


def test_private_file_never_calls_sources(client):
    with (
        patch("backend.sources.fetch", side_effect=AssertionError("local only")) as fetch,
        patch("backend.brain.generate", return_value="[1] These solar panels produce 5 watts."),
    ):
        key = client.post(
            "/api/files",
            data={"space": client.space},
            files={"file": ("demo.md", b"These solar panels produce 5 watts.")},
        ).json()
        run = client.post(
            "/api/runs",
            json={
                "space": client.space,
                "mode": "Deep research",
                "docs": [key],
                "question": "Solar panel power?",
            },
        ).json()
        response = wait(client, run, "done")
        assert response["channel"] == "Files" and response["refs"][0]["doc"] == key
        assert response["findings"][0]["refs"] == [1]
        fetch.assert_not_called()


def test_plan_approval_and_cancel(client):
    with (
        patch("backend.brain.plan", return_value=["ocean energy"]),
        patch("backend.sources.fetch") as fetch,
    ):
        key = client.post(
            "/api/runs",
            json={"space": client.space, "mode": "Academic", "question": "ocean energy"},
        ).json()
        wait(client, key, "review")
        assert (
            client.post("/api/runs/" + key, json={"action": "approve", "plan": ["  "]}).status_code
            == 400
        )
        assert client.post("/api/runs/" + key, json={"action": "stop"}).is_success
        assert (
            client.post(
                "/api/runs/" + key, json={"action": "approve", "plan": ["ocean"]}
            ).status_code
            == 409
        )
        fetch.assert_not_called()


def test_approved_queries_and_bounded_retry():
    state = dict(
        question="secret topic",
        plan=["approved question only"],
        mode="Deep research",
        channel="Web",
        passages=[],
        log=lambda *_: None,
        cancel=lambda: None,
    )
    with (
        patch("backend.sources.wiki", return_value=[]) as pub,
        patch("backend.sources.wikibooks", return_value=[]),
        pytest.raises(Insufficient),
    ):
        agent.invoke(state)
    assert pub.call_count == 2 and all("secret" not in call.args[0] for call in pub.call_args_list)


def test_restart_resets_running(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", tmp_path / "restart.sqlite")
    store.initialize()
    with store.db() as c:
        store.new_user(c)
        key = c.execute("SELECT id FROM runs LIMIT 1").fetchone()[0]
        c.execute("UPDATE runs SET status='running' WHERE id=?", (key,))
    store.initialize()
    with store.db() as c:
        assert c.execute("SELECT status FROM runs WHERE id=?", (key,)).fetchone()[0] == "queued"


def test_semantic_retrieval():
    docs = [
        {"title": "Notes", "text": s}
        for s in [
            "Penguins are seabirds.",
            "A solar cell changes sunlight into electricity.",
            "A cup of tea is a hot drink.",
        ]
    ]
    assert "solar" in brain.rank("How does photovoltaic power work?", docs, 1)[0]["text"]


def test_invalid_citation_and_numbers():
    out = brain.verify(
        [
            ("An unrelated statement", [8]),
            ("The library has eight floors.", [1]),
            ("The library has two floors.", [1]),
        ],
        [{"text": "The library has two floors."}],
    )
    assert len(out) == 2 and out[0]["check"] != "Matched" and out[1]["check"] == "Matched"


def test_extract_docx():
    buf = io.BytesIO()
    d = Document()
    d.add_paragraph("Electric fields and waves")
    d.save(buf)
    assert "fields" in sources.extract("paper.docx", buf.getvalue())[0]["text"]


def test_saved_article_uses_visible_content_only():
    page = b"""<html><body><nav>links</nav><main><article>Rainfall depends on
    <strong>humidity.</strong><span hidden>ignore</span><script>fetch('/test')</script>
    <iframe src='https://example.org'></iframe></article></main></body></html>"""
    with patch("backend.sources.fetch") as fetch:
        assert sources.extract("paper.html", page)[0]["text"] == "Rainfall depends on humidity."
        fetch.assert_not_called()


def test_share_after_private_question_excludes_chat_evidence(client):
    path = "/api/runs/" + client.report
    initial = client.get(path).json()["refs"]
    p = dict(
        title="Private appendix", text="The special budget is private.", kind="Document", score=0.96
    )
    with (
        patch("backend.brain.rank", return_value=[p]),
        patch(
            "backend.brain.write",
            side_effect=lambda *_: [dict(text=p["text"], refs=[1], check="Matched")],
        ),
    ):
        for _ in range(2):
            assert client.post(
                path + "/ask", json={"question": "What about the budget?"}
            ).is_success
    row = client.get(path).json()
    assert row["refs"] == initial and row["chat_refs"] == [p]
    assert all(a["lines"][0]["refs"] == [len(initial) + 1] for a in row["chat"])
    assert client.post(path, json={"action": "share"}).is_success
    shared = client.get("/api/shared/" + client.get(path).json()["share"])
    assert shared.json()["refs"] == initial and "Private appendix" not in shared.text
    assert "Private appendix" not in client.get(path + "/export/md").text
    assert "Private appendix" not in client.get(path + "/export/csv").text


def test_follow_up_preserves_conditions_from_a_short_quotation():
    passage = "The park is closed to cars. Cyclists may enter at the east gate."
    with patch("backend.brain.generate", return_value="[1] The park is closed to cars."):
        answer = brain.write("Can I cycle in?", [{"text": passage}], lambda: None, True)
    assert answer == [{"text": passage, "check": "Excerpt", "refs": [1]}]


def test_unrelated_question_abstains_before_generation():
    state = dict(
        question="Which planet is closest to the sun?",
        plan=["Which planet is closest to the sun?"],
        mode="Documents",
        channel="Files",
        passages=[
            dict(
                title="Opening hours",
                text="The campus library is open on weekdays from 8 AM to 6 PM.",
                doc="test",
            )
        ],
        log=lambda *_: None,
        cancel=lambda: None,
    )
    with (
        patch("backend.brain.generate") as generate,
        pytest.raises(Insufficient, match="relevant evidence"),
    ):
        agent.invoke(state)
    generate.assert_not_called()


def test_document_overview_without_keyword_overlap():
    from backend.workflow import retrieval

    state = dict(
        question="Summarize my documents.",
        mode="Documents",
        channel="Files",
        passages=[],
        log=lambda *_: None,
        cancel=lambda: None,
    )
    low_score = dict(doc="test", score=0.07, text="Solar panels")
    with patch("backend.brain.rank", return_value=[low_score]):
        assert retrieval(state)["ranked"] == [low_score]


def test_unverified_quantities_and_conflicts_use_source_text():
    source = "The rate must exceed 6 kHz. The engineer chose 8 kHz for headroom."
    refs = [{"text": source}]
    claims = [
        dict(text="The engineer sampled at 6 kHz.", refs=[1], check="Review"),
        dict(text="The engineer used a lower rate.", refs=[1], check="Possible conflict"),
    ]
    assert brain.ground(claims, refs) == [dict(text=source, refs=[1], check="Excerpt")]
    valid = dict(text="The engineer chose 8 kHz.", refs=[1], check="Matched")
    assert brain.ground([valid], refs) == [valid]


def test_markdown_keeps_section_boundaries():
    docs = sources.extract(
        "notes.md", b"# Frequency\nSample at 8 kHz.\n\n## Filtering\nUse an analog filter."
    )
    assert len(docs) == 2
    assert docs[0]["text"] == "Sample at 8 kHz."
    assert docs[1]["title"] == "notes.md · Filtering"
    assert docs[1]["text"] == "Use an analog filter."


def test_fallback_retains_comparison_across_a_long_passage():
    passage = (
        "The minimum rate is 6 kHz. "
        + "The filter requires headroom. " * 16
        + "The sampling rate used was 8 kHz."
    )
    line = dict(text="The measured sampling rate was 6 kHz.", refs=[1], check="Review")
    result = brain.ground([line], [{"text": passage}])
    assert result[0]["text"] == passage


def test_promotion_keeps_source_ids_through_export_and_followup(client):
    def upload(name, text):
        return (
            client.post(
                "/api/files", data={"space": client.space}, files={"file": (name, text.encode())}
            )
            .raise_for_status()
            .json()
        )

    a = upload("field.txt", "A canopy in the field is blue.")
    b = upload("lab.txt", "A canopy in the lab is green.")

    def inputs(q, passages, *args, **kwargs):
        return [dict(p, score=0.65) for p in passages]

    with (
        patch("backend.brain.rank", side_effect=inputs),
        patch(
            "backend.brain.generate",
            side_effect=[
                "2",
                "[1] A canopy in the lab is green.",
                "[1] A canopy in the field is blue.",
            ],
        ),
    ):
        run = (
            client.post(
                "/api/runs",
                json={
                    "space": client.space,
                    "mode": "Documents",
                    "docs": [a, b],
                    "question": "What colour is the lab canopy?",
                },
            )
            .raise_for_status()
            .json()
        )
        report = wait(client, run, "done")
        path = "/api/runs/" + run
        assert [r["doc"] for r in report["refs"]] == [b, a]
        assert report["findings"][0]["refs"] == [1]
        assert "[1] lab.txt" in client.get(path + "/export/md").text
        client.post(
            path + "/ask", json={"question": "What colour is the field canopy?"}
        ).raise_for_status()
        response = client.get(path).json()
        assert response["chat"][0]["lines"][0]["refs"] == [2]
        assert not response["chat_refs"]
