# Changelog

## 1.2.0 — 2026-12-20

### Added
- **Box type badges & explanations**: Cards and the detail drawer show `Agent · TUI` (Hermes), `Agent · Web UI` (OpenClaw), `GUI app`, `TUI app` or `Empty box`; the detail drawer, Help overlay, New box chooser, Edit box dialog and header tagline explain what each type is and how it opens (TUI terminal, Web UI dashboard, GUI window, Empty workbench).
- **One Edit box dialog**: pressing `e` (**Edit box — icon, title & notes…**) edits icon, title, tagline, description/notes and (for app boxes) launch command in one place, with type info and Save/Cancel semantics. Choosing a file or resetting the icon previews the change; saving commits metadata + command + icon through one transactional backend path, rewrites the launcher once, and rolls back on failure. The duplicate `m` / info dialog and separate icon-update RPCs were removed.
- **Per-box and all-box Settings with full Incus profile inventory**: Settings now has **This box** (RAM/CPU/processes/swap/autostart overrides with inherited-vs-override sources, per-field Reset, source-aware effective chips), **All Hako boxes** (`hako-agent` defaults without erasing overrides), and **Incus profiles** (every profile on the host with role, usage, config/device summaries, selected box profile chain; read-only except Hako-managed defaults). Per-box overrides live in Incus instance config with transactional rollback; profile defaults are validated/persisted in `settings.json` with profile rollback; Ctrl+1/2/3 switches tabs.
- **Split large files for maintainability**: `hako.py` is now a thin CLI/RPC entrypoint over `hako_core/` modules (`config`, `common`, `profiles`, `containers`, `icons`, `apps`, `launchers`, `agents`, `installs`, `runtime`, `rpc`), and `App.qml` renders extracted `ui/` components (cards, detail drawer, setup screen, dialogs, overlays). `scripts/install-local.sh` copies the new directories.
- **Box info & icon transactional save**: built-in overrides stay in `~/.local/state/hako/meta/<id>.json`, custom/empty defs update in place, icon overrides live in `~/.local/state/hako/icons/overrides/`; internal IDs/containers/workspaces remain unchanged.
- **Single-app polish**: **Any app** is now **Single app**; better `.desktop` selection/scoring, `StartupWMClass` and `Path` support, GUI launch logging to `/root/.hako/gui.log`.
- **One New box flow**: a single **New box** button in the boxes-grid header (`n`; `a` opens the same dialog directly on Single app) replaces the separate Add and Empty cards/dialogs. The chooser has three tabs:
  - **Agent box** (`1`) — Hermes / OpenClaw rows with icons, taglines and *Already boxed* status; boxes the selected unboxed agent.
  - **Empty box** (`2`) — named on-demand workbench with live container/workspace preview and inline validation errors.
  - **Single app** (`3`) — the Arch/Omarchy package search with suggestions, descriptions and optional launch command override.
