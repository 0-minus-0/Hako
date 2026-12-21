"""Hako backend: config."""

import os
import shutil




PLUGIN_ID = "io.github.0-minus-0.hako"


PREFIX = os.environ.get("HAKO_PREFIX", "hako-")


PROFILE = os.environ.get("HAKO_PROFILE", "hako-agent")


IMAGE = os.environ.get("HAKO_IMAGE", "images:archlinux/cloud")


PROXY_DEVICE = "hako-ui"


WORKSPACE_DEVICE = "workspace"


DESKTOP_ACCESS_KEY = "user.hako.desktop_access"


DESKTOP_DEVICES_KEY = "user.hako.desktop_devices"


DESKTOP_DEVICE_PREFIX = "hako-desktop-"


DESKTOP_DEVICE_ROLES = ("gpu", "pulse", "wayland", "x11")


DESKTOP_DEVICE_NAMES = tuple(DESKTOP_DEVICE_PREFIX + role for role in DESKTOP_DEVICE_ROLES)


LEGACY_DESKTOP_DEVICE_NAMES = DESKTOP_DEVICE_ROLES


SETUP_MARKER = "/root/.hako/setup-done"


HOME = os.path.expanduser("~")


APPS_DIR = os.path.join(HOME, ".local/share/applications")


BIN_DIR = os.path.join(HOME, ".local/bin")


ICON_DIR = os.path.join(HOME, ".local/share/icons/hako")


STATE_DIR = os.environ.get("HAKO_STATE_DIR", os.path.join(HOME, ".local/state/hako"))


AGENTS_ROOT = os.environ.get("HAKO_AGENTS_ROOT", os.path.join(HOME, "Agents"))


CUSTOM_DIR = os.path.join(STATE_DIR, "custom")


META_DIR = os.path.join(STATE_DIR, "meta")


RUNTIME_DIR = os.path.join(STATE_DIR, "runtime")


ICONS_DIR = os.path.join(STATE_DIR, "icons")


ICON_OVERRIDE_DIR = os.path.join(ICONS_DIR, "overrides")


BASELINE_DIR = os.path.join(STATE_DIR, "baseline")


LOG = os.path.join(STATE_DIR, "install.log")


FULL_LOG = os.path.join(STATE_DIR, "install.full.log")


PROFILE_HASH_FILE = os.path.join(STATE_DIR, "profile.sha256")


ICON_VERSION_FILE = os.path.join(STATE_DIR, "icons.version")


SETTINGS_FILE = os.path.join(STATE_DIR, "settings.json")


ICON_VERSION = "4"


DEFAULT_SETTINGS = {
    "memory_mib": 4096,
    "cpu_cores": 0,        # 0 = unlimited
    "max_processes": 0,    # 0 = unlimited
    "swap": True,
    "autostart": False,
}


PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


PROFILE_TEMPLATE = os.path.join(PLUGIN_DIR, "profile", "hako-agent.yaml")


ASSETS_DIR = os.path.join(PLUGIN_DIR, "assets")


BADGE = os.path.join(ASSETS_DIR, "badge.png")


INCUS = shutil.which("incus") or "/usr/bin/incus"


PACMAN = shutil.which("pacman") or "/usr/bin/pacman"


MAGICK = shutil.which("magick") or "/usr/bin/magick"


RSVG = shutil.which("rsvg-convert") or "/usr/bin/rsvg-convert"


UPD_DB = shutil.which("update-desktop-database") or "/usr/bin/update-desktop-database"


XDG_TERM = shutil.which("xdg-terminal-exec") or "/usr/bin/xdg-terminal-exec"


OMARCHY_FILE_SELECT = shutil.which("omarchy-file-select") or "/usr/share/omarchy/bin/omarchy-file-select"


OMARCHY_BROWSER = shutil.which("omarchy-launch-browser") or ""


XDG_OPEN = shutil.which("xdg-open") or "/usr/bin/xdg-open"


SETFACL = shutil.which("setfacl") or ""
GETFACL = shutil.which("getfacl") or ""


REQUIRED_HOST_TOOLS = ["incus", "pacman", "magick", "rsvg-convert", "xdg-terminal-exec", "update-desktop-database", "setfacl", "getfacl"]


