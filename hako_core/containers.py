"""Hako backend: containers."""

import hashlib
import html
import json
import os
import re
import shlex
import shutil
import socket
import stat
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
                    "devices": dict(row["devices"]) if isinstance(row.get("devices"), dict) else {},
                    "expanded_devices": dict(row["expanded_devices"]) if isinstance(row.get("expanded_devices"), dict) else {},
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


def _require_setfacl():
    if not config.SETFACL:
        raise SandboxError(
            "setfacl (acl package) is required for shared workspace permissions — "
            "install acl or run Hako's setup, then reopen the box"
        )
    return config.SETFACL


def _verified_workspace_dir(path, agent_id=None):
    """Create/verify a real workspace directory directly beneath ~/Agents.

    Never follows a symlink for ~/Agents or the per-box folder, and checks the
    resolved path is still inside the resolved workspace root. Returns the
    canonical path for ACL and Incus device operations.
    """
    root = os.path.abspath(config.AGENTS_ROOT)
    if os.path.islink(root):
        raise SandboxError("workspace root must be a real directory, not a symlink: %s" % root)
    try:
        os.makedirs(root, mode=0o700, exist_ok=True)
    except OSError as exc:
        raise SandboxError("could not create workspace root: %s" % exc) from exc
    root_st = os.lstat(root)
    if stat.S_ISLNK(root_st.st_mode) or not stat.S_ISDIR(root_st.st_mode):
        raise SandboxError("workspace root must be a real directory: %s" % root)
    real_root = os.path.realpath(root)

    path_abs = os.path.abspath(path)
    name = os.path.basename(path_abs)
    if os.path.dirname(path_abs) != root or not name or name in (".", "..") or "/" in name or "\\" in name:
        raise SandboxError("workspace folder must be a direct child of %s" % root)
    if agent_id is not None and name != agent_id:
        raise SandboxError("workspace folder does not match agent id: %s" % path_abs)
    try:
        os.mkdir(path_abs, 0o700)
    except FileExistsError:
        pass
    except OSError as exc:
        raise SandboxError("could not create workspace folder: %s" % exc) from exc
    st = os.lstat(path_abs)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise SandboxError("workspace folder must be a real directory, not a symlink: %s" % path_abs)
    if st.st_uid != os.getuid():
        raise SandboxError("workspace folder must be owned by the current user: %s" % path_abs)
    real_path = os.path.realpath(path_abs)
    expected = os.path.join(real_root, name)
    if real_path != expected or os.path.commonpath([real_root, real_path]) != real_root:
        raise SandboxError("workspace folder resolves outside ~/Agents: %s" % path_abs)
    return real_path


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
    """Apply scoped ACLs to a verified workspace folder; fail closed otherwise."""
    setfacl = _require_setfacl()
    path = _verified_workspace_dir(path)
    host_uid = os.getuid()
    root_host_uid = _container_root_host_uid(container)
    if root_host_uid is None:
        # Container is stopped or its uid map is unavailable. Leave any
        # existing permissions/ACLs alone; reapply when it is running. A new
        # folder stays at mode 0700 meanwhile.
        return path
    if root_host_uid in (0, host_uid):
        raise SandboxError(
            "container root does not map to an unprivileged subordinate UID; "
            "refusing to grant shared workspace access"
        )
    commands = (
        [setfacl, "-m",
         "u::rwx,u:%d:rwx,u:%d:rwx,g::---,m::rwx,o::---" % (host_uid, root_host_uid),
         path],
        [setfacl, "-d", "-m",
         "u::rw-,u:%d:rw-,u:%d:rw-,g::---,m::rw-,o::---" % (host_uid, root_host_uid),
         path],
    )
    for args in commands:
        try:
            rc, out, err = _run(args, timeout=15)
        except SandboxError as exc:
            raise SandboxError("could not apply scoped workspace ACLs: %s" % exc) from exc
        if rc != 0:
            lines = (err or out or "").strip().splitlines()
            raise SandboxError(
                "could not apply scoped workspace ACLs: %s"
                % (lines[0] if lines else "setfacl failed (exit %s)" % rc)
            )
    return path


