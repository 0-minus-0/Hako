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
  profiles.py           host resources, settings validation, Incus profiles/inventory, per-box overrides & effective resolution, profile render/import
  containers.py         Incus containers, snapshots, workspace device/ACL reconciliation & /root/workspace alias
  icons.py              icon validation/fetch/cache/badge/monogram/overrides
  apps.py               package search, .desktop parsing, command detection/env
  launchers.py          wrapper/desktop writers, migrations, icon refresh
  agents.py             catalog/custom/meta definitions, rows, kind metadata, transactional box editor
  installs.py           Hermes/OpenClaw/app/Empty box install pipeline
  runtime.py            open/setup/terminal/browser/gateway/GUI launch
  rpc.py                RPC handlers + _METHODS catalogue
lib/rpc.js              QML JSON-RPC client
profile/hako-agent.yaml Incus profile template
assets/                 Hako mark/badge, agent icons (Hermes, OpenClaw, Empty box), screenshots
tests/test_hako.py      portable unit tests (no Incus needed)
docs/                   documentation
skills/hako/SKILL.md    agent support skill for operating/diagnosing/fixing Hako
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
- `NewBoxDialog.qml`, `EditBoxDialog.qml`, `SettingsDialog.qml`

Each component declares `property var app` and is instantiated with `app: root`
(inside `DetailDrawer`, children receive `app: detailCard.app`). Components keep
internal field ids and expose `focusFirstField()`, `focusAdd()`/`focusEmpty()`
or `editingText` as needed so the root key catcher can stay disabled while
typing. Dialog/asset paths resolve inside `ui/` with `../assets/...` or through `app.*` helpers.

Dialog keyboard models:
- `SettingsDialog.qml` owns focus navigation via `itemFor()`, `contentOrder()`,
  `focusRelative()`, `focusControl()`, `handleTabKey()`, `handleSettingsKey()`
  and profile helpers `moveProfile()`/`selectProfileEdge()`. All controls have
  `activeFocusOnTab` disabled so the dialog handles Tab/Backtab itself; text
  fields use `fieldHorizontalNav()` for caret-first Left/Right + edge tab
  switching; `SelectSettingsTab` calls `focusInitial()` (selected tab button).
  Reset buttons re-focus their field after disappearing.
- `EditBoxDialog.qml` exposes `itemFor()`, `editControlOrder()`,
  `moveEditFocus()` and `handleEditTab()` with the same Tab/Backtab/Esc model.
- `NewBoxDialog.qml` handles `←`/`→` tabs (including Shift+Tab), `↑`/`↓`
  selection and caret-aware field navigation; `HelpOverlay.qml` exposes
  `scrollBy()`, `scrollPage()`, `scrollTo()` and `maxScroll()` for arrow/Page/
  Home/End scrolling through `App.handleKey()`.

**Plugin UI safety:** every QML `Text` block must set `textFormat` explicitly to
`Text.PlainText` before binding agent/package/profile/log/error text (the only
intentional rich-text block is the static dashboardicons link in
`EditBoxDialog.qml`, which uses `Text.StyledText` with a fixed `onLinkActivated`
handler). The notes `TextEdit` sets `TextEdit.PlainText`. Do not rely on
`Text.AutoText` for downloaded or container-sourced strings; tests enforce this.

**Motion:** use `Style.duration(ms)` for all animation durations so
`omarchy toggle animations` / `Style.reduceMotion` is honored, and use
`Style.easeOut` (via `Easing.Bezier`) or `Easing.OutCubic` for movement and
entrances. Continuous decorative/infinite loops run only when
`!Style.reduceMotion`. Tests reject raw numeric `duration:` literals.

