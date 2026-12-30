"""Opt-in acceptance checks with the installed models, temporary storage and no public queries."""

import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ.update(
    OMP_NUM_THREADS="2",
    OMP_WAIT_POLICY="PASSIVE",
    OPENBLAS_NUM_THREADS="1",
    TOKENIZERS_PARALLELISM="false",
    LANGSMITH_TRACING="false",
    LANGCHAIN_TRACING_V2="false",
)

from fastapi.testclient import TestClient  # noqa: E402

from backend import brain, store  # noqa: E402
from backend.app import app  # noqa: E402
from backend.workflow import alternatives  # noqa: E402


def result(client, path, status):
    deadline = time.monotonic() + 310
    while time.monotonic() < deadline:
        report = client.get(path).raise_for_status().json()
        if report["status"] == status:
            return report
        if report["status"] == "error":
            raise AssertionError(report["step"])
        time.sleep(0.4)
    raise AssertionError("Timeout waiting for " + status)


def check_documents(client, space):
    def upload(filename, content):
        return (
            client.post(
                "/api/files", data={"space": space}, files={"file": (filename, content.encode())}
            )
            .raise_for_status()
            .json()
        )

    def ask(docs, question):
        key = (
            client.post(
                "/api/runs",
                json={"space": space, "mode": "Deep research", "docs": docs, "question": question},
            )
            .raise_for_status()
            .json()
        )
        return "/api/runs/" + key

    question = "How often does the Zephyr rover transmit its position?"
    distractor = upload(
        "Botany.txt", "Chlorophyll absorbs light for photosynthesis in the leaves of a plant."
    )
    for seconds, absent in [(47, 83), (83, 47)]:
        manual = upload(
            "Zephyr.txt",
            f"The Zephyr rover transmits its position every {seconds} seconds. Its battery is rated at 12 volts.",
        )
        path = ask([distractor, manual], question)
        report = result(client, path, "done")
        print("Changed evidence", seconds, "seconds", report["findings"], flush=True)
        assert report["channel"] == "Files"
        assert any(
            str(seconds) in f["text"]
            and f["refs"]
            and all(report["refs"][i - 1]["doc"] == manual for i in f["refs"])
            for f in report["findings"]
        )
        assert str(absent) not in " ".join(f["text"] for f in report["findings"])
    for query in ("What is the price?", "What is the battery voltage?"):
        client.post(path + "/ask", json={"question": query}).raise_for_status()
    turns = client.get(path).raise_for_status().json()["chat"]
    print("Follow-ups", turns, flush=True)
    assert not turns[0]["lines"], "No price was given"
    assert any("12" in line["text"] and line["refs"] for line in turns[1]["lines"])

    # The navigation and wind observations both use 14. Only the offshore
    # section contains evidence of vessel speed, measured in knots.
    root = Path(__file__).with_name("fixtures") / "reports"
    docs = {
        p.name: upload(p.name, p.read_text(encoding="utf-8")) for p in sorted(root.glob("*.md"))
    }
    path = ask(
        list(docs.values()),
        "How fast did Meridian sail while towing the hydrophone outside the harbour?",
    )
    report = result(client, path, "done")
    print("Six-document speed question", report["findings"], flush=True)
    assert report["channel"] == "Files"
    assert any(
        brain.quantities("14 knots") <= brain.quantities(finding["text"])
        and any(
            report["refs"][n - 1]["doc"] == docs["harbour.md"]
            and report["refs"][n - 1]["title"] == "harbour.md · Coastal trial"
            for n in finding["refs"]
        )
        for finding in report["findings"]
    ), "Expected the vessel speed and its specific source section"


def check_decision(client, space):
    """Exercise real planning, decision and synthesis with controlled search results."""
    approved = "wind turbine generator electricity"

    def provider(query):
        if query == approved:
            return [
                {
                    "title": "Wind turbine",
                    "kind": "Fixture",
                    "url": "https://example.org/turbine",
                    "text": "A wind turbine uses the kinetic energy of moving air to rotate its blades and turn a shaft.",
                }
            ]
        return [
            {
                "title": "Wind turbine generator",
                "kind": "Fixture",
                "url": "https://example.org/generator",
                "text": "In a wind turbine, the rotor drives a generator that converts mechanical energy into electrical energy by electromagnetic induction.",
            }
        ]

    with (
        patch("backend.sources.wiki", side_effect=provider) as web,
        patch("backend.sources.wikibooks", return_value=[]) as books,
    ):
        key = (
            client.post(
                "/api/runs",
                json={
                    "space": space,
                    "channel": "Web",
                    "mode": "Deep research",
                    "question": "How does a wind turbine generate electricity from wind?",
                },
            )
            .raise_for_status()
            .json()
        )
        path = "/api/runs/" + key
        review = result(client, path, "review")
        assert review["plan"]
        print("Proposed plan", review["plan"], flush=True)
        web.assert_not_called()
        books.assert_not_called()
        client.post(path, json={"action": "approve", "plan": [approved]}).raise_for_status()
        report = result(client, path, "done")
        queries = [call.args[0] for call in web.call_args_list]
        print("Agent events", report["events"], flush=True)
        print("Controlled search calls", queries, flush=True)
        assert queries[0] == approved and 1 <= len(queries) <= 2
        assert len(queries) == len(set(queries)) and all(
            q in alternatives([approved]) for q in queries[1:]
        )
        assert queries == [call.args[0] for call in books.call_args_list]
        assert any("Qwen selected" in event for event in report["events"])
        assert all(1 <= n <= len(report["refs"]) for f in report["findings"] for n in f["refs"])
        assert report["findings"] and report["status"] == "done"


def main():
    with (
        tempfile.TemporaryDirectory() as folder,
        patch.object(store, "DB", Path(folder) / "ai.sqlite"),
        TestClient(app, headers={"X-ResearchOS": "1"}) as client,
    ):
        home = client.get("/api/home").raise_for_status().json()
        assert home["ready"], "Download the model files using scripts/setup.py"
        with patch(
            "backend.sources.fetch", side_effect=AssertionError("Unexpected public search")
        ) as public:
            check_documents(client, home["spaces"][0]["id"])
            public.assert_not_called()
            check_decision(client, home["spaces"][0]["id"])
            public.assert_not_called()
        print(
            "PASS · changed evidence, unknown answers, cross-document citations, file isolation, plan approval and bounded action"
        )


if __name__ == "__main__":
    main()
