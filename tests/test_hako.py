#!/usr/bin/env python3
"""Portable checks for Hako's stdlib backend (no Incus or desktop needed)."""

import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import hako  # noqa: E402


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
            "[Desktop Action evil]\nName=Evil\nExec=/bin/evil\n"
        )
        meta = hako._parse_desktop_meta(text)
        self.assertEqual(meta["Name"], "Good")
        self.assertEqual(meta["Exec"], "/usr/bin/good %U")
        self.assertEqual(hako._clean_exec_line(meta["Exec"]), "/usr/bin/good")

    def test_clean_exec_line(self):
        self.assertEqual(hako._clean_exec_line("env A=1 /usr/bin/app %F"), "env A=1 /usr/bin/app")
        self.assertEqual(hako._clean_exec_line("/usr/bin/app --x 100%% %U"), "/usr/bin/app --x 100%")


class ProfileTests(unittest.TestCase):
    def test_render_profile_replaces_every_placeholder(self):
        rendered = hako._render_profile()
        for token in ("__UID__", "__GID__", "__RUNTIME_DIR__", "__WAYLAND_DISPLAY__", "__X11_SOCKET__"):
            self.assertNotIn(token, rendered)
        self.assertIn("stable-mirror.omarchy.org", rendered)
        self.assertIn("omarchy-keyring", rendered)
        self.assertIn("yay", rendered)
        # The profile must not introduce privileged user rules of its own.
        self.assertNotIn("passwordless", rendered.lower())
        self.assertNotIn("NOPASS" + "WD", rendered.upper())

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
        self._saved = (hako.APPS_DIR, hako.BIN_DIR, hako.ICON_DIR)
        hako.APPS_DIR = os.path.join(base, "applications")
        hako.BIN_DIR = os.path.join(base, "bin")
        hako.ICON_DIR = os.path.join(base, "icons")
        os.makedirs(hako.APPS_DIR)
        os.makedirs(hako.BIN_DIR)
        os.makedirs(hako.ICON_DIR)

    def tearDown(self):
        hako.APPS_DIR, hako.BIN_DIR, hako.ICON_DIR = self._saved
        self.tmp.cleanup()

    def test_unowned_desktop_is_not_removed(self):
        path = os.path.join(hako.APPS_DIR, "hako-hermes.desktop")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nName=Someone else\nExec=/bin/true\n")
        hako._remove_launcher("hermes")
        self.assertTrue(os.path.exists(path))

    def test_managed_desktop_is_removed(self):
        path = os.path.join(hako.APPS_DIR, "hako-hermes.desktop")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\nName=Hermes (Hako)\nX-Hako-Managed=true\n")
        wrapper = os.path.join(hako.BIN_DIR, "hako-hermes")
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
        icon = os.path.join(hako.ICON_DIR, "custom-x.png")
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

    def test_remove_launcher_ignores_unowned_wrapper(self):
        wrapper = os.path.join(hako.BIN_DIR, "hako-x")
        with open(wrapper, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/bash\necho user file\n")
        hako._remove_launcher("x")
        self.assertTrue(os.path.exists(wrapper))

    def test_tui_desktop_uses_omarchy_terminal_app_id(self):
        defn = {
            "id": "hermes", "name": "Hermes", "tagline": "Test", "type": "tui",
            "container": "hako-hermes",
        }
        icon = os.path.join(hako.ICON_DIR, "hermes.png")
        open(icon, "w").close()
        path = hako._write_desktop("hermes", defn, icon)
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("--app-id=TUI.hako.hermes", content)
        self.assertNotIn("--app-id=Hako.", content)


class IconOverrideTests(unittest.TestCase):
    VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self._saved = hako.ICON_OVERRIDE_DIR
        hako.ICON_OVERRIDE_DIR = os.path.join(base, "overrides")
        os.makedirs(hako.ICON_OVERRIDE_DIR)

    def tearDown(self):
        hako.ICON_OVERRIDE_DIR = self._saved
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

    def test_override_lookup_and_reset_cleanup(self):
        defn = {"id": "hermes", "icon": "/default/hermes.png"}
        self.assertEqual(hako._box_icon_effective(defn), "/default/hermes.png")
        first = os.path.join(hako.ICON_OVERRIDE_DIR, "hermes-aaaa.png")
        with open(first, "wb") as fh:
            fh.write(self.VALID_PNG)
        self.assertEqual(hako._box_icon_effective(defn), first)
        self.assertEqual(hako._override_icon_files("hermes"), [first])
        self.assertEqual(hako._override_icon_files("hermes-extra"), [])


if __name__ == "__main__":
    unittest.main()
