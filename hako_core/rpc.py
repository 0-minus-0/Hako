"""Hako backend: rpc."""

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
from .containers import *  # noqa: F401,F403
from .icons import *  # noqa: F401,F403
from .apps import *  # noqa: F401,F403
from .agents import *  # noqa: F401,F403
from .launchers import *  # noqa: F401,F403
from .installs import *  # noqa: F401,F403
from .runtime import *  # noqa: F401,F403


def rpc_ping(params):
    return {"ok": True}


def _settings_payload():
    return _resources_payload()


def rpc_settings_get(params):
    return _settings_payload()


def rpc_settings_update_profile(params):
    previous = _load_settings()
    updated = _validate_settings(params if isinstance(params, dict) else {}, base=previous)
    _write_private(config.SETTINGS_FILE, json.dumps(updated, indent=2))
    try:
        prepared = _prepare_profile(force=True)
    except Exception:
        try:
            _write_private(config.SETTINGS_FILE, json.dumps(previous, indent=2))
            _prepare_profile(force=True)
        except Exception:  # noqa: BLE001 — best-effort rollback
            pass
        raise
    payload = _resources_payload()
    payload["profile_result"] = prepared
    return payload


def rpc_settings_update_box(params):
    params = params if isinstance(params, dict) else {}
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    if not _container_state(defn["container"])["exists"]:
        raise SandboxError("box does not exist")
    overrides = params.get("overrides")
    if not isinstance(overrides, dict):
        raise SandboxError("overrides must be an object")
    _apply_box_overrides(defn["container"], overrides)
    payload = _resources_payload()
    payload["updated_box"] = agent_id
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
        "profile": config.PROFILE,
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
            info["wrappers_migrated"] = _migrate_wrapper_paths()
        except Exception:  # noqa: BLE001 — wrapper migration is best-effort
            info["wrappers_migrated"] = False
        try:
            info["root_gui_env_migrated"] = _migrate_root_gui_commands()
        except Exception:  # noqa: BLE001 — command migration is best-effort
            info["root_gui_env_migrated"] = False
        try:
            info["runtime_metadata_synced"] = _migrate_runtime_metadata()
        except Exception:  # noqa: BLE001 — runtime metadata sync is best-effort
            info["runtime_metadata_synced"] = False
    info["ready"] = bool(info["incus_ok"] and info["profile_ok"] and not info["tools_missing"])
    return info


def rpc_agents_list(params):
    containers = _containers_map()
    try:
        profiles = _profiles_list()
    except SandboxError:
        profiles = []
    profiles_by_name = _profiles_by_name(profiles)
    rows = []
    for defn in _all_defs():
        try:
            row = _agent_row(defn, containers)
            if row.get("boxed"):
                state = containers.get(defn.get("container", "")) or {}
                row["resource"] = _box_resource_state(defn, state, profiles_by_name)
            rows.append(row)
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
        detail="Checking Incus profile %s…" % config.PROFILE,
        started=int(time.time()), finished=0,
    )


