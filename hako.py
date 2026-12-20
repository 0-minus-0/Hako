#!/usr/bin/env python3
"""hako backend — stdlib-only JSON-RPC bridge over stdio.

Hako gives every AI agent its own full Arch Linux machine inside an Incus
system container:

    hako-hermes         Hermes Agent (Nous Research)
    hako-openclaw       OpenClaw gateway + Control UI
    hako-custom-<pkg>   any Arch / Omarchy package you add
    hako-empty-<name>   a named empty workbench box (git, Node, Python, ...)

The agent is root *inside* its box and the host home is sealed; only an
explicit workspace folder (``~/Agents/<agent>`` -> ``/workspace``) is shared.
Each box is created from the ``hako-agent`` profile (Arch + Omarchy repo,
systemd, Wayland/X11/Pulse proxies) and can be checkpointed/restored with
Incus snapshots.

Wire protocol: newline-delimited JSON on stdin/stdout.

    request : {"id": <str>, "method": "<name>", "params": {…}}
    response: {"id": <str>, "result": <json>}
              {"id": <str>, "error": {"message": "…"}}

No third-party Python. Only subprocess + the standard library.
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

# ---------------------------------------------------------------- constants

PLUGIN_ID = "io.github.0-minus-0.hako"
PREFIX = os.environ.get("HAKO_PREFIX", "hako-")
PROFILE = os.environ.get("HAKO_PROFILE", "hako-agent")
IMAGE = os.environ.get("HAKO_IMAGE", "images:archlinux/cloud")
PROXY_DEVICE = "hako-ui"
WORKSPACE_DEVICE = "workspace"
SETUP_MARKER = "/root/.hako/setup-done"

HOME = os.path.expanduser("~")
APPS_DIR = os.path.join(HOME, ".local/share/applications")
BIN_DIR = os.path.join(HOME, ".local/bin")
ICON_DIR = os.path.join(HOME, ".local/share/icons/hako")
STATE_DIR = os.environ.get("HAKO_STATE_DIR", os.path.join(HOME, ".local/state/hako"))
AGENTS_ROOT = os.environ.get("HAKO_AGENTS_ROOT", os.path.join(HOME, "Agents"))
CUSTOM_DIR = os.path.join(STATE_DIR, "custom")
META_DIR = os.path.join(STATE_DIR, "meta")
RUNTIME_DIR = os.path.join(STATE_DIR, "runtime")
ICONS_DIR = os.path.join(STATE_DIR, "icons")
ICON_OVERRIDE_DIR = os.path.join(ICONS_DIR, "overrides")
BASELINE_DIR = os.path.join(STATE_DIR, "baseline")
LOG = os.path.join(STATE_DIR, "install.log")
FULL_LOG = os.path.join(STATE_DIR, "install.full.log")
PROFILE_HASH_FILE = os.path.join(STATE_DIR, "profile.sha256")
ICON_VERSION_FILE = os.path.join(STATE_DIR, "icons.version")
SETTINGS_FILE = os.path.join(STATE_DIR, "settings.json")
ICON_VERSION = "4"

DEFAULT_SETTINGS = {
    "memory_mib": 4096,
    "cpu_cores": 0,        # 0 = unlimited
    "max_processes": 0,    # 0 = unlimited
    "swap": True,
    "autostart": False,
}

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_TEMPLATE = os.path.join(PLUGIN_DIR, "profile", "hako-agent.yaml")
ASSETS_DIR = os.path.join(PLUGIN_DIR, "assets")
BADGE = os.path.join(ASSETS_DIR, "badge.png")

INCUS = shutil.which("incus") or "/usr/bin/incus"
PACMAN = shutil.which("pacman") or "/usr/bin/pacman"
MAGICK = shutil.which("magick") or "/usr/bin/magick"
RSVG = shutil.which("rsvg-convert") or "/usr/bin/rsvg-convert"
UPD_DB = shutil.which("update-desktop-database") or "/usr/bin/update-desktop-database"
XDG_TERM = shutil.which("xdg-terminal-exec") or "/usr/bin/xdg-terminal-exec"
OMARCHY_FILE_SELECT = shutil.which("omarchy-file-select") or "/usr/share/omarchy/bin/omarchy-file-select"
OMARCHY_BROWSER = shutil.which("omarchy-launch-browser") or ""
XDG_OPEN = shutil.which("xdg-open") or "/usr/bin/xdg-open"
SETFACL = shutil.which("setfacl") or ""

REQUIRED_HOST_TOOLS = ["incus", "pacman", "magick", "rsvg-convert", "xdg-terminal-exec", "update-desktop-database"]

# Base toolchain installed into the agentless Empty box (in addition to the
# packages every box already gets from the profile's cloud-init).
EMPTY_BOX_PACKAGES = [
    "base-devel", "git", "nodejs", "npm", "python", "python-pip",
    "yay", "openssh", "ripgrep", "wl-clipboard",
]

ICON_SOURCE_EXTS = ("png", "svg", "jpg", "jpeg", "webp")
MAX_ICON_SOURCE_BYTES = 4 * 1024 * 1024
MAX_ICON_OUTPUT_BYTES = 2 * 1024 * 1024
INFO_MAX_NAME = 60
INFO_MAX_TAGLINE = 140
INFO_MAX_DESCRIPTION = 800
INFO_MAX_COMMAND = 200

# Built-in agent catalogue. Custom agents are stored in STATE_DIR/custom.
CATALOG = {
    "hermes": {
        "name": "Hermes",
        "vendor": "Nous Research",
        "tagline": "The self-improving agent that grows with you.",
        "description": "Hermes Agent in its own Arch machine: TUI chat, memory, "
                       "skills, cron and its messaging gateway. Run the setup "
                       "wizard once — keys and memory stay inside the box.",
        "type": "tui",
        "icon": os.path.join(ASSETS_DIR, "agents", "hermes.png"),
        "icon_name": "hermes-desktop",
        "widget": "hermes",
        "gateway_port": 0,
        "setup_cmd": "cd /workspace && hermes setup",
        "open_cmd": "cd /workspace && exec hermes",
        "packages": ["hermes-desktop"],
        "host_config": ".hermes",
        "host_config_check": ".hermes/config.yaml",
    },
    "openclaw": {
        "name": "OpenClaw",
        "vendor": "OpenClaw Foundation",
        "tagline": "Your AI assistant on your own hardware, in every chat app.",
        "description": "The OpenClaw gateway and Control UI in its own Arch "
                       "machine. Chat from the browser dashboard or connect "
                       "Telegram, Discord, Signal, WhatsApp and more. Published "
                       "on 127.0.0.1 only.",
        "type": "gui",
        "icon": os.path.join(ASSETS_DIR, "agents", "openclaw.png"),
        "icon_name": "openclaw",
        "widget": "openclaw",
        "gateway_port": 18789,
        "setup_cmd": "cd /workspace && openclaw onboard --flow quickstart --skip-daemon --skip-ui",
        "open_cmd": "",
        "packages": ["openclaw"],
        "host_config": ".openclaw",
        "host_config_check": ".openclaw/openclaw.json",
    },
}

# ---------------------------------------------------------------- plumbing


class SandboxError(Exception):
    pass


def _run(args, timeout=120, input_text=None, binary=False, env=None):
    try:
        kwargs = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        if input_text is None:
            kwargs["stdin"] = subprocess.DEVNULL
        else:
            kwargs["input"] = input_text.encode("utf-8") if isinstance(input_text, str) else input_text
        if env is not None:
            kwargs["env"] = env
        p = subprocess.run(args, **kwargs)
    except FileNotFoundError as exc:
        raise SandboxError("command not found: %s" % args[0]) from exc
    except subprocess.TimeoutExpired:
        raise SandboxError("timeout after %ss: %s" % (timeout, " ".join(str(a) for a in args[:3])))
    out = p.stdout if binary else p.stdout.decode("utf-8", "replace")
    err = b"" if binary else p.stderr.decode("utf-8", "replace")
    return p.returncode, out, err


def _incus(args, timeout=120, input_text=None, binary=False):
    return _run([INCUS] + args, timeout=timeout, input_text=input_text, binary=binary)


def _container_root(container, command, timeout=300):
    """Run a shell command as root inside a box (login shell so /etc/profile applies)."""
    return _incus(["exec", container, "--", "bash", "-lc", command], timeout=timeout)


def _ensure_state_dirs():
    for d in (STATE_DIR, CUSTOM_DIR, META_DIR, RUNTIME_DIR, ICONS_DIR, ICON_OVERRIDE_DIR, BASELINE_DIR, AGENTS_ROOT):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass
    try:
        os.chmod(STATE_DIR, 0o700)
    except OSError:
        pass


def _write_private(path, text, mode=0o600):
    _ensure_state_dirs()
    tmp = path + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass
    os.replace(tmp, path)


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _runtime_get(agent_id, key, default=None):
    data = _read_json(os.path.join(RUNTIME_DIR, "%s.json" % agent_id), {}) or {}
    return data.get(key, default)


def _runtime_set(agent_id, **kw):
    path = os.path.join(RUNTIME_DIR, "%s.json" % agent_id)
    data = _read_json(path, {}) or {}
    data.update(kw)
    _write_private(path, json.dumps(data, indent=2))


# ---------------------------------------------------------------- validation

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,48}$")
_PKG_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@_+.-]{0,79}$")
_SNAP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")
_CONTAINER_RE = re.compile(r"^hako-[a-z0-9][a-z0-9._-]{0,48}$")
_SEARCH_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@_+.-]{1,39}$")
_EMPTY_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$")
_ICON_NAME_RE = re.compile(r"^[A-Za-z0-9_@+.-]{1,80}$")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _valid_id(value):
    return isinstance(value, str) and bool(_ID_RE.match(value)) and ".." not in value


def _valid_pkg(value):
    return isinstance(value, str) and bool(_PKG_RE.match(value))


def _valid_snapshot(value):
    return isinstance(value, str) and bool(_SNAP_RE.match(value)) and ".." not in value


def _valid_search(value):
    return isinstance(value, str) and bool(_SEARCH_RE.match(value)) and ".." not in value


def _valid_empty_name(value):
    if not isinstance(value, str):
        return False
    name = value.strip()
    return bool(name) and ".." not in name and bool(_EMPTY_NAME_RE.match(name))


def _valid_container(name):
    return isinstance(name, str) and bool(_CONTAINER_RE.match(name)) and ".." not in name


def _slug_for(value):
    return re.sub(r"[^a-z0-9._-]+", "-", str(value).lower()).strip("-")[:40] or "agent"


def _clean_meta(value, limit=200):
    text = str(value or "").replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = "".join(ch for ch in text if ord(ch) >= 32 and ord(ch) != 127)
    return text.strip()[:limit]


# ---------------------------------------------------------------- profile


def _detect_wayland(runtime_dir):
    try:
        entries = [n for n in os.listdir(runtime_dir) if n.startswith("wayland-") and not n.endswith(".lock")]
        if entries:
            entries.sort(key=lambda n: os.path.getmtime(os.path.join(runtime_dir, n)), reverse=True)
            return entries[0]
    except OSError:
        pass
    return "wayland-1"


def _host_resources():
    cpus = os.cpu_count() or 1
    mem_bytes = 0
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        mem_bytes = int(parts[1]) * 1024
                    break
    except (OSError, ValueError):
        pass
    if mem_bytes <= 0:
        try:
            mem_bytes = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        except (AttributeError, OSError, ValueError):
            mem_bytes = 8 * 1024 * 1024 * 1024
    mib = max(512, int(mem_bytes // (1024 * 1024)))
    return {"cpus": int(max(1, cpus)), "memory_bytes": int(mem_bytes), "memory_mib": mib}


def _parse_int_setting(value, label):
    if isinstance(value, bool):
        raise SandboxError("%s must be a whole number" % label)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.match(r"^[0-9]+$", value.strip()):
        return int(value.strip())
    raise SandboxError("%s must be a whole number" % label)


def _parse_bool_setting(value, label):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "on", "yes", "1"):
            return True
        if low in ("false", "off", "no", "0"):
            return False
    raise SandboxError("%s must be on or off" % label)


def _validate_settings(params, base=None):
    if base is None:
        base = _load_settings()
    if not isinstance(base, dict):
        base = dict(DEFAULT_SETTINGS)
    if not isinstance(params, dict):
        params = {}
    out = {}
    for key, default in DEFAULT_SETTINGS.items():
        out[key] = base.get(key, default)
    for key in ("memory_mib", "cpu_cores", "max_processes"):
        if key in params:
            out[key] = _parse_int_setting(params[key], key.replace("_", " "))
    for key in ("swap", "autostart"):
        if key in params:
            out[key] = _parse_bool_setting(params[key], key)
    host = _host_resources()
    if out["memory_mib"] < 512 or out["memory_mib"] > host["memory_mib"]:
        raise SandboxError("RAM limit must be between 512 and %d MiB" % host["memory_mib"])
    if out["cpu_cores"] < 0 or out["cpu_cores"] > host["cpus"]:
        raise SandboxError("CPU cores must be 0 (unlimited) or between 1 and %d" % host["cpus"])
    if out["max_processes"] != 0 and not (64 <= out["max_processes"] <= 65536):
        raise SandboxError("Max processes must be 0 (unlimited) or between 64 and 65536")
    return {
        "memory_mib": int(out["memory_mib"]),
        "cpu_cores": int(out["cpu_cores"]),
        "max_processes": int(out["max_processes"]),
        "swap": bool(out["swap"]),
        "autostart": bool(out["autostart"]),
    }


def _load_settings():
    out = dict(DEFAULT_SETTINGS)
    raw = _read_json(SETTINGS_FILE, {})
    if not isinstance(raw, dict):
        return out
    for key in DEFAULT_SETTINGS:
        if key not in raw:
            continue
        try:
            out = _validate_settings({key: raw[key]}, base=out)
        except SandboxError:
            continue
    return out


def _format_memory_limit(mib):
    if mib % 1024 == 0:
        return "%dGiB" % (mib // 1024)
    return "%dMiB" % mib


def _profile_limit_lines(settings):
    """Read-only effective limits shown in Settings (matches rendered profile)."""
    lines = [
        "limits.memory: %s" % _format_memory_limit(settings["memory_mib"]),
        'limits.memory.swap: "%s"' % ("true" if settings["swap"] else "false"),
    ]
    if settings.get("cpu_cores", 0) > 0:
        lines.append('limits.cpu: "%d"' % settings["cpu_cores"])
    if settings.get("max_processes", 0) > 0:
        lines.append('limits.processes: "%d"' % settings["max_processes"])
    lines.append('boot.autostart: "%s"' % ("true" if settings["autostart"] else "false"))
    return lines


def _profile_summary(settings):
    """Shared-profile metadata for the Settings dialog (best-effort box counts)."""
    boxes = 0
    running = 0
    try:
        for state in _containers_map().values():
            boxes += 1
            if state.get("status") == "running":
                running += 1
    except Exception:  # noqa: BLE001 — profile info must not break settings
        pass
    return {
        "name": PROFILE,
        "shared": True,
        "boxes": boxes,
        "running": running,
        "limits": _profile_limit_lines(settings),
        "command": "incus profile show %s" % PROFILE,
    }


def _render_profile():
    uid, gid = os.getuid(), os.getgid()
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % uid
    wayland = os.environ.get("WAYLAND_DISPLAY") or _detect_wayland(runtime_dir)
    wayland = os.path.basename(wayland) or "wayland-1"
    display = os.environ.get("DISPLAY", ":0")
    match = re.search(r":(\d+)", display)
    x11_socket = "/tmp/.X11-unix/X%s" % (match.group(1) if match else "0")
    with open(PROFILE_TEMPLATE, "r", encoding="utf-8") as fh:
        text = fh.read()
    settings = _load_settings()
    extra = []
    if settings.get("cpu_cores", 0) > 0:
        extra.append('  limits.cpu: "%d"' % settings["cpu_cores"])
    if settings.get("max_processes", 0) > 0:
        extra.append('  limits.processes: "%d"' % settings["max_processes"])
    replacements = {
        "__UID__": str(uid),
        "__GID__": str(gid),
        "__RUNTIME_DIR__": runtime_dir,
        "__WAYLAND_DISPLAY__": wayland,
        "__X11_SOCKET__": x11_socket,
        "__LIMITS_MEMORY__": _format_memory_limit(settings["memory_mib"]),
        "__LIMITS_SWAP__": "true" if settings["swap"] else "false",
        "__LIMITS_EXTRA__": "\n".join(extra),
        "__BOOT_AUTOSTART__": "true" if settings["autostart"] else "false",
    }
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text


def _profile_exists():
    rc, _, _ = _incus(["profile", "show", PROFILE], timeout=30)
    return rc == 0


def _clear_launch_autostart_overrides():
    """Let existing boxes inherit boot.autostart from the shared profile."""
    try:
        containers = _containers_map()
    except Exception:  # noqa: BLE001 — best-effort migration
        return
    for name in containers:
        try:
            _incus(["config", "unset", name, "boot.autostart"], timeout=30)
        except SandboxError:
            pass


def _prepare_profile(force=False):
    """Ensure the Incus profile exists and matches this host's rendered template."""
    if not os.path.exists(PROFILE_TEMPLATE):
        raise SandboxError("profile template missing: %s" % PROFILE_TEMPLATE)
    rendered = _render_profile()
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    exists = _profile_exists()
    try:
        with open(PROFILE_HASH_FILE, "r", encoding="utf-8") as fh:
            stored = fh.read().strip()
    except OSError:
        stored = ""
    if exists and stored == digest and not force:
        return {"ok": True, "exists": True, "updated": False}
    if exists:
        rc, out, err = _incus(["profile", "edit", PROFILE], timeout=60, input_text=rendered)
        if rc != 0:
            raise SandboxError("failed to update Incus profile %s: %s" % (PROFILE, (err or out).strip()))
        updated = True
    else:
        rc, out, err = _incus(["profile", "create", PROFILE], timeout=60, input_text=rendered)
        if rc != 0:
            raise SandboxError("failed to create Incus profile %s: %s" % (PROFILE, (err or out).strip()))
        updated = True
    try:
        _write_private(PROFILE_HASH_FILE, digest)
    except OSError:
        pass
    return {"ok": True, "exists": True, "updated": updated}


