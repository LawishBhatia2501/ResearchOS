"""Install dependencies into an isolated environment and verify local ML assets."""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = Path(os.getenv("ROS_MODELS", ROOT / ".models"))
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
FILES = {
    "model.gguf": (
        "Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    "encoder.onnx": (
        "Xenova/all-MiniLM-L6-v2",
        "onnx/model_quantized.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
    "tokenizer.json": (
        "Xenova/all-MiniLM-L6-v2",
        "tokenizer.json",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
    "rerank-model_quantized.onnx": (
        "Xenova/ms-marco-MiniLM-L-6-v2",
        "onnx/model_quantized.onnx",
        "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe",
    ),
    "rerank-tokenizer.json": (
        "Xenova/ms-marco-MiniLM-L-6-v2",
        "tokenizer.json",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    "nli-model_quantized.onnx": (
        "Xenova/nli-deberta-v3-xsmall",
        "onnx/model_quantized.onnx",
        "3fac2500c45c75af42c7711de0d1b93d59577456100208be0dc1f9e8811946b6",
    ),
    "nli-tokenizer.json": (
        "Xenova/nli-deberta-v3-xsmall",
        "tokenizer.json",
        "a86f883318afa11c8c10466f1bf4efaeb6ded28a52cbe57217a8fa0d0a2a87df",
    ),
}


def valid(path, sha):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest() == sha


def weights():
    WEIGHTS.mkdir(exist_ok=True, parents=True)
    for name, (model, artifact, sha) in FILES.items():
        dest = WEIGHTS / name
        if not valid(dest, sha):
            part = dest.with_suffix(".partial")
            for attempt in range(3):
                try:
                    print("Downloading", name, flush=True)
                    url = f"https://huggingface.co/{model}/resolve/main/{artifact}"
                    with urllib.request.urlopen(url, timeout=90) as res, part.open("wb") as out:
                        shutil.copyfileobj(res, out, 1024 * 1024)
                    if not valid(part, sha):
                        raise ValueError("Checksum mismatch for " + name)
                    part.replace(dest)
                    break
                except OSError:
                    if attempt == 2:
                        raise
                    time.sleep(4)
                finally:
                    part.unlink(missing_ok=True)
        print("Verified", name, flush=True)


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def install(dev):
    if not PY.exists():
        venv.create(VENV, with_pip=True)
    pip = [PY, "-m", "pip", "install", "--disable-pip-version-check"]
    run(*pip, "-r", "requirements-dev.txt" if dev else "requirements.txt")
    if sys.version_info[:2] == (3, 12) and sys.platform == "win32":
        run(
            *pip,
            "https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.19/llama_cpp_python-0.3.19-cp312-cp312-win_amd64.whl#sha256=1843b30d90e35296dbd9bd0b2b753b42f0fafa6aec6d2b1c0fff352f801bc89b",
        )
    elif (
        sys.version_info[:2] == (3, 12)
        and platform.system() == "Darwin"
        and platform.machine() == "arm64"
    ):
        run(
            *pip,
            "https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.19/llama_cpp_python-0.3.19-cp312-cp312-macosx_11_0_arm64.whl#sha256=c997d898bee28999c0f885f9a8eae31c3a2e28cd98c94873cf47e92468463c2a",
        )
    else:
        if shutil.which("gcc") and sys.platform.startswith("linux"):
            os.environ.setdefault("CC", "gcc")
            os.environ.setdefault("CXX", "g++")
        os.environ.setdefault("CMAKE_BUILD_PARALLEL_LEVEL", "3")
        os.environ.setdefault(
            "CMAKE_ARGS", "-DGGML_NATIVE=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_TOOLS=OFF"
        )
        run(*pip, "llama-cpp-python==0.3.16")
    run(PY, "-c", "import llama_cpp,backend.app")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dev", action="store_true")
    p.add_argument("--models-only", action="store_true")
    p.add_argument("--build", action="store_true")
    args = p.parse_args()
    if not args.models_only:
        install(args.dev)
        if args.build or not (ROOT / "out/index.html").exists():
            npm = shutil.which("npm")
            if not npm:
                sys.exit("Install Node.js 22 or newer for the frontend build.")
            run(npm, "ci")
            run(npm, "run", "build")
    weights()
    if not args.models_only:
        (VENV / "researchos-ready").write_text("1")
