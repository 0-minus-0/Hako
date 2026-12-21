# Changelog

## 1.2.11 — 2026-12-21

### Security
- **Legacy generic desktop devices are surface-only/manual.** Hako no longer migrates or removes generic `gpu`/`pulse`/`wayland`/`x11` local devices (including old-endpoint proxies). It manages only its reserved `hako-desktop-*` devices tracked in `user.hako.desktop_devices`. Any legacy-shaped generic device is detected without modification: enabling/startup with desktop off raises an explicit unresolved-legacy error with manual-removal guidance, and disabling removes owned managed devices/flag/tracking but still reports unresolved legacy devices and partial cleanup instead of claiming access was removed.
- **Timed-out add cleanup verifies device identity.** Rollback now records failed add attempts and reads back the resulting local device: if Incus applied the add before timing out and the device's type/options exactly match the attempted Hako spec, rollback removes it; if the device differs, it is preserved and reported as partial cleanup. Added regression tests for unresolved legacy devices (including old endpoints), timeout-add matching cleanup, timeout-add mismatched preservation, and updated rollback read-back expectations (135 tests pass).

## 1.2.10 — 2026-12-21

### Security
- **Desktop access state-machine hardening.** Rollback now removes only devices whose add command actually succeeded, so a failed add cannot delete an unrelated device that appeared under a reserved name; leftover differences are surfaced as partial cleanup. Enabling and startup reconciliation reject desktop devices inherited from the shared `hako-agent` profile both before mutation and after read-back. Disable tracking updates use the fresh pre-cleanup read-back, and ownership checks reuse the captured session specs consistently. Added stateful failure-injection tests for every enable and disable command step, crash-leftover cleanup, partial-disable retry across old endpoints, unordered tracking canonicalization, inherited-profile blocking and round-trip admin-device preservation (135 tests pass).

## 1.2.9 — 2026-12-21

### Security
- **Tracked desktop devices remain removable after session endpoint changes.** Added per-box local config `user.hako.desktop_devices` recording managed reserved device names. Ownership now recognizes a reserved device when it is tracked with the expected type, or when its reserved type/stable listen shape matches, even if the current host `WAYLAND_DISPLAY`/`DISPLAY`/`XDG_RUNTIME_DIR` endpoints differ. Enabling replaces stale tracked devices with current endpoints, disabling removes them and verifies read-back even across endpoint changes, and tracking config is restored on rollback and verified/cleared on disable. Added regression tests for old-endpoint disable success/partial cleanup, stale-endpoint enable replacement/rollback and tracking write failure rollback (128 tests pass).

## 1.2.8 — 2026-12-21

### Security
- **Desktop device ownership is explicit and unrelated local devices are preserved.** Managed opt-in devices now use reserved local names (`hako-desktop-gpu`, `hako-desktop-pulse`, `hako-desktop-wayland`, `hako-desktop-x11`) and are treated as Hako-owned only when their name, type and options match the expected spec. Reconciliation, enable and disable leave mismatched/unrelated local devices alone; enabling refuses reserved-name conflicts instead of replacing them. Legacy generic `gpu`/`pulse`/`wayland`/`x11` devices from v1.2.7 are migrated/removed only when they exactly match the plugin's expected configuration.
- **Desktop opt-in rollback and disable verify host state and surface partial cleanup.** Every rollback command result/exit status is checked, then devices and the opt-in flag are read back and compared with the pre-change state. Failed enable/disable cleanup now raises an explicit partial-cleanup error naming leftover devices/flag and command errors instead of silently reporting failure while proxies remain active.

## 1.2.7 — 2026-12-21

### Security
- **Desktop session access is now opt-in per box (off by default).** Removed `gpu`, `pulse`, `wayland` and `x11` devices from the shared `hako-agent` profile, so terminal-only agents and Empty boxes no longer receive host display, clipboard, audio or GPU devices. Enabling desktop access adds those devices as local box devices only after an explicit per-box opt-in (`user.hako.desktop_access`) and a confirmation explaining that apps can connect to the host Wayland/X11 session as the user — seeing/controlling windows and screen contents, using the shared clipboard, audio devices and GPU.
- Added `agent.desktop_access` RPC with rollback/verification; `_ensure_box_desktop_access()` reconciles devices before start/install and rejects devices inherited from the shared profile. Added **Settings → This box → Enable desktop access…**, a GUI-open confirmation prompt when desktop access is off, and desktop-access status in the detail drawer. Docs and agent skill updated.

## 1.2.6 — 2026-12-21

