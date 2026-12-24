# PinPoint-175M shim (DeskDive `openai-grounding`)

CPU ONNX worker for [mistyeye2088/PinPoint-175M](https://huggingface.co/mistyeye2088/PinPoint-175M) v2 INT8.

## Contract

- `GET /health`
- `POST /v1/chat/completions` (non-streaming), model id `pinpoint-175m`
- Input: DeskDive grounding prompt + inline PNG (`data:image/png;base64,...`)
- Output JSON in assistant `content`: `{"x":…,"y":…,"space":"norm1000"}` or `{"found":false}`

## Preprocess (Florence-2-base)

| Tensor | Shape | Notes |
|--------|-------|--------|
| `pixel_values` | `[1,3,768,768]` | `CLIPImageProcessor` from `microsoft/Florence-2-base` |
| `input_ids` / `attention_mask` | `[1,seq]` | `BartTokenizer`, text `<CAPTION_TO_PHRASE_GROUNDING>{query}` |

| Output | Use |
|--------|-----|
| `bbox[0:2]` | Center `(cx,cy)` in 0–1 → `norm1000` |
| `presence_prob` | Refusal if below threshold (default `0.5`, env `PINPOINT_PRESENCE_THRESHOLD`) |

Weights: `v2/pinpoint_175m_v2_int8.onnx` (~179 MB), cached under `~/.cache/deskdive/pinpoint/hf` or `PINPOINT_ONNX`.

## Run

```sh
./run.sh
```

DeskDive provider:

```toml
[providers.pinpoint]
kind = "openai-grounding"
endpoint = "http://127.0.0.1:8001/v1"
model = "pinpoint-175m"
```

## Tests

```sh
cd engine/pinpoint && PYTHONPATH=. .venv/bin/pytest -q test_serve.py
```