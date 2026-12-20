# Development

## Repository layout

```
App.qml                 overlay controller: state, RPC, keys, header, grid shell, footer, confirm
ui/*.qml                overlay components (BoxCard, DetailDrawer, SetupScreen, dialogs, overlays)
BarWidget.qml           bar widget (compact badge, boxed count, tooltip; no dot)
manifest.json           Omarchy plugin manifest
hako.py                 thin stdlib-only CLI / JSON-RPC entrypoint
hako_core/              backend modules (stdlib only, no third-party packages)
  config.py             paths, tool discovery, catalog, defaults, constants
  common.py             subprocess/Incus helpers, validation, private JSON, logs/jobs
  profiles.py           host resources, settings validation, profile render/import
  containers.py         Incus containers, snapshots, workspace ACL sharing
  icons.py              icon validation/fetch/cache/badge/monogram/overrides
  apps.py               package search, .desktop parsing, command detection/env
  launchers.py          wrapper/desktop writers, migrations, icon refresh
  agents.py             catalog/custom/meta definitions, rows, box-info edits
  installs.py           Hermes/OpenClaw/app/Empty box install pipeline
  runtime.py            open/setup/terminal/browser/gateway/GUI launch
  rpc.py                RPC handlers + _METHODS catalogue
lib/rpc.js              QML JSON-RPC client
profile/hako-agent.yaml Incus profile template
assets/                 Hako mark/badge, agent icons (Hermes, OpenClaw, Empty box), screenshots
scripts/host-prepare.sh guided Incus host setup (terminal)
scripts/install-local.sh copy plugin into Omarchy plugins dir + restart shell
scripts/make-icons.sh   regenerate PNG icons from SVG sources
tests/test_hako.py      portable unit tests (no Incus needed)
docs/                   documentation
preview.png / preview.gif marketplace preview assets
```

## Backend modules

`hako.py` imports all `hako_core` modules, copies their `__all__` names into
the module namespace for compatibility, and owns `_handle()` plus the CLI.
Modules are layered: `config` → `common` → `profiles`/`containers`/`icons`/
`apps` → `launchers`/`agents` → `installs`/`runtime` → `rpc`. `profiles` only
imports `containers` inside the two best-effort helper bodies that need it,
avoiding a cycle with `containers._ensure_container()`. Path constants are read
through `config.*` at call time so tests and runtime can patch them safely.

## QML components

`App.qml` keeps overlay state, helpers, key routing, RPC bridge, header, the
boxes grid shell, footer and confirm dialog. Components live in `ui/`:

- `ActionRow.qml`, `FactRow.qml`, `BoxCard.qml`, `DetailDrawer.qml`
- `SetupScreen.qml`, `ProgressOverlay.qml`, `WorkingOverlay.qml`, `HelpOverlay.qml`
- `NewBoxDialog.qml`, `SettingsDialog.qml`, `InfoDialog.qml`, `IconDialog.qml`

Each component declares `property var app` and is instantiated with `app: root`
(inside `DetailDrawer`, children receive `app: detailCard.app`). Components keep
internal field ids and expose `focusFirstField()`, `focusAdd()`/`focusEmpty()`
or `editingText` as needed so the root key catcher can stay disabled while
typing. Dialog/asset paths resolve inside `ui/` with `../assets/...` or through
`app.*` helpers.

## Quick checks

```bash
python3 -m py_compile hako.py hako_core/*.py
python3 -m unittest discover -s tests -v
omarchy plugin validate .
bash -n scripts/host-prepare.sh
scripts/install-local.sh
omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
```

Run the shell after edits and inspect live:

```bash
omarchy restart shell
omarchy-shell shell summon io.github.0-minus-0.hako '{}'
omarchy-shell shell hide io.github.0-minus-0.hako
```

QML lint (if available):

```bash
qmllint -I "$OMARCHY_PATH/shell" App.qml BarWidget.qml
```

## Backend pipe test

The backend speaks newline-delimited JSON on stdin/stdout. Keep stdin open
long enough to read responses (the initial `sleep`):

```bash
(printf '%s\n' \
  '{"id":"1","method":"system.status","params":{}}' \
  '{"id":"2","method":"agents.list","params":{}}' \
  '{"id":"3","method":"packages.search","params":{"query":"btop","limit":5}}' \
  '{"id":"4","method":"install.status","params":{}}'; sleep 10) \
  | python3 -u hako.py
```

