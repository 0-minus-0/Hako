#!/usr/bin/env python3
"""Portable checks for Hako's stdlib backend (no Incus or desktop needed)."""

import json
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import hako  # noqa: E402
from hako_core import agents as hako_agents, apps as hako_apps, common as hako_common  # noqa: E402
from hako_core import config as hako_config, containers as hako_containers  # noqa: E402
from hako_core import icons as hako_icons, launchers as hako_launchers  # noqa: E402
from hako_core import profiles as hako_profiles, rpc as hako_rpc, runtime as hako_runtime  # noqa: E402


class ValidationTests(unittest.TestCase):
    def test_packages(self):
        self.assertTrue(hako._valid_pkg("btop"))
        self.assertTrue(hako._valid_pkg("opencode-bin"))
        self.assertTrue(hako._valid_pkg("python-foo_bar"))
        self.assertFalse(hako._valid_pkg("--overwrite"))
        self.assertFalse(hako._valid_pkg("-S"))
        self.assertFalse(hako._valid_pkg("foo bar"))
        self.assertFalse(hako._valid_pkg("foo;rm"))
        self.assertFalse(hako._valid_pkg(""))

    def test_ids_and_containers(self):
        self.assertTrue(hako._valid_id("hermes"))
        self.assertTrue(hako._valid_id("custom-btop"))
        self.assertFalse(hako._valid_id("../etc"))
        self.assertFalse(hako._valid_id("Hermes"))
        self.assertTrue(hako._valid_container("hako-openclaw"))
        self.assertFalse(hako._valid_container("sandbox"))
        self.assertFalse(hako._valid_container("hako-x/../y"))
        self.assertTrue(hako._valid_snapshot("checkpoint-20261220-101500"))
        self.assertFalse(hako._valid_snapshot("../x"))

    def test_search_query(self):
        self.assertTrue(hako._valid_search("btop"))
        self.assertTrue(hako._valid_search("opencode-bin"))
        self.assertTrue(hako._valid_search("g++"))
        self.assertFalse(hako._valid_search("b"))
        self.assertFalse(hako._valid_search("foo bar"))
        self.assertFalse(hako._valid_search("x;rm"))
        self.assertFalse(hako._valid_search("../etc"))

    def test_pacman_search_parse_and_rank(self):
        sample = (
            "extra/browserify 17.0.1-1\n"
            "    browser-side require() the node way\n"
            "omarchy/chromium 159.0-1 [installed: 158.0-1]\n"
            "    A web browser built for speed,\n"
            "    simplicity, and security\n"
            "extra/firefox 161.0.1-1\n"
            "    Fast, Private & Safe Web Browser\n"
            "extra/angelfish 26.08.3-1 (kde-applications kde-network)\n"
            "    Web browser for Plasma Mobile\n"
            "extra/btop 1.4.6-1\n"
            "    A monitor of system resources\n"
        )
        results = hako._parse_pacman_search(sample, "browser", 10)
        names = [r["name"] for r in results]
        self.assertIn("chromium", names)
        self.assertIn("firefox", names)
        self.assertIn("angelfish", names)  # group suffix in header still parses
        self.assertTrue(next(r for r in results if r["name"] == "chromium")["installed"])
        self.assertTrue(next(r for r in results if r["name"] == "chromium")["description"].endswith("simplicity, and security"))
        # curated omarchy repo ranks ahead of plain description matches
        self.assertLess(names.index("chromium"), names.index("angelfish"))
        exact = hako._parse_pacman_search(sample, "btop", 5)
        self.assertEqual(exact[0]["name"], "btop")
        self.assertEqual(exact[0]["repo"], "extra")

    def test_clean_meta(self):
        dirty = "Name\nExec=/bin/sh\t\x07evil"
        clean = hako._clean_meta(dirty)
        self.assertNotIn("\n", clean)
        self.assertNotIn("\t", clean)
        self.assertNotIn("\x07", clean)

    def test_desktop_parser_only_reads_desktop_entry(self):
        text = (
            "[Desktop Entry]\nName=Good\nExec=/usr/bin/good %U\nTerminal=false\n"
            "URL=https://example.com/app\n"
            "[Desktop Action evil]\nName=Evil\nExec=/bin/evil\n"
        )
        meta = hako._parse_desktop_meta(text)
        self.assertEqual(meta["Name"], "Good")
        self.assertEqual(meta["Exec"], "/usr/bin/good %U")
        self.assertEqual(meta["URL"], "https://example.com/app")
        self.assertEqual(hako._clean_exec_line(meta["Exec"]), "/usr/bin/good")

    def test_clean_exec_line(self):
        self.assertEqual(hako._clean_exec_line("env A=1 /usr/bin/app %F"), "env A=1 /usr/bin/app")
        self.assertEqual(hako._clean_exec_line("/usr/bin/app --x 100%% %U"), "/usr/bin/app --x 100%")

    def test_desktop_entry_scoring_prefers_real_app(self):
        real = {"Name": "Demo", "Exec": "env FOO=1 /usr/bin/demo %U", "Terminal": "false", "Type": "Application"}
        helper = {"Name": "Demo Helper", "Exec": "/usr/bin/demo-helper", "NoDisplay": "true"}
        self.assertEqual(hako._exec_program_name(real["Exec"]), "demo")
        self.assertLess(
            hako._desktop_entry_score("demo", "/usr/share/applications/demo.desktop", real),
            hako._desktop_entry_score("demo", "/usr/share/applications/demo-helper.desktop", helper),
        )
        self.assertEqual(hako._package_stems("demo-bin")[:2], ["demo-bin", "demo"])


class BoxInfoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = (hako_config.META_DIR, hako_config.CUSTOM_DIR)
        hako_config.META_DIR = os.path.join(self.tmp.name, "meta")
        hako_config.CUSTOM_DIR = os.path.join(self.tmp.name, "custom")
        os.makedirs(hako_config.META_DIR)
        os.makedirs(hako_config.CUSTOM_DIR)

    def tearDown(self):
        hako_config.META_DIR, hako_config.CUSTOM_DIR = self._saved
        self.tmp.cleanup()

    def test_info_field_validation(self):
        self.assertEqual(hako._clean_info_single("  Hi\nthere ", "Name", 60), "Hi there")
        self.assertEqual(hako._clean_info_multiline("Line 1\r\nLine 2\x07", "Notes", 800), "Line 1\nLine 2")
        with self.assertRaises(hako.SandboxError):
            hako._clean_info_single("", "Name", 60, required=True)
        with self.assertRaises(hako.SandboxError):
            hako._clean_info_single("x" * 61, "Name", 60)
        with self.assertRaises(hako.SandboxError):
            hako._clean_info_multiline("x" * 801, "Notes", 800)

    def test_builtin_override_roundtrip_and_reset(self):
        base = dict(hako.CATALOG["hermes"])
        with mock.patch.object(hako_agents, "_wire_agent") as wire:
            updated = hako._update_box("hermes", {
                "name": "My Hermes", "tagline": "My tagline", "description": "Line 1\nLine 2",
            })
        wire.assert_called_once()
        self.assertEqual(updated["name"], "My Hermes")
        self.assertEqual(hako._get_def("hermes")["tagline"], "My tagline")
        self.assertEqual(hako._get_def("hermes")["description"], "Line 1\nLine 2")
        self.assertTrue(os.path.exists(os.path.join(hako_config.META_DIR, "hermes.json")))
        with mock.patch.object(hako_agents, "_wire_agent"):
            hako._update_box("hermes", {
                "name": base["name"], "tagline": base["tagline"], "description": base["description"],
            })
        self.assertFalse(os.path.exists(os.path.join(hako_config.META_DIR, "hermes.json")))
        self.assertEqual(hako._get_def("hermes")["name"], "Hermes")

    def test_custom_app_info_and_launch_command_update(self):
        path = os.path.join(hako_config.CUSTOM_DIR, "custom-demo.json")
        defn = {
            "id": "custom-demo", "name": "demo", "tagline": "Boxed package · demo",
            "description": "Demo", "type": "gui", "package": "demo", "command": "demo",
            "builtin": False, "container": "hako-custom-demo",
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(defn, fh)
        with mock.patch.object(hako_agents, "_command_valid", return_value=True) as valid, \
             mock.patch.object(hako_agents, "_wire_agent") as wire:
            updated = hako._update_box("custom-demo", {
                "name": "Demo App", "tagline": "New tag", "description": "New notes",
                "command": "demo --safe-flag",
            })
        valid.assert_called_once_with("hako-custom-demo", "demo --safe-flag")
        wire.assert_called_once()
        self.assertEqual(updated["name"], "Demo App")
        self.assertEqual(updated["command"], "demo --safe-flag")
        saved = hako._read_json(path, {})
        self.assertEqual(saved["name"], "Demo App")
        self.assertEqual(saved["command"], "demo --safe-flag")
        with mock.patch.object(hako_agents, "_command_valid", return_value=False):
            with self.assertRaises(hako.SandboxError):
                hako._update_box("custom-demo", {"name": "Broken", "command": "missing"})
        self.assertEqual(hako._read_json(path, {})["name"], "Demo App")

    def test_builtin_rejects_launch_command_edit(self):
        with self.assertRaises(hako.SandboxError):
            hako._update_box("hermes", {"name": "Hermes", "command": "evil"})


class BoxEditTransactionTests(unittest.TestCase):
    PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.patch = mock.patch.multiple(
            hako_config,
            STATE_DIR=os.path.join(base, "state"),
            CUSTOM_DIR=os.path.join(base, "state", "custom"),
            META_DIR=os.path.join(base, "state", "meta"),
            RUNTIME_DIR=os.path.join(base, "state", "runtime"),
            ICONS_DIR=os.path.join(base, "state", "icons"),
            ICON_OVERRIDE_DIR=os.path.join(base, "state", "icons", "overrides"),
            BASELINE_DIR=os.path.join(base, "state", "baseline"),
            AGENTS_ROOT=os.path.join(base, "Agents"),
            ICON_DIR=os.path.join(base, "icons"),
            APPS_DIR=os.path.join(base, "applications"),
            BIN_DIR=os.path.join(base, "bin"),
        )
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_icon_and_metadata_save_and_reset_together(self):
        with mock.patch.object(hako_agents, "_load_icon_source", return_value=("png", self.PNG)), \
             mock.patch.object(hako_agents, "_convert_icon_bytes_to_png", return_value=self.PNG), \
             mock.patch.object(hako_agents, "_wire_agent") as wire:
            updated = hako._update_box("hermes", {
                "name": "My Hermes", "tagline": "Tag", "description": "Notes",
                "icon_action": "file", "icon_path": "/tmp/icon.png",
            })
        wire.assert_called_once()
        self.assertEqual(updated["name"], "My Hermes")
        self.assertEqual(updated["tagline"], "Tag")
        self.assertEqual(updated["description"], "Notes")
        self.assertTrue(updated["custom_icon"])
        self.assertEqual(len(hako._override_icon_files("hermes")), 1)
        self.assertEqual(hako._get_def("hermes")["name"], "My Hermes")
        with mock.patch.object(hako_agents, "_wire_agent") as wire:
            reset = hako._update_box("hermes", {
                "name": "My Hermes", "tagline": "Tag", "description": "Notes",
                "icon_action": "reset",
            })
        self.assertTrue(reset["custom_icon"] is False)
        self.assertEqual(hako._override_icon_files("hermes"), [])
        self.assertEqual(reset["icon"], hako._get_def("hermes")["icon"])

    def test_wire_agent_syncs_runtime_metadata_after_edit(self):
        os.makedirs(hako_config.CUSTOM_DIR, exist_ok=True)
        path = os.path.join(hako_config.CUSTOM_DIR, "custom-demo.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({
                "id": "custom-demo", "name": "demo", "tagline": "Boxed package · demo",
                "description": "Demo", "type": "gui", "package": "demo", "command": "demo",
                "builtin": False, "container": "hako-custom-demo",
            }, fh)
        hako._runtime_set("custom-demo", command="demo", type="gui", name="demo", tagline="old", icon="keep")
        with mock.patch.object(hako_agents, "_command_valid", return_value=True), \
             mock.patch.object(hako_launchers, "_badge_icon", side_effect=lambda src, dest: dest), \
             mock.patch.object(hako_launchers, "_refresh_desktop_db"), \
             mock.patch.object(hako_launchers, "_log"):
            hako._update_box("custom-demo", {
                "name": "Demo Two", "tagline": "New tag", "description": "New notes",
                "command": "demo --new",
            })
        data = hako._read_json(os.path.join(hako_config.RUNTIME_DIR, "custom-demo.json"), {})
        self.assertEqual(data["name"], "Demo Two")
        self.assertEqual(data["tagline"], "New tag")
        self.assertEqual(data["command"], "demo --new")
        self.assertEqual(data["type"], "gui")
        self.assertEqual(data["icon"], os.path.join(hako_config.ICON_DIR, "custom-demo.png"))

    def test_migrate_runtime_metadata_repairs_stale_cache(self):
        os.makedirs(hako_config.CUSTOM_DIR, exist_ok=True)
        path = os.path.join(hako_config.CUSTOM_DIR, "custom-zed.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({
                "id": "custom-zed", "name": "Zed", "tagline": "A high-performance, multiplayer code editor.",
                "description": "Zed", "type": "gui", "package": "zed",
                "command": "env ZED_ALLOW_ROOT=true zeditor --new",
                "builtin": False, "container": "hako-custom-zed",
            }, fh)
        hako._runtime_set("custom-zed", command="env ZED_ALLOW_ROOT=true zeditor",
                          type="gui", name="Zed", tagline="old")
        self.assertTrue(hako_launchers._migrate_runtime_metadata())
        self.assertFalse(hako_launchers._migrate_runtime_metadata())
        data = hako._read_json(os.path.join(hako_config.RUNTIME_DIR, "custom-zed.json"), {})
        self.assertEqual(data["command"], "env ZED_ALLOW_ROOT=true zeditor --new")
        self.assertEqual(data["tagline"], "A high-performance, multiplayer code editor.")

    def test_meta_and_icon_rollback_when_launcher_write_fails(self):
        with mock.patch.object(hako_agents, "_load_icon_source", return_value=("png", self.PNG)), \
             mock.patch.object(hako_agents, "_convert_icon_bytes_to_png", return_value=self.PNG), \
             mock.patch.object(hako_agents, "_wire_agent"):
            hako._update_box("hermes", {
                "name": "First", "tagline": "Tag", "description": "Notes",
                "icon_action": "file", "icon_path": "/tmp/icon.png",
            })
        icons_before = list(hako._override_icon_files("hermes"))
        with mock.patch.object(hako_agents, "_wire_agent", side_effect=hako.SandboxError("launcher failed")):
            with self.assertRaises(hako.SandboxError):
                hako._update_box("hermes", {
                    "name": "Second", "tagline": "Changed", "description": "Changed",
                    "icon_action": "reset",
                })
        self.assertEqual(hako._get_def("hermes")["name"], "First")
        self.assertEqual(hako._get_def("hermes")["tagline"], "Tag")
        self.assertEqual(sorted(hako._override_icon_files("hermes")), sorted(icons_before))


