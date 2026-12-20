# AGENTS.md — contributor guide for Hako

For humans and coding agents changing Hako. Read this first.
Short version: stdlib-only backend, stable JSON-RPC method names, test through the stdin pipe, always restart the shell after edits.

This repository is the canonical source and the plugin root (one plugin per repository for the Omarchy marketplace): <https://github.com/0-minus-0/Hako>

For user-facing operation and troubleshooting by another person's coding agent, point it at [`skills/hako/SKILL.md`](skills/hako/SKILL.md). This `AGENTS.md` is the contributor contract for changing Hako's source.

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
- Workspace: `~/Agents/<agent>` ↔ `/workspace`, shared with ACLs (`_prepare_workspace`), plus the convenience symlink `/root/workspace -> /workspace`. `/workspace` is canonical; `/root/workspace` is created only when absent (never clobbers a real path/other symlink). Workspace device/ACLs/alias are reconciled on install and every Hako open/shell/setup/gateway path (`_ensure_box_started` / `_ensure_box_workspace`); `/root` otherwise holds private container config.
- State: `~/.local/state/hako/` (`install.log`, `install.full.log`, `settings.json`, `profile.sha256`, `icons.version`, `custom/<id>.json`, `meta/<id>.json`, `runtime/<id>.json`, `icons/<id>.png`, `icons/overrides/<id>-<hash>.png`).
- Icons: `assets/badge.svg` → `badge.png` (colored teal box-spirit tile used on the main page, setup/working overlay and launcher composites), `assets/bar-mark.svg` (compact bold colored badge mark for the ~10px bar slot), `assets/logo.svg` → `logo.png`/`icon.png` (monochrome master mark), `assets/agents/{hermes,openclaw,empty}.png` (Empty box = amber crate + `>_`). Regenerate rasters with `scripts/make-icons.sh`; launcher/custom icon refresh is versioned by `ICON_VERSION = "4"`.
- Bar widget: `BarWidget.qml` uses `BarIconButton` with Omarchy's `Style.bar.*` icon slot/canvas/size tokens, shows the boxed count with `fontSize: Style.font.bodySmall`, and does not draw a running-dot animation.
- UI safety & motion: every QML `Text` block sets `textFormat: Text.PlainText` (only the static dashboardicons link in `EditBoxDialog.qml` is `Text.StyledText` with a fixed `onLinkActivated`); notes `TextEdit` is `TextEdit.PlainText`. Animations use `Style.duration()`/`Style.easeOut`/shared easing tokens and infinite decorative loops run only when `!Style.reduceMotion`. `tests/test_hako.py` enforces both rules.
- Host readiness: `system.status.ready` requires Incus reachable, the `hako-agent` profile ready and `tools_missing` empty. `scripts/host-prepare.sh` installs missing host packages (`incus`, `imagemagick`, `librsvg`, `xdg-terminal-exec`, `desktop-file-utils`, `acl`) through Omarchy's supported `omarchy-pkg-add` workflow (no `pacman -Sy` partial upgrade), creates root's `/etc/subuid` and `/etc/subgid` idmap range `root:1000000:1000000000` (restarting Incus if running), enables `incus.socket`, asks explicit y/N consent before adding the user to `incus-admin` (which grants full local Incus daemon administrative control; declining makes no changes and allows administrator-prepared access), runs `incus admin init --minimal` when no storage pool exists, and when UFW is active allows only `incusbr0` (`allow in`, `route allow in/out`) for DHCP/DNS/forwarding. Clean-host failures without these: `System doesn't have a functional idmap setup`, and boxes get IPv6-only with UFW-blocked DHCP/DNS.

## 2. Data flow

```
BarWidget.qml ─┐
               ├─ lib/rpc.js ── stdin/stdout JSON lines ── hako.py ── incus CLI
App.qml ───────┘   (one bridge process per component)      (thread pool)
```

