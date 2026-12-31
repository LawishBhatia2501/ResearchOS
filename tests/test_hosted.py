"""Run separately with ROS_HOSTED=1 against a disposable local PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from backend import store
from backend.app import app

pytestmark = pytest.mark.skipif(not store.HOSTED, reason="Requires a hosted-mode integration run")


@pytest.fixture
def client():
    assert urlsplit(os.environ["DATABASE_URL"]).hostname in {"127.0.0.1", "localhost"}
    with TestClient(app, base_url="https://test", headers={"X-ResearchOS": "1"}) as c:
        response = c.get("/api/home")
        assert response.json()["hosted"] and "Secure" in response.headers["set-cookie"]
        c.space = response.json()["spaces"][0]["id"]
        yield c


def test_hosted_login_and_scope(client):
    user = {"name": "check_" + store.uid()[:10], "password": store.uid()}
    assert client.post("/api/account", json={"action": "signup", **user}).is_success
    assert client.post("/api/account", json={"action": "logout"}).is_success
    assert client.get("/api/home").json()["spaces"][0]["id"] != client.space
    assert client.delete("/api/spaces/" + client.space).status_code == 404
    user["name"] = user["name"].upper()
    assert client.post("/api/account", json={"action": "signup", **user}).status_code == 409
    assert client.post("/api/account", json={"action": "login", **user}).is_success
    assert client.get("/api/home").json()["spaces"][0]["id"] == client.space


def test_duplicate_process_and_private_file(client):
    response = client.post(
        "/api/files",
        data={"space": client.space},
        files={"file": ("power.md", b"The solar panels produce 5 watts.")},
    )
    assert response.is_success
    assert client.get("/api/home").json()["docs"][0]["count"] == 1
    key = client.post(
        "/api/runs",
        json={
            "mode": "Documents",
            "space": client.space,
            "question": "Solar panel power?",
            "docs": [response.json()],
        },
    ).json()
    path = "/api/runs/" + key
    with (
        patch("backend.sources.fetch", side_effect=AssertionError("private")) as fetch,
        patch(
            "backend.brain.generate", return_value="[1] The solar panels produce 5 watts."
        ) as write,
        ThreadPoolExecutor(max_workers=2) as pool,
    ):
        claims = list(pool.map(lambda _: client.post(path + "/process").json(), range(2)))
        assert sorted(claims) == [False, True]
        write.assert_called_once()
        fetch.assert_not_called()
    report = client.get(path).json()
    assert report["status"] == "done" and report["findings"][0]["refs"] == [1]


def test_hosted_plan_and_timeout(client):
    key = client.post(
        "/api/runs",
        json={"mode": "Deep research", "space": client.space, "question": "ocean energy"},
    ).json()
    path = "/api/runs/" + key
    with patch("backend.brain.plan", return_value=["ocean energy"]):
        assert client.post(path + "/process").json() is True
    assert client.get(path).json()["status"] == "review"
    assert client.post(path, json={"action": "approve", "plan": ["ocean energy"]}).is_success
    with store.db(True) as c:
        c.execute("UPDATE runs SET status='running',started=? WHERE id=?", (store.now() - 320, key))
    client.get("/api/home")
    assert client.get(path).json()["status"] == "error"
