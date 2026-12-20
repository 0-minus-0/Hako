"""Hako backend: runtime."""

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
from . import config
from .config import SandboxError
from .common import *  # noqa: F401,F403
from .containers import *  # noqa: F401,F403
from .apps import *  # noqa: F401,F403
from .agents import *  # noqa: F401,F403
from .launchers import *  # noqa: F401,F403


def _spawn_detached(args):
    subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


_CLIPBOARD_LOCK = threading.Lock()


_CLIPBOARD_PENDING = set()


def _ensure_clipboard_tools_async(container):
    """Best-effort: install wl-clipboard inside older boxes once."""
    if not _valid_container(container):
        return
    with _CLIPBOARD_LOCK:
        if container in _CLIPBOARD_PENDING:
            return
        _CLIPBOARD_PENDING.add(container)

    def worker():
        try:
            rc, out, _ = _incus([
                "exec", container, "--", "bash", "-lc",
                "command -v wl-paste >/dev/null 2>&1 && echo ok",
            ], timeout=15)
            if rc == 0 and "ok" in (out or ""):
                return
            _incus([
                "exec", container, "--", "bash", "-lc",
                "HOME=/root pacman -S --noconfirm --needed wl-clipboard >/dev/null 2>&1",
            ], timeout=240)
        except Exception:  # noqa: BLE001 — clipboard helper install is best-effort
            pass
        finally:
            with _CLIPBOARD_LOCK:
                _CLIPBOARD_PENDING.discard(container)

    threading.Thread(target=worker, daemon=True).start()


def _spawn_terminal(app_id, title, argv, hold=False):
    args = [config.XDG_TERM, "--app-id=%s" % app_id]
    if title:
        args += ["--title=%s" % title]
    if hold:
        args.append("--hold")
    args += ["--"] + list(argv)
    _spawn_detached(args)


def _open_browser(url):
    if config.OMARCHY_BROWSER:
        _spawn_detached([config.OMARCHY_BROWSER, url])
    else:
        _spawn_detached([config.XDG_OPEN, url])


def _gateway_running(container):
    rc, out, _ = _incus(["exec", container, "--", "sh", "-c",
                         "pgrep -f 'openclaw-gatewa[y]' >/dev/null 2>&1 && echo yes || echo no"], timeout=20)
    return rc == 0 and "yes" in (out or "")


def _dashboard_json(container):
    rc, out, _ = _container_root(container, "openclaw dashboard --json 2>/dev/null", timeout=30)
    if rc != 0:
        return None
    text = (out or "").strip()
    if not text:
        return None
    for candidate in (text, text.splitlines()[-1]):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    start = text.find("{")
    if start >= 0:
        try:
            data = json.loads(text[start:])
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
    return None


def _ensure_gateway(container):
    if _gateway_running(container):
        return True
    _log("Starting OpenClaw gateway inside %s…" % container)
    inner = (
        "cd /workspace && setsid nohup openclaw gateway run --allow-unconfigured "
        "--bind loopback --port 18789 >/var/log/hako-gateway.log 2>&1 </dev/null &"
    )
    deadline = time.time() + 120
    last_launch = 0.0
    while time.time() < deadline:
        # OpenClaw may briefly refuse a new gateway while its offline SQLite
        # maintenance finishes after a stop; if the process exits, relaunch
        # once the maintenance window has passed instead of failing at once.
        if not _gateway_running(container) and time.time() - last_launch >= 6:
            rc, out, err = _container_root(container, inner, timeout=30)
            if rc != 0:
                raise SandboxError("failed to start gateway: %s" % (err or out).strip())
            last_launch = time.time()
        data = _dashboard_json(container)
        if data and data.get("ok"):
            return True
        time.sleep(2)
    raise SandboxError("OpenClaw gateway did not become ready — check /var/log/hako-gateway.log inside the box")


def _device_exists(container, device):
    try:
        rc, out, _ = _incus(["config", "device", "list", container], timeout=20)
    except SandboxError:
        return False
    if rc != 0:
        return False
    return device in re.split(r"[\s│|]+", out or "")