Real install through the backend (watch `~/.local/state/hako/install.log`):

```bash
(printf '%s\n' '{"id":"1","method":"agent.install","params":{"id":"empty","name":"scratch"}}'; sleep 60) | python3 -u hako.py
omarchy-shell shell summon io.github.0-minus-0.hako '{}'
```

For a custom package:

```bash
(printf '%s\n' '{"id":"1","method":"agent.install","params":{"id":"custom","package":"fastfetch"}}'; sleep 60) | python3 -u hako.py
```

## RPC methods

All requests: `{"id": "<str>", "method": "<name>", "params": {...}}`.

| Method | Params | Returns |
|---|---|---|
| `ping` | — | `{ok: true}` |
| `system.status` | — | Incus/tool/profile readiness, `ready`, current `job`, current `settings`, `defaults`, `host` resources and `profile` summary; auto-renders/imports profile, refreshes icons and migrates terminal/root-GUI commands |
| `system.host_setup` | — | starts `scripts/host-prepare.sh` in a floating terminal |
| `settings.get` | — | `{settings, defaults, host, profile}` for shared profile resource limits |
| `settings.update` | `{memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}` | validates against host, writes settings, re-renders/updates `hako-agent` profile (rolls back on error); returns `{settings, defaults, host, profile, profile_result}` |
| `packages.search` | `{query, limit?}` | `{query, results: [{name, repo, version, description, installed}]}` |
| `agents.list` | — | built-in + custom agent rows |
| `agent.install` | `{id:"hermes"\|"openclaw"}`, `{id:"empty", name}` or `{id:"custom", package, command?}` | starts background box job |
| `agent.setup` | `{id}` | starts setup wizard terminal inside the box (errors if no wizard) |
| `agent.open` | `{id}` | TUI/prompt terminal, OpenClaw dashboard, or GUI app; Empty box opens its shell |
| `agent.shell` | `{id}` | root terminal in the box at `/workspace` |
| `agent.workspace` | `{id}` | opens `~/Agents/<id>` with `xdg-open` |
| `agent.gateway` | `{id, action: start\|stop\|status}` | `{gateway: bool}` |
| `agent.snapshot` | `{id, action: list\|create\|restore\|delete, name?}` | `{snapshots: [...]}` |
| `agent.import_host` | `{id}` | copies host Hermes/OpenClaw config into the box |
| `agent.pick_icon` | `{id}` | Omarchy portal file chooser → validates/converts PNG/SVG/JPG/WebP into a private override PNG; refreshes card/launcher |
| `agent.set_icon_url` | `{id, url}` | downloads a direct image or auto-discovers a website icon (apple-touch-icon → `/apple-touch-icon.png` → icon links → Google favicon) → validates/converts → private override PNG; refreshes card/launcher |
| `agent.reset_icon` | `{id}` | removes the icon override and restores the original card/launcher icon |
| `agent.update_info` | `{id, name, tagline, description, command?}` | validates display metadata (and app launch command inside the box), updates custom JSON or built-in `meta/<id>.json`, refreshes launcher |
| `agent.remove` | `{id}` | removes launcher + container + custom def/meta/runtime/icon/overrides; workspace kept |
| `install.status` | — | job snapshot |
| `log.tail` | `{lines}` | `{text}` (clamped 1..1500, redacted) |

Agent row fields: `id, name, vendor, tagline, description, builtin, container,
type, kind, kind_label, mode, mode_label, badge_label, icon, boxed, exists,
status, ipv4, configured, gateway, mem_anon, mem_file, mem_current, workspace,
workspace_exists, snapshots, has_host_config, package, command`. `type` is
`tui`, `gui` or `empty`. `_box_kind(defn)` derives `kind` (`agent`, `gui_app`,
`tui_app`, `empty`), `kind_label` (`Agent`, `GUI app`, `TUI app`, `Empty box`),
`mode` (`tui`, `gui`, `web`, `shell`), `mode_label` and `badge_label` (`Agent ·
TUI`, `Agent · Web UI`, `GUI app`, `TUI app`, `Empty box`).

## Adding a built-in agent

Add an entry to `CATALOG` in `hako_core/config.py`:

