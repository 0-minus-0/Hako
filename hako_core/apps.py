"""Hako backend: apps."""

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


_SEARCH_HEADER_RE = re.compile(
    r"^([A-Za-z0-9@_+.-]+)/([A-Za-z0-9@_+-][A-Za-z0-9@_+.-]*)\s+(\S+)"
    r"(?:\s+\[([^\]]+)\])?(?:\s+\([^)]*\))?\s*$"
)


_SEARCH_CACHE = {}


_SEARCH_LOCK = threading.Lock()


_SEARCH_TTL = 60.0


_SEARCH_MAX_ENTRIES = 64


def _parse_pacman_search(text, query="", limit=6):
    """Parse `pacman -Ss --color never` output and rank matches for a query."""
    items = []
    current = None
    for raw in (text or "").splitlines():
        if not raw.strip():
            continue
        if raw[0] not in " \t":
            match = _SEARCH_HEADER_RE.match(raw.strip())
            if not match:
                current = None
                continue
            flag = match.group(4) or ""
            current = {
                "name": match.group(2),
                "repo": match.group(1),
                "version": match.group(3),
                "description": "",
                "installed": flag.startswith("installed"),
            }
            items.append(current)
        elif current is not None:
            part = raw.strip()
            if part:
                current["description"] = (current["description"] + " " + part).strip()[:180]
    q = str(query or "").strip().lower()

    def score(item):
        name = item["name"].lower()
        desc = item["description"].lower()
        curated = item["repo"] == "omarchy" or item["installed"]
        prefix = name.startswith(q)
        word_desc = bool(re.search(r"(^|[^a-z0-9])%s" % re.escape(q), desc))
        if name == q:
            return 0
        if curated and (prefix or word_desc):
            return 1
        if prefix:
            return 2
        if q in name or word_desc:
            return 3
        if q in desc:
            return 4
        return 5

    def sort_key(item):
        return (score(item), len(item["name"]), item["name"])

    seen = set()
    ranked = []
    for item in sorted(items, key=sort_key):
        if item["name"] in seen:
            continue
        seen.add(item["name"])
        ranked.append(item)
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 6
    if limit <= 0:
        return ranked
    return ranked[:max(1, min(limit, 200))]


def _cache_search_get(key):
    now = time.time()
    with _SEARCH_LOCK:
        entry = _SEARCH_CACHE.get(key)
        if entry and now - entry[0] < _SEARCH_TTL:
            return entry[1]
        if entry:
            _SEARCH_CACHE.pop(key, None)
    return None


def _cache_search_put(key, value):
    with _SEARCH_LOCK:
        if len(_SEARCH_CACHE) >= _SEARCH_MAX_ENTRIES:
            _SEARCH_CACHE.clear()
        _SEARCH_CACHE[key] = (time.time(), value)


def _pacman_search(query, limit=6):
    """Search enabled Arch/Omarchy repositories (names and descriptions)."""
    q = str(query or "").strip().lower()
    if not _valid_search(q):
        return []
    cached = _cache_search_get(q)
    if cached is not None:
        return cached[:limit]
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    # Escape the literal query so pacman treats regex metacharacters (. +) as text.
    pattern = re.escape(q)
    try:
        rc, out, err = _run([config.PACMAN, "-Ss", "--color", "never", pattern], timeout=20, env=env)
    except SandboxError as exc:
        raise SandboxError("package search failed: %s" % exc) from exc
    if rc not in (0, 1):
        message = (err or out or "").strip().splitlines()
        raise SandboxError("package search failed: %s" % (message[0] if message else "pacman error"))
    results = _parse_pacman_search(out, q, 0)
    if rc == 0:
        _cache_search_put(q, results)
    return results[:limit]


def _parse_desktop_meta(text):
    data = {"Name": "", "GenericName": "", "Comment": "", "Exec": "", "Icon": "",
            "Categories": "", "Keywords": "", "Terminal": "", "URL": "",
            "Path": "", "StartupWMClass": "", "NoDisplay": "", "Hidden": "", "Type": ""}
    in_entry = False
    seen_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("["):
            if seen_section and not in_entry:
                break
            seen_section = True
            in_entry = stripped == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        base = re.sub(r"\[.*\]$", "", key.strip())
        if base in data and not data[base]:
            data[base] = value.strip()
    return data


def _clean_exec_line(exec_line):
    value = str(exec_line or "").split(";")[0]
    value = re.sub(r"\s%[fFuUdDnNickvm]", "", value)
    value = value.replace("%%", "%")
    return value.strip().strip('"')


def _package_stems(package):
    package = str(package or "").lower()
    stems = [package]
    for suffix in ("-bin", "-git", "-nightly", "-app", "-desktop"):
        if package.endswith(suffix) and len(package) > len(suffix):
            stems.append(package[:-len(suffix)])
    return stems


_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


ROOT_GUI_ENV = {
    "zeditor": "ZED_ALLOW_ROOT=true",
}


def _command_tokens(command):
    try:
        return shlex.split(str(command or ""))
    except ValueError:
        return []


def _command_executable(command):
    """Return the executable token, skipping `env` wrappers/assignments."""
    tokens = _command_tokens(command)
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "env":
            i += 1
            while i < len(tokens):
                opt = tokens[i]
                if opt == "--":
                    i += 1
                    break
                if opt in ("-u", "--unset", "-C", "--chdir"):
                    i += 2
                    continue
                if opt.startswith("-") or _ENV_ASSIGN_RE.match(opt):
                    i += 1
                    continue
                break
            continue
        if _ENV_ASSIGN_RE.match(tok):
            i += 1
            continue
        return tok
    return ""


