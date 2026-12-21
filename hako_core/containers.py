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
        state = _confirm_box_stopped(name, state)
        _detach_workspace_device(name, state)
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
        # Never boot a stopped box with a previously attached workspace: its
        # ACLs are unverified and Incus would mount it before Hako reconciles.
        state = _confirm_box_stopped(container, state)
        _detach_workspace_device(container, state)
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
    if not config.SETFACL or not config.GETFACL:
        raise SandboxError(
            "setfacl/getfacl (acl package) are required for shared workspace permissions — "
            "install acl or run Hako's setup, then reopen the box"
        )
    return config.SETFACL


def _run_acl_command(args, action):
    try:
        rc, out, err = _run(args, timeout=15)
    except SandboxError as exc:
        raise SandboxError("%s: %s" % (action, exc)) from exc
    if rc != 0:
        lines = (err or out or "").strip().splitlines()
        raise SandboxError(
            "%s: %s" % (action, lines[0] if lines else "exit %s" % rc)
        )
    return out or ""


def _parse_effective_acl(text):
    """Parse numeric getfacl output into access/default entry maps."""
    access = {}
    default = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        target = access
        if line.startswith("default:"):
            line = line[len("default:"):]
            target = default
        parts = line.split(":", 2)
        if len(parts) != 3:
            raise SandboxError("unexpected getfacl output: %s" % line)
        tag, qualifier, perms = parts
        key = tag if qualifier == "" else "%s:%s" % (tag, qualifier)
        if key in target:
            raise SandboxError("duplicate ACL entry: %s" % key)
        target[key] = perms
    return access, default


def _workspace_acl_expectations(host_uid, root_host_uid):
    if root_host_uid is None:
        return (
            {"user": "rwx", "group": "---", "other": "---"},
            {},
        )
    return (
        {
            "user": "rwx",
            "user:%d" % host_uid: "rwx",
            "user:%d" % root_host_uid: "rwx",
            "group": "---",
            "mask": "rwx",
            "other": "---",
        },
        {
            "user": "rw-",
            "user:%d" % host_uid: "rw-",
            "user:%d" % root_host_uid: "rw-",
            "group": "---",
            "mask": "rw-",
            "other": "---",
        },
    )


def _verify_workspace_acl(path, host_uid, root_host_uid):
    out = _run_acl_command(
        [config.GETFACL, "-n", "-p", path], "could not verify workspace ACLs"
    )
    access, default = _parse_effective_acl(out)
    expected_access, expected_default = _workspace_acl_expectations(host_uid, root_host_uid)
    if access != expected_access or default != expected_default:
        raise SandboxError(
            "workspace ACL verification failed: unexpected access or default entries on %s" % path
        )
    return path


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
    """Replace and verify complete workspace ACLs; fail closed otherwise."""
    setfacl = _require_setfacl()
    path = _verified_workspace_dir(path)
    host_uid = os.getuid()
    root_host_uid = _container_root_host_uid(container)
    if root_host_uid is None:
        # Container is stopped or its uid map is unavailable. Harden legacy
        # entries to host-owner-only instead of returning with stale grants;
        # scoped access for container root is applied once the box is running.
        _run_acl_command(
            [setfacl, "--set=u::rwx,g::---,o::---", path],
            "could not restrict workspace ACLs",
        )
        _run_acl_command(
            [setfacl, "-d", "-b", path],
            "could not remove legacy default workspace ACLs",
        )
        try:
            os.chmod(path, 0o700)
        except OSError as exc:
            raise SandboxError("could not restrict workspace mode: %s" % exc) from exc
        _verify_workspace_acl(path, host_uid, None)
        return path
    if root_host_uid in (0, host_uid):
        raise SandboxError(
            "container root does not map to an unprivileged subordinate UID; "
            "refusing to grant shared workspace access"
        )
    access_acl = "u::rwx,u:%d:rwx,u:%d:rwx,g::---,m::rwx,o::---" % (host_uid, root_host_uid)
    default_acl = "u::rw-,u:%d:rw-,u:%d:rw-,g::---,m::rw-,o::---" % (host_uid, root_host_uid)
    # --set replaces the entire ACL, removing earlier named users/groups,
    # mapped container UIDs and stale default entries instead of merging.
    _run_acl_command(
        [setfacl, "--set=" + access_acl, path],
        "could not replace workspace access ACLs",
    )
    _run_acl_command(
        [setfacl, "-d", "--set=" + default_acl, path],
        "could not replace workspace default ACLs",
    )
    _verify_workspace_acl(path, host_uid, root_host_uid)
    return path