```python
"myagent": {
    "name": "My Agent",
    "vendor": "Vendor",
    "tagline": "One-line card tagline",
    "description": "Longer drawer description.",
    "type": "tui",                 # or "gui" / "empty"
    "icon": os.path.join(ASSETS_DIR, "agents", "myagent.png"),
    "setup_cmd": "cd /workspace && myagent setup",
    "open_cmd": "cd /workspace && exec myagent",
    "packages": ["myagent-pkg"],
    "host_config": "",             # optional ".myagent"
    "host_config_check": "",
    "gateway_port": 0,
},
```

Then:

1. Add install logic in `_do_install` (or a helper like `_install_openclaw`) that
   installs the package from the Omarchy/Arch repos inside the box and does any
   runtime setup.
2. Add actions/copy in `App.qml` `actionsFor()` if the agent needs special
   buttons (OpenClaw gateway/setup handling and Empty box terminal actions are
   examples).
3. Add an icon under `assets/agents/<id>.png` (or add its SVG source and render
   in `scripts/make-icons.sh`). Because built-in rows are collected by
   `root.agentChoices` (`a.builtin === true`), the agent automatically appears
   in **New box → Agent box** as well as in the grid.
4. Add the agent to the tables in `docs/agents.md` and add tests for any pure
   helper logic.

If the agent has no setup wizard, make sure actions don't offer one and
`configured` resolves to true in `_agent_row`.

## Job model and install pipeline

- `agent.install` validates and calls `_begin_job(...)` synchronously — seeding
  steps, container, name, `detail="Checking Incus profile…"`, `running=True`
  and `started` — before starting the worker thread. This prevents a stale
  non-running snapshot from briefly hiding the progress overlay.
- `_job` is protected by `_job_lock`. `_do_install` calls `_mark(step=…)` /
  `_mark(done=…)` as phases complete and streams host commands through
  `_stream()` (ANSI stripping, noise filtering, secret redaction). `_stream`
  parses pacman `(n/m)` output and calls `_set_active_progress()` to advance
  inside the active step; progress never moves backwards. `_ensure_container`
  and `_wait_ready(on_wait=…)` publish live detail for image download,
  container creation, cloud-init waiting seconds, package lines and wiring.
- `install.log` is the UI log; `install.full.log` keeps all command output for
  debugging. Empty boxes use the step names `Installing base tools` and
  `Wiring workspace`; agent/custom boxes use `Installing <name>` / `Wiring
  launcher`. Named Empty boxes are saved as custom definitions
  (`empty-<slug>.json`) and skip `_wire_agent`.
- QML progress overlay: `progressTrack` shows solid fill for measured progress
  plus the `progressRunner` gradient sweeping continuously while `jobRunning`;
  below it are live `job.detail`, step states and the auto-scrolling log.
  `JobProgressTests` in `tests/test_hako.py` cover monotonic progress/detail.

## Icons and QML assets

- Icon sources are `assets/badge.svg` (colored rounded teal tile with the box
  spirit — `badge.png` on the main-page header, setup screen, working overlay,
  New box dialog and launcher composites), `assets/bar-mark.svg` (compact bold
  colored badge mark with chunky tile/lid/mint wall/eye notches for the bar),
  `assets/logo.svg` (`logo.png`/`icon.png` monochrome master mark), and
  `assets/agents/empty.svg` (amber crate with a `>_` terminal prompt for Empty
  box cards). Run `scripts/make-icons.sh` after changing rasterized sources
  (requires `rsvg-convert`; it also uses ImageMagick for previews). Check at
  512/128/64/48/40/24/22 px on dark and light backgrounds.
- `App.qml` resolves assets relative to the plugin via `Qt.resolvedUrl(".")`;
  components under `ui/` use `../assets/...` or `app.pluginDir`; the plugin
  folder name is never hard-coded. Main-page logos render `assets/badge.png`
  directly (colored tile, no tinting).
