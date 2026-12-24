import asyncio
import base64
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from PIL import Image

from pinpoint.locate import MODEL_ID
from pinpoint.prompt import extract_query, florence_task_text
from pinpoint.serve import create_app


GROUNDING_PROMPT = (
    'Localize the UI element "Save".\n'
    'Return only JSON. For a visible match, return {"x":0,"y":0,"space":"norm1000"}.'
)


def send(app, method, path, **kwargs):
    async def perform():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(perform())


def png_url(size=(40, 30)):
    buf = BytesIO()
    Image.new("RGB", size, (200, 200, 200)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def request_body(image_url):
    return {
        "model": MODEL_ID,
        "messages": [
            {"role": "user", "content": [
                {"type": "text", "text": GROUNDING_PROMPT},
                {"type": "image_url", "image_url": {"url": image_url}},
            ]},
        ],
        "stream": False,
    }


def test_extract_query():
    assert extract_query(GROUNDING_PROMPT) == "Save"
    assert florence_task_text("Save") == "<CAPTION_TO_PHRASE_GROUNDING>Save"


def test_completions_mock_engine():
    seen = {}

    class Engine:
        def locate(self, image, query):
            seen["query"] = query
            seen["size"] = image.size
            return json.dumps({"x": 120, "y": 340, "space": "norm1000"})

        def memory(self):
            return {"backend": "mock"}

    app = create_app(Engine())
    assert send(app, "GET", "/health").json()["model"] == MODEL_ID
    resp = send(app, "POST", "/v1/chat/completions", json=request_body(png_url()))
    assert resp.status_code == 200
    content = resp.json()["choices"][0]["message"]["content"]
    assert json.loads(content) == {"x": 120, "y": 340, "space": "norm1000"}
    assert seen == {"query": "Save", "size": (40, 30)}


def test_found_false_response():
    class Engine:
        def locate(self, image, query):
            return '{"found":false}'

        def memory(self):
            return {}

    app = create_app(Engine())
    content = send(
        app, "POST", "/v1/chat/completions", json=request_body(png_url())
    ).json()["choices"][0]["message"]["content"]
    assert json.loads(content) == {"found": False}


@pytest.mark.parametrize("change", [
    {"model": "wrong"},
    {"stream": True},
    {"messages": [{"role": "user", "content": "no image"}]},
])
def test_bad_request(change):
    class Engine:
        def locate(self, *_):
            pytest.fail("should not run")

        def memory(self):
            return {}

    app = create_app(Engine())
    assert send(app, "POST", "/v1/chat/completions", json=request_body(png_url()) | change).status_code == 422


def test_locate_uses_onnx_session(monkeypatch):
    import numpy as np

    from pinpoint import locate as locate_mod

    calls = []

    class FakeSession:
        def run(self, names, feed):
            calls.append(feed.keys())
            return (
                np.array([[0.25, 0.75, 0.1, 0.1]], dtype=np.float32),
                np.array([0.9], dtype=np.float32),
                np.zeros((1, 2304), dtype=np.float32),
            )

    def tokenizer_call(text, return_tensors="np"):
        return {
            "input_ids": np.array([[1, 2, 3]]),
            "attention_mask": np.array([[1, 1, 1]]),
        }

    def image_call(images, return_tensors="np"):
        return {"pixel_values": np.zeros((1, 3, 768, 768), dtype=np.float32)}

    monkeypatch.setattr(
        locate_mod,
        "BartTokenizer",
        SimpleNamespace(from_pretrained=lambda *_a, **_k: tokenizer_call),
    )
    monkeypatch.setattr(
        locate_mod,
        "CLIPImageProcessor",
        SimpleNamespace(from_pretrained=lambda *_a, **_k: image_call),
    )
    monkeypatch.setattr(locate_mod, "resolve_onnx_path", lambda: __import__("pathlib").Path("/tmp/fake.onnx"))
    monkeypatch.setattr(
        locate_mod.ort,
        "InferenceSession",
        lambda *_a, **_k: FakeSession(),
    )

    engine = locate_mod.PinPointEngine(presence_threshold=0.5)
    out = json.loads(engine.locate(Image.new("RGB", (10, 10)), "Close"))
    assert out == {"x": 250, "y": 750, "space": "norm1000"}
    assert calls