- QML side: each component owns a `Quickshell.Io.Process`; `lib/rpc.js` (no `.pragma library`) handles configure/attach/call/handleLine and the pre-start queue.
- Backend modules: `hako_core/{config,common,profiles,containers,icons,apps,launchers,agents,installs,runtime,rpc}.py`; `hako.py` re-exports their `__all__` names for compatibility and owns `_handle`/CLI.
- QML components: `ui/{ActionRow,FactRow,BoxCard,DetailDrawer,SetupScreen,ProgressOverlay,WorkingOverlay,HelpOverlay,NewBoxDialog,EditBoxDialog,SettingsDialog}.qml`; each takes `property var app` bound to `app: root` (child rows inside `DetailDrawer` get `app: detailCard.app`).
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
7. **Settings are a fixed whitelist, at two scopes.** `settings.update_profile` accepts only memory MiB (bounded by host RAM), CPU cores (bounded by host CPUs), max processes (0 or 64..65536), swap and autostart booleans for the shared `hako-agent` profile; persist privately in `SETTINGS_FILE`, roll back on Incus failure, and never clear per-box overrides. `settings.update_box` accepts the same resource fields as per-box local Incus config (`limits.memory`, `limits.cpu`, `limits.processes`, `limits.memory.swap`, `boot.autostart`) — CPU/process overrides are positive bounded values (1..host CPUs / 64..65536) and `null` unsets to inherit; never accept arbitrary Incus keys or security settings. `settings.get` / `system.status` also return every Incus profile read-only from `incus profile list --format json`.
8. **Ownership markers**: host launchers carry `X-Hako-Managed=true` and `Managed by hako`; `_remove_launcher` refuses to delete files without them. Never write host files that overwrite unowned user files.
9. **Never guess a launch command.** For custom packages use `.desktop` `Exec=` if valid, otherwise resolve binaries from `pacman -Qlq`, then validate with `command -v` / `test -x` inside the box (checking the real executable after any `env` prefix/assignments). Icons come from the package desktop `Icon=`/theme lookup, are format/size validated, converted on the host into `STATE_DIR/icons/`, with a generated monogram fallback.
   - **Root-rejecting GUI apps** get documented env overrides via `ROOT_GUI_ENV` / `_apply_root_gui_env()` on install, command edits, and `_migrate_root_gui_commands()` on `system.status` (Zed: `env ZED_ALLOW_ROOT=true zeditor`); `_normalize_gui_command()` keeps leading `VAR=value` valid after `nohup`.
   - **Package search is host-side**: `pacman -Ss --color never` with `LC_ALL=C`, literal regex escape, 60 s bounded cache, ranking in `_parse_pacman_search` (Omarchy repo/installed bonus). AUR is not searched.
10. **No download-and-execute installers, no passwordless user rules, no predictable `/tmp` PID/control files** in this repo — the marketplace Automated Security Baseline scans every script/config/README. Agent packages come from signed Omarchy/Arch repos (`hermes-desktop`, `openclaw`).
11. **Failure degrades, never crashes the bridge.** `_handle` converts exceptions into `error.message`; install failures land in `_job` with `success: false`.
12. **No symlinks inside the plugin dir**, no `omarchy.*` id.

## 4. Method catalogue

| Method | Params | Returns |
|--------|--------|---------|
| `ping` | — | `{ok: true}` |
| `system.status` | — | incus/tool/profile readiness, `ready`, current `job`, `settings`, `defaults`, `host`, `profile` summary, `profiles` + `boxes` resource inventory; auto-imports/updates profile, refreshes launcher/custom icons (icon version), migrates terminal/root-GUI commands, wrapper paths and runtime metadata when Incus is reachable |
| `system.host_setup` | — | starts `scripts/host-prepare.sh` in a floating terminal |
| `settings.get` | — | `{settings, defaults, host, profile, profiles, profiles_error, boxes}` — all Incus profiles (role, usage, config/device summaries) plus each box's effective/inherited values, sources, overrides and nulls |
| `settings.update_profile` | `{memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}` | validated (host bounds) → private `settings.json` → `_prepare_profile(force=True)`; rolls back on Incus failure; never clears per-box overrides; returns resource payload + `profile_result` |
| `settings.update_box` | `{id, overrides: {memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}}` | validates per-box bounds, applies local Incus config (`incus config set/unset`) with `null` = inherit; rolls back changed keys on failure; returns resource payload + `updated_box` |
| `agents.list` | — | builtin + custom agent rows (see below) |
| `packages.search` | `{query, limit?}` | `{query, results: [{name, repo, version, description, installed}]}` from host `pacman -Ss` |
| `agent.install` | `{id:"hermes"\|"openclaw"}`, `{id:"empty", name}`, or `{id:"custom", package, command?}` | validates, seeds the job synchronously (`_begin_job`), starts background box job |
| `agent.setup` | `{id}` | runs the agent's setup wizard in a terminal inside the box (OpenClaw watcher marks setup done when config appears); errors if the box has no setup wizard |
| `agent.open` | `{id}` | reconciles workspace, then TUI → terminal; OpenClaw → gateway + proxy + browser dashboard; custom GUI → launches app; Empty box → root terminal in the box at `/workspace` |
| `agent.shell` | `{id}` | reconciles workspace, then root terminal in box at `/workspace` |
| `agent.workspace` | `{id}` | opens `~/Agents/<id>` with `xdg-open` |
| `agent.gateway` | `{id, action: start\|stop\|status}` | `{gateway: bool}` (OpenClaw) |
| `agent.snapshot` | `{id, action: list\|create\|restore\|delete, name?}` | `{snapshots: [...]}` |
| `agent.import_host` | `{id}` | copies host `~/.hermes` or `~/.openclaw` config (excluding runtime/code/tools) into `/root` via tar pipe |
| `agent.pick_icon_file` | `{id}` | Omarchy portal file chooser → validates image source, returns `{path}` (or canceled) without mutating the box |
| `agent.update_box` | `{id, name, tagline, description, command?, icon_action?: keep\|file\|url\|reset, icon_path?, icon_url?}` | single transactional editor: validates text/command/image first, writes custom JSON or built-in `meta/<id>.json` + optional override PNG, rewires launcher once, rolls back metadata/icons/launcher on failure |
| `agent.remove` | `{id}` | removes launcher (if any) + deletes container; workspace kept; custom/empty def, meta override, runtime file, cached custom icon and icon overrides removed |
| `install.status` | — | job snapshot |
| `log.tail` | `{lines}` | `{text}` (clamped 1..1500, redacted) |