- The bar uses `BarIconButton` with Omarchy's `Style.bar.iconSlot/iconCanvas/
  iconSize` geometry. Its colored `bar-mark.svg` is held at ~10px inside the
  12px visual icon target by a transparent 19px optical anchor; the boxed count
  uses `Style.font.bodySmall`, and there is no pulsing running dot.
- Theme tokens are always qualified: `Commons.Color.menu.*`,
  `Commons.Color.urgent`, `Commons.Color.warning`, `Style.*`,
  `Util.alpha(...)`. Do not use unqualified `Color.*` (Qt 6.12 shadows it).
- Icon paths from the backend that are absolute are converted with
  `Util.fileUrl(path)`; relative/name paths use `Quickshell.iconPath`.

## Adding UI strings / dialog behavior

The single **New box** dialog lives in `ui/NewBoxDialog.qml` (controller state
and helpers remain in `App.qml`; the dialog receives `app: root`). Its visible entry point is the `New box` button in the boxes-grid
header (`n` opens the dialog, `a` opens it directly on Single app); the old
separate add/empty placeholder cards and dialogs were removed. Relevant state:
`createOpen`, `createMode` (`agent` | `empty` | `app`), `createAgentSel`,
`createAgentError`, `addPackage`, `addCommand`, `addError`, `emptyName`,
`emptyError`, `pkgResults`, `pkgSearching`, `pkgSearchError`, `pkgSel`,
`pkgQuery`, `pkgNavigated`, `addSuggestOpen`. Helpers: `openCreate(mode)`,
`closeCreate()`, `setCreateMode(mode)`, `cycleCreateMode(dir)`,
`focusCreateMode()`, `fieldArrowNav(field, dir, event)`, `nextBoxableAgent()`,
`moveCreateAgent()`, `submitCreate()`, `resetPkgSearch()`. `root.agentChoices` filters built-in
agents for the Agent box tab; `root.hasBoxableAgent` controls whether an
unboxed agent can be created. The debounce timer is `pkgSearchTimer` (180 ms).

`←`/`→` cycle the three tabs from every mode. `emptyField`, `addField` and
`addCmdField` call `fieldArrowNav()`: arrow keys move the caret while there is
text to traverse, and switch to the previous/next tab at the field's start/end
(or immediately when empty). Keep new text fields wired the same way.

Keep Enter semantics:

- **Agent box**: box the selected unboxed agent; if both are already boxed,
  show the inline message and disable the primary action.
- **Empty box**: submit the trimmed name; front-end validation mirrors the
  backend (1–32 chars, starts alphanumeric, `^[A-Za-z0-9][A-Za-z0-9 ._-]{0,31}$`,
  no `..`).
- **Single app**: install the highlighted suggestion if it starts with the typed
  text or the user moved the highlight; otherwise install the exact typed name
  (so a typo is not silently replaced by an unrelated description match).

After a successful `agent.install` RPC, `installAgent` closes the dialog and
sets `pendingSelectId`, so `rebuildCards` selects the new box when the job
refreshes the list. The progress overlay draws a clipped track with solid fill
and a `progressRunner` highlight animation so it moves even during unmeasured
container/cloud-init phases.

## Host wiring and ownership

- `_wire_agent(defn)` composites `<icon> + assets/badge.png` into
  `~/.local/share/icons/hako/<id>.png`, writes the wrapper
  `~/.local/bin/hako-<id>` and desktop file
  `~/.local/share/applications/hako-<id>.desktop` with ownership markers.
- `_remove_launcher` only removes `.desktop` files containing
  `X-Hako-Managed=true` and wrappers containing `Managed by hako`.
- `_extract_package_icon` copies an installed package's icon from the box into
  `~/.local/state/hako/icons/<id>.png` (PNG/SVG/JPG/WebP, size/format
  validated), converting with `rsvg-convert`/ImageMagick and falling back to a
  monogram tile.
- User-chosen box icons: `agent.pick_icon` uses `_pick_image_file()`
  (`omarchy-file-select --extensions "png svg jpg jpeg webp"`), validates the
  source with `_load_icon_source()` / `_valid_icon_payload()` (regular non-symlink
  file, format magic, max 4 MB, SVG script/external-href rejection), converts to
  a 512×512 PNG and stores it at
  `~/.local/state/hako/icons/overrides/<id>-<sha256[:16]>.png` (mode 0600).
  `_box_icon_effective()` prefers the override for cards and `_wire_agent()`
  composites it with the Hako badge for launchers. `agent.reset_icon` removes
  override files and rewires the launcher; removing a box also deletes them.
  The row carries `custom_icon: true`; the only QML action is `icon` (`e`,
  label “Change icon…”); reset is available inside the dialog through
  `resetIconFromDialog()` (`agent.reset_icon`). In `App.qml` the change-icon
  dialog state is `iconOpen`, `iconBoxId`, `iconBoxName`, `iconPreview`,
  `iconUrl`, `iconError`, `iconBusy`, `iconHasCustom`, `iconSeq`; helpers are
  `openIconDialog()` / `closeIconDialog()` / `resetIconDialogState()` /
  `submitIconUrl()` / `pickIconFile()` / `resetIconFromDialog()` /
  `finishedIconUpdate()`. The dialog's `dashboardicons.com` text link opens
  `https://dashboardicons.com/` via `Qt.openUrlExternally`.
  `pickIconFile()` hides the overlay for the portal chooser and
  reopens/reselects afterward; `submitIconUrl()` keeps the dialog open with
  `iconBusy` and inline errors. Empty boxes update only their card icon.