def _workspace_device_matches(device, path):
    if not isinstance(device, dict):
        return False
    return (
        str(device.get("type") or "") == "disk"
        and str(device.get("path") or "") == "/workspace"
        and os.path.normpath(str(device.get("source") or "")) == os.path.normpath(path)
    )


def _workspace_device_entries(state):
    """Return (local, expanded) workspace device configs from container state."""
    local = expanded = None
    if not isinstance(state, dict):
        return local, expanded
    devices = state.get("devices")
    if isinstance(devices, dict):
        local = devices.get(config.WORKSPACE_DEVICE)
    expanded_devices = state.get("expanded_devices")
    if isinstance(expanded_devices, dict):
        expanded = expanded_devices.get(config.WORKSPACE_DEVICE)
    return local, expanded


def _confirm_box_stopped(container, state=None):
    """Stop a box if needed, then confirm its stopped state from host Incus data."""
    if state is None:
        state = _container_state(container)
    if state.get("status") == "stopped" and state.get("exists", True):
        return state
    try:
        rc, out, err = _incus(["stop", container], timeout=180)
    except SandboxError as exc:
        raise SandboxError("failed to stop %s: %s" % (container, exc)) from exc
    if rc != 0:
        raise SandboxError(
            "failed to stop %s: %s"
            % (container, (err or out).strip() or "exit %s" % rc)
        )
    fresh = _container_state(container)
    if fresh.get("status") != "stopped" or not fresh.get("exists", True):
        raise SandboxError(
            "could not confirm %s is stopped (status: %s)"
            % (container, fresh.get("status") or "unknown")
        )
    return fresh


def _detach_workspace_device(container, state=None):
    """Remove a local workspace device only from a host-verified stopped box.

    Returns refreshed container state. Raises when the box is not confirmed
    stopped, the device is inherited from a profile, removal fails, or the
    refreshed host state still shows the device or a non-stopped status.
    """
    if state is None:
        state = _container_state(container)
    if state.get("status") != "stopped" or not state.get("exists", True):
        raise SandboxError(
            "box %s must be stopped before detaching its workspace device "
            "(status: %s)" % (container, state.get("status") or "unknown")
        )
    local, expanded = _workspace_device_entries(state)
    if local is None:
        if expanded is not None:
            raise SandboxError(
                "workspace device in %s is inherited from an Incus profile and "
                "cannot be safely detached" % container
            )
        return state
    try:
        rc, out, err = _incus(
            ["config", "device", "remove", container, config.WORKSPACE_DEVICE],
            timeout=30,
        )
    except SandboxError as exc:
        raise SandboxError(
            "failed to detach workspace device from %s: %s" % (container, exc)
        ) from exc
    if rc != 0:
        raise SandboxError(
            "failed to detach workspace device from %s: %s"
            % (container, (err or out).strip() or "exit %s" % rc)
        )
    fresh = _container_state(container)
    local, expanded = _workspace_device_entries(fresh)
    if local is not None or expanded is not None:
        raise SandboxError(
            "workspace device is still attached to %s after removal" % container
        )
    if fresh.get("status") != "stopped" or not fresh.get("exists", True):
        raise SandboxError(
            "box %s was not confirmed stopped while detaching its workspace "
            "(status: %s)" % (container, fresh.get("status") or "unknown")
        )
    return fresh


def _cleanup_workspace_after_failure(container, original):
    """Fail closed after workspace reconciliation: stop box, verify detached."""
    try:
        state = _container_state(container)
        state = _confirm_box_stopped(container, state)
        _detach_workspace_device(container, state)
        return
    except SandboxError as cleanup_exc:
        raise SandboxError(
            "workspace reconciliation failed (%s); cleanup could not verify a "
            "stopped box without a workspace device (%s)"
            % (original, cleanup_exc)
        ) from original


