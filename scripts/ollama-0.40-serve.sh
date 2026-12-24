#!/usr/bin/env bash
# User-level Ollama v0.40.25 (qwen35 / Deixis-0.8B). System package at :11434 may be older.
set -euo pipefail
ROOT="${OLLAMA_040_ROOT:-$HOME/.local/share/ollama-v0.40.25}"
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11435}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-$HOME/.ollama/models}"
export LD_LIBRARY_PATH="$ROOT/lib/ollama${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$ROOT/bin/ollama" serve "$@"