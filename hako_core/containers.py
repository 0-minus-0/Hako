"""Hako backend: containers."""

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
from .profiles import *  # noqa: F401,F403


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
                if not name.startswith(config.PREFIX):
                    continue
                ipv4 = ""
                for addr in ((row.get("state") or {}).get("network") or {}).get("eth0", {}).get("addresses", []):
                    if addr.get("family") == "inet":
                        ipv4 = addr.get("address", "")
                        break
                result[name] = {
                    "exists": True,
                    "status": (row.get("status") or "").lower(),
                    "ipv4": ipv4,
                    "profiles": list(row.get("profiles") or []),
                    "config": dict(row.get("config") or {}),
                    "expanded_config": dict(row.get("expanded_config") or {}),
                }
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
            ["launch", config.IMAGE, name, "-p", "default", "-p", config.PROFILE],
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


def _workspace_path(agent_id):
    return os.path.join(config.AGENTS_ROOT, agent_id)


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
    if config.SETFACL and root_host_uid is not None:
        try:
            _run([config.SETFACL, "-m",
                  "u::rwx,u:%d:rwx,u:%d:rwx,g::rwx,m::rwx,o::---" % (host_uid, root_host_uid),
                  path], timeout=15)
            _run([config.SETFACL, "-d", "-m",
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
                if token.strip() == config.WORKSPACE_DEVICE:
                    exists = True
                    break
    except SandboxError:
        pass
    if not exists:
        rc, out, err = _incus(
            ["config", "device", "add", container, config.WORKSPACE_DEVICE, "disk", "source=" + path, "path=/workspace"],
            timeout=30,
        )
        if rc != 0:
            raise SandboxError("failed to share workspace folder: %s" % (err or out).strip())
    _prepare_workspace(container, path)
    return path


__all__ = ['_containers_map', '_container_state', '_wait_ready', '_ensure_container', '_ensure_started', '_container_memory', '_snapshots', '_workspace_path', '_container_root_host_uid', '_prepare_workspace', '_ensure_workspace_device']
