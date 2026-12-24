"""ONNX inference for PinPoint-175M v2 INT8."""

from __future__ import annotations

import json
import os
from threading import Lock

import numpy as np
import onnxruntime as ort
from PIL import Image
from transformers import BartTokenizer, CLIPImageProcessor

from pinpoint.download import resolve_onnx_path
from pinpoint.prompt import florence_task_text

FLORENCE_ID = "microsoft/Florence-2-base"
MODEL_ID = "pinpoint-175m"


class PinPointEngine:
    def __init__(self, presence_threshold: float | None = None):
        self._presence_threshold = presence_threshold
        self._lock = Lock()
        self._session: ort.InferenceSession | None = None
        self._tokenizer: BartTokenizer | None = None
        self._image_processor: CLIPImageProcessor | None = None

    @property
    def presence_threshold(self) -> float:
        if self._presence_threshold is not None:
            return self._presence_threshold
        raw = os.environ.get("PINPOINT_PRESENCE_THRESHOLD", "0.5")
        return float(raw)

    def _ensure_loaded(self) -> None:
        if self._session is not None:
            return
        path = resolve_onnx_path()
        self._tokenizer = BartTokenizer.from_pretrained(FLORENCE_ID)
        self._image_processor = CLIPImageProcessor.from_pretrained(FLORENCE_ID)
        self._session = ort.InferenceSession(
            str(path),
            providers=["CPUExecutionProvider"],
        )

    def locate(self, image: Image.Image, query: str) -> str:
        with self._lock:
            self._ensure_loaded()
            assert self._session and self._tokenizer and self._image_processor

            text = florence_task_text(query)
            tokens = self._tokenizer(text, return_tensors="np")
            pixel_values = self._image_processor(
                images=image.convert("RGB"),
                return_tensors="np",
            )["pixel_values"].astype(np.float32)
            feed = {
                "pixel_values": pixel_values,
                "input_ids": tokens["input_ids"].astype(np.int64),
                "attention_mask": tokens["attention_mask"].astype(np.int64),
            }
            bbox, presence_prob, _spatial = self._session.run(
                ["bbox", "presence_prob", "spatial_logits"],
                feed,
            )
        presence = float(np.asarray(presence_prob).reshape(-1)[0])
        if presence < self.presence_threshold:
            return json.dumps({"found": False}, separators=(",", ":"))

        box = np.asarray(bbox, dtype=np.float64).reshape(-1)
        if box.size < 2:
            return json.dumps({"found": False}, separators=(",", ":"))
        cx, cy = float(box[0]), float(box[1])
        x = int(round(max(0.0, min(1.0, cx)) * 1000))
        y = int(round(max(0.0, min(1.0, cy)) * 1000))
        return json.dumps(
            {"x": x, "y": y, "space": "norm1000"},
            separators=(",", ":"),
        )

    def memory(self) -> dict:
        self._ensure_loaded()
        return {
            "backend": "onnxruntime",
            "device": "cpu",
            "onnx": str(resolve_onnx_path()),
            "presence_threshold": self.presence_threshold,
        }