def _ensure_workspace_device(container, agent_id):
    if not _valid_container(container):
        raise SandboxError("bad container name")
    if not _valid_id(agent_id):
        raise SandboxError("bad agent id")
    try:
        state = _container_state(container)
        _require_setfacl()
        path = _verified_workspace_dir(_workspace_path(agent_id), agent_id)
        devices = state.get("devices") if isinstance(state.get("devices"), dict) else {}
        existing = devices.get(config.WORKSPACE_DEVICE)
        if existing is None:
            _, expanded = _workspace_device_entries(state)
            if expanded is not None:
                raise SandboxError(
                    "workspace device in %s is inherited from an Incus profile; "
                    "remove it before opening" % container
                )
        elif not _workspace_device_matches(existing, path):
            # A running box cannot prove the old mount is gone from host-side
            # data, so stop it, detach the device while stopped, and restart
            # before preparing ACLs.
            was_running = state.get("status") == "running"
            state = _confirm_box_stopped(container, state)
            state = _detach_workspace_device(container, state)
            existing = None
            if was_running:
                _ensure_started(container)
        # Replace/verify scoped ACLs before adding the mount. Stopped containers
        # keep the folder at 0700 and defer container access until start/reconcile.
        _prepare_workspace(container, path)
        if existing is None:
            rc, out, err = _incus(
                ["config", "device", "add", container, config.WORKSPACE_DEVICE, "disk",
                 "source=" + path, "path=/workspace"],
                timeout=30,
            )
            if rc != 0:
                raise SandboxError(
                    "failed to share workspace folder: %s"
                    % ((err or out).strip() or "exit %s" % rc)
                )
        return path
    except SandboxError as exc:
        _cleanup_workspace_after_failure(container, exc)
        raise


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


def _desktop_role_specs():
    from .profiles import _host_gui_specs
    specs = _host_gui_specs()
    uid, gid = str(specs["uid"]), str(specs["gid"])
    runtime_dir = str(specs["runtime_dir"])
    proxy_base = [
        "bind=instance",
        "mode=0700",
        "uid=" + uid,
        "gid=" + gid,
        "security.uid=" + uid,
        "security.gid=" + gid,
    ]
    return {
        "gpu": ("gpu", ["uid=" + uid, "gid=" + gid]),
        "pulse": ("proxy", [
            "listen=unix:/mnt/pulse.sock",
            "connect=unix:%s/pulse/native" % runtime_dir,
        ] + proxy_base),
        "wayland": ("proxy", [
            "listen=unix:/mnt/wayland",
            "connect=unix:%s/%s" % (runtime_dir, specs["wayland"]),
        ] + proxy_base),
        "x11": ("proxy", [
            "listen=unix:/mnt/X0",
            "connect=unix:%s" % specs["x11_socket"],
        ] + proxy_base),
    }


def _desktop_device_specs():
    roles = _desktop_role_specs()
    return {
        config.DESKTOP_DEVICE_PREFIX + role: roles[role]
        for role in config.DESKTOP_DEVICE_ROLES
        if role in roles
    }


def _legacy_desktop_name_specs(specs):
    out = {}
    for role in config.LEGACY_DESKTOP_DEVICE_NAMES:
        name = config.DESKTOP_DEVICE_PREFIX + role
        if name in specs:
            out[role] = specs[name]
    return out


def _device_option_map(opts):
    out = {}
    for opt in opts:
        key, value = str(opt).split("=", 1)
        out[key] = value
    return out


def _device_identity(dev):
    if not isinstance(dev, dict):
        return None
    out = {"type": str(dev.get("type") or "")}
    for key, value in dev.items():
        key = str(key)
        if key == "type":
            continue
        out[key] = str(value)
    return out


def _desktop_device_matches(dev, spec):
    if not isinstance(dev, dict):
        return False
    dtype, opts = spec
    expected = {"type": str(dtype)}
    expected.update(_device_option_map(opts))
    return _device_identity(dev) == expected


def _desktop_tracking_value():
    return ",".join(config.DESKTOP_DEVICE_NAMES)


def _config_raw(state, key):
    cfg = state.get("config") if isinstance(state, dict) else None
    if not isinstance(cfg, dict) or key not in cfg:
        return None
    return str(cfg.get(key) if cfg.get(key) is not None else "")


def _tracked_desktop_device_names(state):
    raw = _config_raw(state, config.DESKTOP_DEVICES_KEY)
    if not raw:
        return []
    names = []
    for part in raw.split(","):
        name = part.strip()
        if name in config.DESKTOP_DEVICE_NAMES and name not in names:
            names.append(name)
    return names