def _port_free(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _ensure_proxy(container, agent_id, guest_port):
    stored = _runtime_get(agent_id, "proxy_port")
    if _device_exists(container, config.PROXY_DEVICE) and isinstance(stored, int) and stored > 0:
        return stored
    if _device_exists(container, config.PROXY_DEVICE):
        try:
            _incus(["config", "device", "remove", container, config.PROXY_DEVICE], timeout=30)
        except SandboxError:
            pass
    host_port = guest_port if _port_free(guest_port) else 0
    if not host_port:
        for _ in range(40):
            candidate = 18800 + int(time.time()) % 500
            if _port_free(candidate):
                host_port = candidate
                break
            time.sleep(0.05)
    if not host_port:
        raise SandboxError("no free localhost port for the OpenClaw dashboard")
    rc, out, err = _incus([
        "config", "device", "add", container, config.PROXY_DEVICE, "proxy",
        "listen=tcp:127.0.0.1:%d" % host_port,
        "connect=tcp:127.0.0.1:%d" % guest_port,
    ], timeout=30)
    if rc != 0:
        raise SandboxError("failed to publish dashboard on 127.0.0.1: %s" % (err or out).strip())
    _runtime_set(agent_id, proxy_port=host_port)
    return host_port


def _rewrite_port(url, guest_port, host_port):
    if host_port == guest_port:
        return url
    return url.replace(":%d" % guest_port, ":%d" % host_port).replace(
        "%%3A%d" % guest_port, "%%3A%d" % host_port)


def _open_web(agent_id, defn):
    container = defn["container"]
    _ensure_started(container)
    _ensure_clipboard_tools_async(container)
    _ensure_gateway(container)
    guest_port = int(defn.get("gateway_port") or 18789)
    host_port = _ensure_proxy(container, agent_id, guest_port)
    data = _dashboard_json(container) or {}
    url = data.get("browserUrl") or data.get("url") or ""
    if not url:
        raise SandboxError("could not read the OpenClaw dashboard URL")
    url = _rewrite_port(url, guest_port, host_port)
    _open_browser(url)
    return {"opened": "browser", "url": url}


def _open_gui(container, command, workdir="/workspace"):
    wd = _safe_workdir(workdir, "/workspace")
    log = "/root/.hako/gui.log"
    qlog = shlex.quote(log)
    qwd = shlex.quote(wd)
    launch = _normalize_gui_command(command)
    inner = (
        "mkdir -p /root/.hako && chmod 700 /root/.hako; "
        "cd " + qwd + " 2>/dev/null || cd /workspace; "
        "printf '\\n[%s] launch\\n' \"$(date -Is)\" >> " + qlog + "; "
        "setsid nohup " + launch + " >> " + qlog + " 2>&1 </dev/null &"
    )
    rc, out, err = _container_root(container, inner, timeout=30)
    if rc != 0:
        raise SandboxError("launch failed: %s" % (err or out).strip())


def _attach_cli(agent_id):
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_box_started(defn)
    _ensure_clipboard_tools_async(container)
    if defn.get("type") == "empty":
        os.execvp(config.INCUS, [config.INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"])
        return
    if defn.get("type", "tui") == "gui":
        if defn.get("builtin") and agent_id == "openclaw":
            _open_web(agent_id, defn)
        else:
            command = defn.get("command") or ""
            if not command:
                raise SandboxError("no launch command recorded for %s" % agent_id)
            _open_gui(container, command, defn.get("workdir", ""))
        return
    command = defn.get("open_cmd") or ("cd /workspace && exec %s" % (defn.get("command") or "bash"))
    os.execvp(config.INCUS, [config.INCUS, "exec", container, "--", "bash", "-lc", command])


def _open_rpc(agent_id):
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_box_started(defn)
    _ensure_clipboard_tools_async(container)
    if defn.get("type") == "empty":
        _spawn_terminal(
            "TUI.hako.%s" % agent_id,
            "%s · Hako" % defn.get("name", agent_id),
            [config.INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"],
        )
        return {"opened": "terminal"}
    if defn.get("builtin") and agent_id == "openclaw":
        return _open_web(agent_id, defn)
    wrapper = os.path.join(config.BIN_DIR, "hako-%s" % agent_id)
    if defn.get("type", "tui") == "tui":
        if not os.path.exists(wrapper):
            _wire_agent(defn)
        _spawn_terminal("TUI.hako.%s" % agent_id, "%s · Hako" % defn.get("name", agent_id), [wrapper])
        return {"opened": "terminal"}
    command = defn.get("command") or ""
    if not command:
        if agent_id == "openclaw":
            return _open_web(agent_id, defn)
        raise SandboxError("no launch command recorded for %s" % agent_id)
    _open_gui(container, command, defn.get("workdir", ""))
    return {"opened": "gui"}


def _terminal_finish_script(agent_id):
    return (
        'echo; read -r -p "Press Enter to close this window…" _ || true; '
        'omarchy-shell shell summon %s "{}" >/dev/null 2>&1 || true'
    ) % shlex.quote(config.PLUGIN_ID)


def _setup_script(agent_id, defn):
    container = defn["container"]
    name = _clean_meta(defn.get("name", agent_id), 60)
    setup_cmd = defn.get("setup_cmd") or ""
    if not setup_cmd:
        raise SandboxError("%s has no setup wizard" % name)
    if agent_id == "openclaw":
        # OpenClaw's classic wizard writes its config but can stay alive on an
        # open socket; watch for the fresh config, mark setup done, and stop it.
        watch = (
            "incus exec {c} -- bash -lc 'touch /tmp/hako-setup-start'\n"
            "incus exec -t {c} -- bash -lc {setup} <&0 &\n"
            "wpid=$!\n"
            "while kill -0 $wpid 2>/dev/null; do\n"
            "  sleep 2\n"
            "  if incus exec {c} -- sh -c '[ /root/.openclaw/openclaw.json -nt /tmp/hako-setup-start ]' 2>/dev/null; then\n"
            "    echo; echo '  OpenClaw is set up.'\n"
            "    incus exec {c} -- bash -lc 'mkdir -p /root/.hako && touch {marker}'\n"
            "    sleep 2; kill $wpid 2>/dev/null || true\n"
            "    incus exec {c} -- bash -lc \"pkill -f 'openclaw onboar[d]' || true\" 2>/dev/null || true\n"
            "    break\n"
            "  fi\n"
            "done\n"
            "wait $wpid 2>/dev/null || true\n"
        ).format(c=shlex.quote(container), setup=shlex.quote(setup_cmd), marker=config.SETUP_MARKER)
    else:
        watch = (
            "incus exec -t {c} -- bash -lc {setup} || true\n"
            "incus exec {c} -- bash -lc 'mkdir -p /root/.hako && touch {marker}'\n"
        ).format(c=shlex.quote(container), setup=shlex.quote(setup_cmd), marker=config.SETUP_MARKER)
    return (
        "printf '\\n\\033[1;36m  ▣ Hako · {name} setup\\033[0m\\n"
        "  Runs inside {container} — your host stays untouched.\\n\\n'\n"
        "{watch}"
        "{finish}"
    ).format(name=name, container=container, watch=watch, finish=_terminal_finish_script(agent_id))


def _spawn_setup_terminal(agent_id, defn):
    name = _clean_meta(defn.get("name", agent_id), 60)
    title = "%s setup · Hako" % name
    script = _setup_script(agent_id, defn)
    _spawn_terminal("TUI.hako.setup", title, ["bash", "-c", script])


__all__ = ['_spawn_detached', '_CLIPBOARD_LOCK', '_CLIPBOARD_PENDING', '_ensure_clipboard_tools_async', '_spawn_terminal', '_open_browser', '_gateway_running', '_dashboard_json', '_ensure_gateway', '_device_exists', '_port_free', '_ensure_proxy', '_rewrite_port', '_open_web', '_open_gui', '_attach_cli', '_open_rpc', '_terminal_finish_script', '_setup_script', '_spawn_setup_terminal']
