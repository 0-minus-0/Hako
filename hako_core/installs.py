"""Hako backend: installs."""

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


def _install_hermes(container):
    rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc",
                  "pacman -S --noconfirm --needed hermes-desktop"], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("installing hermes-desktop failed (exit %s)" % rc)
    rc, out, _ = _container_root(container, "cat /opt/hermes-desktop/resources/install-stamp.json", timeout=30)
    commit, branch = "", "main"
    if rc == 0:
        try:
            stamp = json.loads(out or "{}")
            candidate = str(stamp.get("commit", ""))
            if re.match(r"^[0-9a-f]{40}$", candidate):
                commit = candidate
            candidate_branch = str(stamp.get("branch", "main") or "main")
            if re.match(r"^[A-Za-z0-9._/-]{1,40}$", candidate_branch) and ".." not in candidate_branch:
                branch = candidate_branch
        except ValueError:
            pass
    if commit:
        inner = (
            "export config.HOME=/root PATH=/root/.local/bin:/usr/local/bin:$PATH; "
            "npm_config_yes=true bash /usr/share/hermes-desktop/install.sh "
            "--skip-setup --branch %s --commit %s --force-commit --hermes-home /root/.hermes"
        ) % (shlex.quote(branch), shlex.quote(commit))
    else:
        inner = (
            "export config.HOME=/root PATH=/root/.local/bin:/usr/local/bin:$PATH; "
            "npm_config_yes=true bash /usr/share/hermes-desktop/install.sh "
            "--skip-setup --hermes-home /root/.hermes"
        )
    rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc", inner], timeout=2400, phase="install")
    if rc != 0:
        raise SandboxError("Hermes runtime setup failed (exit %s)" % rc)


def _install_openclaw(container):
    rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc",
                  "pacman -S --noconfirm --needed openclaw"], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("installing openclaw failed (exit %s)" % rc)
    inner = (
        "export config.HOME=/root; "
        "bash /usr/share/openclaw/install-cli.sh --install-method npm "
        "--prefix /root/.openclaw --version /usr/share/openclaw/openclaw.tgz --no-onboard"
    )
    rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc", inner], timeout=1800, phase="install")
    if rc != 0:
        raise SandboxError("OpenClaw runtime setup failed (exit %s)" % rc)


