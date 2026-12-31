# ResearchOS

ResearchOS is a research workspace that pairs retrieval-augmented generation (RAG) with a LangGraph agent. Ask a question about your files or public sources, review the search plan, and open the exact passage behind a finding.

**Next.js · TypeScript · FastAPI · PostgreSQL · SQLite · LangGraph · Qwen · ONNX Runtime**

[Live demo](https://researchos-lawish.vercel.app/) · [Run locally](#get-started) · [Architecture](#how-it-works) · [Verification results](docs/verification.md)

![ResearchOS workspace with question composer, source controls and example reports](docs/workspace.png)

[See the report view](docs/report.png) · [See a real follow-up](docs/follow-up.png) · [See the mobile layout](docs/mobile.png) · [Try the sampling notes](docs/sampling-notes.md)

## Try it online

Open [ResearchOS](https://researchos-lawish.vercel.app/) as a guest. Try an example report, or attach [sampling-notes.md](docs/sampling-notes.md) and ask “Why did the engineer choose 8 kHz?” Click a citation to see the supporting passage. To keep your guest library, create an account in the same session.

The demo runs Qwen and the retrieval models on Vercel. Starting a cold instance and generating a report can take a few minutes. Keep the tab open until the run starts. The demo stores extracted text, vectors and reports in cloud PostgreSQL. **Use public or sample files up to 4 MB each.** For sensitive documents, use the local installation below.

## Get started

Install **Python 3.12** and **Node.js 24**. The first run downloads approximately 1.3 GB of models and needs an internet connection. All four models run on your CPU. File research works offline after setup, with no API key or hosted database.

```sh
git clone https://github.com/LawishBhatia2501/ResearchOS.git
cd ResearchOS
```

### Windows

Use 64-bit Python with the Python launcher and the [Microsoft Visual C++ x64 runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe). Double-click **Start ResearchOS.bat** in the project folder. It creates the Python environment and builds the interface the first time. If you have a prebuilt local ZIP that includes the `out` folder, you can skip Node.js.

### Linux and macOS

Linux needs a C++ compiler, CMake and build tools for llama-cpp-python. The first build may take several minutes.

```sh
python3.12 scripts/setup.py
.venv/bin/python start.py
```

Open [ResearchOS on this computer](http://127.0.0.1:8090) once the server starts. Keep the terminal open and press Ctrl+C to stop it. Linux is the tested platform. The Windows and Apple Silicon launch paths have not been tested on those devices.

## Try a question

- **Offline** — Attach [sampling-notes.md](docs/sampling-notes.md) and ask “Why did the engineer choose 8 kHz for a signal limited to 3 kHz?” Open a citation, then ask “Where should the anti-aliasing filter go?” in **Ask**.
- **Online** — Ask “How does wind energy reduce carbon emissions?” in **Deep research**. Edit the proposed search terms, then approve the plan. The report shows which sources responded and flags weak matches.
- **Browse first** — Open any of the three curated example reports. Select a finding in **Graph** to see its supporting sources. Choose **Evidence** to inspect the excerpts together.

Create an account to keep guest work. Organize reports by workspace, bookmark important results and press Ctrl+K to search. The **Export** menu offers PDF, Word, Markdown, a CSV evidence table and BibTeX references.

## Research modes

| Mode | What happens |
| --- | --- |
| Deep research | Qwen proposes queries. You can edit or remove them before a search starts. |
| Quick search | Sends search keywords immediately and selects up to three passages. A short retry may follow. |
| Academic | Searches available abstracts from Crossref, arXiv and Europe PMC after plan approval. |
| Documents | Searches up to six attachments. Attaching a file forces file-only retrieval. |
| Compare | Opens a table of passages for side-by-side review. Works with documents or public sources. |

The **Web** option uses English Wikipedia and Wikibooks. Select **All sources** to include the scholarly connectors. Coverage varies by topic. A slow or unavailable provider can leave gaps. Search uses article introductions and abstracts, so check the original publication before citing a paper.

## How it works

```mermaid
flowchart TD
    UI["Next.js workspace"] --> API["FastAPI and PostgreSQL or SQLite"]
    API --> Mode{"Research mode"}
    Mode -->|Documents| Files["Workspace file index"]
    Mode -->|Public research| Plan["Qwen plan and user approval"]
    Mode -->|Quick search| Search["Public search providers"]
    Plan --> Search
    Search --> Rank["MiniLM, BM25 and cross-encoder"]
    Files --> Rank
    Rank --> Check{"Evidence coverage"}
    Check -->|One optional public retry| Search
    Check -->|Ready| Write["Qwen writes cited findings"]
    Check -->|No evidence| Stop["Show coverage limits"]
    Write --> Verify["DeBERTa and numeric checks"]
    Verify --> Report["Report, evidence, chat and exports"]
```

ResearchOS uses one bounded LangGraph agent. You can inspect the approved plan, retrieval counts, search decisions and completed steps under **Research plan and activity** on your own report.

1. **Plan** — Qwen proposes search terms on the ResearchOS server. Deep research, Academic and public Compare runs wait for you to review them. The database saves the checkpoint, approved queries, progress and results. The local worker requeues interrupted jobs on startup. In the demo, a request claims the job atomically and runs until plan review or completion. Timed-out jobs can be retried.
2. **Retrieve** — The agent fetches public sources in parallel or reads the selected files with page and section metadata. MiniLM produces 384-dimensional embeddings. Cosine similarity and BM25 shortlist up to 24 passages. A cross-encoder reranks those candidates. For document research with multiple relevant passages, Qwen compares up to three leading excerpts and can move one to the front while keeping the others available.
3. **Decide** — File research skips public search. Public research stops searching when at least four distinct source titles qualify, or two in Quick search. With partial coverage, Qwen can finish or pick a shorter query from an allowed list. The choices use only keywords from the first approved query. An empty result or Quick search can trigger a deterministic retry. A search gets at most one follow-up round and skips duplicate queries. Source text cannot create a new network destination or supply new search terms.
4. **Write** — Qwen generates findings with constrained citation numbers. A follow-up retrieves from the report material again. When a question asks for a new detail, it needs relevant evidence before the previous question can influence the ranking.
5. **Check** — DeBERTa estimates whether the cited passage supports a claim. A separate check pairs each written number with its unit and compares exact decimal values. For example, `3.0 V` and `3 V` agree. If the source says `14 knots` and the model writes `14 mph`, ResearchOS shows the source excerpt instead. It does not convert units. “Matched” remains a model estimate.

The model can omit details, miss a contradiction or give a misleading answer. Open the numbered sources before relying on a claim. On a CPU a report can take a minute or more. The app continues processing while you use the library.

![Report with linked findings and an evidence sidebar in dark mode](docs/report.png)

## Data and privacy

- On the local installation, accounts, session records, document text, embeddings, chat and reports live in `data/research.sqlite3`. This file is private to the installation and is **not encrypted at rest**. Passwords are hashed with Argon2. There is no email recovery. Local and demo accounts are separate.
- Guests have a temporary browser session with a 24-hour server limit. Expired guest work is removed when another guest session starts. Creating an account keeps the current guest's work. Signing in to another account switches libraries.
- Uploaded files stay on the host running ResearchOS. Public searches send query terms to the selected providers. Quick search sends terms immediately. A coverage retry can shorten the first approved query. Clicking an external citation opens the publisher's website.
- PDFs need selectable text and at most 100 pages. DOCX, Markdown, plain text and saved HTML are also supported. Each file can contain up to 350 passages and be up to 12 MB locally or 4 MB on the demo. Scans require OCR before upload.
- Deleting an attachment removes its index. Existing reports can retain quoted passages. Delete those reports separately to remove them. Stop the server before backing up the data folder.
- Share links reveal the original report and its source excerpts to anyone who has the link and can reach this server. Follow-up messages and chat-only sources stay private. Revoke the link to stop further access. Localhost links work on the host computer only.
- The local server listens on the loopback interface. The hosted configuration uses secure cookies, account-scoped requests and short-lived rate limits. See [Vercel deployment](docs/deployment.md) for operational details and limitations.

## Development

The repository pins Python 3.12 in `.python-version` and Node.js 24 in `.nvmrc`. Install the developer tools and rebuild the client with the following commands from the project directory.

```sh
python3.12 scripts/setup.py --dev --build
.venv/bin/python start.py
```

Windows source users can run `py -3.12 scripts\setup.py --dev --build` and then use the launcher. If a model download was interrupted, run `python scripts/setup.py --models-only` with Python 3.12 to verify the SHA-256 checksums and restore missing files. Use `npm run build` after editing the frontend. Restart the server for Python changes.

| Path | Purpose |
| --- | --- |
| `app/`, `public/` | Next.js, React, TypeScript, CSS and local SVG artwork |
| `backend/app.py`, `store.py` | FastAPI routes, account scoping and SQLite persistence |
| `api/index.py`, `backend/postgres.py` | Hosted entry point and pooled PostgreSQL transactions |
| `backend/worker.py`, `workflow.py` | Job lifecycle and bounded LangGraph research loop |
| `backend/brain.py`, `sources.py` | Local inference, retrieval, extraction and public providers |
| `backend/measurements.py` | Decimal comparison, unit names and rate parsing for citation checks |
| `backend/export.py` | Five export formats |
| `scripts/setup.py` | Isolated environment, model file checksums and static build |

For local development, override the database path with `ROS_DB` or the model directory with `ROS_MODELS`. Run one server process per database. The backend serves the static Next.js build and the API from the same origin.

## Verification

[Read the local verification report](docs/verification.md) for the controlled source-change test, ranking results, agent decisions and known limitations.

Every push to `main` runs the full Qwen acceptance check and PostgreSQL integration tests in GitHub Actions. Pull requests run the build, type checks and automated tests. For a manual run, select **Run the additional local Qwen acceptance tests** to include generation.

After development setup, run the offline checks from the project directory.

```sh
npm run typecheck
npm run build
.venv/bin/ruff check backend scripts tests start.py
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.evaluate --quick
.venv/bin/python -m scripts.evaluate
.venv/bin/python -m scripts.check_ai
```

The [retrieval evaluation](scripts/evaluate.py) covers **32 questions**. Two sets of ten pair short notes with similar but irrelevant passages. The other [12 questions](scripts/fixtures/questions.json) target specific sections in [six sample reports](scripts/fixtures/reports). For example, the navigation log records a vessel speed of 14 knots and a crosswind of 14 mph in different sections.

The quick version measures ranking before Qwen compares passages. The full version measures the order presented to the writer. Top 1 and top 3 count how often the intended section ranks first or among the first three. MRR@5 averages reciprocal ranks with zero for a miss. These scores measure retrieval. A separate test checks whether the app accepts altered measurements.

The AI acceptance check changes a fact between two uploads, repeats the same question and tests a missing detail. It then uploads all six reports and checks whether the answer cites the correct navigation section. File research must make no public search calls. It runs the installed models and uses controlled search results for a separate planning and decision test. It creates a temporary database. Allow several minutes on a CPU.

The browser test runs real local inference against a generated two-page PDF and a text file. It uses a disposable database and tests five viewport widths, reload, login, citations, follow-ups, bookmarks, all exports and link revocation.

```sh
# Terminal 1
ROS_DB=data/browser-tests.sqlite3 .venv/bin/python start.py --port 8091

# Terminal 2, after the server starts
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/browser.py
# Optional online test. Sends a public wind energy query to the providers.
.venv/bin/python tests/web_smoke.py
```

## Models and credits

The installer downloads [Qwen2.5 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF), [MiniLM L6](https://huggingface.co/Xenova/all-MiniLM-L6-v2), [MS MARCO MiniLM](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2) and [NLI DeBERTa v3 xsmall](https://huggingface.co/Xenova/nli-deberta-v3-xsmall). The model cards describe their terms and intended use. Weights, user data and installed dependencies are excluded from source control.

The example reports include excerpts by Wikipedia contributors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The source links in each report and in [examples.json](backend/examples.json) lead to the articles and their revision histories. The findings are summaries. Publisher rights apply to retrieved material. [Third-party notices](docs/licenses) cover the bundled fonts, icons and frontend packages.
