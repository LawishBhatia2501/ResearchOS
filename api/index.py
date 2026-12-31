"""The serverless API uses Postgres and bundled, checksum-verified model files."""

import os
from pathlib import Path

os.environ["ROS_HOSTED"] = "1"
os.environ["ROS_MODELS"] = str(Path(__file__).resolve().parents[1] / "backend" / "weights")
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

from backend.app import app  # noqa: E402

__all__ = ["app"]
