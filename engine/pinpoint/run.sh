#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi
# Optional CPU torch is not required; preprocessing uses numpy via transformers.
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PINPOINT_ONNX="${PINPOINT_ONNX:-}"
exec .venv/bin/python -m pinpoint.serve --host 127.0.0.1 --port "${PINPOINT_PORT:-8001}" "$@"