Agent row fields: `id, name, vendor, tagline, description, builtin, container, type, kind, kind_label, kind_description, mode, mode_label, badge_label, open_label, icon, icon_default, custom_icon, boxed, exists, status, ipv4, configured, gateway, mem_anon, mem_file, mem_current, workspace, workspace_exists, snapshots, has_host_config, package, command, resource`. `type` is `tui`, `gui` or `empty`; `_box_kind()` is the single source for labels `Agent · TUI`, `Agent · Web UI`, `GUI app`, `TUI app`, `Empty box` plus the plain-language kind description and open hint. `resource` (boxed rows only) mirrors `{profiles, effective, raw, display, sources, inherited, inherit_display, inherit_sources, overrides, has_override, any_override}`.

## 5. Job model

`_job` guarded by `_job_lock`; `agent.install` calls `_begin_job()` synchronously before starting the worker thread so `install.status` is never a stale non-running snapshot. Steps: **Preparing → Container: \<name\> → Installing \<Name\> → Wiring launcher** (named Empty box uses **Installing base tools → Wiring workspace**). `_mark()` moves steps with a monotonic progress floor; `_set_active_progress()` maps pacman `(n/total)` (parsed in `_stream()`) inside the active step and never moves backwards. `_ensure_container()`/`_wait_ready(on_wait=…)` publish live detail lines for image download/container creation and cloud-init wait seconds. `_stream()` strips ANSI, filters noise (cloud-init/pacman noise included), redacts secrets, writes `install.log` (UI) and `install.full.log` (debug). QML draws solid fill plus the moving `progressRunner` highlight, detail, steps, elapsed time and log; the overlay stays visible after finish (`showResult` + `dismissedFinished`) and polls `install.status` + `log.tail`.

## 6. Built-in agents

- **hermes**: pacman `hermes-desktop`; reads `/opt/hermes-desktop/resources/install-stamp.json` for the pinned upstream commit/branch; runs `/usr/share/hermes-desktop/install.sh --skip-setup --branch … --commit … --force-commit --hermes-home /root/.hermes` as root (FHS layout: command `/usr/local/bin/hermes`, code `/usr/local/lib/hermes-agent`, data `/root/.hermes`). Setup: `hermes setup`. Open: `hermes` TUI.
- **openclaw**: pacman `openclaw`; runs `/usr/share/openclaw/install-cli.sh --install-method npm --prefix /root/.openclaw --version /usr/share/openclaw/openclaw.tgz --no-onboard`. Gateway: `openclaw gateway run --allow-unconfigured --bind loopback --port 18789` detached; dashboard via `openclaw dashboard --json` (`browserUrl`) through proxy device `hako-ui` (`127.0.0.1:<host port>` → container 18789). Setup: `openclaw onboard --flow quickstart --skip-daemon --skip-ui` under a watcher that stops it once `/root/.openclaw/openclaw.json` is written.
- **empty**: named agentless workbenches created on demand from **New box** → Empty box (`_empty_def_for_name`, `_valid_empty_name`); there is no fixed built-in `empty` in `CATALOG`. Container `hako-empty-<slug>`, workspace `~/Agents/empty-<slug>`, definition stored in `CUSTOM_DIR/empty-<slug>.json`, type `empty`, no setup wizard, no launcher (skip `_wire_agent`), primary action is `agent.shell`. Multiple differently named boxes can exist; duplicates are rejected. Installs `EMPTY_BOX_PACKAGES` (`base-devel git nodejs npm python python-pip yay openssh ripgrep`) and touches the setup marker. `configured` is true for `type == "empty"` and non-builtin custom defs.

