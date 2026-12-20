# AGENTS.md — contributor guide for Hako

For humans and coding agents changing Hako. Read this first.
Short version: stdlib-only backend, stable JSON-RPC method names, test through the stdin pipe, always restart the shell after edits.

This repository is the canonical source and the plugin root (one plugin per repository for the Omarchy marketplace).

```bash
python3 -m unittest discover -s tests -v   # portable checks
scripts/install-local.sh                   # copy into plugins dir + restart shell
omarchy plugin validate .                  # manifest/schema check
```

## 1. What this is

An Omarchy shell plugin (`io.github.0-minus-0.hako`, kinds `bar-widget` + `overlay`) that gives each AI agent a full Arch Linux machine inside an **Incus system container** and wires badged host launchers.

- Entry points: `App.qml` (overlay controller + `ui/` components), `BarWidget.qml` (bar), `hako.py` (thin CLI/RPC entrypoint over `hako_core/` modules).
- Plugin IPC target: `io.github.0-minus-0.hako`.
- Containers: `hako-hermes`, `hako-openclaw`, named `hako-empty-<slug>`, `hako-custom-<slug>` (prefix `hako-`).
- Profile: `hako-agent` rendered from `profile/hako-agent.yaml` (placeholders `__UID__`, `__GID__`, `__RUNTIME_DIR__`, `__WAYLAND_DISPLAY__`, `__X11_SOCKET__`, `__LIMITS_MEMORY__`, `__LIMITS_SWAP__`, `__LIMITS_EXTRA__`, `__BOOT_AUTOSTART__`), imported automatically by `_prepare_profile()`.
- Image: `images:archlinux/cloud`.
- Workspace: `~/Agents/<agent>` ↔ `/workspace`, shared with ACLs (`_prepare_workspace`).
- State: `~/.local/state/hako/` (`install.log`, `install.full.log`, `settings.json`, `profile.sha256`, `icons.version`, `custom/<id>.json`, `meta/<id>.json`, `runtime/<id>.json`, `icons/<id>.png`, `icons/overrides/<id>-<hash>.png`).
- Icons: `assets/badge.svg` → `badge.png` (colored teal box-spirit tile used on the main page, setup/working overlay and launcher composites), `assets/bar-mark.svg` (compact bold colored badge mark for the ~10px bar slot), `assets/logo.svg` → `logo.png`/`icon.png` (monochrome master mark), `assets/agents/{hermes,openclaw,empty}.png` (Empty box = amber crate + `>_`). Regenerate rasters with `scripts/make-icons.sh`; launcher/custom icon refresh is versioned by `ICON_VERSION = "4"`.
- Bar widget: `BarWidget.qml` uses `BarIconButton` with Omarchy's `Style.bar.*` icon slot/canvas/size tokens, shows the boxed count with `fontSize: Style.font.bodySmall`, and does not draw a running-dot animation.

## 2. Data flow

```
BarWidget.qml ─┐
               ├─ lib/rpc.js ── stdin/stdout JSON lines ── hako.py ── incus CLI
App.qml ───────┘   (one bridge process per component)      (thread pool)
```

- QML side: each component owns a `Quickshell.Io.Process`; `lib/rpc.js` (no `.pragma library`) handles configure/attach/call/handleLine and the pre-start queue.
- Backend modules: `hako_core/{config,common,profiles,containers,icons,apps,launchers,agents,installs,runtime,rpc}.py`; `hako.py` re-exports their `__all__` names for compatibility and owns `_handle`/CLI.
- QML components: `ui/{ActionRow,FactRow,BoxCard,DetailDrawer,SetupScreen,ProgressOverlay,WorkingOverlay,HelpOverlay,NewBoxDialog,SettingsDialog,InfoDialog,IconDialog}.qml`; each takes `property var app` bound to `app: root` (child rows inside `DetailDrawer` get `app: detailCard.app`).
- Wire protocol: `{"id": "<str>", "method": "<name>", "params": {…}}` → `{"id": …, "result": …}` or `{"id": …, "error": {"message": …}}`.
- `main()` reads lines and dispatches to a 6-thread pool through `_handle()`/`_METHODS`. Installs run on their own thread and report through `_job`.
- CLI modes (used by host launchers): `hako.py --attach <agent>` (TUI: `os.execvp` into `incus exec`) and `hako.py --open <agent>` (dashboard/GUI/empty shell).