def _missing_tools():
    return [tool for tool in REQUIRED_HOST_TOOLS if shutil.which(tool) is None]


def _incus_available():
    if shutil.which("incus") is None and not os.path.exists(INCUS):
        return False, "incus is not installed"
    try:
        rc, out, err = _incus(["info"], timeout=15)
    except SandboxError as exc:
        return False, str(exc)
    if rc != 0:
        msg = (err or out).strip().splitlines()
        return False, (msg[0] if msg else "cannot talk to the Incus daemon")
    return True, ""


# ---------------------------------------------------------------- containers


def _containers_map():
    try:
        rc, out, _ = _incus(["list", "--format", "json"], timeout=30)
    except SandboxError:
        return {}
    result = {}
    if rc == 0:
        try:
            for row in json.loads(out or "[]"):
                name = row.get("name", "")
                if not name.startswith(PREFIX):
                    continue
                ipv4 = ""
                for addr in ((row.get("state") or {}).get("network") or {}).get("eth0", {}).get("addresses", []):
                    if addr.get("family") == "inet":
                        ipv4 = addr.get("address", "")
                        break
                result[name] = {"exists": True, "status": (row.get("status") or "").lower(), "ipv4": ipv4}
        except ValueError:
            pass
    return result


def _container_state(name):
    state = _containers_map().get(name)
    if state:
        return state
    return {"exists": False, "status": "missing", "ipv4": ""}


def _wait_ready(name, timeout=900, on_wait=None):
    deadline = time.time() + timeout
    started = time.time()
    polls = 0
    while time.time() < deadline:
        try:
            rc, out, _ = _incus(["exec", name, "--", "cloud-init", "status"], timeout=30)
        except SandboxError:
            polls += 1
            if on_wait:
                on_wait(polls, int(time.time() - started))
            time.sleep(5)
            continue
        txt = (out or "").strip()
        if "status: done" in txt:
            return True
        if "status: error" in txt:
            raise SandboxError("cloud-init failed in %s" % name)
        polls += 1
        if on_wait:
            on_wait(polls, int(time.time() - started))
        time.sleep(5)
    raise SandboxError("timed out waiting for %s to finish bootstrapping" % name)


def _ensure_container(name, log=None):
    if not _valid_container(name):
        raise SandboxError("invalid container name: %s" % name)
    _prepare_profile()
    state = _container_state(name)
    if not state["exists"]:
        if log:
            log("Creating box %s (first boot installs the base system)…" % name)
        _set_job(detail="Downloading the Arch image and creating container %s…" % name)
        rc, out, err = _incus(
            ["launch", IMAGE, name, "-p", "default", "-p", PROFILE],
            timeout=900,
        )
        if rc != 0:
            raise SandboxError("failed to create %s: %s" % (name, (err or out).strip()))
        _set_job(detail="Starting container %s and waiting for cloud-init…" % name)

        def _on_boot_wait(polls, secs):
            _set_job(detail="First boot: waiting for cloud-init in %s… %ds" % (name, secs))
            if polls == 1 and log:
                log("Waiting for first boot (cloud-init) in %s…" % name)

        _wait_ready(name, on_wait=_on_boot_wait)
        _set_job(detail="Container %s is ready" % name)
        state = _container_state(name)
    elif state["status"] != "running":
        if log:
            log("Starting box %s…" % name)
        _set_job(detail="Starting box %s…" % name)
        rc, out, err = _incus(["start", name], timeout=300)
        if rc != 0:
            raise SandboxError("failed to start %s: %s" % (name, (err or out).strip()))
        state = _container_state(name)
    return state


def _ensure_started(container):
    state = _container_state(container)
    if not state["exists"]:
        raise SandboxError("box %s does not exist — box the agent first" % container)
    if state["status"] != "running":
        rc, out, err = _incus(["start", container], timeout=300)
        if rc != 0:
            raise SandboxError("failed to start %s: %s" % (container, (err or out).strip()))
    return container


def _container_memory(name):
    empty = {"current": 0, "anon": 0, "file": 0}
    script = (
        "if [ -f /sys/fs/cgroup/memory.current ]; then "
        "cur=$(cat /sys/fs/cgroup/memory.current); "
        "anon=$(awk '/^anon /{print $2}' /sys/fs/cgroup/memory.stat); "
        "file=$(awk '/^file /{print $2}' /sys/fs/cgroup/memory.stat); "
        "else cur=$(cat /sys/fs/cgroup/memory/memory.usage_in_bytes 2>/dev/null); "
        "anon=$(awk '/^total_rss /{print $2}' /sys/fs/cgroup/memory/memory.stat); "
        "file=$(awk '/^total_cache /{print $2}' /sys/fs/cgroup/memory/memory.stat); fi; "
        "echo \"${cur:-0} ${anon:-0} ${file:-0}\""
    )
    try:
        rc, out, _ = _incus(["exec", name, "--", "sh", "-c", script], timeout=20)
    except SandboxError:
        return empty
    if rc != 0:
        return empty
    try:
        parts = (out or "").split()
        return {"current": int(parts[0]), "anon": int(parts[1]), "file": int(parts[2])}
    except (ValueError, IndexError):
        return empty


def _snapshots(container):
    try:
        rc, out, _ = _incus(["snapshot", "list", container, "--format", "json"], timeout=30)
    except SandboxError:
        return []
    if rc != 0:
        return []
    try:
        rows = json.loads(out or "[]")
    except ValueError:
        return []
    result = []
    for row in rows:
        result.append({
            "name": row.get("name", ""),
            "created": row.get("created_at", "") or row.get("creation_date", ""),
            "stateful": bool(row.get("stateful", False)),
        })
    result.sort(key=lambda r: r.get("created", ""), reverse=True)
    return result


# ---------------------------------------------------------------- workspaces


def _workspace_path(agent_id):
    return os.path.join(AGENTS_ROOT, agent_id)


def _container_root_host_uid(container):
    """Host uid that container root maps to (from the container's uid_map)."""
    try:
        rc, out, _ = _incus(["exec", container, "--", "cat", "/proc/self/uid_map"], timeout=15)
    except SandboxError:
        return None
    if rc != 0:
        return None
    line = (out or "").strip().splitlines()[0] if (out or "").strip() else ""
    parts = line.split()
    if len(parts) >= 2:
        try:
            return int(parts[1])
        except ValueError:
            return None
    return None


def _prepare_workspace(container, path):
    """Shared folder writable by both the host user and the container's root."""
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o755)
    except OSError:
        pass
    host_uid = os.getuid()
    root_host_uid = _container_root_host_uid(container)
    if SETFACL and root_host_uid is not None:
        try:
            _run([SETFACL, "-m",
                  "u::rwx,u:%d:rwx,u:%d:rwx,g::rwx,m::rwx,o::---" % (host_uid, root_host_uid),
                  path], timeout=15)
            _run([SETFACL, "-d", "-m",
                  "u::rw-,u:%d:rw-,u:%d:rw-,g::rw-,m::rw-,o::---" % (host_uid, root_host_uid),
                  path], timeout=15)
            return
        except SandboxError:
            pass
    try:
        os.chmod(path, 0o777)
    except OSError:
        pass


def _ensure_workspace_device(container, agent_id):
    path = _workspace_path(agent_id)
    os.makedirs(path, exist_ok=True)
    exists = False
    try:
        rc, out, _ = _incus(["config", "device", "list", container], timeout=20)
        if rc == 0:
            for token in re.split(r"[\s│|]+", out or ""):
                if token.strip() == WORKSPACE_DEVICE:
                    exists = True
                    break
    except SandboxError:
        pass
    if not exists:
        rc, out, err = _incus(
            ["config", "device", "add", container, WORKSPACE_DEVICE, "disk", "source=" + path, "path=/workspace"],
            timeout=30,
        )
        if rc != 0:
            raise SandboxError("failed to share workspace folder: %s" % (err or out).strip())
    _prepare_workspace(container, path)
    return path


# ---------------------------------------------------------------- host wiring


def _refresh_desktop_db():
    if os.path.isdir(APPS_DIR):
        try:
            _run([UPD_DB, APPS_DIR], timeout=30)
        except SandboxError:
            pass