class GuiAppTests(unittest.TestCase):
    def test_resolve_package_command_prefers_real_desktop_entry(self):
        desktops = {
            "/usr/share/applications/demo-helper.desktop": (
                "[Desktop Entry]\nName=Demo Helper\nExec=/usr/bin/demo-helper\nNoDisplay=true\n"
            ),
            "/usr/share/applications/demo.desktop": (
                "[Desktop Entry]\nName=Demo\nExec=/usr/bin/demo %U\nTerminal=false\n"
                "StartupWMClass=Demo\nPath=/opt/demo\n"
            ),
        }

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            if args[0] == "exec" and "pacman -Qlq" in args[-1]:
                files = list(desktops) + ["/usr/bin/demo", "/usr/bin/demo-helper"]
                return 0, "\n".join(files) + "\n", ""
            if args[0] == "exec" and args[-2] == "cat":
                return 0, desktops.get(args[-1], ""), ""
            raise AssertionError("unexpected incus call: %r" % (args,))

        with mock.patch.object(hako_apps, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_apps, "_command_valid", return_value=True):
            command, app_type, meta = hako._resolve_package_command("hako-custom-demo", "demo")
        self.assertEqual(command, "/usr/bin/demo")
        self.assertEqual(app_type, "gui")
        self.assertEqual(meta.get("_desktop_stem"), "demo")
        self.assertEqual(meta.get("StartupWMClass"), "Demo")
        self.assertEqual(meta.get("Path"), "/opt/demo")

    def test_open_gui_uses_safe_workdir_and_logs(self):
        with mock.patch.object(hako_runtime, "_container_root", return_value=(0, "", "")) as root:
            hako._open_gui("hako-demo", "demo --flag", "/opt/demo")
        inner = root.call_args.args[1]
        self.assertIn("cd /opt/demo", inner)
        self.assertIn("/root/.hako/gui.log", inner)
        self.assertIn("setsid nohup demo --flag", inner)
        self.assertEqual(hako._safe_workdir("../../etc", "/workspace"), "/workspace")
        self.assertEqual(hako._safe_workdir("/opt/demo", "/workspace"), "/opt/demo")
        self.assertEqual(hako._safe_workdir("relative", "/workspace"), "/workspace")

    def test_open_gui_normalizes_leading_env_assignments(self):
        with mock.patch.object(hako_runtime, "_container_root", return_value=(0, "", "")) as root:
            hako._open_gui("hako-custom-zed", "ZED_ALLOW_ROOT=true zeditor --new")
        self.assertIn("setsid nohup env ZED_ALLOW_ROOT=true zeditor --new", root.call_args.args[1])


class GuiRootCompatTests(unittest.TestCase):
    def test_command_valid_checks_executable_after_env_prefix(self):
        seen = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            seen.append(args)
            return 0, "ok\n", ""

        with mock.patch.object(hako_apps, "_incus", side_effect=fake_incus):
            self.assertTrue(hako._command_valid("hako-demo", "env ZED_ALLOW_ROOT=true zeditor --new"))
            self.assertTrue(hako._command_valid("hako-demo", "ZED_ALLOW_ROOT=true /usr/bin/demo"))
            self.assertFalse(hako._command_valid("hako-demo", "env ZED_ALLOW_ROOT=true"))
        self.assertIn("command -v zeditor", seen[0][-1])
        self.assertIn("test -x /usr/bin/demo", seen[1][-1])

    def test_apply_root_gui_env_is_idempotent(self):
        self.assertEqual(hako._apply_root_gui_env("zeditor"), "env ZED_ALLOW_ROOT=true zeditor")
        self.assertEqual(hako._apply_root_gui_env("/usr/bin/zeditor --new"),
                         "env ZED_ALLOW_ROOT=true /usr/bin/zeditor --new")
        self.assertEqual(hako._apply_root_gui_env("env ZED_ALLOW_ROOT=true zeditor"),
                         "env ZED_ALLOW_ROOT=true zeditor")
        self.assertEqual(hako._apply_root_gui_env("demo"), "demo")

    def test_resolve_package_command_adds_zed_root_env(self):
        desktops = {
            "/usr/share/applications/dev.zed.Zed.desktop": (
                "[Desktop Entry]\nName=Zed\nExec=zeditor %U\nTerminal=false\n"
            ),
        }

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            if args[0] == "exec" and "pacman -Qlq" in args[-1]:
                return 0, "\n".join(list(desktops) + ["/usr/bin/zeditor"]) + "\n", ""
            if args[0] == "exec" and args[-2] == "cat":
                return 0, desktops.get(args[-1], ""), ""
            raise AssertionError("unexpected incus call: %r" % (args,))

        with mock.patch.object(hako_apps, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_apps, "_command_valid", return_value=True):
            command, app_type, _meta = hako._resolve_package_command("hako-custom-zed", "zed")
        self.assertEqual(command, "env ZED_ALLOW_ROOT=true zeditor")
        self.assertEqual(app_type, "gui")

    def test_migrate_root_gui_commands_updates_existing_boxes(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom = os.path.join(tmp, "custom")
            runtime = os.path.join(tmp, "runtime")
            os.makedirs(custom)
            os.makedirs(runtime)
            path = os.path.join(custom, "custom-zed.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({
                    "id": "custom-zed", "name": "Zed", "type": "gui",
                    "package": "zed", "command": "zeditor", "builtin": False,
                    "container": "hako-custom-zed",
                }, fh)
            with mock.patch.object(hako_config, "CUSTOM_DIR", custom), \
                 mock.patch.object(hako_config, "RUNTIME_DIR", runtime):
                self.assertTrue(hako._migrate_root_gui_commands())
                self.assertFalse(hako._migrate_root_gui_commands())
            with open(path, encoding="utf-8") as fh:
                saved = json.load(fh)
            self.assertEqual(saved["command"], "env ZED_ALLOW_ROOT=true zeditor")
            with open(os.path.join(runtime, "custom-zed.json"), encoding="utf-8") as fh:
                runtime_data = json.load(fh)
            self.assertEqual(runtime_data["command"], "env ZED_ALLOW_ROOT=true zeditor")

    def test_update_info_adds_zed_root_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom = os.path.join(tmp, "custom")
            os.makedirs(custom)
            path = os.path.join(custom, "custom-zed.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({
                    "id": "custom-zed", "name": "Zed", "type": "gui",
                    "package": "zed", "command": "zeditor", "builtin": False,
                    "container": "hako-custom-zed",
                }, fh)
            with mock.patch.object(hako_config, "CUSTOM_DIR", custom), \
                 mock.patch.object(hako_config, "RUNTIME_DIR", os.path.join(tmp, "runtime")), \
                 mock.patch.object(hako_agents, "_command_valid", return_value=True) as valid, \
                 mock.patch.object(hako_agents, "_wire_agent"):
                updated = hako._update_box("custom-zed", {"command": "zeditor --new"})
            valid.assert_called_once_with(
                "hako-custom-zed", "env ZED_ALLOW_ROOT=true zeditor --new")
            self.assertEqual(updated["command"], "env ZED_ALLOW_ROOT=true zeditor --new")