def _desktop_device_shape_matches(dev, spec):
    """Recognize a reserved device even when session endpoints changed."""
    if not isinstance(dev, dict):
        return False
    dtype, opts = spec
    if str(dev.get("type") or "") != str(dtype):
        return False
    if str(dtype) == "gpu":
        return True
    expected = _device_option_map(opts)
    return str(dev.get("listen") or "") == str(expected.get("listen") or "")


def _desktop_managed_device_matches(dev, spec, tracked=False):
    if _desktop_device_matches(dev, spec):
        return True
    if not isinstance(dev, dict):
        return False
    dtype, _ = spec
    if str(dev.get("type") or "") != str(dtype):
        return False
    if tracked:
        return True
    return _desktop_device_shape_matches(dev, spec)


def _desktop_local_devices(state):
    local = state.get("devices") if isinstance(state, dict) else None
    return local if isinstance(local, dict) else {}


def _desktop_local_ownership(state, specs=None):
    """Return (owned_names, reserved_conflicts) for local desktop devices."""
    if specs is None:
        specs = _desktop_device_specs()
    local = _desktop_local_devices(state)
    tracked = set(_tracked_desktop_device_names(state))
    owned = []
    conflicts = []
    for name in config.DESKTOP_DEVICE_NAMES:
        if name not in local:
            continue
        spec = specs.get(name)
        if spec and _desktop_managed_device_matches(
                local[name], spec, tracked=name in tracked):
            owned.append(name)
        else:
            conflicts.append(name)
    return owned, conflicts


def _unresolved_legacy_desktop_names(state, specs=None):
    """Detect old generic Hako-style devices without ever claiming ownership."""
    if specs is None:
        specs = _desktop_device_specs()
    local = _desktop_local_devices(state)
    unresolved = []
    for name, spec in _legacy_desktop_name_specs(specs).items():
        if name in local and _desktop_device_shape_matches(local[name], spec):
            unresolved.append(name)
    return unresolved


def _legacy_desktop_unresolved_error(container, names, action):
    return (
        "unresolved legacy desktop device(s) on %s: %s; Hako only manages "
        "reserved hako-desktop-* devices and never modifies legacy generic "
        "devices — inspect them with `incus config device show %s` and remove "
        "the legacy device(s) manually before %s"
        % (container, ", ".join(names), container, action)
    )


def _desktop_devices_match(state, specs):
    local = _desktop_local_devices(state)
    for name, spec in specs.items():
        if not _desktop_device_matches(local.get(name), spec):
            return False
    return True


def _local_desktop_device_names(state, specs=None):
    owned, _ = _desktop_local_ownership(state, specs)
    return owned


def _inherited_desktop_device_names(state, specs=None):
    if specs is None:
        specs = _desktop_device_specs()
    expanded = state.get("expanded_devices") if isinstance(state, dict) else None
    expanded = expanded if isinstance(expanded, dict) else {}
    local = _desktop_local_devices(state)
    inherited = []
    for name in config.DESKTOP_DEVICE_NAMES:
        if name in expanded and name not in local:
            inherited.append(name)
    for name, spec in _legacy_desktop_name_specs(specs).items():
        if (name in expanded and name not in local and name not in inherited
                and _desktop_device_shape_matches(expanded[name], spec)):
            inherited.append(name)
    return inherited


def _local_device_snapshot(state):
    local = _desktop_local_devices(state)
    return {str(name): _device_identity(dev) for name, dev in local.items()}


def _incus_result(args, timeout=30):
    try:
        rc, out, err = _incus(args, timeout=timeout)
    except SandboxError as exc:
        return False, str(exc)
    if rc != 0:
        return False, (err or out).strip() or "exit %s" % rc
    return True, ""


def _add_local_desktop_device(container, name, dtype, opts):
    ok, detail = _incus_result(
        ["config", "device", "add", container, name, dtype] + list(opts),
        timeout=30,
    )
    if not ok:
        raise SandboxError(
            "failed to add desktop device %s to %s: %s" % (name, container, detail)
        )


def _restore_local_device(container, name, dev):
    dtype = str(dev.get("type") or "")
    opts = [
        "%s=%s" % (str(key), str(value))
        for key, value in sorted(dev.items())
        if str(key) != "type"
    ]
    return _incus_result(
        ["config", "device", "add", container, name, dtype] + opts,
        timeout=30,
    )


