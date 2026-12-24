"""Parse OpenAI-style chat messages with inline PNG screenshots."""

import base64
from io import BytesIO

from PIL import Image


def decode_png(url: str) -> Image.Image:
    prefix = "data:image/png;base64,"
    if not isinstance(url, str) or not url.startswith(prefix):
        raise ValueError("Expected an inline PNG")
    raw = base64.b64decode(url[len(prefix) :], validate=True)
    with Image.open(BytesIO(raw), formats=["PNG"]) as image:
        if image.width * image.height > 8192 * 4320:
            raise ValueError("Image too large")
        return image.convert("RGB")


def conversation(messages: list) -> list:
    result = []
    has_image = False
    for message in messages:
        role = message["role"]
        if role not in ("system", "user", "assistant"):
            raise ValueError("Invalid role")
        parts = message["content"]
        if isinstance(parts, str):
            parts = [{"type": "text", "text": parts}]
        content = []
        for part in parts:
            if part["type"] == "text" and isinstance(part["text"], str):
                content.append({"type": "text", "text": part["text"]})
            elif part["type"] == "image_url":
                image = decode_png(part["image_url"]["url"])
                content.append({"type": "image", "image": image})
                has_image = True
            else:
                raise ValueError("Invalid message content")
        result.append({"role": role, "content": content})
    if not has_image:
        raise ValueError("Missing screenshot")
    return result


def latest_user_text(messages: list) -> str:
    for message in reversed(messages):
        if message["role"] != "user":
            continue
        parts = message["content"]
        if isinstance(parts, str):
            return parts
        return "\n".join(part["text"] for part in parts if part["type"] == "text")
    return ""