class ProfileTests(unittest.TestCase):
    def test_render_profile_replaces_every_placeholder(self):
        with mock.patch.object(hako_profiles, "_load_settings", return_value=dict(hako.DEFAULT_SETTINGS)):
            rendered = hako._render_profile()
        for token in ("__UID__", "__GID__", "__RUNTIME_DIR__", "__WAYLAND_DISPLAY__", "__X11_SOCKET__",
                      "__LIMITS_MEMORY__", "__LIMITS_SWAP__", "__LIMITS_EXTRA__", "__BOOT_AUTOSTART__"):
            self.assertNotIn(token, rendered)
        self.assertIn("stable-mirror.omarchy.org", rendered)
        self.assertIn("omarchy-keyring", rendered)
        self.assertIn("yay", rendered)
        self.assertIn("limits.memory: 4GiB", rendered)
        self.assertIn('limits.memory.swap: "true"', rendered)
        self.assertIn('boot.autostart: "false"', rendered)
        self.assertIn("This is a Hako box", rendered)
        self.assertIn("/root/workspace links to it", rendered)
        # The profile must not introduce privileged user rules of its own.
        self.assertNotIn("passwordless", rendered.lower())
        self.assertNotIn("NOPASS" + "WD", rendered.upper())

    def test_render_profile_includes_resource_limits(self):
        settings = {
            "memory_mib": 3072, "cpu_cores": 2, "max_processes": 2048,
            "swap": False, "autostart": True,
        }
        with mock.patch.object(hako_profiles, "_load_settings", return_value=settings):
            rendered = hako._render_profile()
        self.assertIn("limits.memory: 3GiB", rendered)
        self.assertIn('limits.memory.swap: "false"', rendered)
        self.assertIn('limits.cpu: "2"', rendered)
        self.assertIn('limits.processes: "2048"', rendered)
        self.assertIn('boot.autostart: "true"', rendered)
        self.assertNotIn("limits.cpu:", rendered.replace('limits.cpu: "2"', ""))
        self.assertNotIn("limits.processes:", rendered.replace('limits.processes: "2048"', ""))

    def test_render_profile_omits_optional_limits(self):
        settings = {
            "memory_mib": 6144, "cpu_cores": 0, "max_processes": 0,
            "swap": True, "autostart": False,
        }
        with mock.patch.object(hako_profiles, "_load_settings", return_value=settings):
            rendered = hako._render_profile()
        self.assertIn("limits.memory: 6GiB", rendered)
        self.assertNotIn("limits.cpu:", rendered)
        self.assertNotIn("limits.processes:", rendered)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = hako_config.AGENTS_ROOT
        self._saved_setfacl = hako_config.SETFACL
        self._saved_getfacl = hako_config.GETFACL
        hako_config.AGENTS_ROOT = os.path.join(self.tmp.name, "Agents")
        hako_config.SETFACL = "/usr/bin/setfacl"
        hako_config.GETFACL = "/usr/bin/getfacl"
        os.makedirs(hako_config.AGENTS_ROOT, mode=0o700)

    def tearDown(self):
        hako_config.AGENTS_ROOT = self._saved
        hako_config.SETFACL = self._saved_setfacl
        hako_config.GETFACL = self._saved_getfacl
        self.tmp.cleanup()

    def _getfacl_text(self, root_uid=1000000, extra_access="", extra_default=""):
        uid = os.getuid()
        if root_uid is None:
            return ("# file: x\nuser::rwx\ngroup::---\nother::---\n"
                    + extra_access + extra_default)
        return (
            "# file: x\n"
            "user::rwx\n"
            "user:%d:rwx\n"
            "user:%d:rwx\n"
            "%s"
            "group::---\n"
            "mask::rwx\n"
            "other::---\n"
            "default:user::rw-\n"
            "default:user:%d:rw-\n"
            "default:user:%d:rw-\n"
            "%s"
            "default:group::---\n"
            "default:mask::rw-\n"
            "default:other::---\n"
        ) % (uid, root_uid, extra_access, uid, root_uid, extra_default)

    def test_containers_map_keeps_devices(self):
        row = {
            "name": "hako-demo", "status": "Running", "profiles": ["default", "hako-agent"],
            "config": {}, "expanded_config": {},
            "devices": {"workspace": {"type": "disk", "path": "/workspace", "source": "/tmp/demo"}},
            "expanded_devices": {
                "workspace": {"type": "disk", "path": "/workspace", "source": "/tmp/demo"},
                "eth0": {"type": "nic"},
            },
        }
        with mock.patch.object(hako_containers, "_incus", return_value=(0, json.dumps([row]), "")):
            state = hako_containers._containers_map()
        self.assertEqual(state["hako-demo"]["devices"]["workspace"]["source"], "/tmp/demo")
        self.assertEqual(state["hako-demo"]["expanded_devices"]["eth0"]["type"], "nic")

    def test_workspace_device_added_when_missing(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "running", "devices": {},
        }), mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace") as prepare:
            got = hako_containers._ensure_workspace_device("hako-demo", "demo")
        self.assertEqual(got, path)
        self.assertTrue(os.path.isdir(path))
        self.assertIn(
            ["config", "device", "add", "hako-demo", "workspace", "disk",
             "source=" + path, "path=/workspace"],
            calls,
        )
        prepare.assert_called_once_with("hako-demo", path)

    def test_workspace_device_repaired_when_path_or_source_differs(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        wrong_devices = (
            {"type": "disk", "path": "/old", "source": path},
            {"type": "disk", "path": "/workspace", "source": "/tmp/other"},
            {"type": "proxy", "path": "/workspace", "source": path},
        )
        for wrong in wrong_devices:
            calls = []
            states = [
                {"exists": True, "status": "running", "devices": {"workspace": wrong}},
                {"exists": True, "status": "stopped", "devices": {"workspace": wrong}},
                {"exists": True, "status": "stopped", "devices": {}},
                {"exists": True, "status": "stopped", "devices": {}},
            ]

            def fake_incus(args, timeout=120, input_text=None, binary=False):
                calls.append(args)
                return 0, "", ""

            with self.subTest(wrong=wrong), \
                 mock.patch.object(hako_containers, "_container_state", side_effect=states), \
                 mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
                 mock.patch.object(hako_containers, "_prepare_workspace"):
                hako_containers._ensure_workspace_device("hako-demo", "demo")
            self.assertEqual(calls, [
                ["stop", "hako-demo"],
                ["config", "device", "remove", "hako-demo", "workspace"],
                ["start", "hako-demo"],
                ["config", "device", "add", "hako-demo", "workspace", "disk",
                 "source=" + path, "path=/workspace"],
            ])

    def test_workspace_device_matches_without_changes(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        device = {"type": "disk", "path": "/workspace", "source": path}
        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "running", "devices": {"workspace": device},
        }), mock.patch.object(hako_containers, "_incus", side_effect=AssertionError("unexpected incus call")), \
             mock.patch.object(hako_containers, "_prepare_workspace") as prepare:
            got = hako_containers._ensure_workspace_device("hako-demo", "demo")
        self.assertEqual(got, path)
        prepare.assert_called_once_with("hako-demo", path)

    def test_workspace_link_is_safe_and_idempotent(self):
        outputs = {
            "present\n": "present",
            "created\n": "created",
            "blocked\n": "blocked",
            "other\n": "other",
            "unexpected\n": "error",
        }
        for output, expected in outputs.items():
            with self.subTest(output=output), \
                 mock.patch.object(hako_containers, "_incus", return_value=(0, output, "")) as incus:
                got = hako_containers._ensure_workspace_link("hako-demo")
            self.assertEqual(got, expected)
            args = incus.call_args.args[0]
            self.assertEqual(args[:4], ["exec", "hako-demo", "--", "sh"])
            script = args[-1]
            self.assertIn("ln -s /workspace /root/workspace", script)
            self.assertLess(script.index("-L /root/workspace"), script.index("-e /root/workspace"))
            self.assertNotIn("rm ", script)
        with mock.patch.object(hako_containers, "_incus", return_value=(1, "", "failed")):
            self.assertEqual(hako_containers._ensure_workspace_link("hako-demo"), "error")
        with mock.patch.object(hako_containers, "_incus", side_effect=hako.SandboxError("no exec")):
            self.assertEqual(hako_containers._ensure_workspace_link("hako-demo"), "error")

    def test_ensure_box_workspace_reconciles_device_then_link(self):
        defn = {"id": "demo", "container": "hako-demo"}
        with mock.patch.object(hako_containers, "_ensure_workspace_device", return_value="/host/ws") as device, \
             mock.patch.object(hako_containers, "_ensure_workspace_link", return_value="created") as link:
            got = hako_containers._ensure_box_workspace(defn)
        self.assertEqual(got, {"path": "/host/ws", "link": "created"})
        device.assert_called_once_with("hako-demo", "demo")
        link.assert_called_once_with("hako-demo")

    def test_ensure_box_started_creates_host_dir_then_reconciles(self):
        defn = {"id": "demo", "container": "hako-demo"}
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        events = []

        def fake_started(container):
            events.append(("start", container, os.path.isdir(path)))

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "stopped",
        }), mock.patch.object(hako_containers, "_ensure_started", side_effect=fake_started), \
             mock.patch.object(hako_containers, "_ensure_box_workspace",
                               side_effect=lambda d: events.append(("workspace", d["id"]))):
            got = hako_containers._ensure_box_started(defn)
        self.assertEqual(got, "hako-demo")
        self.assertEqual(events, [("start", "hako-demo", True), ("workspace", "demo")])

    def test_ensure_box_started_rejects_missing_box(self):
        defn = {"id": "demo", "container": "hako-demo"}
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        with mock.patch.object(hako_containers, "_container_state", return_value={"exists": False}):
            with self.assertRaises(hako.SandboxError):
                hako_containers._ensure_box_started(defn)
        self.assertFalse(os.path.exists(path))

    def test_prepare_workspace_hardens_legacy_when_container_map_unavailable(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "ws-defer")
        os.makedirs(path)
        os.chmod(path, 0o750)
        calls = []

        def fake_run(args, timeout=120):
            calls.append(args)
            if args[0] == "/usr/bin/getfacl":
                return 0, self._getfacl_text(root_uid=None), ""
            return 0, "", ""

        with mock.patch.object(hako_config, "SETFACL", "/usr/bin/setfacl"), \
             mock.patch.object(hako_config, "GETFACL", "/usr/bin/getfacl"), \
             mock.patch.object(hako_containers, "_container_root_host_uid", return_value=None), \
             mock.patch.object(hako_containers, "_run", side_effect=fake_run):
            got = hako_containers._prepare_workspace("hako-demo", path)
        self.assertEqual(got, path)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0][:2], ["/usr/bin/setfacl", "--set=u::rwx,g::---,o::---"])
        self.assertEqual(calls[1][:3], ["/usr/bin/setfacl", "-d", "-b"])
        self.assertEqual(calls[2][:2], ["/usr/bin/getfacl", "-n"])
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_prepare_workspace_replaces_and_verifies_scoped_acls_when_running(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "ws-acl")
        os.makedirs(path)
        calls = []

        def fake_run(args, timeout=120):
            calls.append(args)
            if args[0] == "/usr/bin/getfacl":
                return 0, self._getfacl_text(root_uid=1000000), ""
            return 0, "", ""

        with mock.patch.object(hako_config, "SETFACL", "/usr/bin/setfacl"), \
             mock.patch.object(hako_config, "GETFACL", "/usr/bin/getfacl"), \
             mock.patch.object(hako_containers, "_container_root_host_uid", return_value=1000000), \
             mock.patch.object(hako_containers, "_run", side_effect=fake_run):
            hako_containers._prepare_workspace("hako-demo", path)
        self.assertEqual(len(calls), 3)
        first, second, third = calls
        self.assertEqual(first[:2], ["/usr/bin/setfacl", "--set=" + first[1][len("--set="):]])
        self.assertTrue(first[1].startswith("--set="))
        self.assertIn("u:%d:rwx" % os.getuid(), first[1])
        self.assertIn("u:1000000:rwx", first[1])
        self.assertIn("g::---", first[1])
        self.assertIn("o::---", first[1])
        self.assertEqual(second[:2], ["/usr/bin/setfacl", "-d"])
        self.assertTrue(second[2].startswith("--set="))
        self.assertIn("g::---", second[2])
        self.assertIn("o::---", second[2])
        self.assertEqual(third[:2], ["/usr/bin/getfacl", "-n"])
        self.assertEqual(third[-1], path)

    def test_prepare_workspace_rejects_unexpected_effective_acl_grants(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "ws-legacy")
        os.makedirs(path)
        cases = (
            (1000000, "user:1234:rwx\n", ""),
            (None, "", "default:user:1234:rw-\n"),
        )
        for root_uid, extra_access, extra_default in cases:
            def fake_run(args, timeout=120, *_, ru=root_uid, ea=extra_access, ed=extra_default):
                if args[0] == "/usr/bin/getfacl":
                    return 0, self._getfacl_text(ru, ea, ed), ""
                return 0, "", ""
            with self.subTest(root_uid=root_uid), \
                 mock.patch.object(hako_config, "SETFACL", "/usr/bin/setfacl"), \
                 mock.patch.object(hako_config, "GETFACL", "/usr/bin/getfacl"), \
                 mock.patch.object(hako_containers, "_container_root_host_uid", return_value=root_uid), \
                 mock.patch.object(hako_containers, "_run", side_effect=fake_run):
                with self.assertRaises(hako.SandboxError):
                    hako_containers._prepare_workspace("hako-demo", path)

    def test_workspace_dir_is_created_private_and_verified(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "fresh")
        got = hako_containers._verified_workspace_dir(path, "fresh")
        self.assertEqual(got, path)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_workspace_rejects_symlink_folder_and_outside_paths(self):
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside)
        link = os.path.join(hako_config.AGENTS_ROOT, "linked")
        os.symlink(outside, link)
        nested = os.path.join(hako_config.AGENTS_ROOT, "sub", "nested")
        with mock.patch.object(hako_containers, "_run") as run:
            for bad in (link, outside, nested):
                with self.subTest(path=bad):
                    with self.assertRaises(hako.SandboxError):
                        hako_containers._prepare_workspace("hako-demo", bad)
        run.assert_not_called()

    def test_workspace_rejects_symlinked_agents_root(self):
        real = os.path.join(self.tmp.name, "real-agents")
        os.makedirs(real)
        link = os.path.join(self.tmp.name, "linked-agents")
        os.symlink(real, link)
        with mock.patch.object(hako_config, "AGENTS_ROOT", link):
            with self.assertRaises(hako.SandboxError):
                hako_containers._verified_workspace_dir(os.path.join(link, "demo"), "demo")

    def test_prepare_workspace_fails_closed_without_acl_tools(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "no-acl")
        os.makedirs(path, mode=0o700)
        for attr in ("SETFACL", "GETFACL"):
            with self.subTest(attr=attr), \
                 mock.patch.object(hako_config, attr, ""), \
                 mock.patch.object(hako_containers, "_container_root_host_uid", return_value=1000000), \
                 mock.patch.object(hako_containers, "_run") as run:
                with self.assertRaises(hako.SandboxError):
                    hako_containers._prepare_workspace("hako-demo", path)
            run.assert_not_called()
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_prepare_workspace_fails_closed_on_setfacl_error(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "acl-fail")
        os.makedirs(path, mode=0o700)
        with mock.patch.object(hako_config, "SETFACL", "/usr/bin/setfacl"), \
             mock.patch.object(hako_config, "GETFACL", "/usr/bin/getfacl"), \
             mock.patch.object(hako_containers, "_container_root_host_uid", return_value=1000000), \
             mock.patch.object(hako_containers, "_run", return_value=(1, "", "Operation not permitted")):
            with self.assertRaises(hako.SandboxError):
                hako_containers._prepare_workspace("hako-demo", path)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_prepare_workspace_rejects_privileged_root_mapping(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "bad-map")
        os.makedirs(path, mode=0o700)
        for mapped in (0, os.getuid()):
            with self.subTest(mapped=mapped), \
                 mock.patch.object(hako_containers, "_container_root_host_uid", return_value=mapped), \
                 mock.patch.object(hako_containers, "_run") as run:
                with self.assertRaises(hako.SandboxError):
                    hako_containers._prepare_workspace("hako-demo", path)
            run.assert_not_called()

    def test_workspace_device_not_mounted_when_acl_missing_or_fails(self):
        for setup in ("missing", "fails"):
            with self.subTest(setup=setup):
                path = os.path.join(hako_config.AGENTS_ROOT, "nomount-" + setup)
                setfacl = "" if setup == "missing" else "/usr/bin/setfacl"
                states = [
                    {"exists": True, "status": "running", "devices": {}},
                    {"exists": True, "status": "running", "devices": {}},
                    {"exists": True, "status": "stopped", "devices": {}},
                ]
                with mock.patch.object(hako_config, "SETFACL", setfacl), \
                     mock.patch.object(hako_config, "GETFACL", "/usr/bin/getfacl"), \
                     mock.patch.object(hako_containers, "_container_state", side_effect=states), \
                     mock.patch.object(hako_containers, "_incus", return_value=(0, "", "")) as incus, \
                     mock.patch.object(hako_containers, "_container_root_host_uid", return_value=1000000), \
                     mock.patch.object(hako_containers, "_run", return_value=(1, "", "denied")):
                    with self.assertRaises(hako.SandboxError) as raised:
                        hako_containers._ensure_workspace_device("hako-demo", "demo-" + setup)
                calls = [call.args[0] for call in incus.call_args_list]
                self.assertEqual(calls, [["stop", "hako-demo"]])
                self.assertIn("acl package" if setup == "missing" else "could not replace workspace access ACLs",
                              str(raised.exception))
                self.assertFalse(any("exec" in call for call in calls))
                self.assertFalse(any("device" in call for call in calls))
                if os.path.exists(path):
                    self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_workspace_device_detached_when_existing_acl_cannot_be_verified(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "detach")
        device = {"type": "disk", "path": "/workspace", "source": path}
        calls = []
        states = [
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=hako.SandboxError("bad acl")):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "detach")
        self.assertIn("bad acl", str(raised.exception))
        self.assertEqual(calls, [
            ["stop", "hako-demo"],
            ["config", "device", "remove", "hako-demo", "workspace"],
        ])

    def test_workspace_device_remove_is_verified_and_failure_stops_running_box(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "detach-unverified")
        device = {"type": "disk", "path": "/workspace", "source": path}
        calls = []
        states = [
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
        ]

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=hako.SandboxError("bad acl")):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "detach-unverified")
        self.assertIn("bad acl", str(raised.exception))
        self.assertIn("still attached to hako-demo after removal", str(raised.exception))
        self.assertEqual(calls, [
            ["stop", "hako-demo"],
            ["config", "device", "remove", "hako-demo", "workspace"],
        ])

    def test_workspace_detach_requires_stopped_host_state_and_verified_removal(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "mount-check")
        device = {"type": "disk", "path": "/workspace", "source": path}

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "running", "devices": {"workspace": device},
        }), mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._detach_workspace_device("hako-demo")
        self.assertIn("must be stopped", str(raised.exception))
        incus.assert_not_called()

        states = [
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
        ]
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._detach_workspace_device("hako-demo")
        self.assertIn("still attached to hako-demo after removal", str(raised.exception))
        self.assertEqual(calls, [["config", "device", "remove", "hako-demo", "workspace"]])

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "stopped", "devices": {"workspace": device},
        }), mock.patch.object(hako_containers, "_incus",
                               return_value=(1, "", "device busy")) as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._detach_workspace_device("hako-demo")
        self.assertIn("failed to detach workspace device", str(raised.exception))
        self.assertEqual(incus.call_args.args[0],
                         ["config", "device", "remove", "hako-demo", "workspace"])

        states = [
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "running", "devices": {}},
        ]
        calls = []
        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._detach_workspace_device("hako-demo")
        self.assertIn("was not confirmed stopped", str(raised.exception))
        self.assertEqual(calls, [["config", "device", "remove", "hako-demo", "workspace"]])
        self.assertFalse(any("exec" in call for call in calls))

    def test_ensure_workspace_device_rejects_inherited_workspace_device(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "inherited")
        device = {"type": "disk", "path": "/workspace", "source": path}
        calls = []
        states = [
            {"exists": True, "status": "running", "devices": {},
             "expanded_devices": {"workspace": device}},
            {"exists": True, "status": "running", "devices": {},
             "expanded_devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {},
             "expanded_devices": {"workspace": device}},
        ]

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace") as prepare:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "inherited")
        self.assertIn("inherited from an Incus profile", str(raised.exception))
        self.assertEqual(calls, [["stop", "hako-demo"]])
        prepare.assert_not_called()

        calls = []
        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "stopped", "devices": {},
            "expanded_devices": {"workspace": device},
        }), mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace") as prepare:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "inherited")
        self.assertIn("inherited from an Incus profile", str(raised.exception))
        self.assertEqual(calls, [])
        prepare.assert_not_called()

    def test_ensure_started_detaches_existing_workspace_before_booting(self):
        container = "hako-demo"
        device = {"type": "disk", "path": "/workspace", "source": "/tmp/ws"}
        calls = []
        states = [
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            hako_containers._ensure_started(container)
        self.assertEqual(calls, [
            ["config", "device", "remove", container, "workspace"],
            ["start", container],
        ])

    def test_ensure_started_aborts_before_start_when_detach_unverified(self):
        container = "hako-demo"
        device = {"type": "disk", "path": "/workspace", "source": "/tmp/ws"}
        cases = (
            ((1, "", "device busy"), [{"exists": True, "status": "stopped", "devices": {"workspace": device}}],
             [["config", "device", "remove", container, "workspace"]]),
            ((0, "", ""), [
                {"exists": True, "status": "stopped", "devices": {"workspace": device}},
                {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            ], [["config", "device", "remove", container, "workspace"]]),
        )
        for result, states, expected_calls in cases:
            calls = []

            def fake_incus(args, timeout=120, input_text=None, binary=False,
                           result=result, calls=calls):
                calls.append(args)
                return result

            with self.subTest(result=result), \
                 mock.patch.object(hako_containers, "_container_state", side_effect=states), \
                 mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
                with self.assertRaises(hako.SandboxError):
                    hako_containers._ensure_started(container)
            self.assertEqual(calls, expected_calls)
            self.assertNotIn(["start", container], calls)

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "stopped", "devices": {},
            "expanded_devices": {"workspace": device},
        }), mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError):
                hako_containers._ensure_started(container)
        incus.assert_not_called()

    def test_ensure_box_started_detaches_before_start_and_reattaches_after_acl_check(self):
        defn = {"id": "demo", "container": "hako-demo"}
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        device = {"type": "disk", "path": "/workspace", "source": path}
        states = [
            {"exists": True, "status": "stopped"},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {}},
            {"exists": True, "status": "running", "devices": {}},
        ]
        events = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            events.append(("incus", args))
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=lambda c, p: events.append(("prepare", c, p))), \
             mock.patch.object(hako_containers, "_ensure_workspace_link", return_value="present"):
            got = hako_containers._ensure_box_started(defn)
        self.assertEqual(got, "hako-demo")
        self.assertEqual(events[0], ("incus", ["config", "device", "remove", "hako-demo", "workspace"]))
        self.assertEqual(events[1], ("incus", ["start", "hako-demo"]))
        self.assertEqual(events[2], ("prepare", "hako-demo", path))
        self.assertEqual(events[3], ("incus", [
            "config", "device", "add", "hako-demo", "workspace", "disk",
            "source=" + path, "path=/workspace",
        ]))

    def test_ensure_box_started_stops_and_verifies_when_reconcile_fails_after_start(self):
        defn = {"id": "demo", "container": "hako-demo"}
        states = [
            {"exists": True, "status": "stopped"},
            {"exists": True, "status": "stopped"},
            {"exists": True, "status": "running", "devices": {}},
            {"exists": True, "status": "running", "devices": {}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=hako.SandboxError("bad workspace")), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_box_started(defn)
        self.assertIn("bad workspace", str(raised.exception))
        self.assertEqual(calls, [["start", "hako-demo"], ["stop", "hako-demo"]])

    def test_ensure_box_started_early_failures_route_through_cleanup(self):
        defn = {"id": "demo", "container": "hako-demo"}
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        os.symlink(os.path.join(self.tmp.name, "outside"), path)
        device = {"type": "disk", "path": "/workspace", "source": path}
        states = [
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "running", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_box_started(defn)
        self.assertIn("real directory", str(raised.exception))
        self.assertEqual(calls, [
            ["stop", "hako-demo"],
            ["config", "device", "remove", "hako-demo", "workspace"],
        ])

        os.unlink(path)
        os.makedirs(path, mode=0o700)
        states = [
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {"workspace": device}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]
        calls = []
        with mock.patch.object(hako_config, "SETFACL", ""), \
             mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_box_started(defn)
        self.assertIn("acl package", str(raised.exception))
        self.assertEqual(calls, [["config", "device", "remove", "hako-demo", "workspace"]])

    def test_workspace_mismatch_repair_failure_stops_again_and_reports_error(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        wrong = {"type": "disk", "path": "/old", "source": path}
        states = [
            {"exists": True, "status": "running", "devices": {"workspace": wrong}},
            {"exists": True, "status": "stopped", "devices": {"workspace": wrong}},
            {"exists": True, "status": "stopped", "devices": {}},
            {"exists": True, "status": "stopped", "devices": {}},
            {"exists": True, "status": "running", "devices": {}},
            {"exists": True, "status": "stopped", "devices": {}},
        ]
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=hako.SandboxError("bad acl after restart")):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "demo")
        self.assertIn("bad acl after restart", str(raised.exception))
        self.assertEqual(calls, [
            ["stop", "hako-demo"],
            ["config", "device", "remove", "hako-demo", "workspace"],
            ["start", "hako-demo"],
            ["stop", "hako-demo"],
        ])

    def test_workspace_cleanup_reports_unconfirmed_stop(self):
        path = os.path.join(hako_config.AGENTS_ROOT, "demo")
        states = [
            {"exists": True, "status": "running", "devices": {}},
            {"exists": True, "status": "running", "devices": {}},
            {"exists": True, "status": "running", "devices": {}},
        ]
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_containers, "_prepare_workspace",
                               side_effect=hako.SandboxError("acl failed")):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_workspace_device("hako-demo", "demo")
        self.assertIn("acl failed", str(raised.exception))
        self.assertIn("could not confirm hako-demo is stopped", str(raised.exception))
        self.assertEqual(calls, [["stop", "hako-demo"]])
        self.assertTrue(os.path.exists(path))

    def test_required_host_tools_includes_acl_tools_and_no_0777_or_guest_mount_checks(self):
        self.assertIn("setfacl", hako_config.REQUIRED_HOST_TOOLS)
        self.assertIn("getfacl", hako_config.REQUIRED_HOST_TOOLS)
        with open(os.path.join(REPO, "hako_core", "containers.py"), encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("0777", source)
        self.assertNotIn("/proc/self/mountinfo", source)
        self.assertNotIn("_workspace_mount_present", source)

    def test_shell_and_open_entrypoints_reconcile_workspace_before_launch(self):
        empty = {"id": "empty-demo", "container": "hako-empty-demo", "name": "Demo", "type": "empty"}
        with mock.patch.object(hako_rpc, "_get_def", return_value=empty), \
             mock.patch.object(hako_rpc, "_ensure_box_started") as started, \
             mock.patch.object(hako_rpc, "_ensure_clipboard_tools_async"), \
             mock.patch.object(hako_rpc, "_spawn_terminal") as terminal:
            res = hako_rpc.rpc_agent_shell({"id": "empty-demo"})
        self.assertEqual(res, {"started": True})
        started.assert_called_once_with(empty)
        self.assertEqual(terminal.call_args.args[2][-1], "cd /workspace && exec bash")

        with mock.patch.object(hako_runtime, "_get_def", return_value=empty), \
             mock.patch.object(hako_runtime, "_ensure_box_started") as started, \
             mock.patch.object(hako_runtime, "_ensure_clipboard_tools_async"), \
             mock.patch.object(hako_runtime, "_spawn_terminal") as terminal:
            res = hako_runtime._open_rpc("empty-demo")
        self.assertEqual(res, {"opened": "terminal"})
        started.assert_called_once_with(empty)
        self.assertEqual(terminal.call_args.args[2][-1], "cd /workspace && exec bash")

        with mock.patch.object(hako_runtime, "_get_def", return_value=empty), \
             mock.patch.object(hako_runtime, "_ensure_box_started") as started, \
             mock.patch.object(hako_runtime, "_ensure_clipboard_tools_async"), \
             mock.patch.object(hako_runtime.os, "execvp") as execvp:
            hako_runtime._attach_cli("empty-demo")
        started.assert_called_once_with(empty)
        self.assertEqual(execvp.call_args.args[1][-1], "cd /workspace && exec bash")

    def test_import_host_and_snapshot_restore_use_workspace_reconciliation(self):
        defn = {"id": "openclaw", "name": "OpenClaw", "container": "hako-openclaw"}
        with mock.patch.object(hako_rpc, "_get_def", return_value=defn), \
             mock.patch.object(hako_rpc, "_ensure_started") as old_start, \
             mock.patch.object(hako_rpc, "_ensure_box_started") as new_start:
            with self.assertRaises(hako.SandboxError):
                hako_rpc.rpc_agent_import_host({"id": "openclaw"})
        new_start.assert_called_once_with(defn)
        old_start.assert_not_called()

        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_rpc, "_get_def", return_value=defn), \
             mock.patch.object(hako_rpc, "_container_state", return_value={
                 "exists": True, "status": "running",
             }), mock.patch.object(hako_rpc, "_incus", side_effect=fake_incus), \
             mock.patch.object(hako_rpc, "_ensure_box_started",
                               side_effect=hako.SandboxError("workspace failed")) as started, \
             mock.patch.object(hako_rpc, "_snapshots") as snapshots:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_rpc.rpc_agent_snapshot({
                    "id": "openclaw", "action": "restore", "name": "checkpoint-1",
                })
        self.assertIn("workspace failed", str(raised.exception))
        started.assert_called_once_with(defn)
        snapshots.assert_not_called()
        self.assertEqual(calls, [
            ["stop", "hako-openclaw"],
            ["snapshot", "restore", "hako-openclaw", "checkpoint-1"],
        ])


