"""Hako backend: agents."""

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
from .icons import *  # noqa: F401,F403
from .apps import *  # noqa: F401,F403
from .launchers import *  # noqa: F401,F403


def _load_custom_defs():
    result = []
    if not os.path.isdir(config.CUSTOM_DIR):
        return result
    for name in sorted(os.listdir(config.CUSTOM_DIR)):
        if not name.endswith(".json"):
            continue
        data = _read_json(os.path.join(config.CUSTOM_DIR, name), None)
        if not isinstance(data, dict):
            continue
        aid = data.get("id", "")
        if not _valid_id(aid):
            continue
        data["builtin"] = False
        data.setdefault("container", config.PREFIX + aid)
        data.setdefault("type", "tui")
        data.setdefault("tagline", "Boxed package · %s" % data.get("package", ""))
        result.append(data)
    return result


def _meta_override_path(agent_id):
    return os.path.join(config.META_DIR, "%s.json" % agent_id)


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
    base = config.CATALOG.get(agent_id)
    if not base:
        return None
    d = dict(base)
    d["id"] = agent_id
    d["builtin"] = True
    d["container"] = config.PREFIX + agent_id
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
    out = [_builtin_def(aid) for aid in config.CATALOG]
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
        "icon": os.path.join(config.ASSETS_DIR, "agents", "empty.png"),
        "icon_extracted": True,
        "builtin": False,
        "container": config.PREFIX + agent_id,
        "package": "",
        "command": "",
        "host_config": "",
    }


def _has_host_config(defn):
    rel = defn.get("host_config") or ""
    if not rel:
        return False
    check = defn.get("host_config_check") or rel
    path = os.path.join(config.HOME, check)
    return os.path.exists(path) or os.path.isdir(os.path.join(config.HOME, rel))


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
        params.get("name", defn.get("name", agent_id)), "Box name", config.INFO_MAX_NAME, required=True)
    new_tagline = _clean_info_single(
        params.get("tagline", defn.get("tagline", "")), "Tagline", config.INFO_MAX_TAGLINE)
    new_description = _clean_info_multiline(
        params.get("description", defn.get("description", "")), "Description", config.INFO_MAX_DESCRIPTION)
    command = None
    if "command" in params:
        if defn.get("builtin", False) or defn.get("type") == "empty" or not defn.get("package"):
            raise SandboxError("launch command is only editable for app boxes")
        command = _clean_info_single(params.get("command", ""), "Launch command", config.INFO_MAX_COMMAND, required=True)
        command = _apply_root_gui_env(command)
        container = defn["container"]
        if not _command_valid(container, command):
            raise SandboxError("command not found in box: %s" % command)
    values = {"name": new_name, "tagline": new_tagline, "description": new_description}
    if defn.get("builtin", False):
        base = config.CATALOG.get(agent_id, {})
        overrides = {}
        for field in ("name", "tagline", "description"):
            if values[field] != str(base.get(field, "")):
                overrides[field] = values[field]
        path = _meta_override_path(agent_id)
        if overrides:
            os.makedirs(config.META_DIR, exist_ok=True)
            _write_private(path, json.dumps(overrides, indent=2))
        else:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
    else:
        path = os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id)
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
                "echo g:$(pgrep -f 'openclaw-gatewa[y]' >/dev/null 2>&1 && echo 1 || echo 0)" % config.SETUP_MARKER,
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


__all__ = ['_load_custom_defs', '_meta_override_path', '_read_meta_override', '_apply_meta_override', '_builtin_def', '_get_def', '_all_defs', '_empty_def_for_name', '_has_host_config', '_clean_info_single', '_clean_info_multiline', '_update_box_info', '_box_kind', '_agent_row']
