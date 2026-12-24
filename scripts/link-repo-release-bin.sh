#!/usr/bin/env bash
# Symlink ~/.local/bin/deskdive to this repo's release binary (Linux: build with --features wayland).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROFILE="${PROFILE:-release}"
BIN="$ROOT/target/$PROFILE/deskdive"
DEST="${DESKDIVE_INSTALL_BIN:-$HOME/.local/bin/deskdive}"

if [[ ! -x "$BIN" ]]; then
  echo "missing binary: $BIN" >&2
  if [[ "$PROFILE" == release ]]; then
    echo "run: cargo build --release --features wayland" >&2
    echo "fast local HITL: cargo build --profile release-local --features wayland" >&2
  else
    echo "run: cargo build --profile $PROFILE --features wayland" >&2
  fi
  exit 1
fi

mkdir -p "$(dirname "$DEST")"
ln -sf "$BIN" "$DEST"
echo "linked $DEST -> $(readlink -f "$DEST")"
sha256sum "$BIN" "$DEST"