class DesktopAccessTests(unittest.TestCase):
    def setUp(self):
        self.specs_patch = mock.patch.object(hako_profiles, "_host_gui_specs", return_value={
            "uid": 1000,
            "gid": 1000,
            "runtime_dir": "/run/user/1000",
            "wayland": "wayland-1",
            "x11_socket": "/tmp/.X11-unix/X0",
        })
        self.specs_patch.start()
        self.addCleanup(self.specs_patch.stop)
        self.specs = hako_containers._desktop_device_specs()

    def _state(self, enabled=False, devices=None, tracked=None):
        devices = devices or {}
        cfg = {"user.hako.desktop_access": "true"} if enabled else {}
        if (tracked is None and enabled and devices
                and all(name in devices
                        for name in hako_containers.config.DESKTOP_DEVICE_NAMES)):
            tracked = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        if tracked is not None:
            cfg[hako_containers.config.DESKTOP_DEVICES_KEY] = tracked
        return {
            "exists": True,
            "status": "running",
            "config": cfg,
            "devices": devices,
            "expanded_devices": dict(devices),
        }

    def _devices(self):
        out = {}
        for name, (dtype, opts) in self.specs.items():
            dev = {"type": dtype}
            for opt in opts:
                key, value = opt.split("=", 1)
                dev[key] = value
            out[name] = dev
        return out

    def test_profile_has_no_default_desktop_proxies(self):
        with open(os.path.join(REPO, "profile", "hako-agent.yaml"), encoding="utf-8") as fh:
            template = fh.read()
        self.assertNotIn("devices:", template)
        self.assertNotIn("type: proxy", template)
        self.assertNotIn("type: gpu", template)
        with mock.patch.object(hako_profiles, "_load_settings", return_value=dict(hako.DEFAULT_SETTINGS)):
            rendered = hako._render_profile()
        self.assertNotIn("devices:", rendered)
        self.assertNotIn("type: proxy", rendered)
        self.assertNotIn("type: gpu", rendered)
        self.assertIn("desktop access opt-in", rendered)

    def test_desktop_access_enable_adds_devices_and_disable_removes_them(self):
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        states = [self._state(False, {}), self._state(True, self._devices())]
        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))
        add_calls = [call for call in calls
                     if call[:3] == ["config", "device", "add"]]
        self.assertEqual([call[4] for call in add_calls],
                         list(hako_containers.config.DESKTOP_DEVICE_NAMES))
        for call in add_calls:
            self.assertEqual(call[:3], ["config", "device", "add"])
            self.assertEqual(call[3], "hako-demo")
        wayland_call = next(call for call in add_calls
                            if call[4] == "hako-desktop-wayland")
        self.assertIn("connect=unix:/run/user/1000/wayland-1", wayland_call)
        x11_call = next(call for call in add_calls
                        if call[4] == "hako-desktop-x11")
        self.assertIn("connect=unix:/tmp/.X11-unix/X0", x11_call)
        self.assertIn(
            ["config", "set", "hako-demo", "user.hako.desktop_access=true"],
            calls,
        )
        self.assertIn(
            ["config", "set", "hako-demo",
             "user.hako.desktop_devices="
             + ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)],
            calls,
        )

        calls = []
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        states = [self._state(True, self._devices()),
                  self._state(False, {}, tracked=marker),
                  self._state(False, {})]
        with mock.patch.object(hako_containers, "_container_state", side_effect=states), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        remove_calls = [call for call in calls
                        if call[:3] == ["config", "device", "remove"]]
        self.assertEqual([call[4] for call in remove_calls],
                         list(hako_containers.config.DESKTOP_DEVICE_NAMES))
        for call in remove_calls:
            self.assertEqual(call[:3], ["config", "device", "remove"])
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_access"],
            calls,
        )
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_devices"],
            calls,
        )

    def test_desktop_access_enable_is_idempotent_and_rolls_back_on_failure(self):
        with mock.patch.object(hako_containers, "_container_state",
                               return_value=self._state(True, self._devices())), \
             mock.patch.object(hako_containers, "_incus",
                               side_effect=AssertionError("unexpected incus call")):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))

        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if args[:3] == ["config", "device", "add"] and args[4] == "hako-desktop-pulse":
                return 1, "", "pulse add failed"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               return_value=self._state(False, {})), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        self.assertIn("failed to add desktop device hako-desktop-pulse",
                      str(raised.exception))
        self.assertEqual([call[4] for call in calls],
                         ["hako-desktop-gpu", "hako-desktop-pulse",
                          "hako-desktop-gpu"])
        self.assertEqual(calls[0][:3], ["config", "device", "add"])
        self.assertEqual(calls[1][:3], ["config", "device", "add"])
        self.assertEqual(calls[2], ["config", "device", "remove", "hako-demo",
                                    "hako-desktop-gpu"])
        self.assertFalse(any(call[:3] == ["config", "set"] for call in calls))

    def test_ensure_box_desktop_access_reconciles_and_rejects_inherited(self):
        with mock.patch.object(hako_containers, "_incus") as incus:
            self.assertFalse(hako_containers._ensure_box_desktop_access(
                "hako-demo", self._state(False, {})))
        incus.assert_not_called()

        with mock.patch.object(hako_containers, "_set_box_desktop_access",
                               return_value=True) as setter:
            self.assertTrue(hako_containers._ensure_box_desktop_access(
                "hako-demo", self._state(True, {})))
        setter.assert_called_once_with("hako-demo", True)

        with mock.patch.object(hako_containers, "_set_box_desktop_access",
                               return_value=False) as setter:
            self.assertFalse(hako_containers._ensure_box_desktop_access(
                "hako-demo", self._state(False, self._devices())))
        setter.assert_called_once_with("hako-demo", False)

        inherited = self._state(False, {})
        inherited["expanded_devices"] = {
            "hako-desktop-wayland": self._devices()["hako-desktop-wayland"],
        }
        with self.assertRaises(hako.SandboxError) as raised:
            hako_containers._ensure_box_desktop_access("hako-demo", inherited)
        self.assertIn("inherited from the hako-agent profile", str(raised.exception))

        legacy_inherited = self._state(False, {})
        legacy_inherited["expanded_devices"] = {
            "wayland": self._devices()["hako-desktop-wayland"],
        }
        with self.assertRaises(hako.SandboxError) as raised:
            hako_containers._ensure_box_desktop_access("hako-demo", legacy_inherited)
        self.assertIn("wayland", str(raised.exception))

    def test_desktop_access_rpc_and_ui_explain_opt_in(self):
        defn = {"id": "demo", "name": "Demo", "container": "hako-demo"}
        with mock.patch.object(hako_rpc, "_get_def", return_value=defn), \
             mock.patch.object(hako_rpc, "_container_state", return_value={"exists": True}), \
             mock.patch.object(hako_rpc, "_prepare_profile") as prepare, \
             mock.patch.object(hako_rpc, "_set_box_desktop_access", return_value=True) as setter:
            res = hako_rpc.rpc_agent_desktop_access({"id": "demo", "enabled": True})
        self.assertEqual(res, {"id": "demo", "desktop_access": True})
        prepare.assert_called_once_with()
        setter.assert_called_once_with("hako-demo", True)
        with mock.patch.object(hako_rpc, "_get_def", return_value=defn), \
             mock.patch.object(hako_rpc, "_container_state", return_value={"exists": True}), \
             mock.patch.object(hako_rpc, "_prepare_profile"), \
             mock.patch.object(hako_rpc, "_set_box_desktop_access") as setter:
            with self.assertRaises(hako.SandboxError):
                hako_rpc.rpc_agent_desktop_access({"id": "demo", "enabled": "yes"})
        setter.assert_not_called()
        self.assertIn("agent.desktop_access", hako_rpc._METHODS)
        self.assertTrue(hako_containers._desktop_access_enabled(
            self._state(True, self._devices())))

        with open(os.path.join(REPO, "App.qml"), encoding="utf-8") as fh:
            app_qml = fh.read()
        with open(os.path.join(REPO, "ui", "SettingsDialog.qml"), encoding="utf-8") as fh:
            settings_qml = fh.read()
        for text in ("Wayland and X11 displays", "shared clipboard", "audio devices and GPU",
                     "Only enable this for boxes that need a GUI or audio",
                     "requestSettingsDesktopAccess", "applySettingsDesktopAccess"):
            self.assertIn(text, app_qml)
        self.assertIn("Desktop session access — opt-in", settings_qml)
        self.assertIn("Off by default", settings_qml)
        self.assertIn("Enable desktop access…", settings_qml)
        for rel in ("README.md", "docs/security.md", "docs/getting-started.md",
                    "docs/troubleshooting.md", "skills/hako/SKILL.md"):
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                doc = fh.read()
            self.assertIn("opt-in", doc, rel)
            self.assertIn("clipboard", doc, rel)
            self.assertIn("GPU", doc, rel)

    def test_desktop_access_preserves_unrelated_local_devices(self):
        admin = {
            "gpu": {"type": "disk", "source": "/tmp/gpu", "path": "/data-gpu"},
            "pulse": {"type": "proxy", "listen": "unix:/mnt/custom-pulse",
                      "connect": "unix:/tmp/custom-pulse"},
            "wayland": {"type": "disk", "source": "/tmp/admin", "path": "/data"},
            "hako-desktop-gpu": {"type": "disk", "source": "/tmp/admin2", "path": "/admin"},
            "hako-desktop-x11": {"type": "proxy", "listen": "unix:/mnt/custom",
                                 "connect": "unix:/tmp/custom"},
        }
        state = self._state(False, admin)
        with mock.patch.object(hako_containers, "_incus") as incus:
            self.assertFalse(hako_containers._ensure_box_desktop_access(
                "hako-demo", state))
        incus.assert_not_called()

        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, state, state]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        self.assertFalse(any(call[:3] == ["config", "device", "remove"] for call in calls))
    def test_desktop_access_enable_refuses_mismatched_reserved_device(self):
        admin = {"hako-desktop-gpu": {"type": "disk", "source": "/tmp/admin",
                                      "path": "/admin"}}
        state = self._state(False, admin)
        with mock.patch.object(hako_containers, "_container_state",
                               return_value=state), \
             mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        self.assertIn("not managed by Hako", str(raised.exception))
        self.assertIn("hako-desktop-gpu", str(raised.exception))
        incus.assert_not_called()

    def test_desktop_access_enable_preserves_unrelated_generic_devices(self):
        admin_gpu = {"type": "disk", "source": "/tmp/gpu", "path": "/data-gpu"}
        admin_wayland = {"type": "proxy", "listen": "unix:/mnt/custom",
                         "connect": "unix:/tmp/custom"}
        state = self._state(False, {"gpu": admin_gpu, "wayland": admin_wayland})
        fresh = self._state(True, {
            **self._devices(),
            "gpu": admin_gpu,
            "wayland": admin_wayland,
        })
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, fresh]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))
        self.assertEqual(
            [call[4] for call in calls if call[:3] == ["config", "device", "add"]],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )
        self.assertFalse(any(call[:3] == ["config", "device", "remove"]
                             for call in calls))
    def test_desktop_access_legacy_devices_are_unresolved_and_manual(self):
        legacy = {
            name[len("hako-desktop-"):]: dev
            for name, dev in self._old_endpoint_devices().items()
        }
        legacy_state = self._state(True, legacy)
        with mock.patch.object(hako_containers, "_container_state",
                               return_value=legacy_state), \
             mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("unresolved legacy desktop device(s)", msg)
        self.assertIn("remove", msg)
        for role in hako_containers.config.DESKTOP_DEVICE_ROLES:
            self.assertIn(role, msg)
        incus.assert_not_called()

        startup_state = self._state(False, legacy)
        with mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_box_desktop_access("hako-demo", startup_state)
        self.assertIn("unresolved legacy desktop device(s)", str(raised.exception))
        incus.assert_not_called()

        admin = {"admin-disk": {"type": "disk", "source": "/tmp/admin", "path": "/admin"}}
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        initial = self._state(True, {**self._devices(), **legacy, **admin}, tracked=marker)
        state, calls, container_state, incus = self._stateful_fake(initial)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", False)
        msg = str(raised.exception)
        self.assertIn("partial cleanup", msg)
        self.assertIn("unresolved legacy desktop device(s) require manual removal", msg)
        for role in hako_containers.config.DESKTOP_DEVICE_ROLES:
            self.assertIn(role, msg)
        self.assertEqual(state["config"], {})
        self.assertEqual(set(state["devices"]),
                         set(list(legacy) + ["admin-disk"]))
        removed = [call[4] for call in calls
                   if call[:3] == ["config", "device", "remove"]]
        self.assertEqual(sorted(removed),
                         sorted(hako_containers.config.DESKTOP_DEVICE_NAMES))
        for role in hako_containers.config.DESKTOP_DEVICE_ROLES:
            self.assertNotIn(role, removed)
    def test_desktop_access_failed_enable_reports_partial_cleanup(self):
        before = self._state(False, {})
        dirty = self._state(False, {
            "hako-desktop-gpu": self._devices()["hako-desktop-gpu"],
        })
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if (args[:3] == ["config", "device", "add"]
                    and args[4] == "hako-desktop-pulse"):
                return 1, "", "pulse add failed"
            if (args[:3] == ["config", "device", "remove"]
                    and args[4] == "hako-desktop-gpu"):
                return 1, "", "device busy"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[before, dirty, dirty]) as states, \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("pulse add failed", msg)
        self.assertIn("partial cleanup", msg)
        self.assertIn("hako-desktop-gpu", msg)
        self.assertIn("still attached", msg)
        self.assertIn("remove hako-desktop-gpu: device busy", msg)
        self.assertEqual(states.call_count, 3)
    def test_desktop_access_timed_out_add_matching_spec_is_removed_by_rollback(self):
        before = self._state(False, {})

        def hook(args, state):
            if (args[:3] == ["config", "device", "add"]
                    and args[4] == "hako-desktop-pulse"):
                dev = {"type": args[5]}
                for opt in args[6:]:
                    key, value = opt.split("=", 1)
                    dev[key] = value
                state["devices"]["hako-desktop-pulse"] = dev
                state["expanded_devices"]["hako-desktop-pulse"] = dict(dev)
                return 1, "", "add timed out after applying"
            return None

        state, calls, container_state, incus = self._stateful_fake(before, hook=hook)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("failed to add desktop device hako-desktop-pulse", msg)
        self.assertIn("add timed out after applying", msg)
        self.assertNotIn("partial cleanup", msg)
        self.assertIn(
            ["config", "device", "remove", "hako-demo", "hako-desktop-pulse"],
            calls,
        )
        self.assertEqual(state["config"], {})
        self.assertEqual(state["devices"], {})
        self.assertEqual(state["expanded_devices"], {})
    def test_desktop_access_disable_reports_partial_cleanup(self):
        state = self._state(True, self._devices())
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        fresh_pre = self._state(False, {
            "hako-desktop-gpu": self._devices()["hako-desktop-gpu"],
        }, tracked=marker)
        fresh = self._state(False, {
            "hako-desktop-gpu": self._devices()["hako-desktop-gpu"],
        }, tracked="hako-desktop-gpu")
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if (args[:3] == ["config", "device", "remove"]
                    and args[4] == "hako-desktop-gpu"):
                return 1, "", "device busy"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, fresh_pre, fresh]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", False)
        msg = str(raised.exception)
        self.assertIn("partial cleanup", msg)
        self.assertIn("hako-desktop-gpu", msg)
        self.assertIn("still attached", msg)
        self.assertIn("device busy", msg)
        self.assertEqual(
            [call[4] for call in calls if call[:3] == ["config", "device", "remove"]],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )
        self.assertTrue(any(call[:2] == ["config", "unset"]
                            for call in calls))

    def test_desktop_access_rollback_failure_to_unset_flag_reports_partial(self):
        before = self._state(False, {})
        dirty = self._state(True, {})
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if args[:2] == ["config", "unset"]:
                return 1, "", "unset failed"
            if (args[:3] == ["config", "device", "remove"]
                    and args[4] == "hako-desktop-gpu"):
                return 1, "", "device busy"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[before, before, dirty]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("partial cleanup", msg)
        self.assertIn("desktop access flag", msg)
        self.assertIn("unset failed", msg)

    def _old_endpoint_devices(self):
        devices = self._devices()
        devices["hako-desktop-pulse"]["connect"] = "unix:/run/user/1000/old/pulse/native"
        devices["hako-desktop-wayland"]["connect"] = "unix:/run/user/1000/wayland-old"
        devices["hako-desktop-x11"]["connect"] = "unix:/tmp/.X11-unix/X9"
        devices["hako-desktop-gpu"]["uid"] = "4242"
        devices["hako-desktop-gpu"]["gid"] = "4242"
        return devices

    def test_desktop_access_disable_removes_old_endpoint_devices(self):
        old = self._old_endpoint_devices()
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        state = self._state(True, old, tracked=marker)
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state,
                                            self._state(False, {}, tracked=marker),
                                            self._state(False, {})]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        self.assertEqual(
            [call[4] for call in calls if call[:3] == ["config", "device", "remove"]],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_access"], calls)
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_devices"], calls)

        # Pre-tracking v1.2.8 boxes are recognized by reserved resource shape.
        untracked = self._state(True, self._old_endpoint_devices())
        untracked["config"].pop(hako_containers.config.DESKTOP_DEVICES_KEY, None)
        calls = []
        empty_off = self._state(False, {})
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[untracked, empty_off, empty_off]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        self.assertEqual(
            [call[4] for call in calls if call[:3] == ["config", "device", "remove"]],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )

    def test_desktop_access_disable_failed_old_endpoint_reports_partial(self):
        old = self._old_endpoint_devices()
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        state = self._state(True, old, tracked=marker)
        leftover_pre = self._state(
            False,
            {"hako-desktop-wayland": old["hako-desktop-wayland"]},
            tracked=marker,
        )
        leftover = self._state(
            False,
            {"hako-desktop-wayland": old["hako-desktop-wayland"]},
            tracked="hako-desktop-wayland",
        )
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if (args[:3] == ["config", "device", "remove"]
                    and args[4] == "hako-desktop-wayland"):
                return 1, "", "wayland busy"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, leftover_pre, leftover]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", False)
        msg = str(raised.exception)
        self.assertIn("partial cleanup", msg)
        self.assertIn("hako-desktop-wayland", msg)
        self.assertIn("still attached", msg)
        self.assertIn("wayland busy", msg)
        self.assertIn(
            ["config", "set", "hako-demo",
             "user.hako.desktop_devices=hako-desktop-wayland"],
            calls,
        )

    def test_desktop_access_enable_replaces_old_endpoint_devices(self):
        old = self._old_endpoint_devices()
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        state = self._state(True, old, tracked=marker)
        fresh = self._state(True, self._devices())
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, fresh]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))
        self.assertEqual(
            [call[4] for call in calls if call[:3] == ["config", "device", "remove"]],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )
        add_calls = [call for call in calls if call[:3] == ["config", "device", "add"]]
        self.assertEqual(
            [call[4] for call in add_calls],
            list(hako_containers.config.DESKTOP_DEVICE_NAMES),
        )
        wayland_add = next(call for call in add_calls
                           if call[4] == "hako-desktop-wayland")
        self.assertIn("connect=unix:/run/user/1000/wayland-1", wayland_add)
        self.assertFalse(any(call[:3] == ["config", "set"] for call in calls))

    def test_desktop_access_old_endpoint_replace_failure_rolls_back(self):
        old = self._old_endpoint_devices()
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        state = self._state(True, old, tracked=marker)
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if (args[:3] == ["config", "device", "add"]
                    and args[4] == "hako-desktop-pulse"
                    and "connect=unix:/run/user/1000/pulse/native" in args):
                return 1, "", "pulse add failed"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, state, state]) as states, \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        self.assertIn("failed to add desktop device hako-desktop-pulse",
                      str(raised.exception))
        self.assertNotIn("partial cleanup", str(raised.exception))
        self.assertEqual(states.call_count, 3)
        restores = [call for call in calls
                    if call[:3] == ["config", "device", "add"]
                    and call[4] == "hako-desktop-pulse"
                    and "connect=unix:/run/user/1000/old/pulse/native" in call]
        self.assertEqual(len(restores), 1)
    def test_desktop_access_tracking_write_failure_rolls_back(self):
        before = self._state(False, {})
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if (args[:2] == ["config", "set"]
                    and args[3].startswith("user.hako.desktop_devices=")):
                return 1, "", "tracking failed"
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[before, before]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("failed to track desktop devices", msg)
        self.assertNotIn("partial cleanup", msg)
        self.assertIn(
            ["config", "device", "remove", "hako-demo", "hako-desktop-gpu"],
            calls)
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_access"], calls)
        self.assertIn(
            ["config", "unset", "hako-demo", "user.hako.desktop_devices"], calls)

    def _stateful_fake(self, initial, fail_on=None, hook=None):
        state = json.loads(json.dumps(initial))
        calls = []

        def container_state(name):
            return json.loads(json.dumps(state))

        def incus(args, timeout=120, input_text=None, binary=False):
            calls.append(list(args))
            if hook is not None:
                hooked = hook(args, state)
                if hooked is not None:
                    return hooked
            if fail_on is not None and fail_on(args):
                return 1, "", "injected failure"
            if args[:3] == ["config", "device", "add"]:
                name = args[4]
                dev = {"type": args[5]}
                for opt in args[6:]:
                    key, value = opt.split("=", 1)
                    dev[key] = value
                state["devices"][name] = dev
                state.setdefault("expanded_devices", {})[name] = dev
            elif args[:3] == ["config", "device", "remove"]:
                name = args[4]
                state["devices"].pop(name, None)
                state.setdefault("expanded_devices", {}).pop(name, None)
            elif args[:2] == ["config", "set"]:
                key, value = args[3].split("=", 1)
                state["config"][key] = value
            elif args[:2] == ["config", "unset"]:
                state["config"].pop(args[3], None)
            else:
                raise AssertionError("unexpected incus call: %r" % (args,))
            return 0, "", ""

        return state, calls, container_state, incus

    def test_desktop_access_enable_rollback_restores_state_at_every_step(self):
        before = self._state(False, {})
        for fail_index in range(1, 7):
            count = [0]
            failed = [False]

            def fail_on(args, count=count, failed=failed, fail_index=fail_index):
                count[0] += 1
                if not failed[0] and count[0] == fail_index:
                    failed[0] = True
                    return True
                return False

            state, calls, container_state, incus = self._stateful_fake(
                before, fail_on=fail_on)
            with mock.patch.object(hako_containers, "_container_state",
                                   side_effect=container_state), \
                 mock.patch.object(hako_containers, "_incus", side_effect=incus):
                with self.assertRaises(hako.SandboxError) as raised:
                    hako_containers._set_box_desktop_access("hako-demo", True)
            self.assertIn("injected failure", str(raised.exception))
            self.assertNotIn("partial cleanup", str(raised.exception))
            self.assertEqual(state["config"], {})
            self.assertEqual(state["devices"], {})
            self.assertEqual(state["expanded_devices"], {})

    def test_desktop_access_disable_failure_at_every_step_reports_partial(self):
        admin = {"admin-disk": {"type": "disk", "source": "/tmp/admin", "path": "/admin"}}
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        for fail_index in range(1, 7):
            initial = self._state(True, {**self._devices(), **admin}, tracked=marker)
            count = [0]
            failed = [False]

            def fail_on(args, count=count, failed=failed, fail_index=fail_index):
                if args[0:2] == ["config", "device"] or args[0:2] == ["config", "unset"]:
                    count[0] += 1
                    if not failed[0] and count[0] == fail_index:
                        failed[0] = True
                        return True
                return False

            state, calls, container_state, incus = self._stateful_fake(
                initial, fail_on=fail_on)
            with mock.patch.object(hako_containers, "_container_state",
                                   side_effect=container_state), \
                 mock.patch.object(hako_containers, "_incus", side_effect=incus):
                with self.assertRaises(hako.SandboxError) as raised:
                    hako_containers._set_box_desktop_access("hako-demo", False)
            msg = str(raised.exception)
            self.assertIn("partial cleanup", msg)
            self.assertEqual(state["devices"].get("admin-disk"), admin["admin-disk"])
            if fail_index <= 4:
                left = hako_containers.config.DESKTOP_DEVICE_NAMES[fail_index - 1]
                self.assertIn(left, msg)
                self.assertEqual(
                    [name for name in state["devices"] if name != "admin-disk"],
                    [left],
                )
                self.assertNotIn("user.hako.desktop_access", state["config"])
                self.assertEqual(
                    state["config"].get("user.hako.desktop_devices"), left)
            elif fail_index == 5:
                self.assertIn("desktop access flag is still set", msg)
                self.assertEqual(
                    state["config"].get("user.hako.desktop_access"), "true")
                self.assertEqual(list(state["devices"]), ["admin-disk"])
                self.assertNotIn("user.hako.desktop_devices", state["config"])
            else:
                self.assertIn("desktop device tracking was not cleared", msg)
                self.assertNotIn("user.hako.desktop_access", state["config"])
                self.assertEqual(list(state["devices"]), ["admin-disk"])
                self.assertEqual(
                    state["config"].get("user.hako.desktop_devices"), marker)

    def test_desktop_access_roundtrip_and_retry_preserve_admin_devices(self):
        admin = {"admin-disk": {"type": "disk", "source": "/tmp/admin", "path": "/admin"}}
        before = self._state(False, dict(admin))
        state, calls, container_state, incus = self._stateful_fake(before)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))
            self.assertEqual(state["config"].get("user.hako.desktop_access"), "true")
            self.assertEqual(
                state["config"].get("user.hako.desktop_devices"),
                ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES),
            )
            self.assertEqual(
                sorted(state["devices"]),
                sorted(["admin-disk"] + list(hako_containers.config.DESKTOP_DEVICE_NAMES)),
            )
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        self.assertEqual(state["config"], {})
        self.assertEqual(state["devices"], admin)

        # Crash leftover: flag off, stale tracking + managed devices + admin device.
        leftover = self._state(False, {
            **self._devices(),
            **admin,
        }, tracked="hako-desktop-gpu,hako-desktop-wayland")
        for name in ("hako-desktop-pulse", "hako-desktop-x11"):
            leftover["devices"].pop(name, None)
            leftover["expanded_devices"].pop(name, None)
        state, calls, container_state, incus = self._stateful_fake(leftover)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            self.assertFalse(hako_containers._ensure_box_desktop_access(
                "hako-demo", leftover))
        self.assertEqual(state["config"], {})
        self.assertEqual(state["devices"], admin)

    def test_desktop_access_partial_disable_retry_cleans_old_endpoint(self):
        admin = {"admin-disk": {"type": "disk", "source": "/tmp/admin", "path": "/admin"}}
        old = self._old_endpoint_devices()
        marker = ",".join(hako_containers.config.DESKTOP_DEVICE_NAMES)
        initial = self._state(True, {**old, **admin}, tracked=marker)
        failed = [False]

        def fail_once(args):
            if (not failed[0]
                    and args[:3] == ["config", "device", "remove"]
                    and args[4] == "hako-desktop-wayland"):
                failed[0] = True
                return True
            return False

        state, calls, container_state, incus = self._stateful_fake(
            initial, fail_on=fail_once)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", False)
            self.assertIn("hako-desktop-wayland", str(raised.exception))
            self.assertIn("partial cleanup", str(raised.exception))
            self.assertEqual(
                state["config"].get("user.hako.desktop_devices"),
                "hako-desktop-wayland",
            )
            self.assertIn("hako-desktop-wayland", state["devices"])
            self.assertFalse(hako_containers._set_box_desktop_access("hako-demo", False))
        self.assertEqual(state["config"], {})
        self.assertEqual(state["devices"], admin)

    def test_desktop_access_timed_out_add_with_different_identity_is_preserved(self):
        admin = {"type": "proxy", "listen": "unix:/mnt/other",
                 "connect": "unix:/tmp/other"}
        before = self._state(False, {})

        def hook(args, state):
            if (args[:3] == ["config", "device", "add"]
                    and args[4] == "hako-desktop-pulse"):
                state["devices"]["hako-desktop-pulse"] = dict(admin)
                state["expanded_devices"]["hako-desktop-pulse"] = dict(admin)
                return 1, "", "add timed out after applying"
            return None

        state, calls, container_state, incus = self._stateful_fake(before, hook=hook)
        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=container_state), \
             mock.patch.object(hako_containers, "_incus", side_effect=incus):
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        msg = str(raised.exception)
        self.assertIn("partial cleanup", msg)
        self.assertIn("hako-desktop-pulse", msg)
        self.assertIn("still attached", msg)
        self.assertNotIn(
            ["config", "device", "remove", "hako-demo", "hako-desktop-pulse"], calls)
        self.assertEqual(state["devices"], {"hako-desktop-pulse": admin})
        self.assertEqual(state["config"], {})
    def test_desktop_access_inherited_profile_devices_block_enable(self):
        legacy_dev = self._devices()["hako-desktop-wayland"]
        state = self._state(False, {})
        state["expanded_devices"] = {"wayland": legacy_dev}
        with mock.patch.object(hako_containers, "_container_state",
                               return_value=state), \
             mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._set_box_desktop_access("hako-demo", True)
        self.assertIn("inherited from", str(raised.exception))
        incus.assert_not_called()

        enabled = self._state(True, self._devices())
        enabled["expanded_devices"]["wayland"] = legacy_dev
        with mock.patch.object(hako_containers, "_container_state",
                               return_value=enabled), \
             mock.patch.object(hako_containers, "_incus") as incus:
            with self.assertRaises(hako.SandboxError) as raised:
                hako_containers._ensure_box_desktop_access("hako-demo", enabled)
        self.assertIn("inherited from", str(raised.exception))
        incus.assert_not_called()

    def test_desktop_access_canonicalizes_unordered_tracking_without_devices(self):
        names = list(hako_containers.config.DESKTOP_DEVICE_NAMES)
        state = self._state(True, self._devices(), tracked=",".join(reversed(names)))
        fresh = self._state(True, self._devices())
        calls = []

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_containers, "_container_state",
                               side_effect=[state, fresh]), \
             mock.patch.object(hako_containers, "_incus", side_effect=fake_incus):
            self.assertTrue(hako_containers._set_box_desktop_access("hako-demo", True))
        self.assertFalse(any(call[:3] == ["config", "device", "add"] for call in calls))
        self.assertFalse(any(call[:3] == ["config", "device", "remove"] for call in calls))
        self.assertIn(
            ["config", "set", "hako-demo", "user.hako.desktop_devices=" + ",".join(names)],
            calls,
        )

    def test_ensure_box_started_reconciles_desktop_access_before_start(self):
        defn = {"id": "demo", "container": "hako-demo"}
        events = []

        def fake_desktop(container, state=None):
            events.append(("desktop", container))
            return False

        def fake_started(container):
            events.append(("start", container))

        with mock.patch.object(hako_containers, "_container_state", return_value={
            "exists": True, "status": "stopped", "config": {}, "devices": {},
        }), mock.patch.object(hako_containers, "_verified_workspace_dir"), \
             mock.patch.object(hako_containers, "_require_setfacl"), \
             mock.patch.object(hako_containers, "_ensure_box_desktop_access",
                               side_effect=fake_desktop), \
             mock.patch.object(hako_containers, "_ensure_started", side_effect=fake_started), \
             mock.patch.object(hako_containers, "_ensure_box_workspace",
                               side_effect=lambda d: events.append(("workspace", d["id"]))):
            got = hako_containers._ensure_box_started(defn)
        self.assertEqual(got, "hako-demo")
        self.assertEqual(events, [
            ("desktop", "hako-demo"),
            ("start", "hako-demo"),
            ("workspace", "demo"),
        ])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = (
            hako_config.SETTINGS_FILE,
            hako_profiles._host_resources,
            hako_containers._containers_map,
            hako_profiles._profiles_list,
        )
        hako_config.SETTINGS_FILE = os.path.join(self.tmp.name, "settings.json")
        self.host = {"cpus": 16, "memory_bytes": 32 * 1024 ** 3, "memory_mib": 32768}
        hako_profiles._host_resources = lambda: dict(self.host)
        hako_containers._containers_map = lambda: {}
        hako_profiles._profiles_list = lambda: []

    def tearDown(self):
        (hako_config.SETTINGS_FILE, hako_profiles._host_resources,
         hako_containers._containers_map, hako_profiles._profiles_list) = self._saved
        self.tmp.cleanup()

    def test_settings_defaults_and_roundtrip(self):
        self.assertEqual(hako._load_settings(), hako.DEFAULT_SETTINGS)
        values = hako._validate_settings({
            "memory_mib": "8192", "cpu_cores": "4", "max_processes": "2048",
            "swap": False, "autostart": True,
        })
        self.assertEqual(values, {
            "memory_mib": 8192, "cpu_cores": 4, "max_processes": 2048,
            "swap": False, "autostart": True,
        })
        hako._write_private(hako_config.SETTINGS_FILE, json.dumps(values))
        self.assertEqual(hako._load_settings(), values)

    def test_settings_validation_rejects_bad_values(self):
        base = dict(hako.DEFAULT_SETTINGS)
        for bad in (
            {"memory_mib": 511},
            {"memory_mib": 32769},
            {"memory_mib": "4GiB"},
            {"memory_mib": True},
            {"cpu_cores": -1},
            {"cpu_cores": 17},
            {"cpu_cores": "two"},
            {"max_processes": 1},
            {"max_processes": 65537},
            {"swap": "maybe"},
            {"autostart": 1},
        ):
            with self.assertRaises(hako.SandboxError):
                hako._validate_settings(bad, base=base)
        partial = hako._validate_settings({"cpu_cores": 2}, base=base)
        self.assertEqual(partial["memory_mib"], 4096)
        self.assertEqual(partial["cpu_cores"], 2)

    def test_settings_update_profile_applies_without_clearing_overrides(self):
        hako._write_private(hako_config.SETTINGS_FILE, json.dumps(dict(hako.DEFAULT_SETTINGS)))
        with mock.patch.object(hako_rpc, "_prepare_profile", return_value={"ok": True, "updated": True}) as prep:
            res = hako.rpc_settings_update_profile({
                "memory_mib": 2048, "cpu_cores": 1, "max_processes": 1024,
                "swap": False, "autostart": True,
            })
        prep.assert_called_once_with(force=True)
        self.assertEqual(res["settings"]["memory_mib"], 2048)
        self.assertEqual(res["settings"]["cpu_cores"], 1)
        self.assertTrue(res["settings"]["autostart"])
        self.assertEqual(hako._load_settings(), res["settings"])
        self.assertEqual(res["defaults"], hako.DEFAULT_SETTINGS)
        self.assertEqual(res["profile"]["name"], "hako-agent")
        self.assertIn("limits.memory: 2GiB", res["profile"]["limits"])
        self.assertIn('limits.cpu: "1"', res["profile"]["limits"])
        self.assertIn("boxes", res)
        self.assertIn("profiles", res)

    def test_profile_summary_reports_usage_and_limit_lines(self):
        settings = {
            "memory_mib": 3072, "cpu_cores": 2, "max_processes": 2048,
            "swap": False, "autostart": True,
        }
        with mock.patch.object(hako_containers, "_containers_map", return_value={
            "hako-a": {"status": "running"},
            "hako-b": {"status": "stopped"},
        }):
            info = hako._profile_summary(settings)
        self.assertEqual(info["name"], "hako-agent")
        self.assertTrue(info["shared"])
        self.assertEqual(info["boxes"], 2)
        self.assertEqual(info["running"], 1)
        self.assertEqual(info["command"], "incus profile show hako-agent")
        self.assertEqual(info["limits"], [
            "limits.memory: 3GiB",
            'limits.memory.swap: "false"',
            'limits.cpu: "2"',
            'limits.processes: "2048"',
            'boot.autostart: "true"',
        ])

    def test_profile_limit_lines_omit_unlimited_cpu_and_processes(self):
        lines = hako._profile_limit_lines(dict(hako.DEFAULT_SETTINGS))
        self.assertEqual(lines, [
            "limits.memory: 4GiB",
            'limits.memory.swap: "true"',
            'boot.autostart: "false"',
        ])

    def test_box_kind_labels(self):
        cases = [
            ({"id": "hermes", "builtin": True, "type": "tui"},
             ("agent", "Agent", "tui", "TUI", "Agent · TUI")),
            ({"id": "openclaw", "builtin": True, "type": "gui"},
             ("agent", "Agent", "web", "Web UI", "Agent · Web UI")),
            ({"id": "custom-zed", "type": "gui", "package": "zed"},
             ("gui_app", "GUI app", "gui", "GUI", "GUI app")),
            ({"id": "custom-opencode", "type": "tui", "package": "opencode"},
             ("tui_app", "TUI app", "tui", "TUI", "TUI app")),
            ({"id": "empty-demo", "type": "empty"},
             ("empty", "Empty box", "shell", "Terminal", "Empty box")),
        ]
        for defn, expected in cases:
            info = hako._box_kind(defn)
            self.assertEqual((
                info["kind"], info["kind_label"], info["mode"],
                info["mode_label"], info["badge_label"],
            ), expected)

    def test_settings_update_rolls_back_when_profile_update_fails(self):
        previous = dict(hako.DEFAULT_SETTINGS)
        hako._write_private(hako_config.SETTINGS_FILE, json.dumps(previous))
        with mock.patch.object(hako_rpc, "_prepare_profile", side_effect=[hako.SandboxError("incus failed"), {"ok": True}]):
            with self.assertRaises(hako.SandboxError):
                hako.rpc_settings_update_profile({"memory_mib": 2048})
        self.assertEqual(hako._load_settings(), previous)

    def test_box_effective_resources_sources_and_overrides(self):
        profiles = {
            "default": {"name": "default", "config": {}},
            "hako-agent": {"name": "hako-agent", "config": {
                "limits.memory": "4GiB", "limits.cpu": "2", "limits.memory.swap": "true",
                "boot.autostart": "false",
            }},
        }
        state = {
            "exists": True, "status": "running", "profiles": ["default", "hako-agent"],
            "config": {"limits.memory": "6GiB", "limits.cpu": "3"},
            "expanded_config": {
                "limits.memory": "6GiB", "limits.cpu": "3", "limits.memory.swap": "true",
                "boot.autostart": "false",
            },
        }
        defn = {"id": "demo", "container": "hako-demo", "type": "empty"}
        info = hako_profiles._box_resource_state(defn, state, profiles)
        self.assertEqual(info["effective"]["memory_mib"], 6144)
        self.assertEqual(info["effective"]["cpu_cores"], 3)
        self.assertEqual(info["effective"]["max_processes"], 0)
        self.assertTrue(info["effective"]["swap"])
        self.assertFalse(info["effective"]["autostart"])
        self.assertTrue(info["has_override"]["memory_mib"])
        self.assertTrue(info["has_override"]["cpu_cores"])
        self.assertFalse(info["has_override"]["swap"])
        self.assertEqual(info["sources"]["memory_mib"]["label"], "Box override")
        self.assertEqual(info["sources"]["swap"]["name"], "hako-agent")
        self.assertEqual(info["display"]["memory_mib"], "6 GiB")
        self.assertEqual(info["display"]["max_processes"], "Unlimited")
        self.assertEqual(info["overrides"]["memory_mib"], 6144)
        self.assertIsNone(info["overrides"]["swap"])
        self.assertEqual(info["inherited"]["memory_mib"], 4096)
        self.assertEqual(info["inherited"]["cpu_cores"], 2)
        self.assertEqual(info["inherit_sources"]["memory_mib"]["label"], "hako-agent profile")
        self.assertEqual(info["inherit_sources"]["max_processes"]["label"], "Incus default")
        self.assertEqual(info["sources"]["max_processes"]["label"], "Incus default")

    def test_box_override_validation(self):
        host = {"cpus": 8, "memory_mib": 16384, "memory_bytes": 16 * 1024 ** 3}
        self.assertEqual(hako_profiles._validate_box_overrides({
            "memory_mib": "2048", "cpu_cores": 2, "max_processes": "512",
            "swap": False, "autostart": True,
        }, host), {
            "memory_mib": 2048, "cpu_cores": 2, "max_processes": 512,
            "swap": False, "autostart": True,
        })
        self.assertEqual(hako_profiles._validate_box_overrides({"cpu_cores": None}, host), {"cpu_cores": None})
        for bad in (
            {"memory_mib": 256},
            {"cpu_cores": 0},
            {"cpu_cores": 9},
            {"max_processes": 0},
            {"max_processes": 32},
            {"swap": "maybe"},
            {"unknown": 1},
        ):
            with self.assertRaises(hako.SandboxError):
                hako_profiles._validate_box_overrides(bad, host)

    def test_apply_box_overrides_sets_unsets_and_rolls_back(self):
        calls = []
        container = "hako-demo"
        state = {"hako-demo": {"exists": True, "config": {"limits.memory": "4GiB"}}}
        host = {"cpus": 8, "memory_mib": 16384, "memory_bytes": 16 * 1024 ** 3}

        def fake_incus(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            return 0, "", ""

        with mock.patch.object(hako_profiles, "_host_resources", return_value=host), \
             mock.patch.object(hako_containers, "_containers_map", return_value=state), \
             mock.patch.object(hako_profiles, "_incus", side_effect=fake_incus):
            hako_profiles._apply_box_overrides(container, {
                "memory_mib": 2048, "cpu_cores": 1, "max_processes": 256,
                "swap": False, "autostart": True,
            })
        self.assertIn(["config", "set", container, "limits.memory=2GiB"], calls)
        self.assertIn(["config", "set", container, "limits.cpu=1"], calls)
        self.assertIn(["config", "set", container, "limits.processes=256"], calls)
        self.assertIn(["config", "set", container, "limits.memory.swap=false"], calls)
        self.assertIn(["config", "set", container, "boot.autostart=true"], calls)

        calls.clear()

        def fake_incus_fail(args, timeout=120, input_text=None, binary=False):
            calls.append(args)
            if args[-1] == "limits.processes=128":
                return 1, "", "invalid value"
            return 0, "", ""

        with mock.patch.object(hako_profiles, "_host_resources", return_value=host), \
             mock.patch.object(hako_containers, "_containers_map", return_value={
                 "hako-demo": {"exists": True, "config": {"limits.cpu": "1"}},
             }), \
             mock.patch.object(hako_profiles, "_incus", side_effect=fake_incus_fail):
            with self.assertRaises(hako.SandboxError):
                hako_profiles._apply_box_overrides("hako-demo", {
                    "memory_mib": 2048, "cpu_cores": 2, "max_processes": 128,
                })
        # Earlier changes are rolled back in reverse order.
        self.assertIn(["config", "set", "hako-demo", "limits.cpu=1"], calls)
        self.assertIn(["config", "unset", "hako-demo", "limits.memory"], calls)

    def test_profile_rows_expose_all_profiles_and_usage(self):
        rows = hako_profiles._profile_rows([
            {"name": "default", "description": "Default Incus profile", "config": {},
             "devices": {}, "used_by": ["/1.0/instances/other"]},
            {"name": "hako-agent", "description": "Hako", "config": {
                "limits.memory": "4GiB", "limits.cpu": "2", "security.privileged": "false",
                "cloud-init.vendor-data": "x" * 4000,
             }, "devices": {"workspace": {"type": "proxy", "listen": "unix:/mnt/w"}},
             "used_by": ["/1.0/instances/hako-hermes"]},
        ])
        self.assertEqual([r["name"] for r in rows], ["hako-agent", "default"])
        self.assertEqual(rows[1]["role"], "Incus default")
        self.assertEqual(rows[0]["role"], "Hako managed")
        self.assertEqual(rows[0]["used_by"], ["hako-hermes"])
        self.assertEqual(rows[0]["hako_boxes"], ["hako-hermes"])
        keys = [i["key"] for i in rows[0]["config_items"]]
        self.assertIn("limits.memory", keys)
        self.assertIn("security.privileged", keys)
        cloud = next(i for i in rows[0]["config_items"] if i["key"] == "cloud-init.vendor-data")
        self.assertIn("inline cloud-init data", cloud["value"])
        self.assertEqual(rows[0]["devices"][0]["name"], "workspace")

    def test_box_kind_descriptions_distinguish_agent_app_and_interface(self):
        hermes = hako._box_kind({"id": "hermes", "builtin": True, "type": "tui"})
        openclaw = hako._box_kind({"id": "openclaw", "builtin": True, "type": "gui"})
        zed = hako._box_kind({"id": "custom-zed", "type": "gui", "package": "zed"})
        btop = hako._box_kind({"id": "custom-btop", "type": "tui", "package": "btop"})
        empty = hako._box_kind({"id": "empty-demo", "type": "empty"})
        self.assertIn("terminal", hermes["kind_description"])
        self.assertIn("dashboard", openclaw["kind_description"])
        self.assertIn("desktop", zed["kind_description"])
        self.assertIn("terminal", btop["kind_description"])
        self.assertIn("workbench", empty["kind_description"])
        for info in (hermes, openclaw, zed, btop, empty):
            self.assertTrue(info["kind_description"])
            self.assertTrue(info["open_label"])

    def test_empty_box_catalog_and_tools(self):
        # Empty boxes are user-created named definitions, not a fixed card.
        self.assertNotIn("empty", hako.CATALOG)
        for pkg in ("base-devel", "git", "nodejs", "npm", "python", "python-pip", "yay", "wl-clipboard"):
            self.assertIn(pkg, hako.EMPTY_BOX_PACKAGES)
        self.assertIn("wl-clipboard", hako._render_profile())
        defn = hako._empty_def_for_name("Tool Test")
        self.assertEqual(defn["id"], "empty-tool-test")
        self.assertEqual(defn["name"], "Tool Test")
        self.assertEqual(defn["type"], "empty")
        self.assertEqual(defn["container"], "hako-empty-tool-test")
        self.assertFalse(defn["builtin"])
        self.assertTrue(os.path.exists(defn["icon"]))

    def test_empty_box_names(self):
        self.assertTrue(hako._valid_empty_name("scratch"))
        self.assertTrue(hako._valid_empty_name("Tool Test"))
        self.assertTrue(hako._valid_empty_name("build-env_2.0"))
        self.assertTrue(hako._valid_empty_name("a" * 32))
        self.assertFalse(hako._valid_empty_name(""))
        self.assertFalse(hako._valid_empty_name("   "))
        self.assertFalse(hako._valid_empty_name("-bad"))
        self.assertFalse(hako._valid_empty_name("bad..name"))
        self.assertFalse(hako._valid_empty_name("bad/name"))
        self.assertFalse(hako._valid_empty_name("bad<script>"))
        self.assertFalse(hako._valid_empty_name("a" * 33))
        with self.assertRaises(hako.SandboxError):
            hako.rpc_agent_install({"id": "empty", "name": "bad/name"})


class JobProgressTests(unittest.TestCase):
    def setUp(self):
        with hako._job_lock:
            hako._job.update({
                "running": True, "agent": "demo", "name": "demo",
                "container": "hako-demo", "phase": "test",
                "steps": hako._steps(["Preparing", "Container: hako-demo", "Installing", "Wiring"]),
                "step": "Preparing", "progress": 0.0, "success": None,
                "message": "", "detail": "", "started": 1, "finished": 0,
            })

    def tearDown(self):
        with hako._job_lock:
            hako._job.update({
                "running": False, "agent": "", "name": "", "container": "",
                "phase": "", "steps": [], "step": "", "progress": 0.0,
                "success": None, "message": "", "detail": "", "started": 0, "finished": 0,
            })

    def test_progress_is_monotonic_across_every_stage(self):
        def progress():
            return hako._job_snapshot()["progress"]

        seen = [progress()]
        hako._mark(step="Preparing")
        seen.append(progress())
        hako._mark(done="Preparing")
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 0.25)

        # package counters move within the active step and can never move back
        hako._set_active_progress(0.5)
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 0.375)
        hako._set_active_progress(0.1)
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 0.375)

        hako._mark(done="Container: hako-demo")
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 0.5)
        hako._mark(step="Installing")
        hako._set_active_progress(0.9)
        seen.append(progress())
        self.assertGreater(seen[-1], 0.70)
        hako._mark(done="Installing")
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 0.75)
        hako._mark(step="Wiring")
        hako._mark(done="Wiring")
        seen.append(progress())
        self.assertAlmostEqual(seen[-1], 1.0)
        self.assertEqual(seen, sorted(seen))

    def test_detail_is_published_in_snapshot(self):
        hako._set_job(detail="First boot: waiting for cloud-init… 15s")
        snap = hako._job_snapshot()
        self.assertEqual(snap["detail"], "First boot: waiting for cloud-init… 15s")
        self.assertEqual(snap["steps"][0]["state"], "active")
        hako._mark(done="Preparing")
        states = [s["state"] for s in hako._job_snapshot()["steps"]]
        self.assertEqual(states[0], "done")
        self.assertEqual(states[1], "active")