**Host readiness:** `system.status.ready` requires Incus reachable, the
`hako-agent` profile ready and `tools_missing` empty. Hako never runs `sudo`
or changes the host: there is no host setup script and the setup card is a
manual checklist plus **Recheck** (`r`). Manual setup instructions (packages,
`incus-admin` scope, subordinate IDs, socket, storage init, scoped UFW rules)
live in [getting-started.md](getting-started.md#manual-host-setup). Tests
enforce that runtime files contain no `sudo`, host-setup script, systemd/group/
firewall mutation, or `system.host_setup` RPC.

## Quick checks

```bash
python3 -m py_compile hako.py hako_core/*.py
python3 -m unittest discover -s tests -v
omarchy plugin validate .
# copy this checkout into ~/.config/omarchy/plugins/io.github.0-minus-0.hako
omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
omarchy restart shell
```

There are no host setup or helper scripts in the repository; local checks copy
the checkout into the plugin folder directly and restart the shell.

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
| `system.status` | — | Incus/tool/profile readiness, `ready`, current `job`, `settings`, `defaults`, `host`, `profile` summary, `profiles` and per-box `boxes` resources; auto-renders/imports profile, refreshes icons, migrates terminal/root-GUI commands, wrapper paths and runtime metadata |
| `settings.get` | — | `{settings, defaults, host, profile, profiles, profiles_error, boxes}` — all Incus profiles plus each box's effective/inherited values, sources and overrides |
| `settings.update_profile` | `{memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}` | validates against host, writes settings, re-renders/updates `hako-agent` profile (rolls back on error, never clears per-box overrides); returns resource payload + `profile_result` |
| `settings.update_box` | `{id, overrides: {memory_mib?, cpu_cores?, max_processes?, swap?, autostart?}}` | validates per-box bounds, applies Incus local config with `null` = inherit (rolls back on error); returns resource payload + `updated_box` |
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
| `agent.desktop_access` | `{id, enabled: true\|false}` | validates box, refreshes profile, adds/removes reserved local opt-in `hako-desktop-gpu`/`hako-desktop-pulse`/`hako-desktop-wayland`/`hako-desktop-x11` devices with ownership checks, verified rollback/disable and host-state verification; returns `{id, desktop_access}` |
| `agent.pick_icon_file` | `{id}` | Omarchy portal file chooser → validates image source and returns `{path}` (or canceled) without mutating the box |
| `agent.update_box` | `{id, name, tagline, description, command?, icon_action?: keep\|file\|url\|reset, icon_path?, icon_url?}` | single transactional editor: validates text/command/image, writes custom JSON or built-in `meta/<id>.json` + optional override PNG, rewires launcher once, rolls back on failure |
| `agent.remove` | `{id}` | removes launcher + container + custom def/meta/runtime/icon/overrides; workspace kept |
| `install.status` | — | job snapshot |
| `log.tail` | `{lines}` | `{text}` (clamped 1..1500, redacted) |

Agent row fields: `id, name, vendor, tagline, description, builtin, container,
type, kind, kind_label, kind_description, mode, mode_label, badge_label,
open_label, icon, icon_default, boxed, exists, status, ipv4, configured,
gateway, mem_anon, mem_file, mem_current, workspace, workspace_exists,
snapshots, has_host_config, desktop_access, package, command`, plus `resource`
for boxed rows
(`{profiles, effective, display, inherited, inherit_display, sources,
inherit_sources, overrides, has_override, any_override}`). `type` is `tui`,
`gui` or `empty`. `_box_kind(defn)` derives `kind` (`agent`, `gui_app`,
`tui_app`, `empty`), `kind_label` (`Agent`, `GUI app`, `TUI app`, `Empty box`),
`mode` (`tui`, `gui`, `web`, `shell`), `mode_label`, `badge_label` (`Agent ·
TUI`, `Agent · Web UI`, `GUI app`, `TUI app`, `Empty box`), and the plain-
language `kind_description`/`open_label`.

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
   the PNG with `rsvg-convert`). Because built-in rows are collected by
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
  box cards). Regenerate rasters from the SVG sources with `rsvg-convert` after
  changing them (it also uses ImageMagick for previews). Check at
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

