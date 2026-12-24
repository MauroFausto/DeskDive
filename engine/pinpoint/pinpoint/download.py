"""Download PinPoint ONNX weights on demand."""

from __future__ import annotations

import os
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO = "mistyeye2088/PinPoint-175M"
ONNX_FILE = "v2/pinpoint_175m_v2_int8.onnx"
DEFAULT_CACHE = Path.home() / ".cache" / "deskdive" / "pinpoint" / "hf"


def cache_dir() -> Path:
    raw = os.environ.get("PINPOINT_CACHE", "")
    return Path(raw) if raw else DEFAULT_CACHE


def resolve_onnx_path() -> Path:
    override = os.environ.get("PINPOINT_ONNX", "").strip()
    if override:
        path = Path(override)
        if not path.is_file():
            raise FileNotFoundError(f"PINPOINT_ONNX is not a file: {path}")
        return path
    downloaded = hf_hub_download(
        repo_id=REPO,
        filename=ONNX_FILE,
        cache_dir=str(cache_dir()),
    )
    return Path(downloaded)