Setup-done marker: `/root/.hako/setup-done` (touched after wizard; Hermes has default `config.yaml`/`.env` at install time so file-presence is not enough). `yay` is installed in the profile `runcmd` after the Omarchy keyring is trusted (it is an Omarchy-repo package, so it cannot be in cloud-init `packages:`).

## 7. QML map

- `App.qml`: overlay controller plus `ui/` components (cards show a kind badge; detail drawer shows `kind` + kind description + `package`; header tagline covers agents & apps with TUI/Web UI/GUI; setup screen; Settings, Edit box and New box dialogs; progress/working/help overlays). `systemReady` → setup card (checklist + Set up Hako/Recheck) or main split: grid header with `YOUR BOXES` count, one **New box** button and **Settings** button, 2-column card grid (`root.cards = agents` only — no placeholder card) + detail drawer (facts/chips/actions/checkpoints). State: `selectedIndex`, `focusSection` (`grid` | `detail`), `detailIndex`, `showResult`, `dismissedFinished`, `working`, single New box dialog state (`createOpen`, `createMode` = `agent`|`empty`|`app`, `createAgentSel`, `createAgentError`, `emptyName`, `emptyError`, `addPackage`, `addCommand`, `addError`), help/confirm flags, `settings`/`settingsDefaults`/`hostResources`/`profile`/`resourceBoxes`/`resourceProfiles`/`resourceProfilesError`. `limitChips` reflects the selected box's effective resource values. `handleKey()` routes all keys (help overlay scrolls via `helpOverlay.scrollBy/scrollPage/scrollTo`; Settings falls back to `settingsDialog.handleSettingsKey`); mouse handlers mirror them. Dialog helpers: `openCreate(mode)`, `closeCreate()`, `setCreateMode(mode)`, `cycleCreateMode(dir)`, `focusCreateMode()`, `fieldArrowNav(field, dir, event)`, `nextBoxableAgent()`, `moveCreateAgent()`, `submitCreate()`; `root.agentChoices` filters built-in agents (`a.builtin === true`) and `root.hasBoxableAgent` disables the agent action when both are boxed. Single app autocomplete state: `pkgResults`, `pkgSearching`, `pkgSearchError`, `pkgSel`, `pkgQuery`, `pkgNavigated`, `addSuggestOpen`; debounce timer `pkgSearchTimer` (180 ms, calls `packages.search` with `limit: 6`). `actionsFor()` special-cases `a.type === "empty"` (terminal primary, no setup/open agent) and adds one shared boxed `edit` action (key `e`, **Edit box — icon, title & notes…**) once for all boxed cards; there is no separate `m` action. The unified Edit box dialog (`ui/EditBoxDialog.qml`) has single state `editOpen`, `editBoxId`, `editBoxName`, `editKindLabel`, `editKindDescription`, `editTagline`, `editDescription`, `editCommand`, `editCanCommand`, `editIconMode` (`keep`|`file`|`url`|`reset`), `editIconPreview`, `editIconDefault`, `editIconPath`, `editIconUrl`, `editIconHasCustom`, `editError`, `editBusy`, `editSeq`; helpers `resetEditDialogState()`, `openEditDialog()`, `closeEditDialog()`, `setEditIconMode()`, `pickEditIconFile()` (hides overlay, calls non-mutating `agent.pick_icon_file`, restores overlay/editor state), `submitEdit()` (one `agent.update_box` call commits text+command+icon together), and computed `editPreviewIcon`. Edit box keyboard: `itemFor()`, `editControlOrder()`, `moveEditFocus()`, `handleEditTab()`; controls have `activeFocusOnTab` disabled and root Keys handlers implement Tab/Backtab/Esc across fields, icon buttons, Cancel and Save (description keeps Ctrl+Enter to save). Settings state is `settingsOpen`, `settingsTab` (`box`|`defaults`|`profiles`), `settingsBoxId`, `settingsProfileSel`, profile-default form (`settingsMemory/Cpu/Processes/Swap/Autostart`), per-box form (`settingsBoxMemory/Cpu/Processes/Swap/Autostart` + `settingsBoxOv*` override flags), `settingsError`, `settingsBusy`, `settingsSeq`; helpers `applyResourcePayload()`, `openSettingsDialog()` (fetches `settings.get`, focuses initial tab via `settingsDialog.focusInitial()`), `closeSettingsDialog()`, `selectSettingsTab()` (cycles via tab buttons/Left-Right; focuses selected tab), `selectSettingsProfile()`, `initSettingsForms()`, `populateSettingsProfileForm()`, `populateSettingsBoxForm()`, `settingsBox()`, `settingsProfile()`, `settingsBoxInheritSource()`, `settingsBoxChain()`, `resetSettingsDefaults()`, `resetSettingsBoxField()`, `resetSettingsBoxAll()`, `submitSettingsProfile()`, `submitSettingsBox()`, `submitSettingsActive()`. Settings dialog tabs: **This box** (effective sources, inherited values, per-field overrides/reset, local Incus config), **All Hako boxes** (`hako-agent` defaults; never erases box overrides), **Incus profiles** (all profiles from Incus, role/usage/config/devices, selected box chain; read-only except Hako-managed profile/box overrides). Settings keyboard model in `ui/SettingsDialog.qml`: `itemFor()`, `allControlIds()`, `activeFocusId()`, `contentOrder()`, `footerOrder()`, `focusRelative()`, `focusControl()`, `focusInitial()`, `handleTabKey()`, `handleSettingsKey()`, `cycleSettingsTab()`, `fieldHorizontalNav()` (caret-first Left/Right, edge tab switch), profile `moveProfile()`/`selectProfileEdge()` (Up/Down/Home/End with scroll-into-view), `scrollSettings()`/`ensureSettingsVisible()`; all runtime controls have `activeFocusOnTab` disabled in `Component.onCompleted` so Tab/Backtab go through the dialog model; reset buttons return focus to their field, `PgUp`/`PgDn` scroll, `Esc` closes from anywhere, and `Ctrl+1/2/3` jumps tabs. New box keyboard: `handleKey()` cycles tabs with `←`/`→` when the chooser has focus; each text field calls `fieldArrowNav(field, dir, event)`, which moves the caret normally and cycles tabs only at the field's start/end (or immediately when empty); `Shift+Tab`/Backtab from fields moves backward (single app command field returns to search, search field cycles tabs backward). HelpOverlay exposes `scrollBy/scrollPage/scrollTo/maxScroll` for arrow/page/Home/End reading. `modalOpen` includes `editOpen`, `settingsOpen`; `handleKey()` and per-field handlers route Esc/Enter. Components expose `editingText`, `focusFirstField()`/`focusAdd()`/`focusEmpty()` for key/focus handoff (`focusMain()`). Progress overlay draws `progressTrack` (solid fill) + `progressRunner` (continuous highlight animation) + live `job.detail`, steps, elapsed and log.
- Theme tokens: `import qs.Commons as Commons`, use `Commons.Color.menu.*`, `Commons.Color.urgent`, `Commons.Color.warning`, `Style.*`, `Util.alpha/fileUrl`. Don't use unqualified `Color.*` (Qt 6.12 shadows it).
- Asset paths resolve via `Qt.resolvedUrl(".")` → `root.pluginDir`, so the plugin folder name does not matter.