- Terminal app IDs: all Hako terminal windows (box shell, agent TUI, setup, host setup and TUI `.desktop` launchers) must use `TUI.hako.*`; Omarchy's Hyprland terminal tag matches `TUI.*`/`org.omarchy.*` and drives `SUPER+C/V` terminal copy/paste. `_migrate_terminal_launchers()` rewrites old managed `--app-id=Hako.` launchers on `system.status`. Profile and Empty box packages include `wl-clipboard`; `_ensure_clipboard_tools_async()` best-effort installs it in older boxes on terminal/workbench open.
- Icon overrides must remain validated/converted into `ICON_OVERRIDE_DIR` (never trust user paths or URLs directly in QML/desktop files). Icon URLs: http/https only, revalidate redirects, 10 s timeout, 4 MB cap, validate downloaded magic; reject SVG script/entity/external refs. Default custom-app icon fallback order: package icon → package homepage/website icon → monogram.

## 3. Backend rules

1. **Stdlib only.** No third-party Python in `hako.py` or `hako_core/`.
2. **Incus through the CLI**, always with `stdin=DEVNULL` unless feeding input (a child that inherits the open RPC stdin pipe can hang — this bit us).
3. **Commands inside a box run as root** via `incus exec <box> -- bash -lc "<cmd>"` (login shell applies `/etc/profile` GUI env and the `/root/.local/bin:/root/.openclaw/bin` PATH).
4. **Keep `_METHODS` names stable.** Add new methods there; don't rename existing ones.
5. **Validate everything crossing RPC**: ids `^[a-z0-9][a-z0-9._-]{0,48}$`, packages `^[a-z0-9@_+][a-z0-9@_+.-]{0,79}$` (no leading `-`), snapshots `^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$`, containers `^hako-[a-z0-9][a-z0-9._-]{0,48}$`, search queries `^[a-z0-9@_+][a-z0-9@_+.-]{1,39}$`, named Empty boxes `^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$` (trimmed, no `..`; slug via `_slug_for`).
6. **Sanitize container-sourced metadata** with `_clean_meta` before writing host `.desktop` files (no newlines/control chars). User metadata edits go through `_clean_info_single` / `_clean_info_multiline` with length limits; app launch command edits are validated inside the box. Built-in metadata overrides live in `META_DIR/<id>.json` and are removed when reset to `CATALOG` values.
7. **Settings are a fixed whitelist.** `settings.update` accepts only memory MiB (bounded by host RAM), CPU cores (bounded by host CPUs), max processes (0 or 64..65536), swap and autostart booleans; never arbitrary Incus keys or security settings. Persist privately in `SETTINGS_FILE`, roll back on Incus failure.
7. **Ownership markers**: host launchers carry `X-Hako-Managed=true` and `Managed by hako`; `_remove_launcher` refuses to delete files without them. Never write host files that overwrite unowned user files.
8. **Never guess a launch command.** For custom packages use `.desktop` `Exec=` if valid, otherwise resolve binaries from `pacman -Qlq`, then validate with `command -v` / `test -x` inside the box (checking the real executable after any `env` prefix/assignments). Icons come from the package desktop `Icon=`/theme lookup, are format/size validated, converted on the host into `STATE_DIR/icons/`, with a generated monogram fallback.
   - **Root-rejecting GUI apps** get documented env overrides via `ROOT_GUI_ENV` / `_apply_root_gui_env()` on install, command edits, and `_migrate_root_gui_commands()` on `system.status` (Zed: `env ZED_ALLOW_ROOT=true zeditor`); `_normalize_gui_command()` keeps leading `VAR=value` valid after `nohup`.
   - **Package search is host-side**: `pacman -Ss --color never` with `LC_ALL=C`, literal regex escape, 60 s bounded cache, ranking in `_parse_pacman_search` (Omarchy repo/installed bonus). AUR is not searched.