- **Workspace lifecycle:** `_containers_map()` retains each box's local and
  expanded `devices` from `incus list --format json`.
  `_ensure_workspace_device(container, agent_id)` validates ids, requires
  `setfacl`, verifies `~/Agents/<id>` with `_verified_workspace_dir()` (real
  directory owned by the current user directly under the real `~/Agents` root;
  rejects symlinks, non-directories and escapes; creates missing folders
  `0700`), checks that the local `workspace` device is a `disk` with
  `path=/workspace` and `source=<verified path>` (rejecting a `workspace`
  device inherited from a profile), and routes validation, mismatch repair,
  ACL preparation, and device-add failures through one cleanup path.
  `_confirm_box_stopped(container, state)` stops a non-stopped box via Incus,
  re-reads host container state, and requires status `stopped`.
  `_detach_workspace_device()` requires that host-confirmed stopped state,
  removes a local workspace device with `config device remove`, re-reads fresh
  host state to confirm `workspace` is absent from both local and expanded
  devices, and requires the box to still be `stopped`; a profile-inherited
  device is rejected. A mismatched device on a running box is repaired by
  stopping and confirming stopped, detaching, restarting via `_ensure_started()`,
  then preparing ACLs and adding the workspace. `_prepare_workspace()`
  re-verifies the path and replaces the complete access/default ACLs
  (`setfacl --set`) for the host uid and the host uid mapped to container root
  only; group/other access is denied. It verifies the effective ACL with
  `getfacl -n -p` and rejects unexpected named users, groups or masks. If the
  uid map is unavailable, legacy ACL grants/default entries are removed and the
  folder is hardened to host-only mode `0700` before attaching. Missing
  `setfacl`/`getfacl` or any failed ACL command raises `SandboxError` — there
  is no `0777` fallback. On any reconciliation failure,
  `_cleanup_workspace_after_failure()` stops a running box and confirms its
  host-reported stopped state, removes any local workspace device while stopped
  and verifies its absence from fresh host state, and raises a combined error
  when stop/removal cannot be verified instead of trusting guest-side mount
  reports. `_ensure_workspace_link(container)` runs an idempotent `sh` check
  inside the box, creates `/root/workspace -> /workspace` only when
  `/root/workspace` is absent, never replaces a real directory/file or
  different symlink, and returns `present|created|blocked|other|error`
  best-effort. `_ensure_box_started(defn)` verifies the host folder and
  requires `setfacl`/`getfacl` before starting; its validation/start failures
  also route through workspace cleanup, and `_ensure_started()` confirms the
  stopped state and detaches/verifies any existing workspace device before
  `incus start`, after which `_ensure_box_workspace(defn)` reconciles ACLs and
  re-adds the device (device + ACL + alias). If reconciliation fails after Hako
  started the box, cleanup stops it again and confirms host state. Used by
  install wiring, `--attach`/`--open`, `agent.open`, `agent.shell`,
  `agent.setup`, `agent.gateway`, and host-config import; snapshot restore
  re-reconciles through `_ensure_box_started()` and propagates failures.
  `/workspace` remains canonical; `/root` is never mounted or moved.
- `_wire_agent(defn)` composites `<icon> + assets/badge.png` into
  `~/.local/share/icons/hako/<id>.png`, writes the wrapper
  `~/.local/bin/hako-<id>` and desktop file
  `~/.local/share/applications/hako-<id>.desktop` with ownership markers.
- `_remove_launcher` only removes `.desktop` files containing
  `X-Hako-Managed=true` and wrappers containing `Managed by hako`.
- **Launcher wrapper target & runtime cache:** `_wrapper_target()` uses the
  installed plugin entrypoint (`~/.config/omarchy/plugins/<plugin-id>/hako.py`)
  whenever it exists, so wrappers written while developing/running from a repo
  never depend on the repo staying at that path; otherwise it falls back to
  `PLUGIN_DIR/hako.py`. `_migrate_wrapper_paths()` rewrites only managed
  wrappers whose content differs from `_wrapper_body()` (repo-path wrappers
  included) on `system.status`. `_wire_agent()` also stores `name`, `tagline`,
  `command` and `type` in `RUNTIME_DIR/<id>.json`; `_migrate_runtime_metadata()`
  syncs existing runtime files from current definitions on `system.status`.