### Removed
- **All host setup automation removed**: deleted the host setup script and removed the `system.host_setup` RPC. Hako no longer ships or invokes any shell scripts, never runs `sudo`, and never installs packages, edits `/etc`, changes groups, enables systemd units, or modifies firewall rules. The plugin only uses existing Incus access and installed host tools.
- **Manual-only setup screen**: the setup card is now a checklist plus **Recheck** (`r`), explaining that Hako never runs sudo or changes the host.
- **Clear manual host setup docs**: README, getting-started, troubleshooting, security, development, contributor guide and agent skill now document manual setup by the owner (or an AI agent guiding them): package installation, `incus-admin` scope and consent, root subordinate IDs, Incus socket, storage init, and scoped UFW rules (DHCP/DNS ports 67/53 plus separate forwarding — never a broad bridge rule).
- **Local dev instructions without scripts**: repository layout and contributor/agent instructions use direct copy/validate/restart commands instead of helper scripts.

## 1.2.5 — 2026-12-21

### Fixed
- **Host-side workspace mount verification**: removed guest-executed `/proc/self/mountinfo` attestation for running boxes. Hako now uses host Incus state only: `_confirm_box_stopped()` stops a non-stopped box and verifies host status `stopped`; `_detach_workspace_device()` only removes a local `workspace` device from a host-confirmed stopped box and verifies from refreshed host state that the device is gone and the box remains stopped.
- **Every reconciliation failure routes through fail-closed cleanup**: validation, profile-inherited device rejection, mismatched-device repair, ACL preparation, and device add are wrapped in one cleanup path. A running box is stopped and host-confirmed `stopped`, its local workspace device is removed and verified absent while stopped, and cleanup errors are reported as combined failures. Mismatched running boxes are repaired via confirmed stop, verified detach, restart, ACL verification, and add; failures stop the box again. Early `_ensure_box_started()` validation and start failures also trigger cleanup.

## 1.2.4 — 2026-12-21

### Fixed
- **Verified workspace detach before start and on failure**: `_ensure_started()` now detaches any existing local `workspace` device and verifies from refreshed Incus state that it is removed before booting a stopped box; the device is re-added only after ACL replacement and verification. A profile-inherited `workspace` device is rejected.
- **No unverified mounts left on running boxes**: workspace removal now checks the remove command result, re-reads container state to confirm the device is gone, and for running boxes verifies `/workspace` is absent from `/proc/self/mountinfo`. Failed ACL preparation or `config device add` triggers verified cleanup instead of ignoring removal errors; if cleanup cannot be verified, a running box is stopped. Snapshot restore and host-config import now reconcile through `_ensure_box_started()` and propagate failures instead of swallowing them.

## 1.2.3 — 2026-12-21

### Fixed
- **Complete ACL replacement and verification**: workspace preparation now replaces the entire access and default ACLs with `setfacl --set` instead of merging named entries, then verifies the effective ACL with `getfacl -n -p` and rejects unexpected users, groups or masks before attaching/opening. Legacy named grants and default entries are removed.
- **Legacy workspaces hardened without a UID map**: when the container root's mapped host UID cannot be read (stopped container or unavailable uid map), Hako now removes legacy ACL grants and resets the workspace to host-only mode `0700` instead of returning with old permissions. `getfacl` was added to `REQUIRED_HOST_TOOLS` alongside `setfacl`.

## 1.2.2 — 2026-12-21

### Fixed
- **Workspace preparation now fails closed**: removed the `0777` fallback when `setfacl` is missing or fails. Scoped ACLs grant only the host UID and the container root's mapped subordinate UID, with group/other access denied; missing/failing `setfacl` raises a clear error and new workspace folders stay `0700`. `setfacl` is now part of `REQUIRED_HOST_TOOLS`, so the setup card reports a missing `acl` package before a box is opened.
- **Verified workspace source path**: Hako now requires `~/Agents` and `~/Agents/<id>` to be real directories owned by the current user, rejecting symlinks, non-directories and paths that resolve outside `~/Agents`. The verified canonical path is used for scoped ACLs and Incus workspace mounts, and workspace opening uses the same validation.

## 1.2.1 — 2026-12-20

### Fixed
- **No partial-upgrade package installs**: `scripts/host-prepare.sh` now installs missing host packages through Omarchy's supported `omarchy-pkg-add` workflow instead of running `pacman -Sy`. If that Omarchy helper is missing, setup stops and asks for a fully updated system or administrator-prepared packages instead of risking a partial upgrade.
- **Explicit `incus-admin` consent with scope**: the setup screen now explains before setup that `incus-admin` gives the desktop account full administrative control over the local Incus daemon — equivalent to root for its containers, profiles, storage and devices — and that Hako adds no passwordless sudo rules. `scripts/host-prepare.sh` asks an explicit y/N question before adding the group and exits without changing anything if declined; existing/administrator-prepared membership is respected and only needs a fresh login when the active session lacks the group.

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
- **Agent support skill**: `skills/hako/SKILL.md` gives users a safe, read-only-first troubleshooting/repair playbook to hand to their own coding agent, covering host setup, idmap/UFW, workspaces, agents/gateway, launchers/icons, updates/removal and code-fix validation.
- Tests for monotonic progress and detail snapshots (`JobProgressTests`); workspace reconciliation tests; docs, manifest, screenshots and preview regenerated for 1.2.0.