def _workspace_device_matches(device, path):
    if not isinstance(device, dict):
        return False
    return (
        str(device.get("type") or "") == "disk"
        and str(device.get("path") or "") == "/workspace"
        and os.path.normpath(str(device.get("source") or "")) == os.path.normpath(path)
    )


def _ensure_workspace_device(container, agent_id):
    if not _valid_container(container):
        raise SandboxError("bad container name")
    if not _valid_id(agent_id):
        raise SandboxError("bad agent id")
    _require_setfacl()
    path = _verified_workspace_dir(_workspace_path(agent_id), agent_id)
    state = _container_state(container)
    devices = state.get("devices") if isinstance(state.get("devices"), dict) else {}
    existing = devices.get(config.WORKSPACE_DEVICE)
    if existing is not None and not _workspace_device_matches(existing, path):
        rc, out, err = _incus(
            ["config", "device", "remove", container, config.WORKSPACE_DEVICE],
            timeout=30,
        )
        if rc != 0:
            raise SandboxError("failed to reset workspace device: %s" % (err or out).strip())
        existing = None
    # Verify scope/ACLs before adding the mount. Stopped containers keep the
    # folder at 0700 and defer ACLs until start/reconcile.
    _prepare_workspace(container, path)
    if existing is None:
        rc, out, err = _incus(
            ["config", "device", "add", container, config.WORKSPACE_DEVICE, "disk",
             "source=" + path, "path=/workspace"],
            timeout=30,
        )
        if rc != 0:
            raise SandboxError("failed to share workspace folder: %s" % (err or out).strip())
    return path


def _ensure_workspace_link(container):
    """Best-effort /root/workspace -> /workspace alias; never clobbers user paths."""
    script = (
        'if [ -L /root/workspace ]; then\n'
        '  if [ "$(readlink /root/workspace)" = "/workspace" ]; then echo present; else echo other; fi\n'
        'elif [ -e /root/workspace ]; then\n'
        '  echo blocked\n'
        'else\n'
        '  ln -s /workspace /root/workspace 2>/dev/null || true\n'
        '  if [ -L /root/workspace ] && [ "$(readlink /root/workspace)" = "/workspace" ]; then echo created\n'
        '  elif [ -L /root/workspace ]; then echo other\n'
        '  elif [ -e /root/workspace ]; then echo blocked\n'
        '  else echo error; fi\n'
        'fi\n'
    )
    try:
        rc, out, _ = _incus(["exec", container, "--", "sh", "-c", script], timeout=20)
    except SandboxError:
        return "error"
    if rc != 0:
        return "error"
    lines = [line.strip() for line in (out or "").splitlines() if line.strip()]
    status = lines[-1] if lines else "error"
    return status if status in ("present", "created", "blocked", "other") else "error"


def _workspace_targets(defn):
    if not isinstance(defn, dict):
        raise SandboxError("invalid box definition")
    agent_id = str(defn.get("id") or "").strip()
    container = str(defn.get("container") or "").strip()
    if not _valid_id(agent_id):
        raise SandboxError("invalid agent id")
    if not _valid_container(container):
        raise SandboxError("bad container name")
    return agent_id, container


def _ensure_box_workspace(defn):
    """Reconcile the host folder, Incus workspace device, ACLs and /root/workspace alias."""
    agent_id, container = _workspace_targets(defn)
    path = _ensure_workspace_device(container, agent_id)
    link = _ensure_workspace_link(container)
    return {"path": path, "link": link}


def _ensure_box_started(defn):
    """Start a box and reconcile its shared workspace before opening anything."""
    agent_id, container = _workspace_targets(defn)
    state = _container_state(container)
    if not state["exists"]:
        raise SandboxError("box %s does not exist — box the agent first" % container)
    _require_setfacl()
    _verified_workspace_dir(_workspace_path(agent_id), agent_id)
    _ensure_started(container)
    _ensure_box_workspace(defn)
    return container


__all__ = ['_containers_map', '_container_state', '_wait_ready', '_ensure_container', '_ensure_started', '_container_memory', '_snapshots', '_workspace_path', '_require_setfacl', '_verified_workspace_dir', '_container_root_host_uid', '_prepare_workspace', '_workspace_device_matches', '_ensure_workspace_device', '_ensure_workspace_link', '_ensure_box_workspace', '_ensure_box_started']
