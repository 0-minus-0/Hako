# Changelog

## 1.0.0 — 2026-12-20

First release — **Hako: your agents, in a box.**

### Added
- Omarchy shell plugin (`io.github.0-minus-0.hako`, bar widget + overlay) that gives every AI agent its own full Arch Linux machine inside an Incus system container.
- Curated agents: **Hermes** (`hermes-desktop` + pinned upstream runtime) and **OpenClaw** (gateway + Control UI), installed from signed Omarchy repo packages — no download-and-pipe installers.
- **Box any agent or app**: enter any Arch/Omarchy package; Hako builds a dedicated `hako-custom-*` box, resolves/validates its launch command and wires a badged launcher.
- Per-box workspace: `~/Agents/<agent>` ↔ `/workspace` with host↔container ACLs; nothing else from the host home is mounted.
- One-click setup card: checks Incus and host tools, guided `host-prepare.sh` terminal for missing Incus, auto-rendered + auto-imported `hako-agent` profile (uid/gid, Wayland/X11/Pulse sockets).
- Agent workflow: official setup wizard in a terminal inside the box, TUI/dashboard/app open, root box terminal, workspace folder, OpenClaw gateway start/stop, host-config import (`Copy host settings & keys`).
- **Checkpoints**: create/restore/delete Incus snapshots from the panel; restore keeps the workspace.
- Card-grid panel with theme-reactive Omarchy tokens (`Commons.Color.*`, `Style.*`), status pills, live gateway dot, isolation chips, action drawer with keyboard + mouse, persistent job/result overlay with live log and copy-log, add-agent dialog, help overlay.
- Bar widget: boxed count + pulsing dot when any box runs; tooltip summary.
- Host launchers `~/.local/share/applications/hako-<id>.desktop` + badged icons; OpenClaw Control UI published on host loopback only through an Incus proxy device.
- Hardening: strict input validation (ids/packages/snapshots/containers), sanitized container metadata, ownership markers before overwrite/delete, secret redaction in logs, private state dir, stdlib-only backend.
- Tests (`tests/test_hako.py`), `scripts/install-local.sh`, `scripts/make-icons.sh`, README, AGENTS.md.
