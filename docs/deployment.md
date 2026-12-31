# Running ResearchOS on Vercel

The Next.js build produces the static workspace in `out/`. Vercel routes `/api/*` to one Python 3.12 FastAPI function in Singapore. The function uses a dedicated Neon PostgreSQL database. The local launcher continues to use SQLite and its own worker.

## Build settings

- Use the **Other** framework preset and the checked-in `vercel.json`. The install command downloads and verifies four models under `backend/weights`. The Python function includes those files. Keep model weights and credentials out of Git.
- Set `DATABASE_URL` through a dedicated PostgreSQL integration. Use a pooled connection with TLS. The first request initializes the schema. Give previews a separate disposable database if you need backend previews.
- Set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` with Fluid compute enabled. The Python function with model weights is about 1.5 GB uncompressed. The standard 500 MB limit is too small.
- For the CPU build, set `CMAKE_BUILD_PARALLEL_LEVEL=2` and `CMAKE_ARGS` to `-DGGML_NATIVE=OFF -DGGML_AVX512=OFF -DGGML_CPU_REPACK=OFF -DGGML_OPENMP=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TOOLS=OFF`. The build compiles llama.cpp for a portable CPU target. Disabling runtime weight repacking reduces memory use.
- Keep the common dependencies in `api/requirements.txt` aligned with `requirements.txt`. The Vercel Python builder reads a standalone list in the API directory.

## Execution and limits

The browser starts a separate POST for each queued run, then polls for progress. The server verifies the session and uses a conditional PostgreSQL update to claim a job once. A second tab can observe progress without starting a second generation. Deep research pauses for approval. Approving the plan queues the next phase. A new function instance never resets other work.

Each invocation can last up to 300 seconds. If a worker disappears mid-run, the next workspace refresh after 310 seconds marks it as timed out. Retry from the report. Keep the app open while work is queued. A job can wait until the next visit if the browser closes before dispatch.

The demo accepts files up to 4 MB to stay within Vercel's request limit. The server processes uploads, stores extracted text and vectors, and keeps supporting passages in reports. It does not use an external generation API. Public searches send query terms to the selected providers. Use the local app for confidential material.

The demo is designed for occasional interactive use. Login attempts, guest creation, uploads and new inference requests have per-minute limits using temporary hashes of the client address. Review Vercel compute usage and Neon storage before opening access to a large group.

## Verification

Run `ROS_HOSTED=1 DATABASE_URL=... .venv/bin/python -m pytest tests/test_hosted.py -q` with a disposable PostgreSQL database on localhost. The tests create workspaces and accounts, verify isolation, race two claims for a single run and exercise timeout recovery. CI runs these separately from SQLite tests.

After deploying, check that `/api/home` returns `hosted` and `ready` as true, then test a private document question and a public plan. The opt-in browser tests accept `ROS_TEST_ORIGIN` and create real records, so use synthetic files and test accounts.
