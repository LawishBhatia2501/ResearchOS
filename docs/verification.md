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

A separate run uploaded all six [sample reports](../scripts/fixtures/reports) together. It asked how fast Meridian sailed while towing the hydrophone. In the harbour report, the vessel speed is 14 knots and the crosswind is 14 mph. ResearchOS returned a direct excerpt from [Coastal trial](../scripts/fixtures/reports/harbour.md#coastal-trial) with the correct speed and citation.

The retrieval stage combines 384-dimensional MiniLM embeddings, BM25 keyword matching and a cross-encoder. The document workflow then asks Qwen to prioritize one of up to three candidate passages. This final step changes the order and preserves all the selected evidence. Qwen writes from the selected passages. DeBERTa and numeric checks flag weak or conflicting claims.

## How well did the right passage rank?

The first two sets each pair ten short notes with ten similar passages. The [third set](../scripts/fixtures/questions.json) asks 12 questions about 18 sections in [six fictional technical reports](../scripts/fixtures/reports). It uses the Markdown upload parser, and a hit requires the right section within the right file. Each question has one designated answer passage.

| Question set | First before Qwen | First after Qwen | Top three after Qwen |
| --- | ---: | ---: | ---: |
| Engineering and research | 3/10 | 9/10 | 10/10 |
| Additional questions | 3/10 | 8/10 | 10/10 |
| Multi-section reports | 10/12 | 9/12 | 12/12 |
| **Combined** | **16/32** | **26/32** | **32/32** |

Mean reciprocal rank at five rose from 0.740 to 0.896. The intended passage already appeared in the top three for all 32 questions before Qwen. Qwen can change only the order of those three.

On the new reports, Qwen moved the correct local recording passage from first to second for a question about saving video when a wireless link failed. The cold battery and filter bypass questions also had another section ahead of the expected one. These measurements describe retrieval on a small, author-written sample. They cannot establish general answer accuracy.

## What happens when a measurement changes?

The original verifier gave **Matched** to “The ship travels at 14 mph” when the only citation said “The ship travels at 14 knots.” Both suffixes had been discarded. The [measurement check](../backend/measurements.py) now retains unfamiliar units, distinguishes common symbols by case and compares decimal values without floating-point rounding. Only the model input receives normalized number formatting and unit spellings. Cited text stays intact.

| Source | Candidate finding | Observed result |
| --- | --- | --- |
| 14 knots | 14 mph | The source excerpt replaces the claim. |
| 14 knots | 14 knots | Matched |
| 14 knots | 14 kn | Matched |
| 3.0 V | 3 V | Matched |

The [six-report test](../tests/test_reports.py) changes one measurement per document and checks each claim against its own cited section. All six altered claims fell back to the corresponding excerpt. The [measurement tests](../tests/test_measurements.py) include 23 changes that require review and 11 equivalent spellings. The verifier replaced all 23 changed claims with excerpts and accepted all 11 equivalent forms in this controlled set. Each changed case also runs with simulated high model confidence to check that the numerical comparison still takes precedence.

The comparison does not convert units or evaluate formulas. It can miss a mix-up between two entities if both measurements appear in the cited passage. Check the original text before using a result.

## What decisions does the agent make?

- **Approval** — A controlled web test ran the local planner and paused before any search. We replaced its suggestions with one approved query. The model never received a way to specify an arbitrary network destination.
- **Partial coverage** — With one source about turbine blades, Qwen selected a shorter query from a constrained list. The search changed from “wind turbine generator electricity” to “wind turbine generator”. The graph retrieved a second passage about electrical generation, reranked the results and stopped after one additional round. The providers returned fixed fixtures in this test. Planning, action selection, retrieval and synthesis used the installed models.
- **Sufficient coverage** — A live wind-energy run selected five passages from 71 candidates and stopped at the coverage target. The browser opened a cited passage and checked its publisher link. Some Crossref requests failed and arXiv timed out. The report disclosed the gaps.
- **Limits** — Separate tests covered duplicate searches, invalid action numbers, instructions embedded in retrieved text, cancellation, empty results, no extra search when the target is met, and offline file research. Quick search uses a simpler rule-based policy.

Open **Research plan and activity** on a completed report to inspect the steps taken by the agent.

## Other results

- 84 automated checks passed. The frontend build, TypeScript and Ruff checks passed.
- The browser run covered five viewport widths, account creation and login, a two-page PDF and a text file, refresh during research, citations, follow-up chat, bookmarks, all five exports and revocation of a local report link.
- A separate test forced a change in source order and checked reference numbers in the report, Markdown export and follow-up.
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