- `_extract_package_icon` copies an installed package's icon from the box into
  `~/.local/state/hako/icons/<id>.png` (PNG/SVG/JPG/WebP, size/format
  validated), converting with `rsvg-convert`/ImageMagick and falling back to a
  monogram tile.
- **Unified Edit box editor:** one action `edit` (key `e`, label “Edit box — icon, title & notes…”) and one dialog `ui/EditBoxDialog.qml` handle icon, title, tagline, description and app launch command together. `agent.pick_icon_file` opens `_pick_image_file()` and only validates/returns the chosen path (no mutation). `agent.update_box` calls `_update_box()` in `hako_core/agents.py`: it validates metadata (limits 60/140/800), app `command` via `_command_valid()` (root-GUI env applied), and optional icon action (`keep`/`file`/`url`/`reset`) by loading/converting the image (`_load_icon_source()`, `_resolve_icon_from_url()`, `_convert_icon_bytes_to_png()`, 512×512 PNG, 4 MB cap, SVG script/external-ref rejection). Before writing it captures old metadata/icon files, stages new override PNG at `ICON_OVERRIDE_DIR/<id>-<sha256[:16]>.png` (mode 0600), quarantines replaced override files, writes custom JSON or built-in `META_DIR/<id>.json`, calls `_wire_agent()` once, and rolls back metadata/icons/launcher on any failure. Built-in override files disappear when values match `CATALOG`; custom/Empty definitions update in `CUSTOM_DIR`; internal id/container/workspace never change. QML state: `editOpen`, `editBoxId`, `editBoxName`, `editKindLabel`, `editKindDescription`, `editTagline`, `editDescription`, `editCommand`, `editCanCommand`, `editIconMode` (`keep`|`file`|`url`|`reset`), `editIconPreview`, `editIconDefault`, `editIconPath`, `editIconUrl`, `editIconHasCustom`, `editError`, `editBusy`, `editSeq`; helpers `resetEditDialogState()`, `openEditDialog()`, `closeEditDialog()`, `setEditIconMode()`, `pickEditIconFile()` (hides overlay, calls `agent.pick_icon_file`, preserves editor state), `submitEdit()` (one `agent.update_box`), and `editPreviewIcon`. `_box_kind()` supplies `kind_description` and `open_label` for cards/detail/Help.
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
- **Opt-in desktop access:** `profile/hako-agent.yaml` has no devices.
  `_host_gui_specs()` supplies uid/gid/runtime/display paths;
  `_desktop_device_specs()` builds reserved local `hako-desktop-gpu`,
  `hako-desktop-pulse`, `hako-desktop-wayland` and `hako-desktop-x11` device
  arguments. Per-box local config `user.hako.desktop_access` defaults off and
  `user.hako.desktop_devices` records the reserved managed device names across
  upgrades/session changes. A reserved device is owned when tracked (with the
  expected type) or when its reserved type/stable listen shape matches even if
  runtime/display endpoints differ; unrelated/mismatched local devices are
  preserved and enabling refuses reserved-name conflicts. Legacy generic names
  (`gpu`, `pulse`, `wayland`, `x11`) are never modified or owned:
  `_unresolved_legacy_desktop_names()` detects old-shape devices
  (type + stable listen / gpu type) and surfaces them for manual removal before
  enabling and after disable/startup reconciliation instead of claiming access
  was removed.
  `_set_box_desktop_access(container, enabled)` adds/removes owned devices
  (replacing stale tracked endpoints), maintains/clears
  `user.hako.desktop_devices`, and uses transactional rollback that checks every
  command result and reads back host state including devices, flag and tracking;
  rollback removes confirmed successful adds and, for a timed-out add, reads
  the resulting device back and removes it only when its type/options exactly
  match the spec Hako attempted; differing/unrelated devices are preserved and
  reported. Inherited profile desktop devices are rejected before enabling and
  after read-back. If rollback or
  disable leaves devices/flag/tracking behind, it raises an explicit
  partial-cleanup error naming what remains (surfaced in the UI). Tests include
  stateful failure injection at every enable/disable command step, partial
  cleanup/retry recovery, crash leftovers, canonical tracking, and admin-device
  preservation.
  `_ensure_box_desktop_access()` reconciles before box start/install, removing
  owned local devices unless explicitly enabled and rejecting desktop devices
  inherited from the shared profile. `_agent_row()` and `_resource_boxes()`
  expose `desktop_access`. `App.qml` `requestSettingsDesktopAccess()` /
  `applySettingsDesktopAccess()` and `openAgent()` prompt with a confirmation
  explaining Wayland/X11 window/screen access, shared clipboard, audio and GPU
  before enabling; `SettingsDialog.qml` shows the opt-in toggle and
  `DetailDrawer.qml` shows the current state. Tests cover default-off profile,
  enable/disable/rollback, ownership preservation/conflicts, partial-cleanup
  errors, unresolved legacy device surfacing/manual removal, timed-out add
  identity verification, inherited-device rejection, RPC validation and UI
  explanation text.