class WireTests(unittest.TestCase):
    def test_rewrite_port(self):
        url = "http://127.0.0.1:18789/#t=1&gatewayUrl=ws%3A%2F%2F127.0.0.1%3A18789"
        out = hako._rewrite_port(url, 18789, 18888)
        self.assertIn("127.0.0.1:18888", out)
        self.assertIn("%3A18888", out)
        self.assertNotIn("18789", out)
        self.assertEqual(hako._rewrite_port(url, 18789, 18789), url)

    def test_redact(self):
        line = "export OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz123456"
        red = hako._redact(line)
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz", red)
        self.assertIn("[redacted]", red)
        self.assertEqual(hako._redact("plain text"), "plain text")

    def test_slug(self):
        self.assertEqual(hako._slug_for("OpenCode Bin!"), "opencode-bin")
        self.assertEqual(hako._slug_for("---"), "agent")


class LauncherOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self._saved = (hako_config.APPS_DIR, hako_config.BIN_DIR, hako_config.ICON_DIR)
        hako_config.APPS_DIR = os.path.join(base, "applications")
        hako_config.BIN_DIR = os.path.join(base, "bin")
        hako_config.ICON_DIR = os.path.join(base, "icons")
        os.makedirs(hako_config.APPS_DIR)
        os.makedirs(hako_config.BIN_DIR)
        os.makedirs(hako_config.ICON_DIR)

    def tearDown(self):
        hako_config.APPS_DIR, hako_config.BIN_DIR, hako_config.ICON_DIR = self._saved
        self.tmp.cleanup()

    def test_unowned_desktop_is_not_removed(self):
        path = os.path.join(hako_config.APPS_DIR, "hako-hermes.desktop")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nName=Someone else\nExec=/bin/true\n")
        hako._remove_launcher("hermes")
        self.assertTrue(os.path.exists(path))

    def test_managed_desktop_is_removed(self):
        path = os.path.join(hako_config.APPS_DIR, "hako-hermes.desktop")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nName=Hermes (Hako)\nX-Hako-Managed=true\n")
        wrapper = os.path.join(hako_config.BIN_DIR, "hako-hermes")
        with open(wrapper, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/bash\n# Managed by hako — test\nexit 0\n")
        removed = hako._remove_launcher("hermes")
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(wrapper))
        self.assertEqual(len(removed), 2)

    def test_desktop_metadata_is_single_line(self):
        defn = {
            "id": "custom-x", "name": "Evil\nExec=/bin/sh", "tagline": "line1\nline2",
            "type": "gui", "container": "hako-custom-x",
        }
        icon = os.path.join(hako_config.ICON_DIR, "custom-x.png")
        open(icon, "w").close()
        path = hako._write_desktop("custom-x", defn, icon)
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        execs = [ln for ln in content.splitlines() if ln.startswith("Exec=")]
        self.assertEqual(len(execs), 1)
        self.assertTrue(execs[0].endswith("hako-custom-x"))
        for line in content.splitlines():
            if line.startswith("Name="):
                self.assertNotIn("\n", line)
                self.assertIn("Exec=/bin/sh", line)  # neutralized on the Name line

    def test_wrapper_prefers_installed_plugin_entrypoint(self):
        home = os.path.join(self.tmp.name, "home")
        installed_dir = os.path.join(home, ".config", "omarchy", "plugins", hako_config.PLUGIN_ID)
        dev_dir = os.path.join(self.tmp.name, "dev-plugin")
        os.makedirs(installed_dir)
        os.makedirs(dev_dir)
        installed = os.path.join(installed_dir, "hako.py")
        dev = os.path.join(dev_dir, "hako.py")
        for path in (installed, dev):
            open(path, "w").close()
        defn = {"id": "demo", "name": "Demo", "type": "tui", "container": "hako-demo"}
        with mock.patch.object(hako_config, "HOME", home), \
             mock.patch.object(hako_config, "PLUGIN_DIR", dev_dir):
            path = hako_launchers._write_wrapper("demo", defn)
            body = open(path, encoding="utf-8").read()
            self.assertIn(installed, body)
            self.assertNotIn(dev, body)
            self.assertIn("--attach demo", body)

    def test_migrate_wrapper_paths_only_rewrites_managed_file(self):
        home = os.path.join(self.tmp.name, "home")
        installed_dir = os.path.join(home, ".config", "omarchy", "plugins", hako_config.PLUGIN_ID)
        dev_dir = os.path.join(self.tmp.name, "dev-plugin")
        os.makedirs(installed_dir)
        os.makedirs(dev_dir)
        installed = os.path.join(installed_dir, "hako.py")
        dev = os.path.join(dev_dir, "hako.py")
        for path in (installed, dev):
            open(path, "w").close()
        defs = [
            {"id": "demo", "name": "Demo", "type": "tui", "container": "hako-demo"},
            {"id": "other", "name": "Other", "type": "gui", "container": "hako-other"},
        ]
        managed = os.path.join(hako_config.BIN_DIR, "hako-demo")
        with open(managed, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/bash\n# Managed by hako — old\nexec /usr/bin/python3 %s --attach demo\n" % dev)
        foreign = os.path.join(hako_config.BIN_DIR, "hako-other")
        foreign_text = "#!/bin/bash\n# user wrapper\nexec /bin/true\n"
        with open(foreign, "w", encoding="utf-8") as fh:
            fh.write(foreign_text)
        with mock.patch.object(hako_config, "HOME", home), \
             mock.patch.object(hako_config, "PLUGIN_DIR", dev_dir), \
             mock.patch.object(hako_agents, "_all_defs", return_value=defs):
            self.assertTrue(hako_launchers._migrate_wrapper_paths())
            self.assertFalse(hako_launchers._migrate_wrapper_paths())
        self.assertIn(installed, open(managed, encoding="utf-8").read())
        self.assertEqual(open(foreign, encoding="utf-8").read(), foreign_text)

    def test_remove_launcher_ignores_unowned_wrapper(self):
        wrapper = os.path.join(hako_config.BIN_DIR, "hako-x")
        with open(wrapper, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/bash\necho user file\n")
        hako._remove_launcher("x")
        self.assertTrue(os.path.exists(wrapper))

    def test_tui_desktop_uses_omarchy_terminal_app_id(self):
        defn = {
            "id": "hermes", "name": "Hermes", "tagline": "Test", "type": "tui",
            "container": "hako-hermes",
        }
        icon = os.path.join(hako_config.ICON_DIR, "hermes.png")
        open(icon, "w").close()
        path = hako._write_desktop("hermes", defn, icon)
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("--app-id=TUI.hako.hermes", content)
        self.assertNotIn("--app-id=Hako.", content)

    def test_gui_desktop_includes_startup_wm_class(self):
        defn = {
            "id": "custom-demo", "name": "Demo", "tagline": "Single app", "type": "gui",
            "container": "hako-custom-demo", "startup_wm_class": "Demo",
        }
        icon = os.path.join(hako_config.ICON_DIR, "custom-demo.png")
        open(icon, "w").close()
        path = hako._write_desktop("custom-demo", defn, icon)
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("GenericName=Single app", content)
        self.assertIn("StartupWMClass=Demo", content)


class IconOverrideTests(unittest.TestCase):
    VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self._saved = hako_config.ICON_OVERRIDE_DIR
        hako_config.ICON_OVERRIDE_DIR = os.path.join(base, "overrides")
        os.makedirs(hako_config.ICON_OVERRIDE_DIR)

    def tearDown(self):
        hako_config.ICON_OVERRIDE_DIR = self._saved
        self.tmp.cleanup()

    def test_icon_payload_validation(self):
        self.assertTrue(hako._valid_icon_payload("png", self.VALID_PNG))
        self.assertTrue(hako._valid_icon_payload("jpg", b"\xff\xd8\xff\xe0" + b"0" * 20))
        self.assertTrue(hako._valid_icon_payload("webp", b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"0" * 12))
        self.assertTrue(hako._valid_icon_payload("svg", b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>'))
        self.assertFalse(hako._valid_icon_payload("png", b"not a png"))
        self.assertFalse(hako._valid_icon_payload("gif", b"GIF89a"))
        self.assertFalse(hako._valid_icon_payload("svg", b'<svg><script>alert(1)</script></svg>'))
        self.assertFalse(hako._valid_icon_payload("svg", b'<svg><image href="https://evil.example/x.png"/></svg>'))

    def test_icon_source_rejects_non_image_and_symlink(self):
        good = os.path.join(self.tmp.name, "icon.png")
        with open(good, "wb") as fh:
            fh.write(self.VALID_PNG)
        self.assertEqual(hako._load_icon_source(good)[0], "png")
        bad = os.path.join(self.tmp.name, "icon.txt")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("hello")
        with self.assertRaises(hako.SandboxError):
            hako._load_icon_source(bad)
        link = os.path.join(self.tmp.name, "link.png")
        os.symlink(good, link)
        with self.assertRaises(hako.SandboxError):
            hako._load_icon_source(link)

    def test_validate_icon_url(self):
        self.assertEqual(hako._validate_icon_url("notion.so"), "https://notion.so")
        self.assertEqual(hako._validate_icon_url("//cdn.example.com/a.png"), "https://cdn.example.com/a.png")
        self.assertEqual(hako._validate_icon_url("http://example.com/a"), "http://example.com/a")
        for bad in ("", "file:///etc/passwd", "javascript:alert(1)", "http://user:pw@example.com/a", "https://example.com/a b"):
            with self.assertRaises(hako.SandboxError):
                hako._validate_icon_url(bad)

    def test_http_get_retries_transient_http_error_once(self):
        png_data = self.VALID_PNG

        class Resp:
            def __init__(self):
                self.headers = mock.Mock()
                self.headers.get_content_type.return_value = "image/png"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def geturl(self):
                return "https://cdn.example.com/icon.png"

            def read(self, n=-1):
                return png_data

        class Opener:
            calls = 0

            def open(self, req, timeout=10):
                Opener.calls += 1
                if Opener.calls == 1:
                    raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
                return Resp()

        with mock.patch.object(hako.urllib.request, "build_opener", return_value=Opener()), \
             mock.patch.object(hako.time, "sleep") as sleep:
            data, ctype, final = hako._http_get("https://cdn.example.com/icon.png")
        self.assertEqual(Opener.calls, 2)
        sleep.assert_called_once_with(0.75)
        self.assertEqual(data, self.VALID_PNG)
        self.assertEqual(ctype, "image/png")
        self.assertEqual(final, "https://cdn.example.com/icon.png")

    def test_http_get_does_not_retry_non_transient_errors(self):
        class Opener:
            calls = 0

            def open(self, req, timeout=10):
                Opener.calls += 1
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

        with mock.patch.object(hako.urllib.request, "build_opener", return_value=Opener()), \
             mock.patch.object(hako.time, "sleep") as sleep:
            with self.assertRaises(hako.SandboxError) as ctx:
                hako._http_get("https://cdn.example.com/missing.png")
        self.assertEqual(Opener.calls, 1)
        sleep.assert_not_called()
        self.assertIn("Not Found", str(ctx.exception))

    def test_http_get_retries_403_only_once(self):
        class Opener:
            calls = 0

            def open(self, req, timeout=10):
                Opener.calls += 1
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

        with mock.patch.object(hako.urllib.request, "build_opener", return_value=Opener()), \
             mock.patch.object(hako.time, "sleep") as sleep:
            with self.assertRaises(hako.SandboxError) as ctx:
                hako._http_get("https://cdn.example.com/blocked.png")
        self.assertEqual(Opener.calls, 2)
        sleep.assert_called_once_with(0.75)
        self.assertIn("Forbidden", str(ctx.exception))

    def test_detect_image_ext(self):
        self.assertEqual(hako._detect_image_ext(self.VALID_PNG), "png")
        self.assertEqual(hako._detect_image_ext(b"\xff\xd8\xff" + b"0" * 10), "jpg")
        self.assertEqual(hako._detect_image_ext(b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 10), "webp")
        self.assertEqual(hako._detect_image_ext(b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'), "svg")
        self.assertEqual(hako._detect_image_ext(b"<!DOCTYPE html><html><svg></svg></html>"), "")
        self.assertEqual(hako._detect_image_ext(b"\x00\x01\x02"), "")

    def test_discover_site_icons_order_and_resolution(self):
        page = (
            b'<html><head><link rel="apple-touch-icon" href="//cdn.example.com/touch.png">'
            b'<link rel="icon" href="/favicon.svg"></head></html>'
        )
        icons = hako._discover_site_icons(page, "https://example.com/app?x=1")
        self.assertEqual(icons[0], "https://cdn.example.com/touch.png")
        self.assertEqual(icons[1], "https://example.com/apple-touch-icon.png")
        self.assertEqual(icons[2], "https://example.com/favicon.svg")
        self.assertIn("google.com/s2/favicons", icons[3])

    def test_resolve_icon_direct_url(self):
        with mock.patch.object(hako_icons, "_http_get", return_value=(self.VALID_PNG, "image/png", "https://cdn.example.com/icon.png")):
            ext, raw, source = hako._resolve_icon_from_url("https://cdn.example.com/icon.png")
        self.assertEqual(ext, "png")
        self.assertEqual(raw, self.VALID_PNG)
        self.assertEqual(source, "https://cdn.example.com/icon.png")

    def test_resolve_icon_from_page_uses_apple_touch_icon(self):
        page = b'<html><head><link rel="apple-touch-icon" href="/touch.png"></head></html>'

        def fake_get(url, max_bytes=0, timeout=10):
            if url == "https://example.com/page":
                return page, "text/html", "https://example.com/page"
            if url == "https://example.com/touch.png":
                return self.VALID_PNG, "image/png", url
            raise hako.SandboxError("not found")

        with mock.patch.object(hako_icons, "_http_get", side_effect=fake_get):
            ext, raw, source = hako._resolve_icon_from_url("https://example.com/page")
        self.assertEqual(ext, "png")
        self.assertEqual(raw, self.VALID_PNG)
        self.assertEqual(source, "https://example.com/touch.png")

    def test_resolve_icon_from_page_falls_back_to_well_known_path(self):
        page = b"<!doctype html><html><head><title>No link</title></head></html>"

        def fake_get(url, max_bytes=0, timeout=10):
            if url in ("https://example.com", "https://example.com/"):
                return page, "text/html", "https://example.com/"
            if url == "https://example.com/apple-touch-icon.png":
                return self.VALID_PNG, "image/png", url
            raise hako.SandboxError("not found")

        with mock.patch.object(hako_icons, "_http_get", side_effect=fake_get):
            ext, raw, source = hako._resolve_icon_from_url("https://example.com")
        self.assertEqual(ext, "png")
        self.assertEqual(source, "https://example.com/apple-touch-icon.png")

    def test_resolve_icon_from_page_reports_failure(self):
        page = b"<!doctype html><html><head><title>No icon</title></head></html>"

        def fake_get(url, max_bytes=0, timeout=10):
            if url in ("https://example.com", "https://example.com/"):
                return page, "text/html", "https://example.com/"
            raise hako.SandboxError("not found")

        with mock.patch.object(hako_icons, "_http_get", side_effect=fake_get):
            with self.assertRaises(hako.SandboxError) as ctx:
                hako._resolve_icon_from_url("https://example.com")
        self.assertIn("dashboard-icons", str(ctx.exception))

    def test_package_icon_fallback_order(self):
        with mock.patch.object(hako_icons, "_extract_package_icon", return_value="/pkg.png"):
            self.assertEqual(hako._resolve_package_card_icon("c", "pkg", {}, "id"), "/pkg.png")
        with mock.patch.object(hako_icons, "_extract_package_icon", return_value=""), \
             mock.patch.object(hako_icons, "_fetch_package_site_icon", return_value="/site.png"):
            self.assertEqual(hako._resolve_package_card_icon("c", "pkg", {}, "id"), "/site.png")
        with mock.patch.object(hako_icons, "_extract_package_icon", return_value=""), \
             mock.patch.object(hako_icons, "_fetch_package_site_icon", return_value=""), \
             mock.patch.object(hako_icons, "_monogram_icon", return_value="/mono.png"):
            self.assertEqual(hako._resolve_package_card_icon("c", "pkg", {}, "id"), "/mono.png")

    def test_override_lookup_and_reset_cleanup(self):
        defn = {"id": "hermes", "icon": "/default/hermes.png"}
        self.assertEqual(hako._box_icon_effective(defn), "/default/hermes.png")
        first = os.path.join(hako_config.ICON_OVERRIDE_DIR, "hermes-aaaa.png")
        second = os.path.join(hako_config.ICON_OVERRIDE_DIR, "hermes-bbbb.png")
        for path in (first, second):
            with open(path, "wb") as fh:
                fh.write(self.VALID_PNG)
        self.assertEqual(hako._override_icon_files("hermes"), [first, second])
        hako._remove_override_icons("hermes", keep=first)
        self.assertEqual(hako._override_icon_files("hermes"), [first])
        hako._remove_override_icons("hermes")
        self.assertEqual(hako._override_icon_files("hermes"), [])
        self.assertEqual(hako._override_icon_files("hermes-extra"), [])



class QmlSafetyTests(unittest.TestCase):
    def _qml_files(self):
        root = os.path.join(REPO, "ui")
        files = [os.path.join(REPO, "App.qml"), os.path.join(REPO, "BarWidget.qml")]
        files += [os.path.join(root, name) for name in sorted(os.listdir(root)) if name.endswith(".qml")]
        return files

    def test_qml_text_has_explicit_format(self):
        blocks = 0
        styled = 0
        for path in self._qml_files():
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            text = "\n".join(lines)
            self.assertNotIn("Text.AutoText", text, path)
            for i, line in enumerate(lines):
                m = re.match(r"^(\s*)(?:(?:delegate|[A-Za-z_][A-Za-z0-9_.]*)\s*:\s*)?Text \{\s*$", line)
                if not m:
                    continue
                blocks += 1
                indent = m.group(1)
                closing = re.compile(r"^" + re.escape(indent) + r"\}\s*$")
                fmt = None
                body = []
                j = i + 1
                while j < len(lines) and not closing.match(lines[j]):
                    body.append(lines[j])
                    fm = re.match(r"^" + re.escape(indent) + r"\s+textFormat:\s*(\S+)\s*$", lines[j])
                    if fm and fmt is None:
                        fmt = fm.group(1)
                    j += 1
                if fmt == "Text.StyledText":
                    styled += 1
                    self.assertTrue(os.path.basename(path) == "EditBoxDialog.qml")
                    self.assertIn("dashboardicons.com", "\n".join(body))
                    self.assertIn("onLinkActivated", "\n".join(body))
                else:
                    self.assertEqual(fmt, "Text.PlainText", "%s:%d needs PlainText" % (path, i + 1))
        self.assertGreaterEqual(blocks, 151)
        self.assertEqual(styled, 1)

    def test_qml_notes_editor_is_plain_text(self):
        path = os.path.join(REPO, "ui", "EditBoxDialog.qml")
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("TextEdit {", text)
        self.assertIn("textFormat: TextEdit.PlainText", text)

    def test_qml_animations_use_style_duration(self):
        for path in self._qml_files():
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotRegex(text, r"duration:\s*\d", path)
            if "Animation" in text:
                self.assertIn("Style.duration(", text, path)

    def test_ensure_gateway_retries_after_early_gateway_exit(self):
        state = {"t": 0.0}
        launches = []

        def fake_time():
            return state["t"]

        def fake_sleep(dt):
            state["t"] += dt

        def fake_running(container):
            return len(launches) >= 2

        def fake_root(container, inner, timeout=30):
            launches.append(inner)
            return 0, "", ""

        def fake_dashboard(container):
            return {"ok": True} if len(launches) >= 2 else None

        with mock.patch.object(hako_runtime.time, "time", side_effect=fake_time), \
             mock.patch.object(hako_runtime.time, "sleep", side_effect=fake_sleep), \
             mock.patch.object(hako_runtime, "_gateway_running", side_effect=fake_running), \
             mock.patch.object(hako_runtime, "_container_root", side_effect=fake_root), \
             mock.patch.object(hako_runtime, "_dashboard_json", side_effect=fake_dashboard):
            self.assertTrue(hako_runtime._ensure_gateway("hako-openclaw"))
        self.assertEqual(len(launches), 2)

    def test_container_shell_commands_use_home_not_config_home(self):
        for rel in ("hako_core/installs.py", "hako_core/runtime.py"):
            with open(os.path.join(REPO, rel), "r", encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("config.HOME=", text, rel)
            self.assertNotIn("export config.", text, rel)

    def test_no_host_setup_script_or_runtime_privileged_host_commands(self):
        self.assertFalse(os.path.exists(os.path.join(REPO, "scripts")))
        for root, dirs, files in os.walk(REPO):
            dirs[:] = [d for d in dirs if d != ".git"]
            for name in files:
                self.assertFalse(name.endswith(".sh"), os.path.join(root, name))
        runtime_files = [os.path.join(REPO, name) for name in ("hako.py", "App.qml", "BarWidget.qml")]
        for folder in ("hako_core", "ui", "lib"):
            directory = os.path.join(REPO, folder)
            for name in sorted(os.listdir(directory)):
                if name.endswith((".py", ".qml", ".js")):
                    runtime_files.append(os.path.join(directory, name))
        forbidden = (
            "host-prepare", "host_setup", "runHostSetup", "omarchy-pkg-add",
            "sudo", "usermod", "ufw", "systemctl", "incus admin init",
            "pacman -Sy",
        )
        for path in runtime_files:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            for token in forbidden:
                self.assertNotIn(token, text, "%s contains forbidden %r" % (path, token))
        self.assertNotIn("system.host_setup", hako_rpc._METHODS)
        self.assertFalse(hasattr(hako_rpc, "rpc_system_host_setup"))

    def test_setup_screen_is_manual_only_with_recheck(self):
        with open(os.path.join(REPO, "ui", "SetupScreen.qml"), encoding="utf-8") as fh:
            qml = fh.read()
        self.assertIn("never requests administrator privileges", qml)
        self.assertIn("Recheck", qml)
        self.assertIn("docs/getting-started.md", qml)
        self.assertNotIn("Set up Hako", qml)
        self.assertNotIn("runHostSetup", qml)
        self.assertNotIn("host_setup", qml)
        with open(os.path.join(REPO, "App.qml"), encoding="utf-8") as fh:
            app = fh.read()
        self.assertNotIn("runHostSetup", app)
        self.assertNotIn("system.host_setup", app)
        self.assertNotIn("host-prepare", app)

    def test_docs_host_setup_is_manual_and_firewall_rules_are_scoped(self):
        for rel in ("README.md", "AGENTS.md", "docs/getting-started.md",
                    "docs/troubleshooting.md", "docs/security.md",
                    "docs/development.md", "docs/how-it-works.md",
                    "skills/hako/SKILL.md"):
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("host-prepare.sh", text, rel)
            self.assertNotIn("Set up Hako", text, rel)
        with open(os.path.join(REPO, "docs", "getting-started.md"), encoding="utf-8") as fh:
            getting = fh.read()
        self.assertIn("## Manual host setup", getting)
        self.assertIn("Hako never runs `sudo`", getting)
        scoped = (
            "sudo ufw allow in on incusbr0 to any port 67 proto udp",
            "sudo ufw allow in on incusbr0 to any port 53 proto udp",
            "sudo ufw allow in on incusbr0 to any port 53 proto tcp",
            "sudo ufw route allow in on incusbr0",
            "sudo ufw route allow out on incusbr0",
        )
        for rel in ("docs/getting-started.md", "docs/troubleshooting.md",
                    "docs/security.md", "skills/hako/SKILL.md"):
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                text = fh.read()
            lines = [line.strip() for line in text.splitlines()]
            self.assertNotIn("ufw allow in on incusbr0", lines, rel)
            self.assertNotIn("sudo ufw allow in on incusbr0", lines, rel)
            if rel != "docs/security.md":
                for cmd in scoped:
                    self.assertIn(cmd, text, "%s missing scoped rule %s" % (rel, cmd))
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as fh:
            self.assertIn("docs/getting-started.md#manual-host-setup", fh.read())

    def test_system_status_requires_host_tools(self):
        patches = [
            mock.patch.object(hako_rpc.shutil, "which", return_value="/usr/bin/incus"),
            mock.patch.object(hako_rpc, "_incus_available", return_value=(True, "")),
            mock.patch.object(hako_rpc, "_prepare_profile", return_value={"ok": True}),
            mock.patch.object(hako_rpc, "_settings_payload", return_value={}),
            mock.patch.object(hako_rpc, "_refresh_icons_if_needed", return_value=False),
            mock.patch.object(hako_rpc, "_migrate_terminal_launchers", return_value=False),
            mock.patch.object(hako_rpc, "_migrate_wrapper_paths", return_value=False),
            mock.patch.object(hako_rpc, "_migrate_root_gui_commands", return_value=False),
            mock.patch.object(hako_rpc, "_migrate_runtime_metadata", return_value=False),
        ]
        with mock.patch.object(hako_rpc, "_missing_tools", return_value=["magick"]):
            for patcher in patches:
                patcher.start()
            try:
                info = hako_rpc.rpc_system_status({})
            finally:
                for patcher in reversed(patches):
                    patcher.stop()
        self.assertFalse(info["ready"])
        self.assertEqual(info["tools_missing"], ["magick"])
        with mock.patch.object(hako_rpc, "_missing_tools", return_value=[]):
            for patcher in patches:
                patcher.start()
            try:
                info = hako_rpc.rpc_system_status({})
            finally:
                for patcher in reversed(patches):
                    patcher.stop()
        self.assertTrue(info["ready"])


if __name__ == "__main__":
    unittest.main()