def _do_install(agent_id, params=None):
    params = params or {}
    custom = params.get("custom") is True or agent_id == "custom"
    empty_request = params.get("empty") is True or agent_id == "empty"
    try:
        if empty_request:
            raw_name = str(params.get("name", "")).strip()
            if not _valid_empty_name(raw_name):
                raise SandboxError("Empty box name must be 1–32 characters: letters, numbers, spaces or . _ -")
            defn = _empty_def_for_name(raw_name)
            agent_id = defn["id"]
            if (os.path.exists(os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id))
                    or _container_state(defn["container"])["exists"]):
                raise SandboxError("an empty box named \"%s\" already exists" % defn["name"])
            package = ""
        elif custom:
            package = str(params.get("package", "")).strip()
            if not _valid_pkg(package):
                raise SandboxError("invalid package name: %s" % package)
            slug = _slug_for(package)
            agent_id = "custom-" + slug
            if os.path.exists(os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id)):
                raise SandboxError("%s is already boxed" % package)
            defn = {
                "id": agent_id,
                "name": package,
                "vendor": "Custom agent",
                "tagline": "Boxed package · %s" % package,
                "description": "Installed from the Arch/Omarchy repositories into its own "
                               "Hako box, with a badged launcher in your menu.",
                "type": "auto",
                "icon": os.path.join(config.ASSETS_DIR, "badge.png"),
                "icon_extracted": False,
                "builtin": False,
                "container": config.PREFIX + agent_id,
                "package": package,
                "command": str(params.get("command", "")).strip(),
                "host_config": "",
            }
        else:
            defn = _get_def(agent_id)
            container_existing = _container_state(defn["container"])
            if container_existing["exists"]:
                raise SandboxError("%s is already boxed" % defn["name"])
            package = defn.get("package", "") or ""

        container = defn["container"]
        if not _valid_container(container):
            raise SandboxError("bad container name")
        name = defn.get("name", agent_id)
        empty = defn.get("type") == "empty"
        install_step = "Installing base tools" if empty else "Installing " + name
        final_step = "Wiring workspace" if empty else "Wiring launcher"

        _log_reset()
        _set_job(
            running=True, agent=agent_id, name=name, container=container, phase="prepare",
            steps=_steps([
                "Preparing",
                "Container: " + container,
                install_step,
                final_step,
            ]),
            step="Preparing", progress=0.0, success=None, message="", detail="",
            started=int(time.time()), finished=0,
        )
        _log("Boxing %s into %s" % (name, container))

        _mark(step="Preparing")
        _set_job(detail="Checking Incus profile %s…" % config.PROFILE)
        _log("Checking Incus profile %s…" % config.PROFILE)
        _prepare_profile()
        _mark(done="Preparing")
        _set_job(detail="Preparing container %s…" % container)
        _log("Preparing box %s…" % container)
        _ensure_container(container, log=_log)
        _log("Container %s ready" % container)
        _mark(done="Container: " + container)
        _mark(step=install_step)
        if empty:
            detail = "Installing workbench tools in %s…" % container
        else:
            detail = "Installing %s in %s…" % (package or name, container)
        _set_job(detail=detail)

        if agent_id == "hermes":
            _install_hermes(container)
        elif agent_id == "openclaw":
            _install_openclaw(container)
        elif empty:
            pkgs = " ".join(shlex.quote(pkg) for pkg in config.EMPTY_BOX_PACKAGES)
            _log("Installing workbench tools: %s" % " ".join(config.EMPTY_BOX_PACKAGES))
            rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc",
                          "config.HOME=/root pacman -S --noconfirm --needed %s" % pkgs],
                         timeout=1800, phase="install")
            if rc != 0:
                raise SandboxError("installing base tools failed (exit %s)" % rc)
            _container_root(container, "mkdir -p /root/.hako && touch %s" % config.SETUP_MARKER, timeout=30)
        else:
            rc = _stream([config.INCUS, "exec", container, "--", "bash", "-lc",
                          "config.HOME=/root pacman -S --noconfirm --needed %s" % shlex.quote(package)],
                         timeout=1800, phase="install")
            if rc != 0:
                raise SandboxError("installing %s failed (exit %s)" % (package, rc))
            command, app_type, meta = _resolve_package_command(container, package)
            override = str(defn.get("command", "")).strip()
            if override:
                if not _command_valid(container, override):
                    raise SandboxError("command not found in box: %s" % override)
                command = override
            if not command:
                raise SandboxError("could not find a launch command for %s" % package)
            command = _apply_root_gui_env(command)
            defn["command"] = command
            defn["type"] = app_type
            if meta.get("Name"):
                defn["name"] = _clean_meta(meta["Name"], 60)
            if meta.get("Comment"):
                defn["tagline"] = _clean_meta(meta["Comment"], 120)
            if meta.get("StartupWMClass"):
                wm_class = _clean_meta(meta["StartupWMClass"], 120)
                if wm_class:
                    defn["startup_wm_class"] = wm_class
            if meta.get("Path"):
                workdir = _safe_workdir(meta["Path"], "")
                if workdir:
                    defn["workdir"] = workdir
            icon_path = _resolve_package_card_icon(container, package, meta, agent_id)
            if icon_path:
                defn["icon"] = icon_path
                defn["icon_extracted"] = True
            _runtime_set(agent_id, command=command, type=app_type,
                         name=defn["name"], tagline=defn["tagline"])
        _mark(done=install_step)
        _mark(step=final_step)
        _set_job(detail="Wiring workspace /workspace…" if empty else "Wiring launcher and workspace…")

        _container_root(container, "mkdir -p /root/.hako && chmod 700 /root/.hako", timeout=30)
        _ensure_workspace_device(container, agent_id)

        if custom or empty:
            os.makedirs(config.CUSTOM_DIR, exist_ok=True)
            _write_private(os.path.join(config.CUSTOM_DIR, "%s.json" % agent_id), json.dumps(defn, indent=2))

        if not empty:
            _wire_agent(defn)
        _mark(done=final_step)
        if empty:
            message = "Empty box \"%s\" is ready in %s — open its terminal to work inside." % (name, container)
            _log("Done: Empty box \"%s\" is ready in %s" % (name, container))
        else:
            message = "%s is boxed in %s" % (name, container)
            _log("Done: %s is boxed in %s" % (name, container))
        _set_job(
            running=False, phase="done", success=True, progress=1.0,
            message=message,
            finished=int(time.time()),
        )
    except Exception as exc:  # noqa: BLE001
        _log("ERROR: %s" % exc)
        with _job_lock:
            for step in _job["steps"]:
                if step["name"] == _job["step"]:
                    step["state"] = "failed"
        _set_job(running=False, phase="failed", success=False, message=str(exc),
                 finished=int(time.time()))


__all__ = ['_install_hermes', '_install_openclaw', '_do_install']