### Changed
- **Arrow-key tab navigation**: `←`/`→` move between Agent box, Empty box and Single app from every mode, including the Empty box name field, package search and launch-command override (they edit the caret first and switch tabs at the field edges; empty fields switch immediately). Footer hints and keyboard docs updated.
- **Clean-VM demo assets**: screenshots and marketplace preview regenerated from a fresh Omarchy 4.6 VM (Hermes, OpenClaw with gateway live, opencode, Zed, and an Empty `scratch` workbench; only `default` + `hako-agent` Incus profiles).
- **Default-sized bar icon**: `BarWidget.qml` now uses Omarchy's `BarIconButton` with `Style.bar.*` slot/canvas/size tokens, a compact bold colored `assets/bar-mark.svg` badge held at ~10px, a smaller boxed count (`Style.font.bodySmall`), and no pulsing running dot. The main-page header, setup screen, working overlay and New box dialog use the colored `assets/badge.png` directly.
- Grid cards are real boxes only; the New box button lives in the grid header and the dialog switches modes with `1`/`2`/`3`, `←`/`→`, mouse tabs, and `Tab` from the Empty box field.
- After any install, the new box is selected automatically when the job completes.
- Empty box creation API: `agent.install` `{id:"empty", name}`; the fixed `empty` catalog definition and `hako-empty` container are gone.

### Fixed
- **Broken in-box HOME override fixed**: a module-split refactor had rewritten literal `HOME=/root` prefixes inside container shell commands (package installs for Empty/Single-app boxes, workbench tools, wl-clipboard setup, Hermes/OpenClaw runtime setup) into invalid `config.HOME=/root`, causing new box installs to fail with `config.HOME=/root: No such file or directory` / `Command not found`. Restored real `HOME=/root` environment prefixes and added a regression test rejecting literal `config.HOME=` in container commands.
- **OpenClaw gateway start-after-stop resilience**: OpenClaw can briefly exit a newly started gateway while its offline SQLite maintenance finishes after a stop; `_ensure_gateway` now retries launching until the 120 s readiness deadline instead of failing on the first transient exit, and points failures at `/var/log/hako-gateway.log` inside the box. Added a unit test for the relaunch loop.
- **Fresh-host Incus network/idmap setup**: clean-VM testing caught two host setup gaps — Incus container creation failed without root's subordinate ID range (`root:1000000:1000000000` in `/etc/subuid`/`/etc/subgid`), and Omarchy's default-deny UFW blocked DHCP/DNS/forwarding on `incusbr0`, leaving boxes IPv6-only and cloud-init unable to install packages. `scripts/host-prepare.sh` now adds the idmap range (restarting Incus if running) and allows `incusbr0` only when UFW is active; setup card hides the duplicate `incus` from Host tools. Docs/security/troubleshooting updated.
- **Plugin UI safety — plain text by default**: every dynamic `Text` block now sets `Text.PlainText` (including agent/package names, descriptions, errors, logs and Incus profile data) so markup-shaped content is never interpreted as rich text; the notes `TextEdit` uses plain text too. The only rich-text element is the static dashboardicons link. New unit tests enforce explicit text formats across all QML.
- **Reduce-motion aware animations**: all animation durations now use `Style.duration()` with shared easing tokens; infinite status/progress animations stop under `Style.reduceMotion` (the solid progress fill still works). Unit tests reject raw numeric durations.
- **Fresh-host setup covers all host tools**: `scripts/host-prepare.sh` installs missing signed packages (`incus`, `imagemagick`, `librsvg`, `xdg-terminal-exec`, `desktop-file-utils`, `acl`) before initializing Incus, and `system.status.ready` now requires `tools_missing` to be empty so the setup card surfaces missing tools instead of silently running without them.
- **Requirements and cleanup docs**: README now has an explicit Requirements/external-dependencies section (Omarchy 4.6+, Incus, host tools, `sudo` scope, network/disk) and removal instructions cover managed desktop launchers, wrappers, icons, state and the Incus profile; getting-started/troubleshooting/security docs are aligned.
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