- **Profiles and resources:** `DEFAULT_SETTINGS` = 4096 MiB RAM, unlimited CPU (0), unlimited processes (0), swap on, autostart off, persisted in `SETTINGS_FILE`; `_validate_settings()` enforces host bounds and `_render_profile()` renders `hako-agent`. `settings.update_profile` writes, calls `_prepare_profile(force=True)`, rolls back the file/profile on Incus failure, and intentionally does not touch per-box overrides. `_profiles_list()` reads all profiles via `incus profile list --format json`; `_profile_rows()` summarizes role (`Hako managed`/`Incus default`/`Other profile`), usage, config items (bounded cloud-init summaries) and devices. `_box_resource_state()` resolves each box's profile chain (`default` → `hako-agent`) and local Incus config from `incus list --format json`, returning `effective`, `display`, `inherited`, `inherit_display`, `sources`, `inherit_sources`, `overrides`, `has_override` and `any_override`; `_profile_summary()` reports counts (boxes/running/overridden/inherited). `_validate_box_override(s)()` validates per-box values (RAM 512..host, CPU 1..host — 0 is invalid local config, processes 64..65536 — 0 would freeze pids, booleans); `_apply_box_overrides()` applies `incus config set <box> key=value` / `unset` and rolls back applied keys on failure. `_resources_payload()` bundles settings/defaults/host/profile/profiles/boxes for `settings.get` and `system.status`. QML state: `settingsOpen`, `settingsTab` (`box`|`defaults`|`profiles`), `settingsBoxId`, `settingsProfileSel`, `settingsMemory/Cpu/Processes/Swap/Autostart`, `settingsBoxMemory/Cpu/Processes/Swap/Autostart`, `settingsBoxOv*`, `settingsError`, `settingsBusy`, `settingsSeq`, plus `resourceBoxes`, `resourceProfiles`, `resourceProfilesError`; helpers `applyResourcePayload()`, `openSettingsDialog()`, `closeSettingsDialog()`, `selectSettingsTab()`, `selectSettingsProfile()`, `initSettingsForms()`, `populateSettingsProfileForm()`, `populateSettingsBoxForm()`, `settingsBox()`, `settingsProfile()`, `settingsBoxInheritSource()`, `settingsBoxChain()`, `resetSettingsDefaults()`, `resetSettingsBoxField()`, `resetSettingsBoxAll()`, `submitSettingsProfile()`, `submitSettingsBox()`, `submitSettingsActive()`. `ui/SettingsDialog.qml` has three tabs (This box / All Hako boxes / Incus profiles), shows inherited vs override sources, uses inherited values on Reset, and switches tabs with Ctrl+1/2/3.
- **URL icon fetching:** `_validate_icon_url()` accepts only http/https
  (bare domains become https), rejects credentials/whitespace/backslashes and
  non-http schemes; redirects are revalidated by `_SafeRedirectHandler`.
  `_http_get()` caps downloads at 4 MB with a 10 s timeout and retries transient
  HTTP 403/429/5xx responses once after a short delay. `_resolve_icon_from_url()`
  accepts a direct image or parses HTML with `_discover_site_icons()`:
  apple-touch-icon links → `/apple-touch-icon.png` → icon links → Google favicon
  `sz=256`; every candidate is re-fetched and validated with
  `_detect_image_ext()` / `_valid_icon_payload()`. Downloaded bytes go through
  `_convert_icon_bytes_to_png()`; `_update_box()` in `hako_core/agents.py`
  stages the resulting override PNG and swaps override files transactionally.
  `agent.pick_icon_file` and `agent.update_box` validate the id/container
  through `_get_def()` and `_container_state()`.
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
  TUI, setup and TUI `.desktop` launchers) must use an app ID under
  `TUI.hako.*` (for example `TUI.hako.shell`, `TUI.hako.<id>`,
  `TUI.hako.setup`). Omarchy's Hyprland terminal tag only matches terminal
  classes plus `TUI.*`/`org.omarchy.*`; without that tag Omarchy's `SUPER+C/V`
  universal clipboard sends plain Ctrl+C/V instead of terminal copy/paste.
  `_migrate_terminal_launchers()` rewrites old managed `.desktop` files still
  containing `--app-id=Hako.` on `system.status`. `profile/hako-agent.yaml` and
  `EMPTY_BOX_PACKAGES` include `wl-clipboard`; on boxes opted in to desktop
  access, `wl-copy` / `wl-paste` work through the Wayland proxy.
  `_ensure_clipboard_tools_async()` best-effort installs it into older boxes on
  first terminal/workbench open.