- **Box info / rename:** `agent.update_info` edits display `name`, `tagline`
  and multi-line `description` (limits 60/140/800 after control-character
  stripping); app boxes may also update `command` (validated with
  `_command_valid` inside the box). Custom/Empty definitions update their
  `CUSTOM_DIR/<id>.json`; built-in Hermes/OpenClaw values are overridden via
  `META_DIR/<id>.json` (`_apply_meta_override` in `_builtin_def`) and the file is
  removed when values match `CATALOG` again. The internal id/container/workspace
  never change; `_wire_agent()` rewrites the launcher and wrapper display name.
  QML state: `infoOpen`, `infoBoxId`, `infoName`, `infoTagline`,
  `infoDescription`, `infoCommand`, `infoCanCommand`, `infoError`, `infoBusy`,
  `infoSeq`; helpers `openInfoDialog()`, `closeInfoDialog()`, `submitInfo()`,
  `resetInfoDialogState()` (action `info`, key `m`; commit with Enter or
  Ctrl+Enter in notes).
- **GUI single-app polish:** `_resolve_package_command()` reads up to 12
  `.desktop` candidates, scores them with `_desktop_entry_score()` (penalises
  NoDisplay/Hidden/helper/config entries and prefers matching stem/Exec/Name),
  stores `startup_wm_class` and safe `workdir` from `Path=`, and launches
  `_open_gui(container, command, workdir)` with appended output in
  `/root/.hako/gui.log`. `_write_desktop()` emits `StartupWMClass=` and
  `GenericName=Single app`. Apps that reject root get a `ROOT_GUI_ENV` prefix
  via `_apply_root_gui_env()` (Zed: `env ZED_ALLOW_ROOT=true zeditor`) on
  install, command edits and `_migrate_root_gui_commands()` (called from
  `system.status`, updates existing `custom/*.json` + runtime). `_command_valid()`
  checks the executable after `env` prefixes/assignments using
  `_command_executable()`, and `_open_gui()` normalizes leading `VAR=value`
  commands with `_normalize_gui_command()` so they work after `nohup`.
- **Profile settings:** `DEFAULT_SETTINGS` = 4096 MiB RAM, unlimited CPU (0),
  unlimited processes (0), swap on, autostart off. Settings persist privately at
  `SETTINGS_FILE` (`settings.json`); `_validate_settings()` enforces integer
  bounds (RAM 512..host MemTotal MiB, CPU 0..host cores, processes 0 or
  64..65536, booleans), `_render_profile()` emits `limits.memory`,
  `limits.memory.swap`, optional `limits.cpu`/`limits.processes`, and
  `boot.autostart`. `_profile_limit_lines()` builds the read-only Settings
  preview and `_profile_summary()` returns profile name, usage counts, preview
  lines and the `incus profile show` hint. `settings.update` writes, calls
  `_prepare_profile(force=True)`, rolls the file back if Incus errors, and clears
  legacy per-container `boot.autostart` overrides when autostart changes; its
  result keeps `profile` as the summary and adds `profile_result` for the
  prepare result. `App.qml` state: `settingsOpen`, `settingsMemory`,
  `settingsCpu`, `settingsProcesses`, `settingsSwap`, `settingsAutostart`,
  `settingsError`, `settingsBusy`, `settingsSeq`, `settingsShowProfile`, plus
  `settings`, `settingsDefaults`, `hostResources` and `profile`; helpers
  `openSettingsDialog()`, `closeSettingsDialog()`, `resetSettingsDefaults()`,
  `submitSettings()`, `resetSettingsDialogState()` (key `,` / header Settings
  button). `ui/SettingsDialog.qml` explains that limits are shared per-box
  limits on profile `hako-agent`, labels fields as per box, and shows the
  expandable profile limits. Detail chips use `root.limitChips`.
