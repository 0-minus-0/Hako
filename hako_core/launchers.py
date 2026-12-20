"""Hako backend: launchers."""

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


def _refresh_desktop_db():
    if os.path.isdir(config.APPS_DIR):
        try:
            _run([config.UPD_DB, config.APPS_DIR], timeout=30)
        except SandboxError:
            pass


def _icons_version():
    try:
        with open(config.ICON_VERSION_FILE, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _refresh_icons_if_needed():
    """Refresh launcher composites/custom card icons once per icon set version."""
    if _icons_version() == config.ICON_VERSION:
        return False
    containers = _containers_map()
    pending = False
    changed = False
    from . import agents as _agents
    for defn in _agents._all_defs():
        if defn.get("type") == "empty":
            continue
        aid = defn["id"]
        container = defn["container"]
        state = containers.get(container)
        if not state or not state.get("exists"):
            continue
        src_icon = defn.get("icon") or os.path.join(config.ASSETS_DIR, "badge.png")
        if not defn.get("builtin", False):
            have_icon = bool(defn.get("icon_extracted")) and os.path.exists(src_icon)
            if not have_icon:
                if state.get("status") == "running":
                    extracted = _resolve_package_card_icon(container, defn.get("package", ""), {}, aid)
                    if extracted:
                        defn["icon"] = extracted
                        defn["icon_extracted"] = True
                        src_icon = extracted
                        path = os.path.join(config.CUSTOM_DIR, "%s.json" % aid)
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
            os.path.exists(os.path.join(config.APPS_DIR, "hako-%s.desktop" % aid))
            or os.path.exists(os.path.join(config.ICON_DIR, "%s.png" % aid))
        )
        if launcher_exists:
            _badge_icon(_box_icon_effective(defn, aid), os.path.join(config.ICON_DIR, "%s.png" % aid))
            _runtime_set(aid, icon=os.path.join(config.ICON_DIR, "%s.png" % aid))
            changed = True
    if pending:
        if changed:
            _refresh_desktop_db()
        return False
    _write_private(config.ICON_VERSION_FILE, config.ICON_VERSION)
    if changed:
        _refresh_desktop_db()
    return True


def _wrapper_target():
    """Stable entrypoint for host launchers: the installed plugin if present."""
    installed = os.path.join(config.HOME, ".config", "omarchy", "plugins", config.PLUGIN_ID, "hako.py")
    if os.path.isfile(installed):
        return installed
    return os.path.join(config.PLUGIN_DIR, "hako.py")


def _wrapper_body(agent_id, defn):
    mode = "--attach" if defn.get("type", "tui") == "tui" else "--open"
    return (
        "#!/bin/bash\n"
        "# Managed by hako — %s in its own box.\n"
        "exec /usr/bin/python3 %s %s %s\n"
    ) % (_clean_meta(defn.get("name", agent_id), 60), shlex.quote(_wrapper_target()),
         mode, shlex.quote(agent_id))


def _runtime_fields(defn):
    return {
        "name": str(defn.get("name", defn.get("id", ""))),
        "tagline": str(defn.get("tagline", "")),
        "command": str(defn.get("command", "")),
        "type": str(defn.get("type", "tui")),
    }


def _write_wrapper(agent_id, defn):
    os.makedirs(config.BIN_DIR, exist_ok=True)
    path = os.path.join(config.BIN_DIR, "hako-%s" % agent_id)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_wrapper_body(agent_id, defn))
    os.chmod(path, 0o755)
    return path


def _write_desktop(agent_id, defn, icon_path):
    os.makedirs(config.APPS_DIR, exist_ok=True)
    name = _clean_meta(defn.get("name", agent_id), 80)
    container = defn.get("container", config.PREFIX + agent_id)
    app_type = defn.get("type", "tui")
    wrapper = os.path.join(config.BIN_DIR, "hako-%s" % agent_id)
    if app_type == "tui":
        exec_value = "%s --app-id=TUI.hako.%s -- %s" % (config.XDG_TERM, agent_id, shlex.quote(wrapper))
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
    path = os.path.join(config.APPS_DIR, "hako-%s.desktop" % agent_id)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _wire_agent(defn):
    agent_id = defn["id"]
    name = defn.get("name", agent_id)
    src_icon = _box_icon_effective(defn, agent_id)
    icon_path = _badge_icon(src_icon, os.path.join(config.ICON_DIR, "%s.png" % agent_id))
    wrapper = _write_wrapper(agent_id, defn)
    desktop = _write_desktop(agent_id, defn, icon_path)
    _refresh_desktop_db()
    _runtime_set(agent_id, icon=icon_path, desktop=desktop, wrapper=wrapper, **_runtime_fields(defn))
    _log("launcher: %s" % desktop)
    return {"wrapper": wrapper, "desktop": desktop, "icon": icon_path}


def _migrate_terminal_launchers():
    """Rewrite managed TUI launchers that still use the old Hako.* app id."""
    changed = False
    from . import agents as _agents
    for defn in _agents._all_defs():
        if defn.get("type") == "empty":
            continue
        agent_id = defn["id"]
        path = os.path.join(config.APPS_DIR, "hako-%s.desktop" % agent_id)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except OSError:
            continue
        if "X-Hako-Managed=true" not in content or "--app-id=Hako." not in content:
            continue
        icon_path = os.path.join(config.ICON_DIR, "%s.png" % agent_id)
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


def _migrate_wrapper_paths():
    """Point managed host wrappers at the stable installed plugin entrypoint."""
    changed = False
    from . import agents as _agents
    for defn in _agents._all_defs():
        if defn.get("type") == "empty":
            continue
        agent_id = defn["id"]
        path = os.path.join(config.BIN_DIR, "hako-%s" % agent_id)
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except OSError:
            continue
        if "Managed by hako" not in content:
            continue
        if content == _wrapper_body(agent_id, defn):
            continue
        _write_wrapper(agent_id, defn)
        changed = True
    return changed


def _migrate_runtime_metadata():
    """Keep cached runtime box metadata in sync with current definitions."""
    changed = False
    from . import agents as _agents
    for defn in _agents._all_defs():
        if defn.get("type") == "empty":
            continue
        agent_id = defn["id"]
        path = os.path.join(config.RUNTIME_DIR, "%s.json" % agent_id)
        data = _read_json(path, None)
        if not isinstance(data, dict):
            continue
        fields = _runtime_fields(defn)
        if all(data.get(key) == value for key, value in fields.items()):
            continue
        _runtime_set(agent_id, **fields)
        changed = True
    return changed


def _migrate_root_gui_commands():
    """Apply root-compatibility env prefixes to existing custom GUI boxes."""
    changed = False
    from . import agents as _agents
    for defn in _agents._load_custom_defs():
        if defn.get("builtin") or defn.get("type") != "gui":
            continue
        command = str(defn.get("command", "")).strip()
        updated = _apply_root_gui_env(command)
        if not updated or updated == command:
            continue
        path = os.path.join(config.CUSTOM_DIR, "%s.json" % defn["id"])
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
    desktop = os.path.join(config.APPS_DIR, "hako-%s.desktop" % agent_id)
    wrapper = os.path.join(config.BIN_DIR, "hako-%s" % agent_id)
    icon = os.path.join(config.ICON_DIR, "%s.png" % agent_id)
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


__all__ = ['_refresh_desktop_db', '_icons_version', '_refresh_icons_if_needed', '_write_wrapper', '_write_desktop', '_wire_agent', '_migrate_terminal_launchers', '_migrate_wrapper_paths', '_migrate_runtime_metadata', '_migrate_root_gui_commands', '_file_is_ours', '_remove_launcher']
