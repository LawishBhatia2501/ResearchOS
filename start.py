"""Start ResearchOS locally. Keep one web process for the embedded research worker."""

import argparse
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    if not Path("out/index.html").exists() and not os.getenv("ROS_DB"):
        sys.exit("Run npm ci and npm run build first.")
    os.environ.update(
        OMP_NUM_THREADS="2",
        OMP_WAIT_POLICY="PASSIVE",
        OPENBLAS_NUM_THREADS="1",
        TOKENIZERS_PARALLELISM="false",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    import uvicorn

    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8090)
    p.add_argument("--host", default="127.0.0.1")
    args = p.parse_args()
    uvicorn.run("backend.app:app", host=args.host, port=args.port, access_log=False)
