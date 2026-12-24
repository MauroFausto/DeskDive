#!/usr/bin/env bash
# Follow DeskDive logs during HITL (daemon + MCP proxy + JSONL tool trace).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN_LOG="${DESKDIVE_RUN_LOG:-$HOME/.config/deskdive/run/daemon.log}"
MCP_LOG_DIR="${DESKDIVE_MCP_LOG_DIR:-$ROOT/llms/llm-agency-logs/deskdive-mcp-logs}"
PROXY_LOG_DIR="${DESKDIVE_MCP_PROXY_LOG_DIR:-$HOME/development/PROJECTS_OUTPLACEMENT/llms/llm-agency-logs/2026/12/20/deskdive-diagnostico/logs}"
PROXY_STDERR="${PROXY_LOG_DIR}/deskdive-mcp-proxy.stderr.log"
PROXY_TRACE="${PROXY_LOG_DIR}/deskdive-mcp-proxy-trace.log"
MCP_JSONL="${MCP_LOG_DIR}/deskdive-mcp-tools-latest.jsonl"
TELEMETRY="${HOME}/.config/deskdive/telemetry"

mkdir -p "$(dirname "$RUN_LOG")" "$MCP_LOG_DIR" "$(dirname "$PROXY_STDERR")"
touch "$RUN_LOG" "$PROXY_STDERR"
[[ -f "$MCP_JSONL" ]] || touch "${MCP_LOG_DIR}/deskdive-mcp-tools-$(date +%F).jsonl" && \
  ln -sf "deskdive-mcp-tools-$(date +%F).jsonl" "${MCP_LOG_DIR}/deskdive-mcp-tools-latest.jsonl" 2>/dev/null || true

echo "=== DeskDive HITL log follow ==="
echo "daemon:    $RUN_LOG"
echo "mcp stderr:$PROXY_STDERR"
echo "mcp trace: $PROXY_TRACE"
echo "mcp jsonl: $MCP_JSONL"
echo "telemetry: $TELEMETRY (if present)"
echo "RUST_LOG for new processes: ${RUST_LOG:-deskdive=trace}"
echo "Ctrl+C to stop tail only (daemon keeps running)"
echo

tail_follow() {
  local tag="$1" path="$2"
  if [[ -f "$path" ]]; then
    tail -F -n 0 "$path" 2>/dev/null | sed -u "s/^/[$tag] /" &
  else
  echo "[$tag] (waiting for $path)" >&2
    until [[ -f "$path" ]]; do sleep 0.5; done
    tail -F -n 0 "$path" 2>/dev/null | sed -u "s/^/[$tag] /" &
  fi
}

tail_follow DAEMON "$RUN_LOG"
tail_follow MCP-STDERR "$PROXY_STDERR"
tail_follow MCP-TRACE "$PROXY_TRACE"
tail_follow MCP-JSONL "$MCP_JSONL"
if [[ -d "$TELEMETRY" ]]; then
  find "$TELEMETRY" -type f -name '*.jsonl' 2>/dev/null | head -5 | while read -r t; do
    tail_follow "TEL-$(basename "$t")" "$t"
  done
fi

wait