EMPTY_BOX_PACKAGES = [
    "base-devel", "git", "nodejs", "npm", "python", "python-pip",
    "yay", "openssh", "ripgrep", "wl-clipboard",
]


ICON_SOURCE_EXTS = ("png", "svg", "jpg", "jpeg", "webp")


MAX_ICON_SOURCE_BYTES = 4 * 1024 * 1024


MAX_ICON_OUTPUT_BYTES = 2 * 1024 * 1024


INFO_MAX_NAME = 60


INFO_MAX_TAGLINE = 140


INFO_MAX_DESCRIPTION = 800


INFO_MAX_COMMAND = 200


CATALOG = {
    "hermes": {
        "name": "Hermes",
        "vendor": "Nous Research",
        "tagline": "The self-improving agent that grows with you.",
        "description": "Hermes Agent in its own Arch machine: TUI chat, memory, "
                       "skills, cron and its messaging gateway. Run the setup "
                       "wizard once — keys and memory stay inside the box.",
        "type": "tui",
        "icon": os.path.join(ASSETS_DIR, "agents", "hermes.png"),
        "icon_name": "hermes-desktop",
        "widget": "hermes",
        "gateway_port": 0,
        "setup_cmd": "cd /workspace && hermes setup",
        "open_cmd": "cd /workspace && exec hermes",
        "packages": ["hermes-desktop"],
        "host_config": ".hermes",
        "host_config_check": ".hermes/config.yaml",
    },
    "openclaw": {
        "name": "OpenClaw",
        "vendor": "OpenClaw Foundation",
        "tagline": "Your AI assistant on your own hardware, in every chat app.",
        "description": "The OpenClaw gateway and Control UI in its own Arch "
                       "machine. Chat from the browser dashboard or connect "
                       "Telegram, Discord, Signal, WhatsApp and more. Published "
                       "on 127.0.0.1 only.",
        "type": "gui",
        "icon": os.path.join(ASSETS_DIR, "agents", "openclaw.png"),
        "icon_name": "openclaw",
        "widget": "openclaw",
        "gateway_port": 18789,
        "setup_cmd": "cd /workspace && openclaw onboard --flow quickstart --skip-daemon --skip-ui",
        "open_cmd": "",
        "packages": ["openclaw"],
        "host_config": ".openclaw",
        "host_config_check": ".openclaw/openclaw.json",
    },
}


class SandboxError(Exception):
    pass


__all__ = ['PLUGIN_ID', 'PREFIX', 'PROFILE', 'IMAGE', 'PROXY_DEVICE', 'WORKSPACE_DEVICE', 'DESKTOP_ACCESS_KEY', 'DESKTOP_DEVICES_KEY', 'DESKTOP_DEVICE_PREFIX', 'DESKTOP_DEVICE_ROLES', 'DESKTOP_DEVICE_NAMES', 'LEGACY_DESKTOP_DEVICE_NAMES', 'SETUP_MARKER', 'HOME', 'APPS_DIR', 'BIN_DIR', 'ICON_DIR', 'STATE_DIR', 'AGENTS_ROOT', 'CUSTOM_DIR', 'META_DIR', 'RUNTIME_DIR', 'ICONS_DIR', 'ICON_OVERRIDE_DIR', 'BASELINE_DIR', 'LOG', 'FULL_LOG', 'PROFILE_HASH_FILE', 'ICON_VERSION_FILE', 'SETTINGS_FILE', 'ICON_VERSION', 'DEFAULT_SETTINGS', 'PLUGIN_DIR', 'PROFILE_TEMPLATE', 'ASSETS_DIR', 'BADGE', 'INCUS', 'PACMAN', 'MAGICK', 'RSVG', 'UPD_DB', 'XDG_TERM', 'OMARCHY_FILE_SELECT', 'OMARCHY_BROWSER', 'XDG_OPEN', 'SETFACL', 'GETFACL', 'REQUIRED_HOST_TOOLS', 'EMPTY_BOX_PACKAGES', 'ICON_SOURCE_EXTS', 'MAX_ICON_SOURCE_BYTES', 'MAX_ICON_OUTPUT_BYTES', 'INFO_MAX_NAME', 'INFO_MAX_TAGLINE', 'INFO_MAX_DESCRIPTION', 'INFO_MAX_COMMAND', 'CATALOG']
