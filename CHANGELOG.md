# Changelog

## 1.1.0 — 2026-12-20

### Added
- **Package autocomplete in “Add any agent or app”**: type 2+ characters to search Arch/Omarchy package names and descriptions via `packages.search` (`pacman -Ss` ranking with curated/installed bonuses, 60 s cache, validation). Suggestion list shows name, repo, version, installed flag and description; `↑`/`↓` choose, `Tab` fills, `Enter` installs the suggestion (or exact typed name), click/double-click supported; empty/searching/error states; debounced 180 ms.
- **Empty box** built-in card (`hako-empty`): clean Arch workbench with no agent, no setup wizard and no app launcher; explicitly installs `base-devel`, `git`, `nodejs`, `npm`, `python`, `python-pip`, `yay`, `openssh`, `ripgrep`. Primary action opens a root terminal at `/workspace` (`t`/Enter); workspace, checkpoints, restore and remove work like other boxes.
- **New Hako logo**: unique open-box + terminal-prompt mark (`assets/logo.svg`), new teal badge tile (`assets/badge.svg`, `badge.png`), new amber Empty box icon (`assets/agents/empty.svg`, `empty.png`), and refreshed bar/header/setup/working-overlay branding.
- **Real icons for custom boxes**: after install, Hako extracts the package's icon from inside the box (desktop `Icon=`/theme lookup), validates/converts it into private state, uses it on the card and composites it with the Hako badge for the launcher; monogram fallback if the package has no icon.
- **Versioned icon refresh**: launcher icons and existing custom box card icons refresh automatically once per icon-set version.
- **Full documentation** in `docs/`: getting started, how it works, agents and boxes, security model, troubleshooting, development; rewritten README with docs links; updated AGENTS.md contributor guide.
- Optional **launch command override** remains available in the add dialog; search results include package descriptions to help pick unknown names.

### Fixed
- **Fresh-host Incus setup**: `scripts/host-prepare.sh` now runs `incus admin init --minimal` when Incus has no storage pool, so a new install is ready after the `incus-admin` relogin.
- **Profile `yay` claim**: the `hako-agent` profile now actually installs `yay` (in `runcmd`, after the Omarchy keyring is trusted) instead of listing it in cloud-init `packages`, where its signature was untrusted and broke first boot.
- **Add dialog** after `Tab`-completing a suggestion no longer shows a stale “No package found” box; suggestion area hides once a choice is accepted.
- **Custom package launchers** now use the package's real icon plus the Hako badge instead of the generic badge only.
- **Cleaner install log**: harmless cloud-init/pacman noise (`fchownat` on `/sys/kernel/security`, `Operation not permitted`, duplicate `/tmp/.X11-unix` line, third-party key signature notes) is filtered out of the UI log.
- Custom card icon cleanup on box removal; custom removed boxes also delete their cached state icon.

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