- **URL icon fetching:** `_validate_icon_url()` accepts only http/https
  (bare domains become https), rejects credentials/whitespace/backslashes and
  non-http schemes; redirects are revalidated by `_SafeRedirectHandler`.
  `_http_get()` caps downloads at 4 MB with a 10 s timeout and retries transient
  HTTP 403/429/5xx responses once after a short delay. `_resolve_icon_from_url()`
  accepts a direct image or parses HTML with `_discover_site_icons()`:
  apple-touch-icon links → `/apple-touch-icon.png` → icon links → Google favicon
  `sz=256`; every candidate is re-fetched and validated with
  `_detect_image_ext()` / `_valid_icon_payload()`. Downloaded bytes go through
  `_convert_icon_bytes_to_png()` → `_apply_custom_icon_bytes()`.
  The three icon RPCs share `_icon_rpc_target()` for id/container validation and
  `_remove_override_icons()` for override cleanup.
- **Default custom-box icon fallback:** `_resolve_package_card_icon()` tries
  `_extract_package_icon()` (real package icon), then
  `_fetch_package_site_icon()` (desktop `URL=` or `pacman -Si` homepage fetched
  with the same website discovery), then `_monogram_icon()`. `_parse_desktop_meta`
  now keeps `URL`.
- `_refresh_icons_if_needed()` runs on `system.status` when the stored icon
  version differs (`ICON_VERSION = "4"` in this release); it refreshes
  launcher composites and custom card icons while respecting overrides. Named
  Empty box definitions live in `~/.local/state/hako/custom/empty-<slug>.json`
  and never get launchers.
- **Terminal app IDs / clipboard:** every terminal Hako launches (shell, agent
  TUI, setup, host setup and TUI `.desktop` launchers) must use an app ID under
  `TUI.hako.*` (for example `TUI.hako.shell`, `TUI.hako.<id>`,
  `TUI.hako.setup`). Omarchy's Hyprland terminal tag only matches terminal
  classes plus `TUI.*`/`org.omarchy.*`; without that tag Omarchy's `SUPER+C/V`
  universal clipboard sends plain Ctrl+C/V instead of terminal copy/paste.
  `_migrate_terminal_launchers()` rewrites old managed `.desktop` files still
  containing `--app-id=Hako.` on `system.status`. `profile/hako-agent.yaml` and
  `EMPTY_BOX_PACKAGES` include `wl-clipboard` (for `wl-copy`/`wl-paste` over the
  Wayland proxy), and `_ensure_clipboard_tools_async()` best-effort installs it
  into older boxes on first terminal/workbench open.

## Testing checklist for changes

1. `python3 -m py_compile hako.py hako_core/*.py`
2. `python3 -m unittest discover -s tests -v`
3. `omarchy plugin validate .`
4. `scripts/install-local.sh` (restarts the shell; long-lived bridge processes
   reload the new code)
5. Live UI: open overlay, check the card grid/detail and **New box** button;
   press `n`/`a`, switch all three tabs (agent rows, empty name validation /
   duplicate error / preview, package search suggestions), then create a real
   box and watch the progress line move during container creation/cloud-init
   with live detail. Check `journalctl --user` for no Hako QML warnings.
6. For install/open changes: build a box (Empty box ~35 s, OpenClaw ~70 s,
   Hermes ~3–4 min), open its terminal, check workspace ACLs, checkpoint,
   restore, remove.
7. Regenerate screenshots/preview if UI visuals changed (including the New
   box dialog, moving progress and new icon); update docs and `CHANGELOG.md`;
   run the marketplace baseline scan (no download-and-pipe installers, no
   passwordless rules, no symlinks in the plugin dir).

## Never do

- Add third-party Python dependencies or use the Incus socket API in `hako.py`.
- Use `omarchy.*` as the plugin id or put symlinks inside the plugin directory.
- Use download-and-execute installers or passwordless sudo rules.
- Mount the host home into a box or expose the OpenClaw dashboard beyond
  `127.0.0.1`.
- Run an agent setup wizard through QML text fields — always launch it in a
  terminal inside the box.
- Overwrite/delete host files lacking Hako's ownership markers.
- Hard-code `/home/<user>` paths; resolve with `HOME`, `/proc/self/uid_map`, and
  `Qt.resolvedUrl`.

Next: [How Hako works](how-it-works.md) · [Agents and boxes](agents.md)
