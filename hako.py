#!/usr/bin/env python3
"""hako backend — stdlib-only JSON-RPC bridge over stdio.

Hako gives every AI agent or app its own full Arch Linux machine inside an
Incus system container:

    hako-hermes         Hermes Agent (Nous Research)
    hako-openclaw       OpenClaw gateway + Control UI
    hako-custom-<pkg>   any Arch / Omarchy package you add
    hako-empty-<name>   a named empty workbench box (git, Node, Python, ...)

The app is root *inside* its box and the host home is sealed; only an
explicit workspace folder (``~/Agents/<agent>`` -> ``/workspace``, with a
``/root/workspace`` convenience link) is shared.
Each box is created from profiles ``default`` + ``hako-agent`` (Arch + Omarchy
repo, systemd; desktop/audio/GPU access is opt-in per box), may carry per-box
local Incus resource overrides, and can be checkpointed/restored with Incus
snapshots.

Wire protocol: newline-delimited JSON on stdin/stdout.

    request : {"id": <str>, "method": "<name>", "params": {…}}
    response: {"id": <str>, "result": <json>}
              {"id": <str>, "error": {"message": "…"}}

No third-party Python. Only subprocess + the standard library.
The implementation is split into ``hako_core/`` modules; this file is the
thin CLI/RPC entrypoint and re-exports the backend helpers for compatibility.
"""

import hashlib
import html
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from hako_core import (
    agents,
    apps,
    common,
    config,
    containers,
    icons,
    installs,
    launchers,
    profiles,
    rpc,
    runtime,
)
from hako_core.config import SandboxError

_MODULES = (config, common, profiles, containers, icons, apps, agents,
            launchers, installs, runtime, rpc)
for _module in _MODULES:
    for _name in getattr(_module, "__all__", []):
        globals()[_name] = getattr(_module, _name)

_METHODS = rpc._METHODS


def _handle(req):
    if not isinstance(req, dict):
        return {"id": None, "error": {"message": "request must be an object"}}
    rid = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}
    if not isinstance(params, dict):
        return {"id": rid, "error": {"message": "params must be an object"}}
    fn = _METHODS.get(method)
    if fn is None:
        return {"id": rid, "error": {"message": "unknown method: %s" % method}}
    try:
        return {"id": rid, "result": fn(params)}
    except SandboxError as exc:
        return {"id": rid, "error": {"message": str(exc)}}
    except Exception as exc:  # noqa: BLE001 — keep the bridge alive
        return {"id": rid, "error": {"message": "%s: %s" % (type(exc).__name__, exc)}}


def _main_cli(argv):
    """Standalone helper invoked by host launchers (no bridge process)."""
    try:
        if len(argv) >= 3 and argv[1] == "--attach":
            runtime._attach_cli(argv[2])
            return 0
        if len(argv) >= 3 and argv[1] == "--open":
            result = runtime._open_rpc(argv[2])
            if result.get("opened") == "browser" and result.get("url"):
                return 0
            return 0
        print("usage: hako.py [--attach <agent> | --open <agent>]", file=sys.stderr)
        return 2
    except SandboxError as exc:
        print("hako: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print("hako: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1


def main():
    if len(sys.argv) > 1:
        sys.exit(_main_cli(sys.argv))
    common._ensure_state_dirs()
    pool = ThreadPoolExecutor(max_workers=6)
    write_lock = threading.Lock()
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except ValueError:
            continue

        def respond(req=req):
            resp = _handle(req)
            line = json.dumps(resp) + "\n"
            with write_lock:
                sys.stdout.write(line)
                sys.stdout.flush()

        pool.submit(respond)


if __name__ == "__main__":
    main()