9. **No download-and-execute installers, no passwordless user rules, no predictable `/tmp` PID/control files** in this repo — the marketplace Automated Security Baseline scans every script/config/README. Agent packages come from signed Omarchy/Arch repos (`hermes-desktop`, `openclaw`).
10. **Failure degrades, never crashes the bridge.** `_handle` converts exceptions into `error.message`; install failures land in `_job` with `success: false`.
11. **No symlinks inside the plugin dir**, no `omarchy.*` id.

## 4. Method catalogue

| Method | Params | Returns |
|--------|--------|---------|
| `ping` | — | `{ok: true}` |
| `system.status` | — | incus/tool/profile readiness, `ready`, current `job`, `settings`, `defaults`, `host`, `profile` summary; auto-imports/updates profile, refreshes launcher/custom icons (icon version) and migrates terminal/root-GUI commands when Incus is reachable |
| `system.host_setup` | — | starts `scripts/host-prepare.sh` in a floating terminal |
| `settings.get` | — | `{settings, defaults, host, profile}` (`profile`: name, shared flag, boxes, running, limits preview lines, command) |
| `settings.update` | `{memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}` | validated (host bounds) → private `settings.json` → `_prepare_profile(force=True)`; rolls back file on Incus failure; clears per-container `boot.autostart` when changed; returns settings payload + `profile_result` |
| `agents.list` | — | builtin + custom agent rows (see below) |
| `packages.search` | `{query, limit?}` | `{query, results: [{name, repo, version, description, installed}]}` from host `pacman -Ss` |
| `agent.install` | `{id:"hermes"\|"openclaw"}`, `{id:"empty", name}`, or `{id:"custom", package, command?}` | validates, seeds the job synchronously (`_begin_job`), starts background box job |
| `agent.setup` | `{id}` | runs the agent's setup wizard in a terminal inside the box (OpenClaw watcher marks setup done when config appears); errors if the box has no setup wizard |
| `agent.open` | `{id}` | TUI → terminal; OpenClaw → gateway + proxy + browser dashboard; custom GUI → launches app; Empty box → root terminal in the box |
| `agent.shell` | `{id}` | root terminal in box at `/workspace` |
| `agent.workspace` | `{id}` | opens `~/Agents/<id>` with `xdg-open` |
| `agent.gateway` | `{id, action: start\|stop\|status}` | `{gateway: bool}` (OpenClaw) |
| `agent.snapshot` | `{id, action: list\|create\|restore\|delete, name?}` | `{snapshots: [...]}` |
| `agent.import_host` | `{id}` | copies host `~/.hermes` or `~/.openclaw` config (excluding runtime/code/tools) into `/root` via tar pipe |
| `agent.pick_icon` | `{id}` | Omarchy portal file chooser → validates/converts PNG/SVG/JPG/WebP (max 4 MB, no symlink/SVG script/external refs) → private override PNG + refresh card/launcher |
| `agent.set_icon_url` | `{id, url}` | direct image or website auto-discovery (apple-touch-icon → `/apple-touch-icon.png` → icon links → Google favicon) with http/https-only, redirect validation, 10 s timeout / 4 MB cap → override PNG + refresh |
| `agent.reset_icon` | `{id}` | deletes override file and restores original card/launcher icon |
| `agent.update_info` | `{id, name, tagline, description, command?}` | validates display info (60/140/800) and app command inside box → custom JSON or built-in `meta/<id>.json`; rewrites launcher/wrapper display name |
| `agent.remove` | `{id}` | removes launcher (if any) + deletes container; workspace kept; custom/empty def, meta override, runtime file, cached custom icon and icon overrides removed |
| `install.status` | — | job snapshot |
| `log.tail` | `{lines}` | `{text}` (clamped 1..1500, redacted) |