def _valid_icon_payload(ext, data):
    """Check that raw bytes look like a safe image of the given extension."""
    if not isinstance(data, (bytes, bytearray)):
        return False
    raw = bytes(data)
    if not raw or len(raw) > MAX_ICON_SOURCE_BYTES:
        return False
    ext = str(ext or "").lower()
    if ext == "png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return raw.startswith(b"\xff\xd8")
    if ext == "webp":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if ext == "svg":
        low = raw.lower()
        if b"<svg" not in low[:4096]:
            return False
        if any(tok in low for tok in (b"<!doctype", b"<!entity", b"<script", b"<foreignobject")):
            return False
        for match in re.finditer(rb'(?:xlink:)?href\s*=\s*["\']([^"\']+)["\']', low):
            target = match.group(1).strip()
            if not (target.startswith(b"#") or target.startswith(b"data:image/")):
                return False
        return True
    return False


def _load_icon_source(path):
    raw_path = str(path or "").strip()
    if not raw_path or "\x00" in raw_path:
        raise SandboxError("invalid icon file")
    path_abs = os.path.abspath(os.path.expanduser(raw_path))
    if os.path.islink(path_abs) or not os.path.isfile(path_abs):
        raise SandboxError("icon must be a regular image file")
    ext = os.path.splitext(path_abs)[1].lower().lstrip(".")
    if ext not in ICON_SOURCE_EXTS:
        raise SandboxError("icon must be a PNG, SVG, JPG or WebP image")
    try:
        if os.path.getsize(path_abs) > MAX_ICON_SOURCE_BYTES:
            raise SandboxError("icon file is too large (max 4 MB)")
        with open(path_abs, "rb") as fh:
            data = fh.read(MAX_ICON_SOURCE_BYTES + 1)
    except OSError as exc:
        raise SandboxError("could not read icon file: %s" % exc) from exc
    if len(data) > MAX_ICON_SOURCE_BYTES or not _valid_icon_payload(ext, data):
        raise SandboxError("file is not a valid %s image" % ext.upper())
    return ext, data


def _validate_icon_url(value):
    raw = str(value or "").strip()
    if not raw or len(raw) > 2048:
        raise SandboxError("enter a valid http(s) URL")
    if any(ch.isspace() or ord(ch) < 32 for ch in raw) or "\\" in raw:
        raise SandboxError("URL must not contain spaces or backslashes")
    if raw.startswith("//"):
        raw = "https:" + raw
    elif re.match(r"^https?://", raw, re.I):
        pass
    elif re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw) and not re.match(r"^[A-Za-z0-9.-]+:\d+(?:/|$)", raw):
        raise SandboxError("URL must be an http:// or https:// address")
    else:
        raw = "https://" + raw
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError as exc:
        raise SandboxError("invalid URL") from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise SandboxError("URL must be an http:// or https:// address")
    if parts.username or parts.password:
        raise SandboxError("URL must not contain credentials")
    return raw


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe = _validate_icon_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, safe)


_RETRY_HTTP_CODES = frozenset((403, 429, 500, 502, 503, 504))


def _http_get(url, max_bytes=MAX_ICON_SOURCE_BYTES, timeout=10):
    safe = _validate_icon_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler)
    for attempt in range(2):
        req = urllib.request.Request(safe, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Hako/1.2",
            "Accept": "*/*",
        })
        try:
            with opener.open(req, timeout=timeout) as resp:
                final_url = _validate_icon_url(resp.geturl())
                ctype = (resp.headers.get_content_type() or "").lower()
                data = resp.read(max_bytes + 1)
            break
        except SandboxError:
            raise
        except urllib.error.HTTPError as exc:
            if attempt == 0 and exc.code in _RETRY_HTTP_CODES:
                time.sleep(0.75)
                continue
            detail = getattr(exc, "reason", "") or str(exc) or exc.__class__.__name__
            raise SandboxError("could not download %s (%s)" % (url, str(detail)[:120])) from exc
        except Exception as exc:  # noqa: BLE001 — network/HTTP errors become a clean message
            detail = getattr(exc, "reason", "") or str(exc) or exc.__class__.__name__
            raise SandboxError("could not download %s (%s)" % (url, str(detail)[:120])) from exc
    if len(data) > max_bytes:
        raise SandboxError("downloaded icon is too large (max 4 MB)")
    return bytes(data), ctype, final_url


def _detect_image_ext(data):
    raw = bytes(data or b"")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8"):
        return "jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    head = raw[:1024].lstrip().lower()
    if b"<svg" in head and b"<html" not in head and not head.startswith(b"<!doctype html"):
        if head.startswith((b"<svg", b"<?xml", b"<!--", b"<!doctype svg")):
            return "svg"
    return ""


def _looks_like_html(data, ctype=""):
    ct = str(ctype or "").lower()
    if ct.startswith("text/html") or ct in ("application/xhtml+xml",):
        return True
    head = bytes(data or b"")[:4096].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html")) or b"<html" in head[:512]


def _html_attr(tag, name):
    match = re.search(
        r"\b%s\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))" % re.escape(name),
        tag, re.I,
    )
    if not match:
        return ""
    value = next((g for g in match.groups() if g is not None), "")
    return html.unescape(value).strip()


def _discover_site_icons(page, base_url):
    text = bytes(page or b"")[:200000].decode("utf-8", "replace")
    base = _validate_icon_url(base_url)
    apples = []
    icons = []
    for tag in re.findall(r"<link\b[^>]*>", text, re.I | re.S):
        rel = _html_attr(tag, "rel").lower()
        href = _html_attr(tag, "href")
        if not href:
            continue
        resolved = urllib.parse.urljoin(base, href)
        try:
            if urllib.parse.urlsplit(resolved).scheme.lower() not in ("http", "https"):
                continue
        except ValueError:
            continue
        if "apple-touch-icon" in rel:
            apples.append(resolved)
        elif "icon" in rel.split():
            icons.append(resolved)
    out = []
    def add(url):
        if url and url not in out:
            out.append(url)
    for url in apples:
        add(url)
    add(urllib.parse.urljoin(base, "/apple-touch-icon.png"))
    for url in icons:
        add(url)
    host = urllib.parse.urlsplit(base).hostname or ""
    if host:
        add("https://www.google.com/s2/favicons?domain=%s&sz=256" % urllib.parse.quote(host))
    return out


def _download_icon_candidate(url):
    try:
        data, _, _ = _http_get(url, MAX_ICON_SOURCE_BYTES, timeout=10)
    except SandboxError:
        return None
    ext = _detect_image_ext(data)
    if not ext or not _valid_icon_payload(ext, data):
        return None
    return ext, data


def _resolve_icon_from_url(value):
    url = _validate_icon_url(value)
    data, ctype, final_url = _http_get(url, MAX_ICON_SOURCE_BYTES, timeout=10)
    ext = _detect_image_ext(data)
    if ext and _valid_icon_payload(ext, data):
        return ext, data, url
    if str(ctype or "").startswith("image/"):
        raise SandboxError("image must be PNG, SVG, JPG or WebP")
    if not _looks_like_html(data, ctype):
        raise SandboxError("URL did not return an image or web page")
    for candidate in _discover_site_icons(data, final_url):
        got = _download_icon_candidate(candidate)
        if got:
            return got[0], got[1], candidate
    raise SandboxError(
        "could not find a site icon — paste a direct PNG/SVG/JPG/WebP URL "
        "(for example from homarr-labs/dashboard-icons)"
    )


def _override_icon_files(agent_id):
    if not _valid_id(agent_id) or not os.path.isdir(ICON_OVERRIDE_DIR):
        return []
    prefix = agent_id + "-"
    out = []
    try:
        names = sorted(os.listdir(ICON_OVERRIDE_DIR))
    except OSError:
        return []
    for name in names:
        if not name.startswith(prefix) or not name.endswith(".png"):
            continue
        path = os.path.join(ICON_OVERRIDE_DIR, name)
        if os.path.isfile(path) and not os.path.islink(path):
            out.append(path)
    return out


def _remove_override_icons(agent_id, keep=None):
    keep_abs = os.path.abspath(keep) if keep else ""
    for old in _override_icon_files(agent_id):
        if keep_abs and os.path.abspath(old) == keep_abs:
            continue
        try:
            os.remove(old)
        except OSError:
            pass


def _box_icon_override(agent_id):
    files = _override_icon_files(agent_id)
    if not files:
        return ""
    try:
        return max(files, key=lambda p: (os.path.getmtime(p), p))
    except OSError:
        return files[-1]


def _box_icon_effective(defn, agent_id=None):
    aid = agent_id or defn.get("id", "")
    override = _box_icon_override(aid)
    if override:
        return override
    return defn.get("icon") or os.path.join(ASSETS_DIR, "badge.png")