**No host setup automation:** Hako never runs `sudo` or modifies the host;
never add a host-setup script, `system.host_setup` RPC, or commands that touch
packages, `/etc`, groups, systemd units or firewall rules from runtime code.
Manual setup steps belong in [getting-started.md](getting-started.md#manual-host-setup)
and must use scoped UFW rules for `incusbr0` only (`allow in ... port 67/53`
plus separate `route allow in/out`).

## Testing checklist for changes

1. `python3 -m py_compile hako.py hako_core/*.py`
2. `python3 -m unittest discover -s tests -v`
3. `omarchy plugin validate .`
4. Copy the checkout into `~/.config/omarchy/plugins/io.github.0-minus-0.hako`
   and run `omarchy restart shell` (long-lived bridge processes reload the new
   code; no helper script is used)
5. `omarchy agent look plugin . --out /tmp/hako-bar.png` (renders the bar
   widget and reports QML errors/warnings)
6. Live UI: open overlay, check the card grid/detail and **New box** button;
   press `n`/`a`, switch all three tabs (agent rows, empty name validation /
   duplicate error / preview, package search suggestions), then create a real
   box and watch the progress line move during container creation/cloud-init
   with live detail. Check `journalctl --user` for no Hako QML warnings.
7. For install/open changes: build a box (Empty box ~35 s, OpenClaw ~70 s,
   Hermes ~3–4 min), open its terminal, check workspace ACLs, checkpoint,
   restore, remove.
8. Regenerate screenshots/preview if UI visuals changed (including the New
   box dialog, moving progress and new icon); update docs and `CHANGELOG.md`;
   run the marketplace baseline scan (no download-and-pipe installers, no
   passwordless rules, no symlinks in the plugin dir).

## Never do

- Add host setup scripts or invoke `sudo`/privileged host changes from the plugin.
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