Agent row fields: `id, name, vendor, tagline, description, builtin, container, type, kind, kind_label, mode, mode_label, badge_label, icon, custom_icon, boxed, exists, status, ipv4, configured, gateway, mem_anon, mem_file, mem_current, workspace, workspace_exists, snapshots, has_host_config, package, command`. `type` is `tui`, `gui` or `empty`; `_box_kind()` yields labels `Agent · TUI`, `Agent · Web UI`, `GUI app`, `TUI app`, `Empty box`.

## 5. Job model

`_job` guarded by `_job_lock`; `agent.install` calls `_begin_job()` synchronously before starting the worker thread so `install.status` is never a stale non-running snapshot. Steps: **Preparing → Container: \<name\> → Installing \<Name\> → Wiring launcher** (named Empty box uses **Installing base tools → Wiring workspace**). `_mark()` moves steps with a monotonic progress floor; `_set_active_progress()` maps pacman `(n/total)` (parsed in `_stream()`) inside the active step and never moves backwards. `_ensure_container()`/`_wait_ready(on_wait=…)` publish live detail lines for image download/container creation and cloud-init wait seconds. `_stream()` strips ANSI, filters noise (cloud-init/pacman noise included), redacts secrets, writes `install.log` (UI) and `install.full.log` (debug). QML draws solid fill plus the moving `progressRunner` highlight, detail, steps, elapsed time and log; the overlay stays visible after finish (`showResult` + `dismissedFinished`) and polls `install.status` + `log.tail`.

## 6. Built-in agents

- **hermes**: pacman `hermes-desktop`; reads `/opt/hermes-desktop/resources/install-stamp.json` for the pinned upstream commit/branch; runs `/usr/share/hermes-desktop/install.sh --skip-setup --branch … --commit … --force-commit --hermes-home /root/.hermes` as root (FHS layout: command `/usr/local/bin/hermes`, code `/usr/local/lib/hermes-agent`, data `/root/.hermes`). Setup: `hermes setup`. Open: `hermes` TUI.
- **openclaw**: pacman `openclaw`; runs `/usr/share/openclaw/install-cli.sh --install-method npm --prefix /root/.openclaw --version /usr/share/openclaw/openclaw.tgz --no-onboard`. Gateway: `openclaw gateway run --allow-unconfigured --bind loopback --port 18789` detached; dashboard via `openclaw dashboard --json` (`browserUrl`) through proxy device `hako-ui` (`127.0.0.1:<host port>` → container 18789). Setup: `openclaw onboard --flow quickstart --skip-daemon --skip-ui` under a watcher that stops it once `/root/.openclaw/openclaw.json` is written.
- **empty**: named agentless workbenches created on demand from **New box** → Empty box (`_empty_def_for_name`, `_valid_empty_name`); there is no fixed built-in `empty` in `CATALOG`. Container `hako-empty-<slug>`, workspace `~/Agents/empty-<slug>`, definition stored in `CUSTOM_DIR/empty-<slug>.json`, type `empty`, no setup wizard, no launcher (skip `_wire_agent`), primary action is `agent.shell`. Multiple differently named boxes can exist; duplicates are rejected. Installs `EMPTY_BOX_PACKAGES` (`base-devel git nodejs npm python python-pip yay openssh ripgrep`) and touches the setup marker. `configured` is true for `type == "empty"` and non-builtin custom defs.

Setup-done marker: `/root/.hako/setup-done` (touched after wizard; Hermes has default `config.yaml`/`.env` at install time so file-presence is not enough). `yay` is installed in the profile `runcmd` after the Omarchy keyring is trusted (it is an Omarchy-repo package, so it cannot be in cloud-init `packages:`).

## 7. QML map

