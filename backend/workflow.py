"""A bounded LangGraph research loop with a human checkpoint after planning."""

import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import brain, sources


class State(TypedDict, total=False):
    question: str
    mode: str
    channel: str
    plan: list[str]
    passages: list
    ranked: list
    missing: list
    log: Callable
    cancel: Callable
    retry: str
    next_query: str
    findings: list
    coverage: str


def step(s, label, value):
    s["cancel"]()
    s["log"](label, value)


def planner(s):
    step(s, "Planning search queries with Qwen", 8)
    return {"plan": brain.plan(s["question"], s["mode"], s["cancel"])}


def collect(s):
    local = s["channel"] == "Files"
    second = s.get("retry", "")
    step(
        s,
        f"Searching again for “{second}”"
        if second
        else ("Reading attached documents" if local else "Searching public sources"),
        45 if second else 23,
    )
    if local:
        return {}
    tasks = []
    queries = [second] if second else unique_queries(s["plan"])
    for i, q in enumerate(queries):
        if s["channel"] != "Papers":
            tasks.append(("Wikipedia", sources.wiki, q))
            if i == 0:
                tasks.append(("Wikibooks", sources.wikibooks, q))
        if s["channel"] != "Web":
            tasks.append(("Crossref", sources.crossref, q))
            if i == 0 and s["mode"] != "Quick search":
                tasks.append(("arXiv", sources.arxiv, q))
                tasks.append(("Europe PMC", sources.europe, q))
    passages = list(s["passages"])
    failed = list(s.get("missing", []))
    seen = {(p["title"].lower(), p["text"][:70]) for p in passages}
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(fn, q): name for name, fn, q in tasks}
        for future in as_completed(futures):
            s["cancel"]()
            try:
                items = future.result()
            except Exception as exc:
                logging.warning("%s unavailable: %s", futures[future], type(exc).__name__)
                failed.append(futures[future])
                continue
            for item in items:
                key = (item["title"].lower(), item["text"][:70])
                if key not in seen:
                    passages.append(item)
                    seen.add(key)
    return {"passages": passages, "missing": sorted(set(failed))}


def retrieval(s):
    step(s, "Ranking passages with MiniLM and BM25", 55 if s.get("retry") else 39)
    n = 3 if s["mode"] == "Quick search" else 5
    step(s, "Reranking evidence against the question", 61 if s.get("retry") else 42)
    pool = brain.rank(s["question"], s["passages"], limit=18)
    # Do not pad reports with unrelated material.
    ranked = [
        p
        for p in pool
        if p["score"] >= 0.34 or (p.get("doc") and p["score"] >= brain.FILE_THRESHOLD)
    ][:n]
    if (
        not ranked
        and s["channel"] == "Files"
        and re.search(
            r"\b(?:summari[sz]e|summary|overview|key points|main ideas?)\b|"
            r"\b(?:file|document|paper|article|notes?)\s+(?:about|say|contain)\b",
            s["question"],
            re.IGNORECASE,
        )
    ):
        # A general request to summarize an attachment may have little lexical overlap.
        ranked = pool[:n]
    if s["mode"] == "Documents" and len(ranked) > 1:
        step(s, "Comparing the strongest passages with Qwen", 43)
        ranked = brain.prioritize(s["question"], ranked, s["cancel"])
    return {"ranked": ranked}


def unique_queries(plan):
    queries = {}
    for query in plan:
        normalized = " ".join(query.split())
        if normalized:
            queries.setdefault(normalized.casefold(), normalized)
    return list(queries.values())


def alternatives(plan):
    """Build candidates solely from the first approved query, never source text."""
    queries = unique_queries(plan)
    terms = brain.words(queries[0])
    seen = {q.casefold() for q in queries}
    choices = []
    # Keep at least two words so broad one-word queries are not sent.
    for subset in (terms[:3], terms[:2], terms[:1] + terms[-2:], terms[-2:]):
        query = " ".join(subset)
        if (
            len(subset) >= 2
            and len(query) < len(queries[0])
            and query not in seen
            and len(set(subset)) == len(subset)
        ):
            choices.append(query)
            seen.add(query)
    return choices


