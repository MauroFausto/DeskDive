"""DeskDive openai-grounding shim for PinPoint-175M (ONNX CPU)."""

from __future__ import annotations

import argparse
import logging
from time import perf_counter_ns

import uvicorn
from fastapi import FastAPI, HTTPException

from pinpoint.locate import MODEL_ID, PinPointEngine
from pinpoint.messages import conversation, latest_user_text
from pinpoint.prompt import extract_query


def create_app(engine: PinPointEngine) -> FastAPI:
    app = FastAPI(title="DeskDive PinPoint")

    @app.get("/health")
    def health():
        return {"model": MODEL_ID, **engine.memory()}

    @app.post("/v1/chat/completions")
    def complete(request: dict):
        model = request.get("model", MODEL_ID)
        if model != MODEL_ID or request.get("stream", False):
            raise HTTPException(422, "Expected pinpoint-175m and a non-streaming request")
        start = perf_counter_ns()
        try:
            messages = conversation(request["messages"])
            prompt = latest_user_text(messages)
            query = extract_query(prompt)
            image = next(
                part["image"]
                for message in reversed(messages)
                if message["role"] == "user"
                for part in message["content"]
                if part["type"] == "image"
            )
        except (KeyError, TypeError, ValueError, OSError) as exc:
            raise HTTPException(422, "Expected grounding chat with inline PNG") from exc

        answer = engine.locate(image, query)
        elapsed = (perf_counter_ns() - start) / 1_000_000
        return {
            "model": MODEL_ID,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}}],
            "usage": {"latency_ms": elapsed},
        }

    return app


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1"])
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--presence-threshold", type=float, default=None)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    engine = PinPointEngine(presence_threshold=args.presence_threshold)
    app = create_app(engine)
    uvicorn.run(app, host=args.host, port=args.port, ws="none")


if __name__ == "__main__":
    main()