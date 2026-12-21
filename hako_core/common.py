"""Hako backend: common."""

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
    return _run([config.INCUS] + args, timeout=timeout, input_text=input_text, binary=binary)


def _container_root(container, command, timeout=300):
    """Run a shell command as root inside a box (login shell so /etc/profile applies)."""
    return _incus(["exec", container, "--", "bash", "-lc", command], timeout=timeout)


def _ensure_state_dirs():
    for d in (config.STATE_DIR, config.CUSTOM_DIR, config.META_DIR, config.RUNTIME_DIR, config.ICONS_DIR, config.ICON_OVERRIDE_DIR, config.BASELINE_DIR, config.AGENTS_ROOT):
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            pass
    try:
        os.chmod(config.STATE_DIR, 0o700)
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
    data = _read_json(os.path.join(config.RUNTIME_DIR, "%s.json" % agent_id), {}) or {}
    return data.get(key, default)


def _runtime_set(agent_id, **kw):
    path = os.path.join(config.RUNTIME_DIR, "%s.json" % agent_id)
    data = _read_json(path, {}) or {}
    data.update(kw)
    _write_private(path, json.dumps(data, indent=2))


_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,48}$")


_PKG_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@_+.-]{0,79}$")


_SNAP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")


_CONTAINER_RE = re.compile(r"^hako-[a-z0-9][a-z0-9._-]{0,48}$")


_SEARCH_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@_+.-]{1,39}$")


_EMPTY_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$")


_ICON_NAME_RE = re.compile(r"^[A-Za-z0-9_@+.-]{1,80}$")


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _desktop_access_enabled(state):
    """Whether a box explicitly opted in to host desktop proxies."""
    if not isinstance(state, dict):
        return False
    cfg = state.get("config")
    if not isinstance(cfg, dict):
        return False
    return str(cfg.get(config.DESKTOP_ACCESS_KEY, "")).strip().lower() in ("true", "on", "yes", "1")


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
    for path in (config.LOG, config.FULL_LOG):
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
    _append_log(config.LOG, _redact(str(msg)))


def _log_full(msg):
    _append_log(config.FULL_LOG, _redact(str(msg)))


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
    with open(config.FULL_LOG, "a", encoding="utf-8") as full:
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


__all__ = ['_run', '_incus', '_container_root', '_ensure_state_dirs', '_write_private', '_read_json', '_runtime_get', '_runtime_set', '_desktop_access_enabled', '_ID_RE', '_PKG_RE', '_SNAP_RE', '_CONTAINER_RE', '_SEARCH_RE', '_EMPTY_NAME_RE', '_ICON_NAME_RE', '_ANSI_RE', '_valid_id', '_valid_pkg', '_valid_snapshot', '_valid_search', '_valid_empty_name', '_valid_container', '_slug_for', '_clean_meta', '_ANSI', '_NOISE', '_SECRET_RE', '_strip_ansi', '_redact', '_log_reset', '_append_log', '_log', '_log_full', '_job_lock', '_job', '_set_job', '_job_snapshot', '_steps', '_mark', '_set_active_progress', '_stream']