## 8. Host wiring

- `~/.local/bin/hako-<id>` — wrapper invoking `hako.py --attach <id>` (TUI) or `--open <id>` (GUI/OpenClaw). `_wrapper_target()` always prefers the stable installed plugin entrypoint (`~/.config/omarchy/plugins/<plugin-id>/hako.py`) when present, falling back to the current `PLUGIN_DIR` only when not installed; `_migrate_wrapper_paths()` on `system.status` rewrites managed wrappers still pointing at a repo/dev path.
- `~/.local/share/applications/hako-<id>.desktop` — badged launcher (`Name=<Name> (Hako)`), `X-Hako-Managed=true`, `X-Hako-Agent`, `X-Hako-Container`, `X-Hako-Type`, `X-Incus-Container`.
- `~/.local/share/icons/hako/<id>.png` — agent icon composited with `assets/badge.png`.
- `~/.local/state/hako/custom/<id>.json` — custom box definitions AND named Empty box definitions (`empty-<slug>.json`).
- `~/.local/state/hako/icons/<id>.png` — extracted app icon for a custom box card (fallback monogram tile); `~/.local/state/hako/icons/overrides/<id>-<hash>.png` — validated/converted user icon override chosen via `agent.update_box` (private 0600; `_box_icon_effective()` prefers it for cards and `_wire_agent` badged launchers). `_refresh_icons_if_needed()` updates launcher composites and legacy custom boxes once per `ICON_VERSION` (`"4"` currently, stored in `STATE_DIR/icons.version`). Named Empty boxes get no launcher files.
- Per-box resource overrides live on the Incus instance's local config (`incus config set <box> limits.memory=…`, `limits.cpu`, `limits.processes`, `limits.memory.swap`, `boot.autostart`; unset via `incus config unset`). The `hako-agent` profile supplies defaults; Incus applies `default` → `hako-agent` → local config. All profile inventory is read with `incus profile list --format json`.
- `~/.local/state/hako/runtime/<id>.json` — icon/desktop/wrapper paths, cached box metadata (`name`, `tagline`, `command`, `type`), OpenClaw `proxy_port`. `_wire_agent()` refreshes metadata on every launcher rewrite/box edit; `_migrate_runtime_metadata()` on `system.status` repairs stale files.
- Workspace reconciliation: `_ensure_box_started(defn)` creates `~/Agents/<id>` before starting, starts the container, then `_ensure_box_workspace(defn)` calls `_ensure_workspace_device()` (device `workspace` must be `disk`, `source=~/Agents/<id>`, `path=/workspace`; a mismatched device is removed and re-added) and `_prepare_workspace()` (ACL entries for host uid + container root's mapped host uid; deferred without widening permissions if the container is not running/uid map unavailable; `0777` fallback only when `setfacl` is absent/fails). It then calls `_ensure_workspace_link()` which creates `/root/workspace -> /workspace` only when `/root/workspace` is absent — never overwriting a real directory/file or a different symlink — and returns a best-effort `present|created|blocked|other|error` status. Used by install wiring, `--attach`/`--open`, `agent.open`, `agent.shell`, `agent.setup`, and `agent.gateway`; snapshot restore re-reconciles if it starts the box. All launch commands still start in `/workspace`.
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

Verify a real box when touching install/open paths: open the overlay, check the grid header **New box** button and unified dialog (`n`, `a`, tabs 1/2/3, invalid/duplicate Empty box name error, package search suggestions), then create a named Empty box (~35 s), OpenClaw (~70 s) or Hermes (~4 min). During container creation/cloud-init confirm the progress line's highlight keeps moving and `detail` updates (no QML warnings in `journalctl --user`). Check `~/Agents/<id>` is writable from host and `incus exec <box> -- ... /workspace`, confirm `/root/workspace` is a symlink to `/workspace` (and a pre-existing real path is left untouched), test snapshot create/restore, then `agent.remove` and confirm launcher/def cleanup. Check `scripts/host-prepare.sh` with `bash -n` and keep its package list aligned with `REQUIRED_HOST_TOOLS`/`system.status` readiness. Remember to restart the shell so long-lived bridge processes pick up new code. Live UI can be driven with `wtype` and verified with `grim` screenshots; clean up test boxes/workspaces afterward.

## 10. Never-do list

- No third-party Python packages; no socket API for Incus.
- No `omarchy.*` plugin id, no symlinks in the plugin folder.
- Never write host launchers without validating the command and sanitizing metadata first.
- Never overwrite/delete host files lacking Hako's ownership marker.
- Never mount the host home into a box; only the per-box workspace folder at `/workspace`. Do not move the mount or set `HOME=/workspace`: `/root/workspace` is only a symlink alias, never overwrite a real directory/file there.
- Never run an install wizard through QML text fields — launch it in a terminal inside the box (secrets stay in the container).
- Never treat container-sourced icon names/metadata as trusted text: validate icon names, formats and size before converting them.
- Avoid adding download-and-pipe installers or passwordless permission rules anywhere in this repo.