def rpc_agent_install(params):
    agent_id = str(params.get("id", "")).strip()
    if agent_id == "empty":
        raw_name = str(params.get("name", "")).strip()
        if not _valid_empty_name(raw_name):
            raise SandboxError("Empty box name must be 1–32 characters: letters, numbers, spaces or . _ -")
        defn = _empty_def_for_name(raw_name)
        if (os.path.exists(os.path.join(config.CUSTOM_DIR, "%s.json" % defn["id"]))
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
            _begin_job(custom_id, package, config.PREFIX + custom_id)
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
    _ensure_box_started(defn)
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
    _ensure_box_started(defn)
    _ensure_clipboard_tools_async(container)
    name = _clean_meta(defn.get("name", agent_id), 60)
    _spawn_terminal(
        "TUI.hako.shell",
        "%s · box shell" % name,
        [config.INCUS, "exec", container, "--", "bash", "-lc", "cd /workspace && exec bash"],
    )
    return {"started": True}


def rpc_agent_workspace(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    path = _verified_workspace_dir(_workspace_path(agent_id), agent_id)
    _spawn_detached([config.XDG_OPEN, path])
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
    _ensure_box_started(defn)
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
                try:
                    _ensure_box_started(defn)
                except SandboxError as restart_exc:
                    raise SandboxError(
                        "restore failed: %s (box restart also failed: %s)"
                        % ((err or out).strip(), restart_exc)
                    ) from restart_exc
            raise SandboxError("restore failed: %s" % (err or out).strip())
        if was_running:
            _ensure_box_started(defn)
        return {"snapshots": _snapshots(container), "restored": name}
    raise SandboxError("unknown snapshot action: %s" % action)


def rpc_agent_import_host(params):
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    container = defn["container"]
    _ensure_box_started(defn)
    rel = defn.get("host_config") or ""
    if not rel or agent_id not in ("hermes", "openclaw"):
        raise SandboxError("%s has no host config to import" % defn.get("name", agent_id))
    src = os.path.join(config.HOME, rel)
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
    tar = subprocess.Popen(["tar", "-C", config.HOME] + excludes + ["-cf", "-"] + members,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    inc = subprocess.Popen([config.INCUS, "exec", container, "--", "tar", "-xf", "-", "-C", "/root"],
                           stdin=tar.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if tar.stdout:
        tar.stdout.close()
    inc_rc = inc.wait()
    tar.wait()
    if inc_rc != 0:
        raise SandboxError("importing host config failed")
    _container_root(container, "mkdir -p /root/.hako && touch %s" % config.SETUP_MARKER, timeout=20)
    if agent_id == "openclaw":
        _ensure_gateway(container)
    return {"imported": True, "from": src}


def rpc_agent_desktop_access(params):
    params = params if isinstance(params, dict) else {}
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    if not isinstance(params.get("enabled"), bool):
        raise SandboxError("enabled must be true or false")
    container = defn["container"]
    if not _container_state(container)["exists"]:
        raise SandboxError("box does not exist")
    _prepare_profile()
    enabled = _set_box_desktop_access(container, params["enabled"])
    return {"id": agent_id, "desktop_access": bool(enabled)}


def rpc_agent_pick_icon_file(params):
    agent_id = str((params or {}).get("id", "")).strip()
    defn = _get_def(agent_id)
    if not _container_state(defn["container"])["exists"]:
        raise SandboxError("box does not exist")
    title = "Choose an icon for %s" % _clean_meta(defn.get("name", agent_id), 60)
    src = _pick_image_file(title)
    if not src:
        return {"id": agent_id, "canceled": True, "path": ""}
    _load_icon_source(src)
    return {"id": agent_id, "canceled": False, "path": src}


def rpc_agent_update_box(params):
    params = params if isinstance(params, dict) else {}
    agent_id = str(params.get("id", "")).strip()
    defn = _get_def(agent_id)
    if not _container_state(defn["container"])["exists"]:
        raise SandboxError("box does not exist")
    return _update_box(agent_id, params)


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
        os.path.join(config.RUNTIME_DIR, "%s.json" % agent_id),
        os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id),
        os.path.join(config.META_DIR, "%s.json" % agent_id),
        os.path.join(config.ICONS_DIR, "%s.png" % agent_id),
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
    if not os.path.exists(config.LOG):
        return {"text": ""}
    with open(config.LOG, "r", encoding="utf-8", errors="replace") as fh:
        content = fh.readlines()
    return {"text": "".join(content[-lines:])}


_METHODS = {
    "ping": rpc_ping,
    "system.status": rpc_system_status,
    "settings.get": rpc_settings_get,
    "settings.update_profile": rpc_settings_update_profile,
    "settings.update_box": rpc_settings_update_box,
    "agents.list": rpc_agents_list,
    "agent.install": rpc_agent_install,
    "agent.setup": rpc_agent_setup,
    "agent.open": rpc_agent_open,
    "agent.shell": rpc_agent_shell,
    "agent.workspace": rpc_agent_workspace,
    "agent.gateway": rpc_agent_gateway,
    "agent.snapshot": rpc_agent_snapshot,
    "agent.import_host": rpc_agent_import_host,
    "agent.desktop_access": rpc_agent_desktop_access,
    "agent.pick_icon_file": rpc_agent_pick_icon_file,
    "agent.update_box": rpc_agent_update_box,
    "agent.remove": rpc_agent_remove,
    "packages.search": rpc_packages_search,
    "install.status": rpc_install_status,
    "log.tail": rpc_log_tail,
}


__all__ = ['rpc_ping', '_settings_payload', 'rpc_settings_get', 'rpc_settings_update_profile', 'rpc_settings_update_box', 'rpc_system_status', 'rpc_agents_list', '_begin_job', 'rpc_agent_install', 'rpc_agent_setup', 'rpc_agent_open', 'rpc_agent_open_cli', 'rpc_agent_shell', 'rpc_agent_workspace', 'rpc_packages_search', 'rpc_agent_gateway', 'rpc_agent_snapshot', 'rpc_agent_import_host', 'rpc_agent_desktop_access', 'rpc_agent_pick_icon_file', 'rpc_agent_update_box', 'rpc_agent_remove', 'rpc_install_status', 'rpc_log_tail', '_METHODS']
