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


def _update_box(agent_id, params):
    """Single transactional mutation for box text, command and icon."""
    defn = _get_def(agent_id)
    agent_id = defn["id"]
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
    icon_action = str(params.get("icon_action", "keep") or "keep").strip().lower()
    if icon_action not in ("keep", "file", "url", "reset"):
        raise SandboxError("unknown icon action")
    new_png = None
    icon_source = ""
    if icon_action == "file":
        path = str(params.get("icon_path", "")).strip()
        if not path:
            raise SandboxError("choose an image file")
        ext, raw = _load_icon_source(path)
        new_png = _convert_icon_bytes_to_png(ext, raw, 512)
        icon_source = path
    elif icon_action == "url":
        value = str(params.get("icon_url", "")).strip()
        if not value:
            raise SandboxError("enter an icon URL or website URL")
        ext, raw, icon_source = _resolve_icon_from_url(value)
        new_png = _convert_icon_bytes_to_png(ext, raw, 512)
    values = {"name": new_name, "tagline": new_tagline, "description": new_description}
    if defn.get("builtin", False):
        base = config.CATALOG.get(agent_id, {})
        overrides = {}
        for field in ("name", "tagline", "description"):
            if values[field] != str(base.get(field, "")):
                overrides[field] = values[field]
        target_path = _meta_override_path(agent_id)
        old_meta_exists = os.path.exists(target_path)
        try:
            with open(target_path, "r", encoding="utf-8") as fh:
                old_meta_text = fh.read()
        except OSError:
            old_meta_text = None
        new_meta_text = json.dumps(overrides, indent=2) if overrides else None
    else:
        target_path = os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id)
        data = _read_json(target_path, None)
        if not isinstance(data, dict):
            raise SandboxError("box definition not found")
        old_meta_exists = True
        try:
            with open(target_path, "r", encoding="utf-8") as fh:
                old_meta_text = fh.read()
        except OSError:
            old_meta_text = None
        data.update(values)
        if command is not None:
            data["command"] = command
        new_meta_text = json.dumps(data, indent=2)
    moved = []
    backup_dir = None
    new_dest = None
    new_dest_existed = False
    try:
        _ensure_state_dirs()
        if new_png is not None:
            _ensure_state_dirs()
            os.makedirs(config.ICON_OVERRIDE_DIR, exist_ok=True)
            digest = hashlib.sha256(new_png).hexdigest()[:16]
            new_dest = os.path.join(config.ICON_OVERRIDE_DIR, "%s-%s.png" % (agent_id, digest))
            new_dest_existed = os.path.exists(new_dest)
            tmpdest = new_dest + ".tmp.%d" % os.getpid()
            with open(tmpdest, "wb") as fh:
                fh.write(new_png)
            try:
                os.chmod(tmpdest, 0o600)
            except OSError:
                pass
            os.replace(tmpdest, new_dest)
            try:
                os.utime(new_dest, None)
            except OSError:
                pass
        if icon_action in ("file", "url", "reset"):
            old_icons = _override_icon_files(agent_id)
            if icon_action == "reset":
                to_move = list(old_icons)
            else:
                new_abs = os.path.abspath(new_dest) if new_dest else ""
                to_move = [p for p in old_icons if os.path.abspath(p) != new_abs]
            if to_move:
                backup_dir = tempfile.mkdtemp(prefix=".edit-icons-", dir=config.STATE_DIR)
                for path in to_move:
                    dest_backup = os.path.join(backup_dir, os.path.basename(path))
                    os.replace(path, dest_backup)
                    moved.append((path, dest_backup))
        if new_meta_text is None:
            try:
                if os.path.exists(target_path):
                    os.remove(target_path)
            except OSError:
                pass
        else:
            os.makedirs(os.path.dirname(target_path), exist_ok=True)
            _write_private(target_path, new_meta_text)
        updated = _get_def(agent_id)
        if updated.get("type") != "empty":
            _wire_agent(updated)
    except Exception:
        try:
            if old_meta_exists and old_meta_text is not None:
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                _write_private(target_path, old_meta_text)
            elif not old_meta_exists and os.path.exists(target_path):
                os.remove(target_path)
        except OSError:
            pass
        if new_dest and not new_dest_existed:
            try:
                os.remove(new_dest)
            except OSError:
                pass
        for path, dest_backup in reversed(moved):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                os.replace(dest_backup, path)
            except OSError:
                pass
        if backup_dir:
            shutil.rmtree(backup_dir, ignore_errors=True)
        try:
            restored = _get_def(agent_id)
            if restored.get("type") != "empty":
                _wire_agent(restored)
        except Exception:  # noqa: BLE001 — best-effort launcher restore
            pass
        raise
    if backup_dir:
        shutil.rmtree(backup_dir, ignore_errors=True)
    updated = _get_def(agent_id)
    return {
        "id": agent_id,
        "name": updated.get("name", agent_id),
        "tagline": updated.get("tagline", ""),
        "description": updated.get("description", ""),
        "command": updated.get("command", ""),
        "icon": _box_icon_effective(updated, agent_id),
        "icon_default": updated.get("icon") or os.path.join(config.ASSETS_DIR, "badge.png"),
        "custom_icon": bool(_box_icon_override(agent_id)),
        "icon_source": icon_source,
    }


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
            "kind_description": "Plain Arch workbench with no agent. Opens a root terminal in /workspace with git, Node.js, Python and base-devel.",
            "open_label": "Open terminal",
        }
    if defn.get("builtin"):
        web = defn.get("id") == "openclaw"
        if web:
            mode, mode_label = "web", "Web UI"
            description = "AI agent with a local web dashboard inside its own box. Opens the dashboard in your browser."
            open_label = "Open dashboard"
        elif app_type == "gui":
            mode, mode_label = "gui", "GUI"
            description = "AI agent with a desktop interface inside its own box. Opens through the box's Wayland/X11 proxy."
            open_label = "Open agent"
        else:
            mode, mode_label = "tui", "TUI"
            description = "AI agent that works in a terminal inside its own box. Opens in a box terminal."
            open_label = "Open in terminal"
        return {
            "kind": "agent",
            "kind_label": "Agent",
            "mode": mode,
            "mode_label": mode_label,
            "badge_label": "Agent · " + mode_label,
            "kind_description": description,
            "open_label": open_label,
        }
    if app_type == "gui":
        return {
            "kind": "gui_app",
            "kind_label": "GUI app",
            "mode": "gui",
            "mode_label": "GUI",
            "badge_label": "GUI app",
            "kind_description": "Desktop GUI application in its own box. Opens as a normal window on your desktop through the box's Wayland/X11 proxy.",
            "open_label": "Open app",
        }
    return {
        "kind": "tui_app",
        "kind_label": "TUI app",
        "mode": "tui",
        "mode_label": "TUI",
        "badge_label": "TUI app",
        "kind_description": "Terminal application in its own box. Opens in a box terminal.",
        "open_label": "Open in terminal",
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
        "kind_description": kind_info["kind_description"],
        "open_label": kind_info["open_label"],
        "icon": _box_icon_effective(defn, agent_id),
        "icon_default": defn.get("icon") or os.path.join(config.ASSETS_DIR, "badge.png"),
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
        "workspace_exists": os.path.isdir(workspace) and not os.path.islink(workspace),
        "snapshots": [],
        "desktop_access": _desktop_access_enabled(state),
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


__all__ = ['_load_custom_defs', '_meta_override_path', '_read_meta_override', '_apply_meta_override', '_builtin_def', '_get_def', '_all_defs', '_empty_def_for_name', '_has_host_config', '_clean_info_single', '_clean_info_multiline', '_update_box', '_box_kind', '_agent_row']
