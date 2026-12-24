#!/usr/bin/env python3
"""Um clique com target.query via MCP (motor PinPoint). Exige Confirm na HUD."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_LIB = Path.home() / "development/PROJECTS_OUTPLACEMENT/llms/llm-agency-logs/2026/12/20/deskdive-diagnostico/lib"
sys.path.insert(0, str(_LIB))

from deskdive_tool_log import LoggedMcpClient  # noqa: E402

BIN = os.environ.get("DESKDIVE_BIN", str(_REPO / "target/release-local/deskdive"))
CONFIG = os.environ.get("DESKDIVE_CONFIG", str(Path.home() / ".config/deskdive/deskdive.toml"))
QUERY = os.environ.get("HITL_QUERY", "Wikipédia")
MONITOR = os.environ.get("HITL_MONITOR_ID", "eDP-1")
POLL_SECS = int(os.environ.get("HITL_REVIEW_POLL_SECS", "90"))

env = os.environ.copy()
env.setdefault("DISPLAY", ":1")


def cli_resume() -> None:
    subprocess.run(
        [BIN, "--session", "x11", "--config", CONFIG, "session", "resume", "--json"],
        env=env,
        check=False,
    )


def main() -> int:
    if os.environ.get("HITL_SKIP_X11_CHROME") != "1":
        script = _REPO / "scripts" / "launch-chrome-edp1-x11.sh"
        url = os.environ.get("HITL_WIKI_URL", "https://pt.wikipedia.org/")
        if script.is_file():
            subprocess.run([str(script), url], env=env, check=False)
            time.sleep(2)
    mcp_cmd = [BIN, "mcp", "--session", "x11", "--config", CONFIG]
    dd = LoggedMcpClient("hitl-pinpoint-one-click", mcp_cmd=mcp_cmd, log_dir=_REPO / "llms/llm-agency-logs/deskdive-mcp-logs")
    dd.init_session()
    obs = dd.call_tool("desktop_observe", {"monitor_id": MONITOR, "max_size": [1200, 800]}, 120)
    envelope = obs.get("envelope") if isinstance(obs.get("envelope"), dict) else None
    body = {
        "action": {"click": {"target": {"query": QUERY}, "button": "left", "count": 1}},
    }
    if envelope:
        body["envelope"] = envelope
    out = dd.call_tool("desktop_act", body, 240)
    print(json.dumps({"query": QUERY, "result": out}, ensure_ascii=False, indent=2))
    deadline = time.time() + POLL_SECS
    while time.time() < deadline:
        st = dd.call_tool("session_status", {}, 30)
        state = st.get("state") or (st.get("session") or {}).get("state")
        if state not in ("paused", "reviewing"):
            break
        if state == "paused":
            cli_resume()
        time.sleep(0.5)
    return 0 if out.get("status") in ("executed", "applied", "ok", "verified", "reviewing") else 1


if __name__ == "__main__":
    raise SystemExit(main())