def _rollback_enable_desktop(container, before_state, added_devices,
                             failed_adds, removed_devices, flag_attempted,
                             tracking_attempted):
    action_errors = []
    for name in added_devices:
        ok, detail = _incus_result(["config", "device", "remove", container, name])
        if not ok:
            action_errors.append("remove %s: %s" % (name, detail))
    if failed_adds:
        current = _container_state(container)
        if current.get("exists"):
            current_local = _desktop_local_devices(current)
            for name, dtype, opts in failed_adds:
                dev = current_local.get(name)
                if not isinstance(dev, dict):
                    continue
                if not _desktop_device_matches(dev, (dtype, opts)):
                    continue
                ok, detail = _incus_result(
                    ["config", "device", "remove", container, name])
                if not ok:
                    action_errors.append(
                        "remove timed-out desktop device %s: %s" % (name, detail))
    for name, old in reversed(removed_devices):
        ok, detail = _restore_local_device(container, name, old)
        if not ok:
            action_errors.append("restore %s: %s" % (name, detail))
    before_flag = _config_raw(before_state, config.DESKTOP_ACCESS_KEY)
    if flag_attempted:
        if before_flag is None:
            ok, detail = _incus_result(
                ["config", "unset", container, config.DESKTOP_ACCESS_KEY])
        else:
            ok, detail = _incus_result(
                ["config", "set", container,
                 "%s=%s" % (config.DESKTOP_ACCESS_KEY, before_flag)])
        if not ok:
            action_errors.append("restore desktop access flag: %s" % detail)
    before_tracking = _config_raw(before_state, config.DESKTOP_DEVICES_KEY)
    if tracking_attempted:
        if before_tracking is None:
            ok, detail = _incus_result(
                ["config", "unset", container, config.DESKTOP_DEVICES_KEY])
        else:
            ok, detail = _incus_result(
                ["config", "set", container,
                 "%s=%s" % (config.DESKTOP_DEVICES_KEY, before_tracking)])
        if not ok:
            action_errors.append("restore desktop device tracking: %s" % detail)
    fresh = _container_state(container)
    issues = []
    if not fresh.get("exists"):
        issues.append("box state could not be read back")
    else:
        before_snap = _local_device_snapshot(before_state)
        fresh_snap = _local_device_snapshot(fresh)
        for name in sorted(set(before_snap) | set(fresh_snap)):
            if name not in fresh_snap:
                issues.append("device %s is missing" % name)
            elif name not in before_snap:
                issues.append("device %s is still attached" % name)
            elif before_snap[name] != fresh_snap[name]:
                issues.append("device %s differs from its previous configuration" % name)
        fresh_flag = _config_raw(fresh, config.DESKTOP_ACCESS_KEY)
        if before_flag != fresh_flag:
            issues.append(
                "desktop access flag is %r (expected %r)" % (fresh_flag, before_flag))
        fresh_tracking = _config_raw(fresh, config.DESKTOP_DEVICES_KEY)
        if before_tracking != fresh_tracking:
            issues.append(
                "desktop device tracking is %r (expected %r)"
                % (fresh_tracking, before_tracking))
    return issues, action_errors