- `App.qml`: overlay controller plus `ui/` components (cards show a kind badge; detail drawer shows `kind` + `package`; setup screen; Settings, box-info, icon and New box dialogs; progress/working/help overlays). `systemReady` → setup card (checklist + Set up Hako/Recheck) or main split: grid header with `YOUR BOXES` count, one **New box** button and **Settings** button, 2-column card grid (`root.cards = agents` only — no placeholder card) + detail drawer (facts/chips/actions/checkpoints). State: `selectedIndex`, `focusSection` (`grid` | `detail`), `detailIndex`, `showResult`, `dismissedFinished`, `working`, single New box dialog state (`createOpen`, `createMode` = `agent`|`empty`|`app`, `createAgentSel`, `createAgentError`, `emptyName`, `emptyError`, `addPackage`, `addCommand`, `addError`), help/confirm flags, `settings`/`settingsDefaults`/`hostResources`/`profile`. `handleKey()` routes all keys; mouse handlers mirror them. Dialog helpers: `openCreate(mode)`, `closeCreate()`, `setCreateMode(mode)`, `cycleCreateMode(dir)`, `focusCreateMode()`, `fieldArrowNav(field, dir, event)`, `nextBoxableAgent()`, `moveCreateAgent()`, `submitCreate()`; `root.agentChoices` filters built-in agents (`a.builtin === true`) and `root.hasBoxableAgent` disables the agent action when both are boxed. Single app autocomplete state: `pkgResults`, `pkgSearching`, `pkgSearchError`, `pkgSel`, `pkgQuery`, `pkgNavigated`, `addSuggestOpen`; debounce timer `pkgSearchTimer` (180 ms, calls `packages.search` with `limit: 6`). `actionsFor()` special-cases `a.type === "empty"` (terminal primary, no setup/open agent) and adds the shared boxed `icon` (key `e`, Change icon…) and `info` (key `m`, Edit box info…) actions once for all boxed cards; reset lives only in the change-icon dialog. The change-icon modal state is `iconOpen`, `iconBoxId`, `iconBoxName`, `iconPreview`, `iconUrl`, `iconError`, `iconBusy`, `iconHasCustom`, `iconSeq`; helpers `openIconDialog()` (reuses `resetIconDialogState()`), `closeIconDialog()`, `submitIconUrl()` (agent.set_icon_url), `pickIconFile()` (hides overlay, agent.pick_icon, reopens/reselects), `resetIconFromDialog()`, `finishedIconUpdate()`. The dialog includes a clickable `dashboardicons.com` link that opens `https://dashboardicons.com/` with `Qt.openUrlExternally`. Box-info dialog state is `infoOpen`, `infoBoxId`, `infoName`, `infoTagline`, `infoDescription`, `infoCommand`, `infoCanCommand`, `infoError`, `infoBusy`, `infoSeq`; helpers `openInfoDialog()`, `closeInfoDialog()`, `submitInfo()`, `resetInfoDialogState()`; fields handle Esc/Enter and `infoDescriptionField` is a `TextEdit` (Ctrl+Enter saves). Settings dialog state is `settingsOpen`, `settingsMemory`, `settingsCpu`, `settingsProcesses`, `settingsSwap`, `settingsAutostart`, `settingsError`, `settingsBusy`, `settingsSeq`, `settingsShowProfile`; helpers `openSettingsDialog()`, `closeSettingsDialog()`, `resetSettingsDefaults()`, `submitSettings()`, `resetSettingsDialogState()`; opened by key `,` or header button. The Settings dialog explains the shared `hako-agent` profile applies one per-box limit to every box, shows box usage and a toggled read-only limits preview. `limitChips` reflects live RAM/CPU/process limits. `modalOpen` includes `iconOpen`, `infoOpen`, `settingsOpen`; `handleKey()` and per-field handlers route Esc/Enter. Components expose `editingText`, `focusFirstField()`/`focusAdd()`/`focusEmpty()` for key/focus handoff (`focusMain()`). Progress overlay draws `progressTrack` (solid fill) + `progressRunner` (continuous highlight animation) + live `job.detail`, steps, elapsed and log.
- `BarWidget.qml`: compact colored `bar-mark.svg` badge + boxed count via `BarIconButton` (Omarchy `Style.bar.*` sizing, `Style.font.bodySmall` count, no pulsing dot); click toggles `omarchy-shell shell toggle io.github.0-minus-0.hako`.
- New box keyboard: `handleKey()` cycles tabs with `←`/`→` when the chooser has focus; each text field calls `fieldArrowNav(field, dir, event)`, which moves the caret normally and cycles tabs only at the field's start/end (or immediately when empty).
- Theme tokens: `import qs.Commons as Commons`, use `Commons.Color.menu.*`, `Commons.Color.urgent`, `Commons.Color.warning`, `Style.*`, `Util.alpha/fileUrl`. Don't use unqualified `Color.*` (Qt 6.12 shadows it).
- Asset paths resolve via `Qt.resolvedUrl(".")` → `root.pluginDir`, so the plugin folder name does not matter.