- **Named Empty boxes**: create as many as you like with chosen names (1–32 chars, starting alphanumeric, letters/numbers/spaces `._-`, no `..`). Each becomes container `hako-empty-<slug>`, workspace `~/Agents/empty-<slug>`, and definition `~/.local/state/hako/custom/empty-<slug>.json`; duplicate names/containers are rejected. No fixed built-in Empty box anymore.
- **Refined box-spirit icon**: an open mint crate with its cream lid hinged ajar and a small box spirit peeking over the front rim, with a deeper teal tile with inner rim/glow used on the main page and launchers. Empty box cards keep the distinct amber crate + `>_` icon. `ICON_VERSION` is bumped to `"4"` so existing launcher badges refresh.
- **Live, moving progress**: `agent.install` now seeds the job synchronously (`_begin_job`) so the overlay appears immediately. Progress is monotonic across steps, pacman `(n/total)` counters advance within the active step (`_set_active_progress`) instead of jumping backwards, and the backend publishes live detail lines for profile check, image download/container creation, cloud-init wait seconds, package output and wiring. The QML progress track combines solid fill with a continuously sweeping highlight, so unmeasured phases never look frozen.
- **Custom box icons**: **Edit box…** (`e`) on any boxed agent, app or Empty box includes icon editing — choose a local PNG/SVG/JPG/WebP file **or** paste a full image/website URL, with an inline clickable link to [dashboardicons.com](https://dashboardicons.com/) (opens in your browser) for copying full PNG/SVG icon links. Website URLs auto-fetch the site icon (apple-touch-icon → `/apple-touch-icon.png` → icon links → Google favicon, like Omarchy's webapp installer); downloads are validated, size-capped, retried once on transient 403/429/5xx, and converted into a private hash-named PNG override under `~/.local/state/hako/icons/overrides/`, updating the card and (for agent/app boxes) rebuilding the badged launcher icon. **Reset to default** inside the dialog restores the original icon (the duplicate `E` action was removed); removing a box cleans up overrides. Custom app boxes with no shipped icon now fetch their package homepage icon before falling back to a monogram.
- Tests for monotonic progress and detail snapshots (`JobProgressTests`); workspace reconciliation tests; docs, manifest, screenshots and preview regenerated for 1.2.0.

### Changed
- **Arrow-key tab navigation**: `←`/`→` move between Agent box, Empty box and Single app from every mode, including the Empty box name field, package search and launch-command override (they edit the caret first and switch tabs at the field edges; empty fields switch immediately). Footer hints and keyboard docs updated.
- **Default-sized bar icon**: `BarWidget.qml` now uses Omarchy's `BarIconButton` with `Style.bar.*` slot/canvas/size tokens, a compact bold colored `assets/bar-mark.svg` badge held at ~10px, a smaller boxed count (`Style.font.bodySmall`), and no pulsing running dot. The main-page header, setup screen, working overlay and New box dialog use the colored `assets/badge.png` directly.
- Grid cards are real boxes only; the New box button lives in the grid header and the dialog switches modes with `1`/`2`/`3`, `←`/`→`, mouse tabs, and `Tab` from the Empty box field.
- After any install, the new box is selected automatically when the job completes.
- Empty box creation API: `agent.install` `{id:"empty", name}`; the fixed `empty` catalog definition and `hako-empty` container are gone.

### Fixed
- **Keyboard navigation in dialogs**: Settings now supports full keyboard movement — `←`/`→` switch between **This box**, **All Hako boxes** and **Incus profiles** (plus `Ctrl+1/2/3`), `↑`/`↓` and `Tab`/`Shift+Tab` move through every field, toggle, Reset and footer button (with wrap), Reset actions restore focus to their field, **Incus profiles** selects with `↑`/`↓`/`Home`/`End` and scrolls the selected row into view, `PageUp`/`PageDown` scroll, and `Esc` closes from any control. Text fields move the caret first and switch tabs at the edge. **Edit box** gets a complete Tab/Shift+Tab chain across all fields and buttons plus `Esc` from every control; **New box** handles Shift+Tab from fields; **Help** scrolls with arrows/`PageUp`/`PageDown`/`Home`/`End`.
- **Stable host launcher paths**: managed wrappers now target the installed plugin (`~/.config/omarchy/plugins/io.github.0-minus-0.hako/hako.py`) instead of whichever repo/dev copy last rewrote them; `system.status` migrates existing managed wrappers. Editing a box also refreshes cached runtime metadata (`name`, `tagline`, `command`, `type`), and status sync repairs stale entries such as Zed's missing `--new`.
- **Workspace reconciled on every open (alias at `/root/workspace`)**: `/workspace` remains the canonical mount of `~/Agents/<agent>`, while existing and new boxes get `/root/workspace -> /workspace` as a convenience alias for tools that start in `$HOME=/root`. Hako creates it only when absent and never clobbers a real file/directory or different symlink. Opening/setup/shell/gateway/attach paths ensure the host folder exists before start, verify and repair the Incus `workspace` device (`type=disk`, `source=~/Agents/<id>`, `path=/workspace`), reapply ACLs while the container is running (deferring instead of widening permissions when stopped), and snapshot restores re-reconcile a running box. `/root` otherwise stays private container state; `HOME` is never moved. Help overlay, `/root/.hako/about`, README and docs now explain the alias and Incus's raw `/root` default cwd.
- **Root-rejecting GUI apps**: Single-app detection and command edits now add `env ZED_ALLOW_ROOT=true` for Zed (`zeditor`), existing custom boxes migrate automatically on status refresh, `_command_valid` checks the executable after `env` prefixes, and `_open_gui` normalizes leading `VAR=value` commands.
- **Clipboard between host and box terminals**: Hako terminal windows now use `TUI.hako.*` app IDs so Hyprland tags them `terminal` and Omarchy's `SUPER+C/V` universal clipboard sends terminal copy/paste shortcuts; existing managed TUI launchers are migrated automatically. `wl-clipboard` is included in the profile and Empty box packages, and installed best-effort in older boxes on first terminal open so `wl-copy`/`wl-paste` work through the Wayland proxy.
- Progress line freezing during new-container creation and first boot; pacman progress no longer jumps back to 18% when a new step starts.
- Brief overlay flicker after starting an install (stale non-running status race).
- QML placeholder/null binding warnings and the checkpoint value TypeError on boxes without snapshots.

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
