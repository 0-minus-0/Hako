"""Hako backend: profiles and per-box resources."""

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


RESOURCE_FIELDS = ("memory_mib", "cpu_cores", "max_processes", "swap", "autostart")
RESOURCE_INCUS_KEYS = {
    "memory_mib": "limits.memory",
    "cpu_cores": "limits.cpu",
    "max_processes": "limits.processes",
    "swap": "limits.memory.swap",
    "autostart": "boot.autostart",
}
_RESOURCE_LABELS = {
    "memory_mib": "RAM limit",
    "cpu_cores": "CPU cores",
    "max_processes": "Max processes",
    "swap": "Allow swap",
    "autostart": "Start on boot",
}
_MEMORY_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]*)\s*$")
_MEMORY_UNITS = {
    "": 1,
    "b": 1,
    "k": 1000,
    "kb": 1000,
    "kib": 1024,
    "m": 1000 ** 2,
    "mb": 1000 ** 2,
    "mib": 1024 ** 2,
    "g": 1000 ** 3,
    "gb": 1000 ** 3,
    "gib": 1024 ** 3,
    "t": 1000 ** 4,
    "tb": 1000 ** 4,
    "tib": 1024 ** 4,
}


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


def _validate_box_override(field, value, host=None):
    """Validate one per-box override value (None means inherit from profile)."""
    if field not in RESOURCE_FIELDS:
        raise SandboxError("unknown resource setting: %s" % field)
    if value is None:
        return None
    host = host or _host_resources()
    label = _RESOURCE_LABELS[field]
    if field == "memory_mib":
        out = _parse_int_setting(value, label)
        if out < 512 or out > host["memory_mib"]:
            raise SandboxError("RAM limit per box must be between 512 and %d MiB" % host["memory_mib"])
        return int(out)
    if field == "cpu_cores":
        out = _parse_int_setting(value, label)
        if out < 1 or out > host["cpus"]:
            raise SandboxError("CPU cores per box must be between 1 and %d (use Inherit for the profile default)" % host["cpus"])
        return int(out)
    if field == "max_processes":
        out = _parse_int_setting(value, label)
        if not (64 <= out <= 65536):
            raise SandboxError("Max processes per box must be between 64 and 65536 (use Inherit for the profile default)")
        return int(out)
    return _parse_bool_setting(value, label)


def _validate_box_overrides(overrides, host=None):
    if not isinstance(overrides, dict):
        raise SandboxError("box overrides must be an object")
    unknown = [key for key in overrides if key not in RESOURCE_FIELDS]
    if unknown:
        raise SandboxError("unknown resource setting: %s" % unknown[0])
    host = host or _host_resources()
    out = {}
    for field in RESOURCE_FIELDS:
        if field in overrides:
            out[field] = _validate_box_override(field, overrides[field], host)
    return out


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


