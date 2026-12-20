"""Hako backend: profiles."""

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
        base = dict(config.DEFAULT_SETTINGS)
    if not isinstance(params, dict):
        params = {}
    out = {}
    for key, default in config.DEFAULT_SETTINGS.items():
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
    out = dict(config.DEFAULT_SETTINGS)
    raw = _read_json(config.SETTINGS_FILE, {})
    if not isinstance(raw, dict):
        return out
    for key in config.DEFAULT_SETTINGS:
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
        from . import containers as _containers
        for state in _containers._containers_map().values():
            boxes += 1
            if state.get("status") == "running":
                running += 1
    except Exception:  # noqa: BLE001 — profile info must not break settings
        pass
    return {
        "name": config.PROFILE,
        "shared": True,
        "boxes": boxes,
        "running": running,
        "limits": _profile_limit_lines(settings),
        "command": "incus profile show %s" % config.PROFILE,
    }


def _render_profile():
    uid, gid = os.getuid(), os.getgid()
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % uid
    wayland = os.environ.get("WAYLAND_DISPLAY") or _detect_wayland(runtime_dir)
    wayland = os.path.basename(wayland) or "wayland-1"
    display = os.environ.get("DISPLAY", ":0")
    match = re.search(r":(\d+)", display)
    x11_socket = "/tmp/.X11-unix/X%s" % (match.group(1) if match else "0")
    with open(config.PROFILE_TEMPLATE, "r", encoding="utf-8") as fh:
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
    rc, _, _ = _incus(["profile", "show", config.PROFILE], timeout=30)
    return rc == 0


def _clear_launch_autostart_overrides():
    """Let existing boxes inherit boot.autostart from the shared profile."""
    try:
        from . import containers as _containers
        containers = _containers._containers_map()
    except Exception:  # noqa: BLE001 — best-effort migration
        return
    for name in containers:
        try:
            _incus(["config", "unset", name, "boot.autostart"], timeout=30)
        except SandboxError:
            pass


def _prepare_profile(force=False):
    """Ensure the Incus profile exists and matches this host's rendered template."""
    if not os.path.exists(config.PROFILE_TEMPLATE):
        raise SandboxError("profile template missing: %s" % config.PROFILE_TEMPLATE)
    rendered = _render_profile()
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    exists = _profile_exists()
    try:
        with open(config.PROFILE_HASH_FILE, "r", encoding="utf-8") as fh:
            stored = fh.read().strip()
    except OSError:
        stored = ""
    if exists and stored == digest and not force:
        return {"ok": True, "exists": True, "updated": False}
    if exists:
        rc, out, err = _incus(["profile", "edit", config.PROFILE], timeout=60, input_text=rendered)
        if rc != 0:
            raise SandboxError("failed to update Incus profile %s: %s" % (config.PROFILE, (err or out).strip()))
        updated = True
    else:
        rc, out, err = _incus(["profile", "create", config.PROFILE], timeout=60, input_text=rendered)
        if rc != 0:
            raise SandboxError("failed to create Incus profile %s: %s" % (config.PROFILE, (err or out).strip()))
        updated = True
    try:
        _write_private(config.PROFILE_HASH_FILE, digest)
    except OSError:
        pass
    return {"ok": True, "exists": True, "updated": updated}


def _missing_tools():
    return [tool for tool in config.REQUIRED_HOST_TOOLS if shutil.which(tool) is None]


def _incus_available():
    if shutil.which("incus") is None and not os.path.exists(config.INCUS):
        return False, "incus is not installed"
    try:
        rc, out, err = _incus(["info"], timeout=15)
    except SandboxError as exc:
        return False, str(exc)
    if rc != 0:
        msg = (err or out).strip().splitlines()
        return False, (msg[0] if msg else "cannot talk to the Incus daemon")
    return True, ""


__all__ = ['_detect_wayland', '_host_resources', '_parse_int_setting', '_parse_bool_setting', '_validate_settings', '_load_settings', '_format_memory_limit', '_profile_limit_lines', '_profile_summary', '_render_profile', '_profile_exists', '_clear_launch_autostart_overrides', '_prepare_profile', '_missing_tools', '_incus_available']