def _set_box_desktop_access(container, enabled):
    """Explicitly opt a box in or out of host display, audio and GPU access."""
    state = _container_state(container)
    if not state.get("exists"):
        raise SandboxError("box does not exist")
    specs = _desktop_device_specs()
    if enabled:
        was_enabled = _desktop_access_enabled(state)
        inherited = _inherited_desktop_device_names(state, specs)
        if inherited:
            raise SandboxError(
                "desktop devices are inherited from the hako-agent profile on %s (%s); "
                "refresh the profile or restart the box" % (container, ", ".join(inherited))
            )
        unresolved = _unresolved_legacy_desktop_names(state, specs)
        if unresolved:
            raise SandboxError(
                _legacy_desktop_unresolved_error(
                    container, unresolved, "enabling desktop access"))
        owned, conflicts = _desktop_local_ownership(state, specs)
        if conflicts:
            raise SandboxError(
                "local device(s) %s on %s are not managed by Hako; refusing to replace them"
                % (", ".join(conflicts), container)
            )
        if (was_enabled and _desktop_devices_match(state, specs)
                and _tracked_desktop_device_names(state) == list(config.DESKTOP_DEVICE_NAMES)):
            return True
        before_devices = _desktop_local_devices(state)
        added_devices = []
        failed_adds = []
        removed_devices = []
        flag_attempted = False
        tracking_attempted = False
        try:
            for role in config.DESKTOP_DEVICE_ROLES:
                managed = config.DESKTOP_DEVICE_PREFIX + role
                if managed not in specs:
                    continue
                spec = specs[managed]
                dtype, opts = spec
                existing = before_devices.get(managed)
                if isinstance(existing, dict):
                    if _desktop_device_matches(existing, spec):
                        continue
                    ok, detail = _incus_result(
                        ["config", "device", "remove", container, managed])
                    if not ok:
                        raise SandboxError(
                            "failed to replace desktop device %s on %s: %s"
                            % (managed, container, detail)
                        )
                    removed_devices.append((managed, existing))
                try:
                    _add_local_desktop_device(container, managed, dtype, opts)
                except SandboxError:
                    failed_adds.append((managed, dtype, opts))
                    raise
                added_devices.append(managed)
            if not was_enabled:
                flag_attempted = True
                ok, detail = _incus_result(
                    ["config", "set", container,
                     "%s=true" % config.DESKTOP_ACCESS_KEY])
                if not ok:
                    raise SandboxError(
                        "failed to enable desktop access on %s: %s"
                        % (container, detail)
                    )
            if _tracked_desktop_device_names(state) != list(config.DESKTOP_DEVICE_NAMES):
                tracking_attempted = True
                ok, detail = _incus_result(
                    ["config", "set", container,
                     "%s=%s" % (config.DESKTOP_DEVICES_KEY, _desktop_tracking_value())])
                if not ok:
                    raise SandboxError(
                        "failed to track desktop devices on %s: %s"
                        % (container, detail)
                    )
            fresh = _container_state(container)
            if (not _desktop_access_enabled(fresh)
                    or not _desktop_devices_match(fresh, specs)
                    or _tracked_desktop_device_names(fresh) != list(config.DESKTOP_DEVICE_NAMES)):
                raise SandboxError(
                    "desktop access could not be verified on %s" % container)
            fresh_inherited = _inherited_desktop_device_names(fresh, specs)
            if fresh_inherited:
                raise SandboxError(
                    "desktop devices are still inherited from the profile on %s: %s"
                    % (container, ", ".join(fresh_inherited))
                )
            fresh_unresolved = _unresolved_legacy_desktop_names(fresh, specs)
            if fresh_unresolved:
                raise SandboxError(
                    _legacy_desktop_unresolved_error(
                        container, fresh_unresolved, "enabling desktop access"))
            return True
        except SandboxError as exc:
            issues, action_errors = _rollback_enable_desktop(
                container, state, added_devices, failed_adds, removed_devices,
                flag_attempted, tracking_attempted)
            if issues:
                message = (
                    "%s; partial cleanup on %s: %s"
                    % (exc, container, "; ".join(issues))
                )
                if action_errors:
                    message += "; rollback errors: " + "; ".join(action_errors)
                raise SandboxError(message) from exc
            raise
    owned, _ = _desktop_local_ownership(state, specs)
    command_errors = []
    for name in owned:
        ok, detail = _incus_result(
            ["config", "device", "remove", container, name])
        if not ok:
            command_errors.append("remove %s: %s" % (name, detail))
    if _desktop_access_enabled(state):
        ok, detail = _incus_result(
            ["config", "unset", container, config.DESKTOP_ACCESS_KEY])
        if not ok:
            command_errors.append("disable desktop access: %s" % detail)
    fresh_pre = _container_state(container)
    if fresh_pre.get("exists"):
        remaining_owned = _local_desktop_device_names(fresh_pre, specs)
        remaining_managed = [
            name for name in remaining_owned
            if name in config.DESKTOP_DEVICE_NAMES
        ]
        current_tracking = _config_raw(fresh_pre, config.DESKTOP_DEVICES_KEY)
        if remaining_managed:
            desired_tracking = ",".join(remaining_managed)
            if current_tracking != desired_tracking:
                ok, detail = _incus_result(
                    ["config", "set", container,
                     "%s=%s" % (config.DESKTOP_DEVICES_KEY, desired_tracking)])
                if not ok:
                    command_errors.append(
                        "update desktop device tracking: %s" % detail)
        elif current_tracking is not None:
            ok, detail = _incus_result(
                ["config", "unset", container, config.DESKTOP_DEVICES_KEY])
            if not ok:
                command_errors.append("clear desktop device tracking: %s" % detail)
    fresh = _container_state(container)
    issues = []
    if not fresh.get("exists"):
        issues.append("box state could not be read back")
    else:
        if _desktop_access_enabled(fresh):
            issues.append("desktop access flag is still set")
        remaining = _local_desktop_device_names(fresh, specs)
        if remaining:
            issues.append(
                "desktop devices are still attached: %s" % ", ".join(remaining))
        inherited = _inherited_desktop_device_names(fresh, specs)
        if inherited:
            issues.append(
                "desktop devices are still inherited from the profile: %s"
                % ", ".join(inherited)
            )
        unresolved = _unresolved_legacy_desktop_names(fresh, specs)
        if unresolved:
            issues.append(
                "unresolved legacy desktop device(s) require manual removal: %s"
                % ", ".join(unresolved)
            )
        if not remaining and _config_raw(fresh, config.DESKTOP_DEVICES_KEY) is not None:
            issues.append("desktop device tracking was not cleared")
    if issues:
        message = (
            "failed to disable desktop access on %s: partial cleanup; %s"
            % (container, "; ".join(issues))
        )
        if command_errors:
            message += "; command errors: " + "; ".join(command_errors)
        raise SandboxError(message)
    return False