def _format_memory_display(mib):
    if mib is None:
        return "Not set"
    if mib % 1024 == 0:
        return "%d GiB" % (mib // 1024)
    return "%d MiB" % mib


def _parse_memory_mib(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        mib = int(round(float(value) / (1024 * 1024)))
        return mib if mib > 0 else None
    text = str(value).strip()
    match = _MEMORY_RE.match(text)
    if not match:
        return None
    unit = _MEMORY_UNITS.get(match.group(2).lower())
    if unit is None:
        return None
    try:
        raw_bytes = float(match.group(1)) * unit
    except ValueError:
        return None
    if raw_bytes <= 0:
        return None
    mib = int(round(raw_bytes / (1024 * 1024)))
    return mib if mib > 0 else None


def _parse_incus_int(value):
    text = str(value or "").strip()
    if re.match(r"^[0-9]+$", text):
        try:
            return int(text)
        except ValueError:
            return None
    return None


def _parse_incus_bool(value, default=False):
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("true", "on", "yes", "1"):
        return True
    if text in ("false", "off", "no", "0"):
        return False
    return default


def _incus_value_for(field, value, host=None):
    if field == "memory_mib":
        return _format_memory_limit(int(value))
    if field == "cpu_cores":
        return str(int(value))
    if field == "max_processes":
        return str(int(value))
    if field == "swap":
        return "true" if bool(value) else "false"
    if field == "autostart":
        return "true" if bool(value) else "false"
    raise SandboxError("unknown resource setting: %s" % field)


def _profile_limit_lines(settings):
    """Effective limit keys rendered into the hako-agent profile."""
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


def _profiles_list():
    rc, out, err = _incus(["profile", "list", "--format", "json"], timeout=30)
    if rc != 0:
        msg = (err or out or "").strip().splitlines()
        raise SandboxError("could not list Incus profiles: %s" % (msg[0] if msg else "unknown error"))
    try:
        rows = json.loads(out or "[]")
    except ValueError as exc:
        raise SandboxError("could not parse Incus profile list") from exc
    return [row for row in rows if isinstance(row, dict) and row.get("name")]


def _profiles_by_name(profiles):
    return {str(p.get("name")): p for p in (profiles or []) if isinstance(p, dict) and p.get("name")}


def _profile_config_items(config_map):
    """Readable, bounded summary of a profile's config keys (never secrets)."""
    items = []

    def _priority(key):
        if key.startswith("limits."):
            return 0
        if key == "boot.autostart":
            return 1
        if key.startswith("security."):
            return 2
        if key.startswith("environment."):
            return 4
        if key.startswith("cloud-init."):
            return 6
        return 5

    for key in sorted((config_map or {}).keys(), key=lambda k: (_priority(str(k)), str(k))):
        value = config_map.get(key)
        if value is None:
            continue
        text = str(value)
        if key.startswith("cloud-init."):
            summary = "inline cloud-init data (%d chars)" % len(text)
        else:
            collapsed = re.sub(r"\s+", " ", text).strip()
            summary = collapsed if len(collapsed) <= 180 else collapsed[:177] + "…"
        items.append({"key": str(key), "value": summary})
    return items


def _profile_device_items(devices):
    out = []
    for name in sorted((devices or {}).keys()):
        dev = devices.get(name) or {}
        if not isinstance(dev, dict):
            continue
        out.append({
            "name": str(name),
            "type": str(dev.get("type") or ""),
            "summary": ", ".join("%s=%s" % (k, v) for k, v in sorted(dev.items()) if k != "type")[:140],
        })
    return out


def _profile_rows(profiles, boxes=None):
    rows = []
    for p in profiles or []:
        name = str(p.get("name") or "")
        cfg = p.get("config") if isinstance(p.get("config"), dict) else {}
        used_by = []
        for ref in p.get("used_by") or []:
            token = str(ref).rstrip("/").rsplit("/", 1)[-1]
            if token and token not in used_by:
                used_by.append(token)
        hako_used = [n for n in used_by if n.startswith(config.PREFIX)]
        if name == config.PROFILE:
            role = "Hako managed"
        elif name == "default":
            role = "Incus default"
        else:
            role = "Other profile"
        rows.append({
            "name": name,
            "description": str(p.get("description") or ""),
            "project": str(p.get("project") or "default"),
            "role": role,
            "is_hako": name == config.PROFILE,
            "is_default": name == "default",
            "used_by_count": len(used_by),
            "used_by": used_by,
            "hako_boxes": hako_used,
            "config_items": _profile_config_items(cfg),
            "config_keys": sorted(str(k) for k in cfg.keys()),
            "devices": _profile_device_items(p.get("devices") or {}),
            "command": "incus profile show %s" % name,
        })
    rows.sort(key=lambda r: (0 if r["is_hako"] else (1 if r["is_default"] else 2), r["name"]))
    return rows


def _parse_resource_value(field, raw):
    raw_text = "" if raw is None else str(raw)
    if raw_text == "":
        if field == "memory_mib":
            return None, "Unset"
        if field in ("cpu_cores", "max_processes"):
            return 0, "Unlimited"
        if field == "swap":
            return True, "On"
        return False, "Off"
    if field == "memory_mib":
        parsed = _parse_memory_mib(raw_text)
        return parsed, (_format_memory_display(parsed) if parsed is not None else raw_text)
    if field == "cpu_cores":
        parsed = _parse_incus_int(raw_text)
        if parsed == 0:
            return parsed, "Unlimited"
        if parsed is not None:
            return parsed, "%d %s" % (parsed, "core" if parsed == 1 else "cores")
        return None, raw_text
    if field == "max_processes":
        parsed = _parse_incus_int(raw_text)
        if parsed == 0:
            return parsed, "Unlimited"
        if parsed is not None:
            return parsed, "%d processes" % parsed
        return None, raw_text
    if field == "swap":
        parsed = _parse_incus_bool(raw_text, True)
        return parsed, ("On" if parsed else "Off")
    parsed = _parse_incus_bool(raw_text, False)
    return parsed, ("On" if parsed else "Off")


def _box_resource_state(defn, state, profiles_by_name):
    """Resolve a box's effective limits, inherited values and their sources."""
    state = state if isinstance(state, dict) else {}
    local = state.get("config") if isinstance(state.get("config"), dict) else {}
    profile_names = [str(p) for p in (state.get("profiles") or []) if p]
    effective = {}
    raw_values = {}
    sources = {}
    inherited = {}
    inherit_display = {}
    inherit_sources = {}
    overrides = {}
    has_override = {}
    display = {}
    for field in RESOURCE_FIELDS:
        key = RESOURCE_INCUS_KEYS[field]
        # First resolve what the profile chain supplies without local config.
        inh_raw = None
        inh_source = {"type": "unset", "name": "", "label": "Incus default"}
        for pname in reversed(profile_names):
            cfg = (profiles_by_name.get(pname) or {}).get("config") or {}
            value = cfg.get(key)
            if value is not None and str(value) != "":
                inh_raw = value
                inh_source = {"type": "profile", "name": pname, "label": "%s profile" % pname}
                break
        inh_value, inh_disp = _parse_resource_value(field, inh_raw)
        inherited[field] = inh_value
        inherit_display[field] = inh_disp
        inherit_sources[field] = dict(inh_source)
        local_value = local.get(key)
        local_present = local_value is not None and str(local_value) != ""
        if local_present:
            raw_text = str(local_value)
            source = {"type": "box", "name": "box", "label": "Box override"}
            has_override[field] = True
            overrides[field] = _parse_override_field(field, raw_text)
        else:
            raw_text = "" if inh_raw is None else str(inh_raw)
            source = dict(inh_source)
            has_override[field] = False
            overrides[field] = None
        raw_values[field] = raw_text
        sources[field] = source
        value, disp = _parse_resource_value(field, raw_text)
        effective[field] = value
        display[field] = disp
    return {
        "profiles": profile_names,
        "effective": effective,
        "raw": raw_values,
        "display": display,
        "sources": sources,
        "inherited": inherited,
        "inherit_display": inherit_display,
        "inherit_sources": inherit_sources,
        "overrides": overrides,
        "has_override": has_override,
        "any_override": any(bool(v) for v in has_override.values()),
    }


def _parse_override_field(field, value):
    text = str(value or "").strip()
    if field == "memory_mib":
        return _parse_memory_mib(text)
    if field in ("cpu_cores", "max_processes"):
        return _parse_incus_int(text)
    if field == "swap":
        return _parse_incus_bool(text, True)
    if field == "autostart":
        return _parse_incus_bool(text, False)
    return None


def _resource_boxes(containers, profiles_by_name):
    from . import agents as _agents
    out = []
    for defn in _agents._all_defs():
        container = defn.get("container", "")
        state = (containers or {}).get(container)
        if not state or not state.get("exists"):
            continue
        info = _box_resource_state(defn, state, profiles_by_name)
        row = {
            "id": defn.get("id", ""),
            "name": defn.get("name", defn.get("id", "")),
            "container": container,
            "status": state.get("status", ""),
            "kind": defn.get("type", "tui"),
            "desktop_access": _desktop_access_enabled(state),
        }
        row.update(info)
        out.append(row)
    return out


def _profile_summary(settings, boxes=None, profiles=None):
    """Summary of the hako-agent default profile for settings/system status."""
    if boxes is None:
        boxes_count = 0
        running = 0
        overridden = 0
        try:
            from . import containers as _containers
            containers = _containers._containers_map()
            boxes_count = len(containers)
            running = sum(1 for state in containers.values() if state.get("status") == "running")
            profiles_by_name = _profiles_by_name(profiles or [])
            if profiles is not None:
                resource_boxes = _resource_boxes(containers, profiles_by_name)
                overridden = sum(1 for row in resource_boxes if row.get("any_override"))
        except Exception:  # noqa: BLE001 — profile info must not break settings
            pass
    else:
        boxes_count = len(boxes)
        running = sum(1 for row in boxes if row.get("status") == "running")
        overridden = sum(1 for row in boxes if row.get("any_override"))
    return {
        "name": config.PROFILE,
        "shared": True,
        "boxes": boxes_count,
        "running": running,
        "overridden": overridden,
        "inherited": max(0, boxes_count - overridden),
        "limits": _profile_limit_lines(settings),
        "command": "incus profile show %s" % config.PROFILE,
    }


def _resources_payload(containers=None, profiles=None):
    host = _host_resources()
    settings = _load_settings()
    if containers is None:
        from .containers import _containers_map
        containers = _containers_map()
    profiles_error = ""
    if profiles is None:
        try:
            profiles = _profiles_list()
        except SandboxError as exc:
            profiles = []
            profiles_error = str(exc)
    profiles_by_name = _profiles_by_name(profiles)
    boxes = _resource_boxes(containers, profiles_by_name)
    return {
        "settings": settings,
        "defaults": dict(config.DEFAULT_SETTINGS),
        "host": host,
        "profile": _profile_summary(settings, boxes=boxes),
        "profiles": _profile_rows(profiles, boxes),
        "profiles_error": profiles_error,
        "boxes": boxes,
    }


def _apply_box_overrides(container, overrides):
    """Apply per-box local config overrides; unset keys inherit from profiles."""
    host = _host_resources()
    normalized = _validate_box_overrides(overrides, host)
    from .containers import _containers_map
    containers = _containers_map()
    state = containers.get(container)
    if not state or not state.get("exists"):
        raise SandboxError("box does not exist")
    local = state.get("config") or {}
    applied = []
    try:
        for field in RESOURCE_FIELDS:
            if field not in normalized:
                continue
            key = RESOURCE_INCUS_KEYS[field]
            old = local.get(key)
            old_present = old is not None and str(old) != ""
            value = normalized[field]
            if value is None:
                if not old_present:
                    continue
                rc, out, err = _incus(["config", "unset", container, key], timeout=30)
                expected = None
            else:
                incus_value = _incus_value_for(field, value, host)
                if old_present and str(old) == incus_value:
                    continue
                rc, out, err = _incus(
                    ["config", "set", container, "%s=%s" % (key, incus_value)], timeout=30)
                expected = incus_value
            if rc != 0:
                lines = (err or out or "").strip().splitlines()
                raise SandboxError("could not update %s on %s: %s" % (
                    key, container, lines[0] if lines else "unknown error"))
            applied.append((key, old_present, str(old) if old_present else None, expected))
    except Exception:
        for key, old_present, old_val, _ in reversed(applied):
            try:
                if old_present:
                    _incus(["config", "set", container, "%s=%s" % (key, old_val)], timeout=30)
                else:
                    _incus(["config", "unset", container, key], timeout=30)
            except Exception:  # noqa: BLE001 — best-effort rollback
                pass
        raise
    return normalized


def _host_gui_specs():
    uid, gid = os.getuid(), os.getgid()
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % uid
    wayland = os.environ.get("WAYLAND_DISPLAY") or _detect_wayland(runtime_dir)
    wayland = os.path.basename(wayland) or "wayland-1"
    display = os.environ.get("DISPLAY", ":0")
    match = re.search(r":(\d+)", display)
    x11_socket = "/tmp/.X11-unix/X%s" % (match.group(1) if match else "0")
    return {
        "uid": uid,
        "gid": gid,
        "runtime_dir": runtime_dir,
        "wayland": wayland,
        "x11_socket": x11_socket,
    }


def _render_profile():
    specs = _host_gui_specs()
    with open(config.PROFILE_TEMPLATE, "r", encoding="utf-8") as fh:
        text = fh.read()
    settings = _load_settings()
    extra = []
    if settings.get("cpu_cores", 0) > 0:
        extra.append('  limits.cpu: "%d"' % settings["cpu_cores"])
    if settings.get("max_processes", 0) > 0:
        extra.append('  limits.processes: "%d"' % settings["max_processes"])
    replacements = {
        "__UID__": str(specs["uid"]),
        "__GID__": str(specs["gid"]),
        "__RUNTIME_DIR__": specs["runtime_dir"],
        "__WAYLAND_DISPLAY__": specs["wayland"],
        "__X11_SOCKET__": specs["x11_socket"],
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


__all__ = [
    'RESOURCE_FIELDS', 'RESOURCE_INCUS_KEYS', '_detect_wayland', '_host_resources',
    '_parse_int_setting', '_parse_bool_setting', '_validate_settings',
    '_validate_box_override', '_validate_box_overrides', '_load_settings',
    '_format_memory_limit', '_format_memory_display', '_parse_memory_mib',
    '_parse_incus_int', '_parse_incus_bool', '_incus_value_for',
    '_profile_limit_lines', '_profiles_list', '_profiles_by_name',
    '_profile_config_items', '_profile_device_items', '_profile_rows',
    '_parse_resource_value', '_box_resource_state', '_parse_override_field', '_resource_boxes',
    '_profile_summary', '_resources_payload', '_apply_box_overrides',
    '_host_gui_specs', '_render_profile', '_profile_exists', '_prepare_profile', '_missing_tools',
    '_incus_available',
]