def _convert_icon_bytes_to_png(ext, raw, size=512, allow_magick_svg=False):
    ext = str(ext or "").lower()
    if ext not in ICON_SOURCE_EXTS or not _valid_icon_payload(ext, raw):
        raise SandboxError("file is not a valid %s image" % ext.upper())
    raw = bytes(raw)
    os.makedirs(STATE_DIR, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix=".icon-conv-", dir=STATE_DIR)
    try:
        src = os.path.join(tmpdir, "source.%s" % ext)
        with open(src, "wb") as fh:
            fh.write(raw)
        try:
            os.chmod(src, 0o600)
        except OSError:
            pass
        out = os.path.join(tmpdir, "icon.png")
        ok = False
        if ext == "svg" and os.path.exists(RSVG):
            rc, _, _ = _run([RSVG, "-w", str(size), "-h", str(size), src, "-o", out], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        elif ext != "svg" and os.path.exists(MAGICK):
            rc, _, _ = _run([
                MAGICK, src, "-background", "none", "-resize", "%dx%d" % (size, size),
                "-gravity", "center", "-extent", "%dx%d" % (size, size), "-strip", out,
            ], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        if not ok and ext == "svg" and allow_magick_svg and os.path.exists(MAGICK):
            rc, _, _ = _run([
                MAGICK, src, "-background", "none", "-resize", "%dx%d" % (size, size),
                "-gravity", "center", "-extent", "%dx%d" % (size, size), out,
            ], timeout=60)
            ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
        if not ok and ext == "png" and allow_magick_svg and not os.path.exists(MAGICK):
            shutil.copyfile(src, out)
            ok = os.path.exists(out) and os.path.getsize(out) > 0
        if not ok:
            if ext == "svg" and not os.path.exists(RSVG) and not allow_magick_svg:
                raise SandboxError("SVG icon conversion requires rsvg-convert")
            if ext != "svg" and not os.path.exists(MAGICK):
                raise SandboxError("ImageMagick is required to convert icons")
            raise SandboxError("could not convert icon image")
        try:
            if os.path.getsize(out) > MAX_ICON_OUTPUT_BYTES:
                raise SandboxError("converted icon is too large")
            with open(out, "rb") as fh:
                png = fh.read()
        except OSError as exc:
            raise SandboxError("could not read converted icon") from exc
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SandboxError("converted icon is not a PNG image")
        return png
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _apply_custom_icon_bytes(agent_id, defn, ext, raw):
    png = _convert_icon_bytes_to_png(ext, raw, 512)
    _ensure_state_dirs()
    os.makedirs(ICON_OVERRIDE_DIR, exist_ok=True)
    digest = hashlib.sha256(png).hexdigest()[:16]
    dest = os.path.join(ICON_OVERRIDE_DIR, "%s-%s.png" % (agent_id, digest))
    _remove_override_icons(agent_id, keep=dest)
    tmpdest = dest + ".tmp.%d" % os.getpid()
    with open(tmpdest, "wb") as fh:
        fh.write(png)
    try:
        os.chmod(tmpdest, 0o600)
    except OSError:
        pass
    os.replace(tmpdest, dest)
    return dest


def _apply_custom_icon(agent_id, defn, src_path):
    ext, raw = _load_icon_source(src_path)
    return _apply_custom_icon_bytes(agent_id, defn, ext, raw)


def _refresh_box_icon(defn):
    agent_id = defn["id"]
    if defn.get("type") != "empty":
        _wire_agent(defn)
    return {
        "icon": _box_icon_effective(defn, agent_id),
        "custom_icon": bool(_box_icon_override(agent_id)),
    }


def _pick_image_file(title):
    tool = OMARCHY_FILE_SELECT if os.path.exists(OMARCHY_FILE_SELECT) else shutil.which("omarchy-file-select")
    if not tool:
        raise SandboxError("file chooser is not available (omarchy-file-select missing)")
    rc, out, err = _run([
        tool, "--title", _clean_meta(title, 80),
        "--extensions", " ".join(ICON_SOURCE_EXTS),
    ], timeout=600)
    if rc == 1:
        return ""
    if rc != 0:
        lines = (err or out or "").strip().splitlines()
        raise SandboxError("could not open file chooser: %s" % (lines[0] if lines else "unknown error"))
    for line in (out or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def _badge_icon(src, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not os.path.exists(src):
        src = os.path.join(ASSETS_DIR, "badge.png")
    if shutil.which("magick") and os.path.exists(BADGE):
        try:
            rc, _, _ = _run([
                MAGICK, src, "-resize", "512x512", "-background", "none",
                "-gravity", "center", "-extent", "512x512",
                "(", BADGE, "-resize", "160x160", ")",
                "-gravity", "SouthEast", "-geometry", "+8+8", "-composite", dest,
            ], timeout=60)
            if rc == 0 and os.path.exists(dest):
                return dest
        except SandboxError:
            pass
    try:
        shutil.copyfile(src, dest)
        return dest
    except OSError:
        return src


def _find_icon_in_container(container, names):
    """Find the first readable icon file for any candidate name inside a box."""
    cleaned = []
    for raw in names:
        name = str(raw or "").strip()
        if not name:
            continue
        if name.startswith("/"):
            if ".." not in name and re.match(r"^/[A-Za-z0-9_@+./-]{1,160}$", name):
                cleaned.append(name)
        elif _ICON_NAME_RE.match(name):
            cleaned.append(name)
    if not cleaned:
        return ""
    dirs = (
        "/usr/share/icons/hicolor/256x256/apps",
        "/usr/share/icons/hicolor/128x128/apps",
        "/usr/share/icons/hicolor/scalable/apps",
        "/usr/share/icons/hicolor/64x64/apps",
        "/usr/share/icons/hicolor/48x48/apps",
        "/usr/share/icons/Adwaita/256x256/apps",
        "/usr/share/icons/Adwaita/128x128/apps",
        "/usr/share/icons/Adwaita/scalable/apps",
        "/usr/share/icons/Adwaita/64x64/apps",
        "/usr/share/icons/Adwaita/48x48/apps",
        "/usr/share/pixmaps",
    )
    # Iterate candidate names and stop at the first readable icon file.
    script = "for name in %s; do\n" % " ".join(shlex.quote(n) for n in cleaned)
    script += '  case "$name" in\n'
    script += '    /*) [ -r "$name" ] && { printf "%s\\n" "$name"; exit 0; } ;;\n'
    script += '    *) for d in ' + " ".join(dirs) + '; do for e in png svg; do [ -r "$d/$name.$e" ] && { printf "%s\\n" "$d/$name.$e"; exit 0; }; done; done ;;\n'
    script += "  esac\n"
    script += "done\n"
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc", script], timeout=30)
    if rc != 0:
        return ""
    for line in (out or "").splitlines():
        path = line.strip()
        if path.startswith("/") and ".." not in path and re.match(r"^/[A-Za-z0-9_@+./-]{1,200}$", path):
            return path
    return ""


def _monogram_icon(agent_id, label):
    """Fallback card icon: a simple Hako tile with the package initial."""
    letter = "H"
    for ch in str(label or ""):
        if ch.isalnum():
            letter = ch.upper()
            break
    tile = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">'
        '<rect x="8" y="8" width="240" height="240" rx="54" fill="#12252B"/>'
        '<rect x="12" y="12" width="232" height="232" rx="50" fill="none" stroke="#3FB8AF" stroke-width="8"/>'
        '<text x="128" y="172" text-anchor="middle" font-family="DejaVu Sans, sans-serif" '
        'font-size="132" font-weight="700" fill="#7FE3D8">%s</text></svg>'
    ) % letter
    dest = os.path.join(ICONS_DIR, "%s.png" % agent_id)
    tmpdir = tempfile.mkdtemp(prefix=".mono-", dir=STATE_DIR)
    try:
        src = os.path.join(tmpdir, "mono.svg")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(tile)
        if os.path.exists(RSVG):
            rc, _, _ = _run([RSVG, "-w", "256", "-h", "256", src, "-o", dest], timeout=30)
            if rc == 0 and os.path.exists(dest) and os.path.getsize(dest) > 0:
                try:
                    os.chmod(dest, 0o600)
                except OSError:
                    pass
                return dest
    except (OSError, SandboxError):
        pass
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return ""


def _store_state_icon(agent_id, ext, raw, size=256, allow_magick_svg=False):
    png = _convert_icon_bytes_to_png(ext, raw, size, allow_magick_svg=allow_magick_svg)
    _ensure_state_dirs()
    os.makedirs(ICONS_DIR, exist_ok=True)
    dest = os.path.join(ICONS_DIR, "%s.png" % agent_id)
    tmpdest = dest + ".tmp.%d" % os.getpid()
    with open(tmpdest, "wb") as fh:
        fh.write(png)
    try:
        os.chmod(tmpdest, 0o600)
    except OSError:
        pass
    os.replace(tmpdest, dest)
    return dest


def _extract_package_icon(container, package, meta, agent_id):
    """Copy an installed package's icon out of its box into Hako state."""
    if not _valid_id(agent_id) or not _valid_pkg(package):
        return ""
    names = []
    icon_field = str((meta or {}).get("Icon") or "").strip()
    if icon_field:
        if not icon_field.startswith("/") and icon_field.lower().endswith((".png", ".svg")):
            names.append(os.path.splitext(icon_field)[0])
        names.append(icon_field)
    stem = str((meta or {}).get("_desktop_stem") or "").strip()
    if stem:
        names.append(stem)
    names.append(package)
    for suffix in ("-bin", "-git", "-nightly", "-app", "-desktop"):
        if package.endswith(suffix) and len(package) > len(suffix):
            names.append(package[:-len(suffix)])
    icon_path = _find_icon_in_container(container, names)
    if not icon_path:
        return ""
    ext = os.path.splitext(icon_path)[1].lower().lstrip(".")
    if ext not in ICON_SOURCE_EXTS:
        return ""
    try:
        rc, data, _ = _incus(["exec", container, "--", "bash", "-lc",
                              "cat %s" % shlex.quote(icon_path)], timeout=30, binary=True)
    except SandboxError:
        return ""
    if rc != 0 or not isinstance(data, (bytes, bytearray)) or not (32 <= len(data) <= 400000):
        return ""
    raw = bytes(data)
    if not _valid_icon_payload(ext, raw):
        return ""
    try:
        return _store_state_icon(agent_id, ext, raw, size=256, allow_magick_svg=True)
    except (OSError, SandboxError):
        return ""


def _package_homepage_url(container, package, meta):
    url = str((meta or {}).get("URL") or "").strip()
    if re.match(r"^https?://", url, re.I):
        return url
    try:
        rc, out, _ = _incus([
            "exec", container, "--", "bash", "-lc",
            "LC_ALL=C pacman -Si %s 2>/dev/null | awk -F': ' '/^URL[[:space:]]*:/{print $2; exit}'"
            % shlex.quote(package),
        ], timeout=30)
        if rc == 0:
            for line in (out or "").splitlines():
                candidate = line.strip()
                if re.match(r"^https?://", candidate, re.I):
                    return candidate
    except SandboxError:
        pass
    return ""


def _fetch_package_site_icon(container, package, meta, agent_id):
    if not _valid_id(agent_id) or not _valid_pkg(package):
        return ""
    homepage = _package_homepage_url(container, package, meta)
    if not homepage:
        return ""
    try:
        ext, raw, _ = _resolve_icon_from_url(homepage)
        return _store_state_icon(agent_id, ext, raw, size=256)
    except (OSError, SandboxError):
        return ""


def _resolve_package_card_icon(container, package, meta, agent_id):
    icon = _extract_package_icon(container, package, meta, agent_id)
    if icon:
        return icon
    fetched = _fetch_package_site_icon(container, package, meta, agent_id)
    if fetched:
        return fetched
    return _monogram_icon(agent_id, package)


def _icons_version():
    try:
        with open(ICON_VERSION_FILE, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _refresh_icons_if_needed():
    """Refresh launcher composites/custom card icons once per icon set version."""
    if _icons_version() == ICON_VERSION:
        return False
    containers = _containers_map()
    pending = False
    changed = False
    for defn in _all_defs():
        if defn.get("type") == "empty":
            continue
        aid = defn["id"]
        container = defn["container"]
        state = containers.get(container)
        if not state or not state.get("exists"):
            continue
        src_icon = defn.get("icon") or os.path.join(ASSETS_DIR, "badge.png")
        if not defn.get("builtin", False):
            have_icon = bool(defn.get("icon_extracted")) and os.path.exists(src_icon)
            if not have_icon:
                if state.get("status") == "running":
                    extracted = _resolve_package_card_icon(container, defn.get("package", ""), {}, aid)
                    if extracted:
                        defn["icon"] = extracted
                        defn["icon_extracted"] = True
                        src_icon = extracted
                        path = os.path.join(CUSTOM_DIR, "%s.json" % aid)
                        data = _read_json(path, {}) or {}
                        data["icon"] = extracted
                        data["icon_extracted"] = True
                        _write_private(path, json.dumps(data, indent=2))
                        changed = True
                    else:
                        pending = True
                else:
                    pending = True
        launcher_exists = (
            os.path.exists(os.path.join(APPS_DIR, "hako-%s.desktop" % aid))
            or os.path.exists(os.path.join(ICON_DIR, "%s.png" % aid))
        )
        if launcher_exists:
            _badge_icon(_box_icon_effective(defn, aid), os.path.join(ICON_DIR, "%s.png" % aid))
            _runtime_set(aid, icon=os.path.join(ICON_DIR, "%s.png" % aid))
            changed = True
    if pending:
        if changed:
            _refresh_desktop_db()
        return False
    _write_private(ICON_VERSION_FILE, ICON_VERSION)
    if changed:
        _refresh_desktop_db()
    return True


def _write_wrapper(agent_id, defn):
    os.makedirs(BIN_DIR, exist_ok=True)
    path = os.path.join(BIN_DIR, "hako-%s" % agent_id)
    mode = "--attach" if defn.get("type", "tui") == "tui" else "--open"
    body = (
        "#!/bin/bash\n"
        "# Managed by hako — %s in its own box.\n"
        "exec /usr/bin/python3 %s %s %s\n"
    ) % (_clean_meta(defn.get("name", agent_id), 60), shlex.quote(os.path.join(PLUGIN_DIR, "hako.py")),
         mode, shlex.quote(agent_id))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.chmod(path, 0o755)
    return path


def _write_desktop(agent_id, defn, icon_path):
    os.makedirs(APPS_DIR, exist_ok=True)
    name = _clean_meta(defn.get("name", agent_id), 80)
    container = defn.get("container", PREFIX + agent_id)
    app_type = defn.get("type", "tui")
    wrapper = os.path.join(BIN_DIR, "hako-%s" % agent_id)
    if app_type == "tui":
        exec_value = "%s --app-id=TUI.hako.%s -- %s" % (XDG_TERM, agent_id, shlex.quote(wrapper))
        generic = "Boxed AI agent"
    else:
        exec_value = wrapper
        generic = "Boxed AI agent" if defn.get("builtin", False) else "Single app"
    lines = [
        "[Desktop Entry]",
        "Version=1.0",
        "Type=Application",
        "Name=%s (Hako)" % name,
        "GenericName=%s" % generic,
        "Comment=%s — in its own Incus box" % (_clean_meta(defn.get("tagline", ""), 120) or name),
        "Exec=%s" % exec_value,
        "Icon=%s" % icon_path,
        "Terminal=false",
        "Categories=Development;Utility;",
        "Keywords=ai;agent;hako;box;incus;container;%s;" % _slug_for(agent_id),
        "StartupNotify=true",
        "X-Hako-Managed=true",
        "X-Hako-Agent=%s" % agent_id,
        "X-Hako-Container=%s" % container,
        "X-Hako-Type=%s" % app_type,
        "X-Incus-Container=%s" % container,
    ]
    wm_class = _clean_meta(defn.get("startup_wm_class", ""), 120)
    if wm_class:
        lines.insert(lines.index("StartupNotify=true") + 1, "StartupWMClass=%s" % wm_class)
    path = os.path.join(APPS_DIR, "hako-%s.desktop" % agent_id)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _wire_agent(defn):
    agent_id = defn["id"]
    name = defn.get("name", agent_id)
    src_icon = _box_icon_effective(defn, agent_id)
    icon_path = _badge_icon(src_icon, os.path.join(ICON_DIR, "%s.png" % agent_id))
    wrapper = _write_wrapper(agent_id, defn)
    desktop = _write_desktop(agent_id, defn, icon_path)
    _refresh_desktop_db()
    _runtime_set(agent_id, icon=icon_path, desktop=desktop, wrapper=wrapper)
    _log("launcher: %s" % desktop)
    return {"wrapper": wrapper, "desktop": desktop, "icon": icon_path}


def _migrate_terminal_launchers():
    """Rewrite managed TUI launchers that still use the old Hako.* app id."""
    changed = False
    for defn in _all_defs():
        if defn.get("type") == "empty":
            continue
        agent_id = defn["id"]
        path = os.path.join(APPS_DIR, "hako-%s.desktop" % agent_id)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except OSError:
            continue
        if "X-Hako-Managed=true" not in content or "--app-id=Hako." not in content:
            continue
        icon_path = os.path.join(ICON_DIR, "%s.png" % agent_id)
        if not os.path.exists(icon_path):
            try:
                _badge_icon(_box_icon_effective(defn, agent_id), icon_path)
            except Exception:  # noqa: BLE001
                pass
        _write_desktop(agent_id, defn, icon_path)
        changed = True
    if changed:
        _refresh_desktop_db()
    return changed


def _migrate_root_gui_commands():
    """Apply root-compatibility env prefixes to existing custom GUI boxes."""
    changed = False
    for defn in _load_custom_defs():
        if defn.get("builtin") or defn.get("type") != "gui":
            continue
        command = str(defn.get("command", "")).strip()
        updated = _apply_root_gui_env(command)
        if not updated or updated == command:
            continue
        path = os.path.join(CUSTOM_DIR, "%s.json" % defn["id"])
        data = _read_json(path, None)
        if not isinstance(data, dict):
            continue
        data["command"] = updated
        _write_private(path, json.dumps(data, indent=2))
        _runtime_set(defn["id"], command=updated)
        changed = True
    return changed


def _file_is_ours(path, marker):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return marker in fh.read()
    except OSError:
        return False


def _remove_launcher(agent_id):
    removed = []
    desktop = os.path.join(APPS_DIR, "hako-%s.desktop" % agent_id)
    wrapper = os.path.join(BIN_DIR, "hako-%s" % agent_id)
    icon = os.path.join(ICON_DIR, "%s.png" % agent_id)
    if os.path.exists(desktop) and _file_is_ours(desktop, "X-Hako-Managed=true"):
        try:
            os.remove(desktop)
            removed.append(desktop)
        except OSError:
            pass
    if os.path.exists(wrapper) and _file_is_ours(wrapper, "Managed by hako"):
        try:
            os.remove(wrapper)
            removed.append(wrapper)
        except OSError:
            pass
    if os.path.exists(icon):
        try:
            os.remove(icon)
            removed.append(icon)
        except OSError:
            pass
    _refresh_desktop_db()
    return removed


# ---------------------------------------------------------------- agent defs


def _load_custom_defs():
    result = []
    if not os.path.isdir(CUSTOM_DIR):
        return result
    for name in sorted(os.listdir(CUSTOM_DIR)):
        if not name.endswith(".json"):
            continue
        data = _read_json(os.path.join(CUSTOM_DIR, name), None)
        if not isinstance(data, dict):
            continue
        aid = data.get("id", "")
        if not _valid_id(aid):
            continue
        data["builtin"] = False
        data.setdefault("container", PREFIX + aid)
        data.setdefault("type", "tui")
        data.setdefault("tagline", "Boxed package · %s" % data.get("package", ""))
        result.append(data)
    return result


def _meta_override_path(agent_id):
    return os.path.join(META_DIR, "%s.json" % agent_id)


def _read_meta_override(agent_id):
    if not _valid_id(agent_id):
        return {}
    data = _read_json(_meta_override_path(agent_id), {})
    return data if isinstance(data, dict) else {}


def _apply_meta_override(defn):
    meta = _read_meta_override(defn.get("id", ""))
    for field in ("name", "tagline", "description", "vendor"):
        value = meta.get(field)
        if isinstance(value, str):
            defn[field] = value
    return defn


def _builtin_def(agent_id):
    base = CATALOG.get(agent_id)
    if not base:
        return None
    d = dict(base)
    d["id"] = agent_id
    d["builtin"] = True
    d["container"] = PREFIX + agent_id
    return _apply_meta_override(d)


def _get_def(agent_id):
    if not _valid_id(agent_id):
        raise SandboxError("invalid agent id")
    d = _builtin_def(agent_id)
    if d:
        return d
    for custom in _load_custom_defs():
        if custom.get("id") == agent_id:
            return custom
    raise SandboxError("unknown agent: %s" % agent_id)


def _all_defs():
    out = [_builtin_def(aid) for aid in CATALOG]
    out += _load_custom_defs()
    return out


def _empty_def_for_name(name):
    clean = _clean_meta(str(name or "").strip(), 32)
    agent_id = "empty-" + _slug_for(clean)
    return {
        "id": agent_id,
        "name": clean,
        "vendor": "Hako workbench",
        "tagline": "Clean Arch workbench · git, Node, Python & base-devel",
        "description": "A named box with no agent — a full Arch Linux machine with "
                       "git, Node.js, npm, Python, base-devel and yay. Open its "
                       "terminal to edit files, build, install packages and "
                       "experiment; snapshots undo mistakes.",
        "type": "empty",
        "icon": os.path.join(ASSETS_DIR, "agents", "empty.png"),
        "icon_extracted": True,
        "builtin": False,
        "container": PREFIX + agent_id,
        "package": "",
        "command": "",
        "host_config": "",
    }


def _has_host_config(defn):
    rel = defn.get("host_config") or ""
    if not rel:
        return False
    check = defn.get("host_config_check") or rel
    path = os.path.join(HOME, check)
    return os.path.exists(path) or os.path.isdir(os.path.join(HOME, rel))


def _clean_info_single(value, label, limit, required=False):
    raw = str(value or "").strip()
    clean = _clean_meta(raw, limit + 1)
    if len(clean) > limit:
        raise SandboxError("%s must be %d characters or fewer" % (label, limit))
    if required and not clean:
        raise SandboxError("%s cannot be empty" % label)
    return clean


def _clean_info_multiline(value, label, limit):
    raw = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in raw.split("\n"):
        clean = "".join(ch for ch in line if ch == "\t" or (ord(ch) >= 32 and ord(ch) != 127))
        lines.append(clean.replace("\t", " ").rstrip())
    text = "\n".join(lines).strip("\n").strip()
    if len(text) > limit:
        raise SandboxError("%s must be %d characters or fewer" % (label, limit))
    return text


def _update_box_info(agent_id, params):
    defn = _get_def(agent_id)
    params = params if isinstance(params, dict) else {}
    new_name = _clean_info_single(
        params.get("name", defn.get("name", agent_id)), "Box name", INFO_MAX_NAME, required=True)
    new_tagline = _clean_info_single(
        params.get("tagline", defn.get("tagline", "")), "Tagline", INFO_MAX_TAGLINE)
    new_description = _clean_info_multiline(
        params.get("description", defn.get("description", "")), "Description", INFO_MAX_DESCRIPTION)
    command = None
    if "command" in params:
        if defn.get("builtin", False) or defn.get("type") == "empty" or not defn.get("package"):
            raise SandboxError("launch command is only editable for app boxes")
        command = _clean_info_single(params.get("command", ""), "Launch command", INFO_MAX_COMMAND, required=True)
        command = _apply_root_gui_env(command)
        container = defn["container"]
        if not _command_valid(container, command):
            raise SandboxError("command not found in box: %s" % command)
    values = {"name": new_name, "tagline": new_tagline, "description": new_description}
    if defn.get("builtin", False):
        base = CATALOG.get(agent_id, {})
        overrides = {}
        for field in ("name", "tagline", "description"):
            if values[field] != str(base.get(field, "")):
                overrides[field] = values[field]
        path = _meta_override_path(agent_id)
        if overrides:
            os.makedirs(META_DIR, exist_ok=True)
            _write_private(path, json.dumps(overrides, indent=2))
        else:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
    else:
        path = os.path.join(CUSTOM_DIR, "%s.json" % agent_id)
        data = _read_json(path, None)
        if not isinstance(data, dict):
            raise SandboxError("box definition not found")
        data.update(values)
        if command is not None:
            data["command"] = command
        _write_private(path, json.dumps(data, indent=2))
    updated = _get_def(agent_id)
    if not updated.get("builtin", False) and updated.get("type") == "empty":
        return updated
    _wire_agent(updated)
    return updated


# ---------------------------------------------------------------- package search

_SEARCH_HEADER_RE = re.compile(
    r"^([A-Za-z0-9@_+.-]+)/([A-Za-z0-9@_+-][A-Za-z0-9@_+.-]*)\s+(\S+)"
    r"(?:\s+\[([^\]]+)\])?(?:\s+\([^)]*\))?\s*$"
)
_SEARCH_CACHE = {}
_SEARCH_LOCK = threading.Lock()
_SEARCH_TTL = 60.0
_SEARCH_MAX_ENTRIES = 64


def _parse_pacman_search(text, query="", limit=6):
    """Parse `pacman -Ss --color never` output and rank matches for a query."""
    items = []
    current = None
    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        if raw[0] not in " \t":
            match = _SEARCH_HEADER_RE.match(raw.strip())
            if not match:
                current = None
                continue
            flag = match.group(4) or ""
            current = {
                "name": match.group(2),
                "repo": match.group(1),
                "version": match.group(3),
                "description": "",
                "installed": flag.startswith("installed"),
            }
            items.append(current)
        elif current is not None:
            part = raw.strip()
            if part:
                current["description"] = (current["description"] + " " + part).strip()[:180]
    q = str(query or "").strip().lower()

    def score(item):
        name = item["name"].lower()
        desc = item["description"].lower()
        curated = item["repo"] == "omarchy" or item["installed"]
        prefix = name.startswith(q)
        word_desc = bool(re.search(r"(^|[^a-z0-9])%s" % re.escape(q), desc))
        if name == q:
            return 0
        if curated and (prefix or word_desc):
            return 1
        if prefix:
            return 2
        if q in name or word_desc:
            return 3
        if q in desc:
            return 4
        return 5

    def sort_key(item):
        return (score(item), len(item["name"]), item["name"])

    seen = set()
    ranked = []
    for item in sorted(items, key=sort_key):
        if item["name"] in seen:
            continue
        seen.add(item["name"])
        ranked.append(item)
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 6
    if limit <= 0:
        return ranked
    return ranked[:max(1, min(limit, 200))]


def _cache_search_get(key):
    now = time.time()
    with _SEARCH_LOCK:
        entry = _SEARCH_CACHE.get(key)
        if entry and now - entry[0] < _SEARCH_TTL:
            return entry[1]
        if entry:
            _SEARCH_CACHE.pop(key, None)
    return None


def _cache_search_put(key, value):
    with _SEARCH_LOCK:
        if len(_SEARCH_CACHE) >= _SEARCH_MAX_ENTRIES:
            _SEARCH_CACHE.clear()
        _SEARCH_CACHE[key] = (time.time(), value)


def _pacman_search(query, limit=6):
    """Search enabled Arch/Omarchy repositories (names and descriptions)."""
    q = str(query or "").strip().lower()
    if not _valid_search(q):
        return []
    cached = _cache_search_get(q)
    if cached is not None:
        return cached[:limit]
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    # Escape the literal query so pacman treats regex metacharacters (. +) as text.
    pattern = re.escape(q)
    try:
        rc, out, err = _run([PACMAN, "-Ss", "--color", "never", pattern], timeout=20, env=env)
    except SandboxError as exc:
        raise SandboxError("package search failed: %s" % exc) from exc
    if rc not in (0, 1):
        message = (err or out or "").strip().splitlines()
        raise SandboxError("package search failed: %s" % (message[0] if message else "pacman error"))
    results = _parse_pacman_search(out, q, 0)
    if rc == 0:
        _cache_search_put(q, results)
    return results[:limit]


# ---------------------------------------------------------------- logging


_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_NOISE = re.compile(
    r"uevent|Permission denied|Failed to write 'change'|Failed generating key type|"
    r"lock_passwd|Failed to set locale|Could not resolve|is up to date -- reinstalling|"
    r"fchownat\(\) of /sys/kernel/security|Operation not permitted|"
    r"Duplicate line for path \"/tmp/.X11-unix\"|third-party key signatures using the SHA1|"
    r"use option \"--allow-weak-key-signatures\"|^\s*$",
    re.IGNORECASE,
)
_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|(?i:bearer\s+[A-Za-z0-9._-]{16,}))"
)


def _strip_ansi(text):
    return _ANSI.sub("", text)


def _redact(text):
    return _SECRET_RE.sub("[redacted]", text)


def _log_reset():
    _ensure_state_dirs()
    for path in (LOG, FULL_LOG):
        with open(path, "w", encoding="utf-8"):
            pass
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def _append_log(path, line):
    _ensure_state_dirs()
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line.rstrip("\n") + "\n")


def _log(msg):
    _append_log(LOG, _redact(str(msg)))


def _log_full(msg):
    _append_log(FULL_LOG, _redact(str(msg)))


# ---------------------------------------------------------------- job model


_job_lock = threading.Lock()
_job = {
    "running": False, "agent": "", "name": "", "container": "", "phase": "",
    "steps": [], "step": "", "progress": 0.0, "success": None, "message": "",
    "detail": "", "started": 0, "finished": 0,
}


def _set_job(**kw):
    with _job_lock:
        _job.update(kw)


def _job_snapshot():
    with _job_lock:
        return {
            "running": _job["running"], "agent": _job["agent"], "name": _job["name"],
            "container": _job["container"], "phase": _job["phase"],
            "steps": [dict(s) for s in _job["steps"]], "step": _job["step"],
            "progress": _job["progress"], "success": _job["success"],
            "message": _job["message"], "detail": _job["detail"],
            "started": _job["started"], "finished": _job["finished"],
        }


def _steps(names):
    steps = [{"name": n, "state": "pending"} for n in names]
    if steps:
        steps[0]["state"] = "active"
    return steps


def _mark(step=None, done=None, state=None):
    with _job_lock:
        order = [s["name"] for s in _job["steps"]]
        if step is not None and step in order:
            idx = order.index(step)
            for i in range(idx):
                if _job["steps"][i]["state"] != "failed":
                    _job["steps"][i]["state"] = "done"
            _job["steps"][idx]["state"] = state or "active"
            _job["step"] = step
        if done is not None and done in order:
            idx = order.index(done)
            _job["steps"][idx]["state"] = state or "done"
            if idx + 1 < len(_job["steps"]):
                _job["steps"][idx + 1]["state"] = "active"
        total = len(order) or 1
        active_idx = next((i for i, s in enumerate(_job["steps"]) if s["state"] == "active"), None)
        if active_idx is not None:
            floor = active_idx / float(total)
        else:
            completed = sum(1 for s in _job["steps"] if s["state"] in ("done", "failed"))
            floor = completed / float(total)
        _job["progress"] = max(float(_job.get("progress") or 0.0), min(1.0, floor))


def _set_active_progress(fraction):
    """Advance progress within the currently active step without ever moving backwards."""
    with _job_lock:
        steps = _job["steps"]
        total = len(steps) or 1
        active_idx = next((i for i, s in enumerate(steps) if s["state"] == "active"), None)
        if active_idx is None:
            return
        frac = max(0.0, min(0.96, float(fraction)))
        target = min(0.99, (active_idx + frac) / float(total))
        _job["progress"] = max(float(_job.get("progress") or 0.0), target)


def _stream(cmd, timeout=3600, phase=None):
    """Run a host command, streaming its output into the job log."""
    _ensure_state_dirs()
    with open(FULL_LOG, "a", encoding="utf-8") as full:
        full.write("$ %s\n" % " ".join(str(c) for c in cmd))
        full.flush()
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1)
        except FileNotFoundError as exc:
            raise SandboxError("command not found: %s" % cmd[0]) from exc
        got = total = 0
        try:
            for raw in proc.stdout:
                clean = _strip_ansi(raw.rstrip("\n")).rstrip()
                line = _redact(clean)
                full.write(line + "\n")
                full.flush()
                if not clean:
                    continue
                if _NOISE.search(clean):
                    continue
                _log(clean)
                match = re.search(r"\((\d+)/(\d+)\)", clean)
                if match:
                    got, total = int(match.group(1)), int(match.group(2))
                    if total:
                        _set_active_progress(0.04 + 0.90 * got / float(total))
                        _set_job(detail=line[:160])
                elif phase:
                    _set_job(detail=line[:160])
        except Exception:  # noqa: BLE001
            pass
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            return 124