def assess(s):
    """Observe the retrieved evidence, then choose an allowed action."""
    n = len({p.get("doc") or p["title"].casefold() for p in s["ranked"]})
    count = len(s["ranked"])
    value = 62 if s.get("retry") else 43
    sources_seen = f"{n} source" + ("" if n == 1 else "s")
    step(s, f"Kept {count} of {len(s['passages'])} passages · {sources_seen}", value)
    if s["channel"] == "Files":
        step(s, "Using attached files only", value + 1)
        return {"next_query": ""}
    if s.get("retry"):
        step(s, "Follow-up search complete · search limit reached", value + 1)
        return {"next_query": ""}
    quick = s["mode"] == "Quick search"
    if n >= (2 if quick else 4):
        step(s, "Source coverage target met · ending search", value + 1)
        return {"next_query": ""}
    choices = alternatives(s["plan"])
    if not choices:
        step(s, "No distinct shorter search available", value + 1)
        return {"next_query": ""}
    if not n or quick:
        # No relevant evidence to judge, or the fast path. One bounded retry.
        step(s, "Limited coverage · broadening the approved search", value + 1)
        return {"next_query": choices[0]}
    step(s, "Checking whether the evidence answers the question with Qwen", value + 1)
    choice = brain.choose_action(s["question"], s["ranked"], choices, s["cancel"])
    if not choice:
        step(s, "Qwen selected the existing evidence · no additional search", value + 1)
    else:
        step(s, "Qwen selected a follow-up search", value + 1)
    return {"next_query": choice}


def expand(s):
    return {"retry": s["next_query"]}


class Insufficient(Exception):
    pass


def synthesize(s):
    if not s["ranked"]:
        if s["channel"] == "Files":
            raise Insufficient(
                "I couldn't find relevant evidence in these files. Try another question or add a source."
            )
        raise Insufficient(
            "No relevant passages found. Try a shorter topic or attach a document."
            + (" Unavailable: " + ", ".join(s["missing"]) + "." if s.get("missing") else "")
        )
    step(s, "Writing from " + str(len(s["ranked"])) + " selected passages", 68)
    instruction = s["question"]
    if s["mode"] == "Compare":
        instruction = "Compare the approaches and describe differences. " + instruction
    lines = brain.write(instruction, s["ranked"], s["cancel"])
    return {"findings": lines}


def audit(s):
    step(s, "Checking references and numerical claims", 94)
    lines = s["findings"]
    refs = s["ranked"]
    coverage = []
    if not lines:
        coverage.append(
            "The model could not produce a cited answer. These are direct excerpts to inspect."
        )
        for i, r in enumerate(refs[:3]):
            text = brain.focus(s["question"], r["text"])
            lines.append({"text": text, "refs": [i + 1], "check": "Excerpt"})
    if len({r.get("doc") or r["title"] for r in refs}) < 2:
        coverage.append("Only one source contributed. Look for independent confirmation.")
    if s.get("missing"):
        coverage.append("Some requests failed for " + ", ".join(s["missing"]) + ".")
    if any(p["kind"] in ("Crossref", "arXiv", "Europe PMC") for p in refs):
        coverage.append("Paper evidence is drawn from abstracts, not full texts.")
    if any(p["check"] in ("Review", "Possible conflict") for p in lines):
        coverage.append(
            "Some statements have weak passage matches. Inspect the citations before relying on them."
        )
    return {"coverage": " ".join(coverage), "findings": lines}


def graph():
    g = StateGraph(State)
    for fn in (planner, collect, retrieval, assess, expand, synthesize, audit):
        g.add_node(fn.__name__, fn)
    g.add_conditional_edges(
        START, lambda s: "collect" if s.get("plan") else "planner", ["collect", "planner"]
    )
    g.add_edge("planner", END)
    g.add_edge("collect", "retrieval")
    g.add_edge("retrieval", "assess")
    g.add_conditional_edges(
        "assess", lambda s: "expand" if s["next_query"] else "synthesize", ["expand", "synthesize"]
    )
    g.add_edge("expand", "collect")
    g.add_edge("synthesize", "audit")
    g.add_edge("audit", END)
    return g.compile()


agent = graph()