def _ensure_box_desktop_access(container, state=None):
    """Reconcile desktop devices with the box's explicit opt-in flag."""
    if state is None:
        state = _container_state(container)
    if not state.get("exists"):
        raise SandboxError("box does not exist")
    desired = _desktop_access_enabled(state)
    specs = _desktop_device_specs()
    if desired:
        inherited = _inherited_desktop_device_names(state, specs)
        if inherited:
            raise SandboxError(
                "desktop devices are inherited from the hako-agent profile on %s (%s); "
                "refresh the profile or restart the box" % (container, ", ".join(inherited))
            )
        unresolved = _unresolved_legacy_desktop_names(state, specs)
        if unresolved:
            raise SandboxError(
                _legacy_desktop_unresolved_error(
                    container, unresolved, "enabling desktop access"))
        if (_desktop_devices_match(state, specs)
                and _tracked_desktop_device_names(state) == list(config.DESKTOP_DEVICE_NAMES)):
            return True
        return _set_box_desktop_access(container, True)
    if _local_desktop_device_names(state, specs):
        return _set_box_desktop_access(container, False)
    inherited = _inherited_desktop_device_names(state, specs)
    if inherited:
        raise SandboxError(
            "desktop devices are inherited from the hako-agent profile on %s (%s); "
            "refresh the profile or restart the box" % (container, ", ".join(inherited))
        )
    unresolved = _unresolved_legacy_desktop_names(state, specs)
    if unresolved:
        raise SandboxError(
            _legacy_desktop_unresolved_error(
                container, unresolved, "using this box with desktop access disabled"))
    return False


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
    try:
        _require_setfacl()
        _verified_workspace_dir(_workspace_path(agent_id), agent_id)
        _ensure_box_desktop_access(container, state)
        _ensure_started(container)
    except SandboxError as exc:
        _cleanup_workspace_after_failure(container, exc)
        raise
    _ensure_box_workspace(defn)
    return container


__all__ = ['_containers_map', '_container_state', '_wait_ready', '_ensure_container', '_ensure_started', '_container_memory', '_snapshots', '_workspace_path', '_require_setfacl', '_verified_workspace_dir', '_parse_effective_acl', '_verify_workspace_acl', '_container_root_host_uid', '_prepare_workspace', '_workspace_device_matches', '_workspace_device_entries', '_confirm_box_stopped', '_detach_workspace_device', '_cleanup_workspace_after_failure', '_ensure_workspace_device', '_ensure_workspace_link', '_desktop_device_specs', '_desktop_devices_match', '_set_box_desktop_access', '_ensure_box_desktop_access', '_ensure_box_workspace', '_ensure_box_started']