# ---------------------------------------------------------------- installs


def _install_hermes(container):
    rc = _stream([INCUS, "exec", container, "--", "bash", "-lc",
                  "pacman -S --noconfirm --needed hermes-desktop"], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("installing hermes-desktop failed (exit %s)" % rc)
    rc, out, _ = _container_root(container, "cat /opt/hermes-desktop/resources/install-stamp.json", timeout=30)
    commit, branch = "", "main"
    if rc == 0:
        try:
            stamp = json.loads(out or "{}")
            candidate = str(stamp.get("commit", ""))
            if re.match(r"^[0-9a-f]{40}$", candidate):
                commit = candidate
            candidate_branch = str(stamp.get("branch", "main") or "main")
            if re.match(r"^[A-Za-z0-9._/-]{1,40}$", candidate_branch) and ".." not in candidate_branch:
                branch = candidate_branch
        except ValueError:
            pass
    if commit:
        inner = (
            "export HOME=/root PATH=/root/.local/bin:/usr/local/bin:$PATH; "
            "npm_config_yes=true bash /usr/share/hermes-desktop/install.sh "
            "--skip-setup --branch %s --commit %s --force-commit --hermes-home /root/.hermes"
        ) % (shlex.quote(branch), shlex.quote(commit))
    else:
        inner = (
            "export HOME=/root PATH=/root/.local/bin:/usr/local/bin:$PATH; "
            "npm_config_yes=true bash /usr/share/hermes-desktop/install.sh "
            "--skip-setup --hermes-home /root/.hermes"
        )
    rc = _stream([INCUS, "exec", container, "--", "bash", "-lc", inner], timeout=2400, phase="install")
    if rc != 0:
        raise SandboxError("Hermes runtime setup failed (exit %s)" % rc)


def _install_openclaw(container):
    rc = _stream([INCUS, "exec", container, "--", "bash", "-lc",
                  "pacman -S --noconfirm --needed openclaw"], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("installing openclaw failed (exit %s)" % rc)
    inner = (
        "export HOME=/root; "
        "bash /usr/share/openclaw/install-cli.sh --install-method npm "
        "--prefix /root/.openclaw --version /usr/share/openclaw/openclaw.tgz --no-onboard"
    )
    rc = _stream([INCUS, "exec", container, "--", "bash", "-lc", inner], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("OpenClaw runtime setup failed (exit %s)" % rc)


def _parse_desktop_meta(text):
    data = {"Name": "", "GenericName": "", "Comment": "", "Exec": "", "Icon": "",
            "Categories": "", "Keywords": "", "Terminal": "", "URL": "",
            "Path": "", "StartupWMClass": "", "NoDisplay": "", "Hidden": "", "Type": ""}
    in_entry = False
    seen_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("["):
            if seen_section and not in_entry:
                break
            seen_section = True
            in_entry = stripped == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        base = re.sub(r"\[.*\]$", "", key.strip())
        if base in data and not data[base]:
            data[base] = value.strip()
    return data


def _clean_exec_line(exec_line):
    value = str(exec_line or "").split(";")[0]
    value = re.sub(r"\s%[fFuUdDnNickvm]", "", value)
    value = value.replace("%%", "%")
    return value.strip().strip('"')


def _package_stems(package):
    package = str(package or "").lower()
    stems = [package]
    for suffix in ("-bin", "-git", "-nightly", "-app", "-desktop"):
        if package.endswith(suffix) and len(package) > len(suffix):
            stems.append(package[:-len(suffix)])
    return stems


_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# GUI apps that refuse to run as root inside Hako's root-in-box model.
# Keyed by executable basename; values are prepended via `env` when missing.
ROOT_GUI_ENV = {
    "zeditor": "ZED_ALLOW_ROOT=true",
}


def _command_tokens(command):
    try:
        return shlex.split(str(command or ""))
    except ValueError:
        return []


def _command_executable(command):
    """Return the executable token, skipping `env` wrappers/assignments."""
    tokens = _command_tokens(command)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "env":
            i += 1
            while i < len(tokens):
                opt = tokens[i]
                if opt == "--":
                    i += 1
                    break
                if opt in ("-u", "--unset", "-C", "--chdir"):
                    i += 2
                    continue
                if opt.startswith("-") or _ENV_ASSIGN_RE.match(opt):
                    i += 1
                    continue
                break
            continue
        if _ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        return tok
    return ""


def _normalize_gui_command(command):
    """Keep leading VAR=value assignments working after `nohup`."""
    text = str(command or "").strip()
    tokens = _command_tokens(text)
    if tokens and _ENV_ASSIGN_RE.match(tokens[0]):
        return "env " + text
    return text


def _apply_root_gui_env(command):
    """Prepend known root-compatibility env overrides for GUI apps."""
    text = str(command or "").strip()
    if not text:
        return text
    exe = os.path.basename(_command_executable(text)).lower()
    assignment = ROOT_GUI_ENV.get(exe)
    if not assignment:
        return text
    key = assignment.split("=", 1)[0]
    tokens = _command_tokens(text)
    if any(_ENV_ASSIGN_RE.match(tok) and tok.startswith(key + "=") for tok in tokens):
        return text
    return "env %s %s" % (assignment, text)


def _exec_program_name(exec_line):
    exe = _command_executable(exec_line)
    return os.path.basename(exe).lower() if exe else ""


def _desktop_entry_score(package, path, meta):
    meta = meta if isinstance(meta, dict) else {}
    stem = os.path.splitext(os.path.basename(str(path or "")))[0].lower()
    exe = _exec_program_name(meta.get("Exec", ""))
    score = 0
    if str(meta.get("Type", "Application") or "Application").strip().lower() != "application":
        score += 100
    if str(meta.get("Hidden", "")).strip().lower() == "true":
        score += 100
    if str(meta.get("NoDisplay", "")).strip().lower() == "true":
        score += 40
    for bad in ("-config", "-settings", "kcmshell", "-helper", "open-with",
                "-portal", "-daemon", "-service", "-mime"):
        if bad in stem or bad in exe:
            score += 15
    best = 50
    stems = _package_stems(package)
    name = str(meta.get("Name", "")).strip().lower()
    for idx, candidate in enumerate(stems):
        if stem == candidate or exe == candidate:
            best = min(best, idx)
        elif stem.startswith(candidate) or exe.startswith(candidate):
            best = min(best, 5 + idx)
    if name and name in stems:
        best = min(best, 2)
    return score + best


def _safe_workdir(value, default="/workspace"):
    text = str(value or "").strip()
    if not text or "\x00" in text or not text.startswith("/") or ".." in text.split("/"):
        return default
    if text != "/" and not re.match(r"^/[A-Za-z0-9._+@/-]+$", text):
        return default
    return text


def _resolve_package_command(container, package):
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc",
                         "pacman -Qlq %s" % shlex.quote(package)], timeout=120)
    if rc != 0:
        return "", "tui", {}
    files = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    desktops = [f for f in files if f.endswith(".desktop") and "/applications/" in f]
    command = ""
    meta = {}
    if desktops:
        def quick_key(path):
            low = path.lower()
            return (sum(1 for bad in ("-config", "-settings", "kcmshell", "-helper",
                                      "open-with", "-portal", "-daemon")
                        if bad in low), low)

        entries = []
        for path in sorted(desktops, key=quick_key)[:12]:
            rc2, text, _ = _incus(["exec", container, "--", "cat", path], timeout=30)
            if rc2 != 0:
                continue
            parsed = _parse_desktop_meta(text or "")
            parsed["_desktop_stem"] = os.path.splitext(os.path.basename(path))[0]
            entries.append((_desktop_entry_score(package, path, parsed), path, parsed))
        entries.sort(key=lambda item: (item[0], item[1]))
        for _score, _path, parsed in entries:
            candidate = _clean_exec_line(parsed.get("Exec", "")) if parsed.get("Exec") else ""
            if candidate and _command_valid(container, candidate):
                command = candidate
                meta = parsed
                break
        if not meta and entries:
            meta = entries[0][2]
    if not command:
        bins = []
        for f in files:
            if re.match(r"^/usr(/local)?/(s?bin)/[^/]+$", f) or re.match(r"^/opt/[^/]+/(s?bin)/[^/]+$", f):
                bins.append(f)
        stems = _package_stems(package)

        def rank(path):
            name = os.path.basename(path)
            for i, stem in enumerate(stems):
                if name == stem:
                    return i
            for i, stem in enumerate(stems):
                if name.startswith(stem):
                    return 10 + i
            return 50 + len(name)

        bins.sort(key=rank)
        for candidate in bins[:8]:
            name = os.path.basename(candidate)
            if _command_valid(container, name):
                command = name
                break
    app_type = "tui"
    if meta and str(meta.get("Terminal", "")).lower() != "true":
        app_type = "gui"
    if app_type == "gui":
        command = _apply_root_gui_env(command)
    return command, app_type, meta


def _command_valid(container, command):
    if not command:
        return False
    exe = _command_executable(command)
    if not exe:
        return False
    probe = "test -x %s && echo ok" % shlex.quote(exe) if exe.startswith("/") else \
            "command -v %s >/dev/null 2>&1 && echo ok" % shlex.quote(exe)
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc", probe], timeout=30)
    return rc == 0 and "ok" in (out or "")


def _do_install(agent_id, params=None):
    params = params or {}
    custom = params.get("custom") is True or agent_id == "custom"
    empty_request = params.get("empty") is True or agent_id == "empty"
    try:
        if empty_request:
            raw_name = str(params.get("name", "")).strip()
            if not _valid_empty_name(raw_name):
                raise SandboxError("Empty box name must be 1–32 characters: letters, numbers, spaces or . _ -")
            defn = _empty_def_for_name(raw_name)
            agent_id = defn["id"]
            if (os.path.exists(os.path.join(CUSTOM_DIR, "%s.json" % agent_id))
                    or _container_state(defn["container"])["exists"]):
                raise SandboxError("an empty box named \"%s\" already exists" % defn["name"])
            package = ""
        elif custom:
            package = str(params.get("package", "")).strip()
            if not _valid_pkg(package):
                raise SandboxError("invalid package name: %s" % package)
            slug = _slug_for(package)
            agent_id = "custom-" + slug
            if os.path.exists(os.path.join(CUSTOM_DIR, "%s.json" % agent_id)):
                raise SandboxError("%s is already boxed" % package)
            defn = {
                "id": agent_id,
                "name": package,
                "vendor": "Custom agent",
                "tagline": "Boxed package · %s" % package,
                "description": "Installed from the Arch/Omarchy repositories into its own "
                               "Hako box, with a badged launcher in your menu.",
                "type": "auto",
                "icon": os.path.join(ASSETS_DIR, "badge.png"),
                "icon_extracted": False,
                "builtin": False,
                "container": PREFIX + agent_id,
                "package": package,
                "command": str(params.get("command", "")).strip(),
                "host_config": "",
            }
        else:
            defn = _get_def(agent_id)
            container_existing = _container_state(defn["container"])
            if container_existing["exists"]:
                raise SandboxError("%s is already boxed" % defn["name"])
            package = defn.get("package", "") or ""

        container = defn["container"]
        if not _valid_container(container):
            raise SandboxError("bad container name")
        name = defn.get("name", agent_id)
        empty = defn.get("type") == "empty"
        install_step = "Installing base tools" if empty else "Installing " + name
        final_step = "Wiring workspace" if empty else "Wiring launcher"

        _log_reset()
        _set_job(
            running=True, agent=agent_id, name=name, container=container, phase="prepare",
            steps=_steps([
                "Preparing",
                "Container: " + container,
                install_step,
                final_step,
            ]),
            step="Preparing", progress=0.0, success=None, message="", detail="",
            started=int(time.time()), finished=0,
        )
        _log("Boxing %s into %s" % (name, container))

        _mark(step="Preparing")
        _set_job(detail="Checking Incus profile %s…" % PROFILE)
        _log("Checking Incus profile %s…" % PROFILE)
        _prepare_profile()
        _mark(done="Preparing")
        _set_job(detail="Preparing container %s…" % container)
        _log("Preparing box %s…" % container)
        _ensure_container(container, log=_log)
        _log("Container %s ready" % container)
        _mark(done="Container: " + container)
        _mark(step=install_step)
        if empty:
            detail = "Installing workbench tools in %s…" % container
        else:
            detail = "Installing %s in %s…" % (package or name, container)
        _set_job(detail=detail)

        if agent_id == "hermes":
            _install_hermes(container)
        elif agent_id == "openclaw":
            _install_openclaw(container)
        elif empty:
            pkgs = " ".join(shlex.quote(pkg) for pkg in EMPTY_BOX_PACKAGES)
            _log("Installing workbench tools: %s" % " ".join(EMPTY_BOX_PACKAGES))
            rc = _stream([INCUS, "exec", container, "--", "bash", "-lc",
                          "HOME=/root pacman -S --noconfirm --needed %s" % pkgs],
                         timeout=1800, phase="install")
            if rc != 0:
                raise SandboxError("installing base tools failed (exit %s)" % rc)
            _container_root(container, "mkdir -p /root/.hako && touch %s" % SETUP_MARKER, timeout=30)
        else:
            rc = _stream([INCUS, "exec", container, "--", "bash", "-lc",
                          "HOME=/root pacman -S --noconfirm --needed %s" % shlex.quote(package)],
                         timeout=1800, phase="install")
            if rc != 0:
                raise SandboxError("installing %s failed (exit %s)" % (package, rc))
            command, app_type, meta = _resolve_package_command(container, package)
            override = str(defn.get("command", "")).strip()
            if override:
                if not _command_valid(container, override):
                    raise SandboxError("command not found in box: %s" % override)
                command = override
            if not command:
                raise SandboxError("could not find a launch command for %s" % package)
            command = _apply_root_gui_env(command)
            defn["command"] = command
            defn["type"] = app_type
            if meta.get("Name"):
                defn["name"] = _clean_meta(meta["Name"], 60)
            if meta.get("Comment"):
                defn["tagline"] = _clean_meta(meta["Comment"], 120)
            if meta.get("StartupWMClass"):
                wm_class = _clean_meta(meta["StartupWMClass"], 120)
                if wm_class:
                    defn["startup_wm_class"] = wm_class
            if meta.get("Path"):
                workdir = _safe_workdir(meta["Path"], "")
                if workdir:
                    defn["workdir"] = workdir
            icon_path = _resolve_package_card_icon(container, package, meta, agent_id)
            if icon_path:
                defn["icon"] = icon_path
                defn["icon_extracted"] = True
            _runtime_set(agent_id, command=command, type=app_type,
                         name=defn["name"], tagline=defn["tagline"])
        _mark(done=install_step)
        _mark(step=final_step)
        _set_job(detail="Wiring workspace /workspace…" if empty else "Wiring launcher and workspace…")

        _container_root(container, "mkdir -p /root/.hako && chmod 700 /root/.hako", timeout=30)
        _ensure_workspace_device(container, agent_id)

        if custom or empty:
            os.makedirs(CUSTOM_DIR, exist_ok=True)
            _write_private(os.path.join(CUSTOM_DIR, "%s.json" % agent_id), json.dumps(defn, indent=2))

        if not empty:
            _wire_agent(defn)
        _mark(done=final_step)
        if empty:
            message = "Empty box \"%s\" is ready in %s — open its terminal to work inside." % (name, container)
            _log("Done: Empty box \"%s\" is ready in %s" % (name, container))
        else:
            message = "%s is boxed in %s" % (name, container)
            _log("Done: %s is boxed in %s" % (name, container))
        _set_job(
            running=False, phase="done", success=True, progress=1.0,
            message=message,
            finished=int(time.time()),
        )
    except Exception as exc:  # noqa: BLE001
        _log("ERROR: %s" % exc)
        with _job_lock:
            for step in _job["steps"]:
                if step["name"] == _job["step"]:
                    step["state"] = "failed"
        _set_job(running=False, phase="failed", success=False, message=str(exc),
                 finished=int(time.time()))


# ---------------------------------------------------------------- opening agents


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
    args = [XDG_TERM, "--app-id=%s" % app_id]
    if title:
        args += ["--title=%s" % title]
    if hold:
        args.append("--hold")
    args += ["--"] + list(argv)
    _spawn_detached(args)


def _open_browser(url):
    if OMARCHY_BROWSER:
        _spawn_detached([OMARCHY_BROWSER, url])
    else:
        _spawn_detached([XDG_OPEN, url])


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
    rc, out, err = _container_root(container, inner, timeout=30)
    if rc != 0:
        raise SandboxError("failed to start gateway: %s" % (err or out).strip())
    deadline = time.time() + 35
    while time.time() < deadline:
        data = _dashboard_json(container)
        if data and data.get("ok"):
            return True
        time.sleep(2)
    raise SandboxError("OpenClaw gateway did not become ready — check agent logs")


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
    if _device_exists(container, PROXY_DEVICE) and isinstance(stored, int) and stored > 0:
        return stored
    if _device_exists(container, PROXY_DEVICE):
        try:
            _incus(["config", "device", "remove", container, PROXY_DEVICE], timeout=30)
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
        "config", "device", "add", container, PROXY_DEVICE, "proxy",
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
    _ensure_started(container)
    _ensure_clipboard_tools_async(container)
    if defn.get("type") == "empty":
        os.execvp(INCUS, [INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"])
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
    os.execvp(INCUS, [INCUS, "exec", container, "--", "bash", "-lc", command])


def _open_rpc(agent_id):
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_started(container)
    _ensure_clipboard_tools_async(container)
    if defn.get("type") == "empty":
        _spawn_terminal(
            "TUI.hako.%s" % agent_id,
            "%s · Hako" % defn.get("name", agent_id),
            [INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"],
        )
        return {"opened": "terminal"}
    if defn.get("builtin") and agent_id == "openclaw":
        return _open_web(agent_id, defn)
    wrapper = os.path.join(BIN_DIR, "hako-%s" % agent_id)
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


# ---------------------------------------------------------------- terminal scripts


def _terminal_finish_script(agent_id):
    return (
        'echo; read -r -p "Press Enter to close this window…" _ || true; '
        'omarchy-shell shell summon %s "{}" >/dev/null 2>&1 || true'
    ) % shlex.quote(PLUGIN_ID)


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
        ).format(c=shlex.quote(container), setup=shlex.quote(setup_cmd), marker=SETUP_MARKER)
    else:
        watch = (
            "incus exec -t {c} -- bash -lc {setup} || true\n"
            "incus exec {c} -- bash -lc 'mkdir -p /root/.hako && touch {marker}'\n"
        ).format(c=shlex.quote(container), setup=shlex.quote(setup_cmd), marker=SETUP_MARKER)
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


# ---------------------------------------------------------------- status rows


def _box_kind(defn):
    """Stable user-facing box kind/interface metadata for cards and detail."""
    app_type = str(defn.get("type", "tui") or "tui")
    if app_type == "empty":
        return {
            "kind": "empty",
            "kind_label": "Empty box",
            "mode": "shell",
            "mode_label": "Terminal",
            "badge_label": "Empty box",
        }
    if defn.get("builtin"):
        web = defn.get("id") == "openclaw"
        mode = "web" if web else ("gui" if app_type == "gui" else "tui")
        mode_label = "Web UI" if web else ("GUI" if app_type == "gui" else "TUI")
        return {
            "kind": "agent",
            "kind_label": "Agent",
            "mode": mode,
            "mode_label": mode_label,
            "badge_label": "Agent · " + mode_label,
        }
    if app_type == "gui":
        return {
            "kind": "gui_app",
            "kind_label": "GUI app",
            "mode": "gui",
            "mode_label": "GUI",
            "badge_label": "GUI app",
        }
    return {
        "kind": "tui_app",
        "kind_label": "TUI app",
        "mode": "tui",
        "mode_label": "TUI",
        "badge_label": "TUI app",
    }


def _agent_row(defn, containers):
    agent_id = defn["id"]
    container = defn["container"]
    state = containers.get(container, {"exists": False, "status": "missing", "ipv4": ""})
    workspace = _workspace_path(agent_id)
    kind_info = _box_kind(defn)
    row = {
        "id": agent_id,
        "name": defn.get("name", agent_id),
        "vendor": defn.get("vendor", ""),
        "tagline": defn.get("tagline", ""),
        "description": defn.get("description", ""),
        "builtin": bool(defn.get("builtin", False)),
        "container": container,
        "type": defn.get("type", "tui"),
        "kind": kind_info["kind"],
        "kind_label": kind_info["kind_label"],
        "mode": kind_info["mode"],
        "mode_label": kind_info["mode_label"],
        "badge_label": kind_info["badge_label"],
        "icon": _box_icon_effective(defn, agent_id),
        "custom_icon": bool(_box_icon_override(agent_id)),
        "boxed": bool(state["exists"]),
        "exists": bool(state["exists"]),
        "status": state["status"],
        "ipv4": state.get("ipv4", ""),
        "configured": False,
        "gateway": False,
        "mem_anon": 0,
        "mem_file": 0,
        "mem_current": 0,
        "workspace": workspace,
        "workspace_exists": os.path.isdir(workspace),
        "snapshots": [],
        "has_host_config": _has_host_config(defn),
        "package": defn.get("package", ""),
        "command": defn.get("command", ""),
    }
    if not state["exists"]:
        return row
    row["snapshots"] = _snapshots(container)
    if state["status"] == "running":
        markers = ""
        try:
            rc, out, _ = _incus([
                "exec", container, "--", "sh", "-c",
                "echo c:$([ -f /root/.openclaw/openclaw.json ] && echo 1 || echo 0); "
                "echo m:$([ -f %s ] && echo 1 || echo 0); "
                "echo g:$(pgrep -f 'openclaw-gatewa[y]' >/dev/null 2>&1 && echo 1 || echo 0)" % SETUP_MARKER,
            ], timeout=20)
            if rc == 0:
                markers = out or ""
        except SandboxError:
            markers = ""
        configured = "m:1" in markers
        if agent_id == "openclaw" and "c:1" in markers:
            configured = True
        if not defn.get("builtin", False) or defn.get("type") == "empty":
            configured = True  # custom packages and the Empty box have no setup wizard
        row["configured"] = configured
        row["gateway"] = "g:1" in markers
        mem = _container_memory(container)
        row["mem_anon"], row["mem_file"], row["mem_current"] = mem["anon"], mem["file"], mem["current"]
    return row


# ---------------------------------------------------------------- rpc methods


def rpc_ping(params):
    return {"ok": True}


def _settings_payload():
    host = _host_resources()
    settings = _load_settings()
    return {
        "settings": settings,
        "defaults": dict(DEFAULT_SETTINGS),
        "host": host,
        "profile": _profile_summary(settings),
    }


def rpc_settings_get(params):
    return _settings_payload()


def rpc_settings_update(params):
    previous = _load_settings()
    updated = _validate_settings(params if isinstance(params, dict) else {}, base=previous)
    _write_private(SETTINGS_FILE, json.dumps(updated, indent=2))
    try:
        prepared = _prepare_profile(force=True)
    except Exception:
        try:
            _write_private(SETTINGS_FILE, json.dumps(previous, indent=2))
            _prepare_profile(force=True)
        except Exception:  # noqa: BLE001 — best-effort rollback
            pass
        raise
    if updated.get("autostart") != previous.get("autostart"):
        _clear_launch_autostart_overrides()
    payload = _settings_payload()
    payload["profile_result"] = prepared
    return payload


def rpc_system_status(params):
    have_bin = bool(shutil.which("incus"))
    incus_ok, incus_err = _incus_available() if have_bin else (False, "incus is not installed")
    info = {
        "incus_present": have_bin,
        "incus_ok": incus_ok,
        "incus_error": incus_err,
        "tools_missing": _missing_tools(),
        "uid": os.getuid(),
        "profile": PROFILE,
        "profile_ok": False,
        "profile_updated": False,
        "profile_error": "",
        "ready": False,
        "job": _job_snapshot(),
    }
    info.update(_settings_payload())
    if incus_ok:
        try:
            prepared = _prepare_profile()
            info["profile_ok"] = bool(prepared.get("ok"))
            info["profile_updated"] = bool(prepared.get("updated"))
        except Exception as exc:  # noqa: BLE001
            info["profile_error"] = str(exc)
        try:
            info["icons_refreshed"] = _refresh_icons_if_needed()
        except Exception:  # noqa: BLE001 — icon refresh is best-effort
            info["icons_refreshed"] = False
        try:
            info["launchers_migrated"] = _migrate_terminal_launchers()
        except Exception:  # noqa: BLE001 — launcher migration is best-effort
            info["launchers_migrated"] = False
        try:
            info["root_gui_env_migrated"] = _migrate_root_gui_commands()
        except Exception:  # noqa: BLE001 — command migration is best-effort
            info["root_gui_env_migrated"] = False
    info["ready"] = bool(info["incus_ok"] and info["profile_ok"])
    return info


def rpc_system_host_setup(params):
    script = os.path.join(PLUGIN_DIR, "scripts", "host-prepare.sh")
    if not os.path.exists(script):
        raise SandboxError("host setup script missing")
    _spawn_terminal("TUI.hako.hostsetup", "Hako · Incus setup", ["bash", script])
    return {"started": True}


def rpc_agents_list(params):
    containers = _containers_map()
    rows = []
    for defn in _all_defs():
        try:
            rows.append(_agent_row(defn, containers))
        except Exception:  # noqa: BLE001
            continue
    return rows


def _begin_job(agent_id, name, container, empty=False):
    """Seed the job synchronously so the UI can show progress immediately."""
    install_step = "Installing base tools" if empty else "Installing " + str(name)
    final_step = "Wiring workspace" if empty else "Wiring launcher"
    _log_reset()
    _set_job(
        running=True, agent=agent_id, name=str(name), container=container, phase="prepare",
        steps=_steps(["Preparing", "Container: " + container, install_step, final_step]),
        step="Preparing", progress=0.0, success=None, message="",
        detail="Checking Incus profile %s…" % PROFILE,
        started=int(time.time()), finished=0,
    )


def rpc_agent_install(params):
    agent_id = str(params.get("id", "")).strip()
    if agent_id == "empty":
        raw_name = str(params.get("name", "")).strip()
        if not _valid_empty_name(raw_name):
            raise SandboxError("Empty box name must be 1–32 characters: letters, numbers, spaces or . _ -")
        defn = _empty_def_for_name(raw_name)
        if (os.path.exists(os.path.join(CUSTOM_DIR, "%s.json" % defn["id"]))
                or _container_state(defn["container"])["exists"]):
            raise SandboxError("an empty box named \"%s\" already exists" % defn["name"])
        if _job_snapshot()["running"]:
            raise SandboxError("another box job is already running")
        _begin_job(defn["id"], defn["name"], defn["container"], empty=True)
        threading.Thread(target=_do_install, args=("empty", {
            "empty": True, "name": raw_name,
        }), daemon=True).start()
        return {"started": True, "id": defn["id"]}
    if agent_id == "custom":
        package = str(params.get("package", "")).strip()
        if not _valid_pkg(package):
            raise SandboxError("package name must be a valid Arch package (lowercase, no spaces)")
        if not _job_snapshot()["running"]:
            custom_id = "custom-" + _slug_for(package)
            _begin_job(custom_id, package, PREFIX + custom_id)
            threading.Thread(target=_do_install, args=("custom", {
                "custom": True, "package": package,
                "command": str(params.get("command", "")).strip(),
            }), daemon=True).start()
            return {"started": True, "id": custom_id}
        raise SandboxError("another box job is already running")
    defn = _get_def(agent_id)
    if _container_state(defn["container"])["exists"]:
        raise SandboxError("%s is already boxed" % defn["name"])
    if _job_snapshot()["running"]:
        raise SandboxError("another box job is already running")
    _begin_job(agent_id, defn["name"], defn["container"], empty=defn.get("type") == "empty")
    threading.Thread(target=_do_install, args=(agent_id, {}), daemon=True).start()
    return {"started": True, "id": agent_id}


def rpc_agent_setup(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    if not defn.get("setup_cmd"):
        raise SandboxError("%s has no setup wizard" % defn.get("name", agent_id))
    _ensure_started(defn["container"])
    _ensure_clipboard_tools_async(defn["container"])
    _spawn_setup_terminal(agent_id, defn)
    return {"started": True, "id": agent_id}


def rpc_agent_open(params):
    agent_id = str(params.get("id", "")).strip()
    return _open_rpc(agent_id)


def rpc_agent_open_cli(params):
    return _open_rpc(str(params.get("id", "")).strip())


def rpc_agent_shell(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_started(container)
    _ensure_clipboard_tools_async(container)
    name = _clean_meta(defn.get("name", agent_id), 60)
    _spawn_terminal(
        "TUI.hako.shell",
        "%s · box shell" % name,
        [INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"],
    )
    return {"started": True}


def rpc_agent_workspace(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    path = _workspace_path(agent_id)
    os.makedirs(path, exist_ok=True)
    _spawn_detached([XDG_OPEN, path])
    return {"path": path}


def rpc_packages_search(params):
    query = str(params.get("query", "")).strip().lower()
    if len(query) < 2:
        return {"query": query, "results": []}
    if not _valid_search(query):
        raise SandboxError("search needs 2+ lowercase letters, digits or . _ + -")
    try:
        limit = int(params.get("limit", 6))
    except (TypeError, ValueError):
        limit = 6
    limit = max(1, min(limit, 12))
    return {"query": query, "results": _pacman_search(query, limit)}


def rpc_agent_gateway(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    action = str(params.get("action", "status")).strip()
    container = defn["container"]
    _ensure_started(container)
    if action == "start":
        _ensure_gateway(container)
    elif action == "stop":
        _container_root(container, "pkill -f 'openclaw-gatewa[y]' || true", timeout=20)
        time.sleep(1)
    return {"gateway": _gateway_running(container)}


def rpc_agent_snapshot(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    container = defn["container"]
    action = str(params.get("action", "list")).strip()
    name = str(params.get("name", "")).strip()
    if not _container_state(container)["exists"]:
        raise SandboxError("box does not exist")
    if action == "list":
        return {"snapshots": _snapshots(container)}
    if action == "create":
        if not name:
            name = "checkpoint-" + time.strftime("%Y%m%d-%H%M%S")
        if not _valid_snapshot(name):
            raise SandboxError("invalid checkpoint name")
        rc, out, err = _incus(["snapshot", "create", container, name], timeout=300)
        if rc != 0:
            raise SandboxError("checkpoint failed: %s" % (err or out).strip())
        return {"snapshots": _snapshots(container), "created": name}
    if not _valid_snapshot(name):
        raise SandboxError("invalid checkpoint name")
    if action == "delete":
        rc, out, err = _incus(["snapshot", "delete", container, name], timeout=120)
        if rc != 0:
            raise SandboxError("delete checkpoint failed: %s" % (err or out).strip())
        return {"snapshots": _snapshots(container)}
    if action == "restore":
        state = _container_state(container)
        was_running = state["status"] == "running"
        if was_running:
            rc, out, err = _incus(["stop", container], timeout=180)
            if rc != 0:
                raise SandboxError("stop before restore failed: %s" % (err or out).strip())
        rc, out, err = _incus(["snapshot", "restore", container, name], timeout=600)
        if rc != 0:
            if was_running:
                _incus(["start", container], timeout=180)
            raise SandboxError("restore failed: %s" % (err or out).strip())
        if was_running:
            _incus(["start", container], timeout=180)
        return {"snapshots": _snapshots(container), "restored": name}
    raise SandboxError("unknown snapshot action: %s" % action)


def rpc_agent_import_host(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_started(container)
    rel = defn.get("host_config") or ""
    if not rel or agent_id not in ("hermes", "openclaw"):
        raise SandboxError("%s has no host config to import" % defn.get("name", agent_id))
    src = os.path.join(HOME, rel)
    if not os.path.isdir(src):
        raise SandboxError("no %s folder on this PC" % rel)
    if agent_id == "hermes":
        names = ["config.yaml", ".env", "SOUL.md", "USER.md", "MEMORY.md", "memories",
                 "skills", "cron", "plugins", "sessions", "state.db", "projects.db"]
    else:
        names = ["openclaw.json", "credentials", "credentials.json", "agents", "memory",
                 "workspace", "devices", "identity", "skills"]
    members = ["%s/%s" % (rel, name) for name in names if os.path.exists(os.path.join(src, name))]
    if not members:
        raise SandboxError("nothing to import from ~/%s" % rel)
    excludes = ["--exclude=node_modules", "--exclude=logs", "--exclude=cache",
                "--exclude=browser", "--exclude=*.log"]
    tar = subprocess.Popen(["tar", "-C", HOME] + excludes + ["-cf", "-"] + members,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    inc = subprocess.Popen([INCUS, "exec", container, "--", "tar", "-xf", "-", "-C", "/root"],
                           stdin=tar.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if tar.stdout:
        tar.stdout.close()
    inc_rc = inc.wait()
    tar.wait()
    if inc_rc != 0:
        raise SandboxError("importing host config failed")
    _container_root(container, "mkdir -p /root/.hako && touch %s" % SETUP_MARKER, timeout=20)
    if agent_id == "openclaw":
        _ensure_gateway(container)
    return {"imported": True, "from": src}


def _icon_rpc_target(params):
    agent_id = str((params or {}).get("id", "")).strip()
    defn = _get_def(agent_id)
    if not _container_state(defn["container"])["exists"]:
        raise SandboxError("box does not exist")
    return agent_id, defn


def rpc_agent_pick_icon(params):
    agent_id, defn = _icon_rpc_target(params)
    title = "Choose an icon for %s" % _clean_meta(defn.get("name", agent_id), 60)
    src = _pick_image_file(title)
    if not src:
        return {"id": agent_id, "canceled": True}
    _apply_custom_icon(agent_id, defn, src)
    result = _refresh_box_icon(defn)
    result.update({"id": agent_id, "canceled": False})
    return result


def rpc_agent_set_icon_url(params):
    agent_id, defn = _icon_rpc_target(params)
    value = str((params or {}).get("url", "")).strip()
    if not value:
        raise SandboxError("enter an icon URL or website URL")
    ext, raw, source = _resolve_icon_from_url(value)
    _apply_custom_icon_bytes(agent_id, defn, ext, raw)
    result = _refresh_box_icon(defn)
    result.update({"id": agent_id, "source": source})
    return result


def rpc_agent_update_info(params):
    params = params if isinstance(params, dict) else {}
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    if not _container_state(defn["container"])["exists"]:
        raise SandboxError("box does not exist")
    updated = _update_box_info(agent_id, params)
    return {
        "id": agent_id,
        "name": updated.get("name", agent_id),
        "tagline": updated.get("tagline", ""),
        "description": updated.get("description", ""),
        "command": updated.get("command", ""),
    }


def rpc_agent_reset_icon(params):
    agent_id, defn = _icon_rpc_target(params)
    _remove_override_icons(agent_id)
    result = _refresh_box_icon(defn)
    result.update({"id": agent_id})
    return result


def rpc_agent_remove(params):
    agent_id = str(params.get("id", "")).strip()
    if not _valid_id(agent_id):
        raise SandboxError("invalid agent id")
    defn = _get_def(agent_id)
    container = defn["container"]
    removed = []
    removed += _remove_launcher(agent_id)
    if _container_state(container)["exists"]:
        rc, out, err = _incus(["delete", container, "-f"], timeout=600)
        if rc != 0:
            raise SandboxError("delete box failed: %s" % (err or out).strip())
        removed.append(container)
    for path in [
        os.path.join(RUNTIME_DIR, "%s.json" % agent_id),
        os.path.join(CUSTOM_DIR, "%s.json" % agent_id),
        os.path.join(META_DIR, "%s.json" % agent_id),
        os.path.join(ICONS_DIR, "%s.png" % agent_id),
    ] + _override_icon_files(agent_id):
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass
    return {"removed": removed, "workspace_kept": _workspace_path(agent_id)}


def rpc_install_status(params):
    return _job_snapshot()


def rpc_log_tail(params):
    try:
        lines = int(params.get("lines", 200))
    except (TypeError, ValueError):
        lines = 200
    lines = max(1, min(lines, 1500))
    if not os.path.exists(LOG):
        return {"text": ""}
    with open(LOG, "r", encoding="utf-8", errors="replace") as fh:
        content = fh.readlines()
    return {"text": "".join(content[-lines:])}


_METHODS = {
    "ping": rpc_ping,
    "system.status": rpc_system_status,
    "system.host_setup": rpc_system_host_setup,
    "settings.get": rpc_settings_get,
    "settings.update": rpc_settings_update,
    "agents.list": rpc_agents_list,
    "agent.install": rpc_agent_install,
    "agent.setup": rpc_agent_setup,
    "agent.open": rpc_agent_open,
    "agent.shell": rpc_agent_shell,
    "agent.workspace": rpc_agent_workspace,
    "agent.gateway": rpc_agent_gateway,
    "agent.snapshot": rpc_agent_snapshot,
    "agent.import_host": rpc_agent_import_host,
    "agent.pick_icon": rpc_agent_pick_icon,
    "agent.set_icon_url": rpc_agent_set_icon_url,
    "agent.reset_icon": rpc_agent_reset_icon,
    "agent.update_info": rpc_agent_update_info,
    "agent.remove": rpc_agent_remove,
    "packages.search": rpc_packages_search,
    "install.status": rpc_install_status,
    "log.tail": rpc_log_tail,
}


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
            _attach_cli(argv[2])
            return 0
        if len(argv) >= 3 and argv[1] == "--open":
            result = _open_rpc(argv[2])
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
    _ensure_state_dirs()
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