## 8. Host wiring

- `~/.local/bin/hako-<id>` — wrapper invoking `hako.py --attach <id>` (TUI) or `--open <id>` (GUI/OpenClaw).
- `~/.local/share/applications/hako-<id>.desktop` — badged launcher (`Name=<Name> (Hako)`), `X-Hako-Managed=true`, `X-Hako-Agent`, `X-Hako-Container`, `X-Hako-Type`, `X-Incus-Container`.
- `~/.local/share/icons/hako/<id>.png` — agent icon composited with `assets/badge.png`.
- `~/.local/state/hako/custom/<id>.json` — custom box definitions AND named Empty box definitions (`empty-<slug>.json`).
- `~/.local/state/hako/icons/<id>.png` — extracted app icon for a custom box card (fallback monogram tile); `~/.local/state/hako/icons/overrides/<id>-<hash>.png` — validated/converted user icon override chosen via `agent.pick_icon` (private 0600; `_box_icon_effective()` prefers it for cards and `_wire_agent` badged launchers). `_refresh_icons_if_needed()` updates launcher composites and legacy custom boxes once per `ICON_VERSION` (`"4"` currently, stored in `STATE_DIR/icons.version`). Named Empty boxes get no launcher files.
- `~/.local/state/hako/runtime/<id>.json` — icon/desktop/wrapper paths, OpenClaw `proxy_port`.
- Never delete the workspace folder on remove.

## 9. Test sequence for any change

```bash
cd <repo>
python3 -m py_compile hako.py hako_core/*.py
python3 -m unittest discover -s tests -v
(printf '%s\n' '{"id":1,"method":"system.status","params":{}}' '{"id":2,"method":"agents.list","params":{}}' '{"id":3,"method":"packages.search","params":{"query":"btop"}}'; sleep 10) | python3 -u hako.py
omarchy plugin validate .
scripts/install-local.sh
omarchy-shell shell summon io.github.0-minus-0.hako '{}'
omarchy-shell shell hide io.github.0-minus-0.hako
```

Verify a real box when touching install/open paths: open the overlay, check the grid header **New box** button and unified dialog (`n`, `a`, tabs 1/2/3, invalid/duplicate Empty box name error, package search suggestions), then create a named Empty box (~35 s), OpenClaw (~70 s) or Hermes (~4 min). During container creation/cloud-init confirm the progress line's highlight keeps moving and `detail` updates (no QML warnings in `journalctl --user`). Check `~/Agents/<id>` is writable from host and `incus exec <box> -- ... /workspace`, test snapshot create/restore, then `agent.remove` and confirm launcher/def cleanup. Check `scripts/host-prepare.sh` with `bash -n`. Remember to restart the shell so long-lived bridge processes pick up new code. Live UI can be driven with `wtype` and verified with `grim` screenshots; clean up test boxes/workspaces afterward.

## 10. Never-do list

- No third-party Python packages; no socket API for Incus.
- No `omarchy.*` plugin id, no symlinks in the plugin folder.
- Never write host launchers without validating the command and sanitizing metadata first.
- Never overwrite/delete host files lacking Hako's ownership marker.
- Never mount the host home into a box; only the workspace folder.
- Never run an install wizard through QML text fields — launch it in a terminal inside the box (secrets stay in the container).
- Never treat container-sourced icon names/metadata as trusted text: validate icon names, formats and size before converting them.
- Avoid adding download-and-pipe installers or passwordless permission rules anywhere in this repo.
