# ResearchOS verification

ResearchOS implements retrieval-augmented generation (RAG) and a single bounded LangGraph agent. The checks below ran locally on Linux with CPU inference, Python 3.12 and Chromium. The public search check used live providers. The controlled tests used temporary databases and original sample texts.

## Does the answer depend on the source?

We asked “How often does the Zephyr rover transmit its position?” twice. Each report used a fresh copy of a fictional rover manual and the same irrelevant botany note. Only the interval in the manual changed. Both runs retrieved and cited their own manual.

| Test | Observed result |
| --- | --- |
| First manual | The answer gave 47 seconds. |
| Revised manual | The answer changed to 83 seconds. |
| Follow-up about the price | The app reported insufficient evidence. Neither manual supplied a price. |
| Follow-up about voltage | The response cited the 12-volt battery specification. |
| Connector isolation | The public search function received no calls during these file runs. |

The retrieval stage combines 384-dimensional MiniLM embeddings, BM25 keyword matching and a cross-encoder. The document workflow then asks Qwen to prioritize one of up to three candidate passages. This final step changes the order and preserves all the selected evidence. Qwen writes from the selected passages. DeBERTa and numeric checks flag weak or conflicting claims.

## How well did the right passage rank?

Each set contains ten questions, ten relevant notes and ten related distractors. The same inputs were evaluated with and without the last prioritization step. Each question has one designated answer passage.

| Question set | First before prioritization | First after prioritization | Top three after prioritization |
| --- | ---: | ---: | ---: |
| Engineering and research | 3/10 | 9/10 | 10/10 |
| Additional questions | 3/10 | 8/10 | 10/10 |
| Combined | 6/20 | 17/20 | 20/20 |

Three questions still ranked a distractor first. They concerned filtering before sampling, the type of filter that removes high frequencies, and a circuit that generates its own clock signal. Each correct passage stayed available to the writer. This small test measures passage order. It cannot establish how often final answers are correct across other subjects, long PDFs or live searches.

## What decisions does the agent make?

- **Approval** — A controlled web test ran the local planner and paused before any search. We replaced its suggestions with one approved query. The model never received a way to specify an arbitrary network destination.
- **Partial coverage** — With one source about turbine blades, Qwen selected a shorter query from a constrained list. The search changed from “wind turbine generator electricity” to “wind turbine generator”. The graph retrieved a second passage about electrical generation, reranked the results and stopped after one additional round. The providers returned fixed fixtures in this test. Planning, action selection, retrieval and synthesis used the installed models.
- **Sufficient coverage** — A live wind-energy run selected five passages from 71 candidates and stopped at the coverage target. The browser opened a cited passage and checked its publisher link. Some Crossref requests failed and arXiv timed out. The report disclosed the gaps.
- **Limits** — Separate tests covered duplicate searches, invalid action numbers, instructions embedded in retrieved text, cancellation, empty results, no extra search when the target is met, and offline file research. Quick search uses a simpler rule-based policy.

Open **Research plan and activity** on a completed report to inspect the steps taken by the agent.

## Other results

- 48 automated checks passed. The frontend build, TypeScript and Ruff checks passed.
- The browser run covered five viewport widths, account creation and login, a two-page PDF and a text file, refresh during research, citations, follow-up chat, bookmarks, all five exports and revocation of a local report link.
- A separate test forced a change in source order and checked reference numbers in the report, Markdown export and follow-up.
- The numeric guard rejected a change from 5 milliwatts to 5 watts. It checks signs and common units. It cannot verify every unit conversion, formula or inference.
- The installer verified all seven model and tokenizer files against their recorded SHA-256 digests. No additional model download is required for the prioritization step on an existing installation.

## Reproduce

See the [setup and test commands](../README.md#verification). Run the following from the project root after development setup.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.evaluate --quick
.venv/bin/python -m scripts.evaluate
.venv/bin/python -m scripts.check_ai
```

The last two commands run the real local model and can take several minutes. Search providers, model builds and hardware can affect results. Inspect the underlying sources before relying on a generated claim.