def _normalize_gui_command(command):
    """Keep leading VAR=value assignments working after `nohup`."""
    text = str(command or "").strip()
    tokens = _command_tokens(text)
    if tokens and _ENV_ASSIGN_RE.match(tokens[0]):
        return "env " + text
    return text


def _apply_root_gui_env(command):
    """Prepend known root-compatibility env overrides for GUI apps."""
    text = str(command or "").strip()
    if not text:
        return text
    exe = os.path.basename(_command_executable(text)).lower()
    assignment = ROOT_GUI_ENV.get(exe)
    if not assignment:
        return text
    key = assignment.split("=", 1)[0]
    tokens = _command_tokens(text)
    if any(_ENV_ASSIGN_RE.match(tok) and tok.startswith(key + "=") for tok in tokens):
        return text
    return "env %s %s" % (assignment, text)


def _exec_program_name(exec_line):
    exe = _command_executable(exec_line)
    return os.path.basename(exe).lower() if exe else ""


def _desktop_entry_score(package, path, meta):
    meta = meta if isinstance(meta, dict) else {}
    stem = os.path.splitext(os.path.basename(str(path or "")))[0].lower()
    exe = _exec_program_name(meta.get("Exec", ""))
    score = 0
    if str(meta.get("Type", "Application") or "Application").strip().lower() != "application":
        score += 100
    if str(meta.get("Hidden", "")).strip().lower() == "true":
        score += 100
    if str(meta.get("NoDisplay", "")).strip().lower() == "true":
        score += 40
    for bad in ("-config", "-settings", "kcmshell", "-helper", "open-with",
                "-portal", "-daemon", "-service", "-mime"):
        if bad in stem or bad in exe:
            score += 15
    best = 50
    stems = _package_stems(package)
    name = str(meta.get("Name", "")).strip().lower()
    for idx, candidate in enumerate(stems):
        if stem == candidate or exe == candidate:
            best = min(best, idx)
        elif stem.startswith(candidate) or exe.startswith(candidate):
            best = min(best, 5 + idx)
    if name and name in stems:
        best = min(best, 2)
    return score + best


def _safe_workdir(value, default="/workspace"):
    text = str(value or "").strip()
    if not text or "\x00" in text or not text.startswith("/") or ".." in text.split("/"):
        return default
    if text != "/" and not re.match(r"^/[A-Za-z0-9._+@/-]+$", text):
        return default
    return text


def _resolve_package_command(container, package):
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc",
                         "pacman -Qlq %s" % shlex.quote(package)], timeout=120)
    if rc != 0:
        return "", "tui", {}
    files = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    desktops = [f for f in files if f.endswith(".desktop") and "/applications/" in f]
    command = ""
    meta = {}
    if desktops:
        def quick_key(path):
            low = path.lower()
            return (sum(1 for bad in ("-config", "-settings", "kcmshell", "-helper",
                                      "open-with", "-portal", "-daemon")
                        if bad in low), low)

        entries = []
        for path in sorted(desktops, key=quick_key)[:12]:
            rc2, text, _ = _incus(["exec", container, "--", "cat", path], timeout=30)
            if rc2 != 0:
                continue
            parsed = _parse_desktop_meta(text or "")
            parsed["_desktop_stem"] = os.path.splitext(os.path.basename(path))[0]
            entries.append((_desktop_entry_score(package, path, parsed), path, parsed))
        entries.sort(key=lambda item: (item[0], item[1]))
        for _score, _path, parsed in entries:
            candidate = _clean_exec_line(parsed.get("Exec", "")) if parsed.get("Exec") else ""
            if candidate and _command_valid(container, candidate):
                command = candidate
                meta = parsed
                break
        if not meta and entries:
            meta = entries[0][2]
    if not command:
        bins = []
        for f in files:
            if re.match(r"^/usr(/local)?/(s?bin)/[^/]+$", f) or re.match(r"^/opt/[^/]+/(s?bin)/[^/]+$", f):
                bins.append(f)
        stems = _package_stems(package)

        def rank(path):
            name = os.path.basename(path)
            for i, stem in enumerate(stems):
                if name == stem:
                    return i
            for i, stem in enumerate(stems):
                if name.startswith(stem):
                    return 10 + i
            return 50 + len(name)

        bins.sort(key=rank)
        for candidate in bins[:8]:
            name = os.path.basename(candidate)
            if _command_valid(container, name):
                command = name
                break
    app_type = "tui"
    if meta and str(meta.get("Terminal", "")).lower() != "true":
        app_type = "gui"
    if app_type == "gui":
        command = _apply_root_gui_env(command)
    return command, app_type, meta


def _command_valid(container, command):
    if not command:
        return False
    exe = _command_executable(command)
    if not exe:
        return False
    probe = "test -x %s && echo ok" % shlex.quote(exe) if exe.startswith("/") else \
            "command -v %s >/dev/null 2>&1 && echo ok" % shlex.quote(exe)
    rc, out, _ = _incus(["exec", container, "--", "bash", "-lc", probe], timeout=30)
    return rc == 0 and "ok" in (out or "")


__all__ = ['_SEARCH_HEADER_RE', '_SEARCH_CACHE', '_SEARCH_LOCK', '_SEARCH_TTL', '_SEARCH_MAX_ENTRIES', '_parse_pacman_search', '_cache_search_get', '_cache_search_put', '_pacman_search', '_parse_desktop_meta', '_clean_exec_line', '_package_stems', '_ENV_ASSIGN_RE', 'ROOT_GUI_ENV', '_command_tokens', '_command_executable', '_normalize_gui_command', '_apply_root_gui_env', '_exec_program_name', '_desktop_entry_score', '_safe_workdir', '_resolve_package_command', '_command_valid']
