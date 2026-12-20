# How Hako works

Hako is an Omarchy shell plugin: a QML overlay and bar widget talk to a small
stdlib-only Python backend over newline-delimited JSON, and the backend drives
Incus through its CLI.

```
┌────────────────────┐   JSON lines   ┌──────────────┐   incus CLI   ┌──────────────────────┐
│ App.qml (overlay)  │───────────────▶│ hako.py      │──────────────▶│ Incus daemon         │
│ BarWidget.qml      │◀───────────────│ stdlib only  │◀──────────────│  hako-hermes         │
└────────────────────┘  stdin/stdout  └──────────────┘               │  hako-openclaw       │
                                     ▲     │                         │  hako-empty-<name>   │
                                     │     ├── pacman -Ss (search)   │  hako-custom-<pkg>   │
                                     │     ├── tar pipe (host import)└──────────────────────┘
                                     │     └── image compositing (magick/rsvg)
                       ~/.local/share/applications, ~/.local/bin, ~/.local/state/hako, ~/Agents
```

## Plugin layout

| File | Role |
|---|---|
| `manifest.json` | Marketplace manifest (`io.github.0-minus-0.hako`, `bar-widget` + `overlay`) |
| `App.qml` | Overlay controller: state, RPC, keyboard routing, header, grid shell, footer, confirm; renders `ui/` components |
| `ui/*.qml` | Cards, detail drawer, setup screen, New box / Settings / box-info / icon dialogs, progress / working / help overlays (each gets `app: root`) |
| `BarWidget.qml` | Compact colored Hako mark + boxed count (no dot); click toggles the overlay |
| `lib/rpc.js` | QML side of the JSON-RPC bridge (one bridge process per component) |
| `hako.py` | Thin CLI/RPC entrypoint (`_handle`, `--attach`/`--open`, stdin loop); re-exports backend helpers |
| `hako_core/` | Backend modules: `config`, `common`, `profiles`, `containers`, `icons`, `apps`, `launchers`, `agents`, `installs`, `runtime`, `rpc` |
| `profile/hako-agent.yaml` | Incus profile template rendered for the current host |
| `assets/` | Hako mark/badge (open crate + box spirit peeking), agent icons (Hermes, OpenClaw, amber Empty box crate), screenshots |
| `scripts/` | Host setup, local install, icon generation |
| `tests/test_hako.py` | Portable unit tests (no Incus required) |
| `docs/` | This documentation |

## Request flow

1. `App.qml` and `BarWidget.qml` each start `python3 <pluginDir>/hako.py`.
2. Requests are newline-delimited JSON:
   `{"id":"1","method":"agents.list","params":{}}`.
3. Responses are `{"id":"1","result":...}` or
   `{"id":"1","error":{"message":"..."}}`. Errors never kill the bridge.
4. `hako.py` runs non-job methods on a small thread pool and long installs on a
   dedicated thread. `agent.install` seeds the job synchronously before
   returning, so the overlay appears immediately; then the UI polls
   `install.status` and `log.tail`.
5. Host launchers call `hako.py --attach <id>` (TUI) or `hako.py --open <id>`
   (GUI / OpenClaw dashboard / Empty box shell) without going through the
   overlay.

Every validated parameter crosses the RPC boundary: ids, packages, snapshot
names, containers and search queries all have strict regexes. Subprocesses get
`stdin=DEVNULL` unless data is piped in, so they cannot hang on the bridge's
stdin pipe.

## The `hako-agent` Incus profile

`profile/hako-agent.yaml` is a template. On every open (`system.status`) Hako:

1. Renders it with the host's real values: `__UID__`, `__GID__`,
   `__RUNTIME_DIR__`, `__WAYLAND_DISPLAY__`, `__X11_SOCKET__`, and the resource
   limits from `~/.local/state/hako/settings.json` (`__LIMITS_MEMORY__`,
   `__LIMITS_SWAP__`, `__LIMITS_EXTRA__`, `__BOOT_AUTOSTART__`).
2. Hashes the result and compares it with
   `~/.local/state/hako/profile.sha256`.
3. Creates or edits the `hako-agent` profile in Incus when missing or changed.

The profile gives every container:

- **Base system**: Arch Linux cloud image `images:archlinux/cloud`.
- **Repositories**: Omarchy stable mirror with `[core]`, `[extra]`,
  `[multilib]`, `[omarchy]`, keyrings initialized in `runcmd`.
- **Base packages**: `base-devel`, `git`, `curl`, `fzf`, `gum`, `jq`,
  `plocate`, `pulseaudio`, `mesa-utils`, `less`, `nano`, `which`; then `yay`
  is installed from the Omarchy repository after the keyring is trusted.
- **Services**: systemd; pacman-init is disabled after bootstrapping.
- **Resources**: `limits.memory` (default `4GiB`), `limits.memory.swap`,
  optional `limits.cpu` / `limits.processes` and `boot.autostart` — one shared
  per-box limit for every container using the profile. Edit them in
  **Settings** (`settings.update` → `_render_profile` → profile edit); the
  dialog shows the shared profile name, box usage and a read-only **Show
  profile** limits preview.
- **GUI / audio proxies** (bound to the current user, never the network):
  - Wayland socket → `/mnt/wayland`
  - X11 socket → `/mnt/X0`
  - PulseAudio socket → `/mnt/pulse.sock`
- **Environment** written to `/etc/profile`: `DISPLAY=:0`,
  `WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR=/run/user/1000`, `PULSE_SERVER`, and
  `PATH` including `/root/.local/bin`, `/root/.openclaw/bin` and
  `/usr/local/bin`.
- **About file**: `/root/.hako/about` reminds the agent it is root inside a
  box and that `/workspace` is the shared folder.

The profile contains no passwordless sudo rules and no download-and-execute
installers.

## Containers and jobs

- Containers are named `hako-hermes`, `hako-openclaw`, `hako-empty-<name>`
  (one per named Empty box) and `hako-custom-<package>`, all under a `hako-`
  prefix.
- Every container inherits `boot.autostart` from the shared `hako-agent`
  profile (Settings defaults it to off); Hako starts it when you open the agent
  or terminal.
- New containers are launched with `incus launch images:archlinux/cloud <name>
  -p default -p hako-agent`, then Hako waits for `cloud-init status` to report
  `done` (up to 15 minutes).
- Install jobs update a single job structure protected by a lock. Job states:
  `Preparing → Container: <name> → Installing <name> | Installing base tools →
  Wiring launcher | Wiring workspace`. Progress is strictly monotonic: step
  boundaries set the floor and pacman `(n/total)` lines advance within the
  active step (`_set_active_progress`), never jumping backwards. For phases
  without a measurable percentage (image download, container creation,
  cloud-init first boot) the backend publishes a live detail line instead:
  profile check, “Downloading the Arch image and creating container…”, “First
  boot: waiting for cloud-init… Ns”, package output, wiring. The QML progress
  bar combines solid fill with a continuously sweeping highlight, so the line
  always visibly moves while a job runs.
- Only one install job runs at a time; the UI shows the overlay with steps,
  live detail, elapsed time and log and keeps it visible after completion until
  dismissed. The filtered/redacted UI log and full debug log are written under
  `~/.local/state/hako/` (`install.log`, `install.full.log`).

## Inside a box

Commands run as **root inside the container** via
`incus exec <box> -- bash -lc "<command>"` so `/etc/profile` sets GUI
variables and PATH.

### Hermes

1. `pacman -S --needed hermes-desktop` from the Omarchy repository.
2. Reads `/opt/hermes-desktop/resources/install-stamp.json` to pin the
   upstream commit/branch and runs the package's installer into
   `/root/.hermes`, `/usr/local/bin/hermes` and `/usr/local/lib/hermes-agent`.
3. Setup wizard: `cd /workspace && hermes setup`.
4. Open: `hermes` TUI in a terminal (`hako-hermes` wrapper uses
   `hako.py --attach hermes`).

### OpenClaw

1. `pacman -S --needed openclaw`, then the package's local installer creates a
   private Node runtime under `/root/.openclaw`.
2. Setup wizard: `cd /workspace && openclaw onboard --flow quickstart
   --skip-daemon --skip-ui` in a terminal; a watcher marks setup done when
   `/root/.openclaw/openclaw.json` is written and stops the wizard.
3. Gateway: `openclaw gateway run --allow-unconfigured --bind loopback --port
   18789` detached inside the box (`/var/log/hako-gateway.log`).
4. Dashboard: Hako reads `openclaw dashboard --json` for the tokenised
   `browserUrl`, publishes the gateway on a host loopback port through an
   Incus `proxy` device named `hako-ui`
   (`listen=tcp:127.0.0.1:<port>`, `connect=tcp:127.0.0.1:18789`), rewrites the
   port if needed, and opens it in the browser. It is never bound to the LAN.

### Empty box

Named boxes with no agent, created from **New box** → **Empty box**. Hako
validates the chosen name (1–32 letters, numbers, spaces or `._-`, starting
with a letter/number, no `..`), slugs it (`empty-<slug>`), writes
`~/.local/state/hako/custom/empty-<slug>.json`, and builds container
`hako-empty-<slug>` with workspace `~/Agents/empty-<slug>`. Multiple
differently named Empty boxes can exist at once; duplicate names/containers
are rejected before a job starts.

Hako explicitly installs:

`base-devel git nodejs npm python python-pip yay openssh ripgrep`

(then touches `/root/.hako/setup-done`). It has no setup wizard, no CLI/agent
launcher and no app-menu entry. Its primary action is **Open box terminal
(root)** (`t`/Enter), which runs `bash -lc "cd /workspace && exec bash"` in a
terminal. Workspaces, checkpoints, restore and removal use the same machinery
as every other box; removing one keeps `~/Agents/empty-<slug>` and deletes its
definition JSON.

### Any Arch / Omarchy package (custom boxes)

1. Search: `packages.search` runs `pacman -Ss --color never` on the host with
   `LC_ALL=C`, parses repo/name/version/`[installed]` and descriptions, and
   ranks results (exact name, prefix, name/description word matches, with a
   bonus for curated `omarchy` repo packages and installed packages).
   Queries are 2–40 lowercase characters (`a-z 0-9 @ _ + . -`), escaped so
   regex characters are literal, cached for 60 seconds, and return at most 12
   rows (UI asks for 6).
2. Install: `pacman -S --noconfirm --needed <package>` inside the new box.
3. Command detection: reads up to 12 package `.desktop` entries, scores them
   to prefer the real app over config/NoDisplay/helper entries, takes the first
   valid `Exec=` (field codes stripped), otherwise resolves binaries from
   `pacman -Qlq <package>` and validates with `command -v` / `test -x` inside
   the box. A user-supplied override is also validated before use. Desktop
   `StartupWMClass=` and a safe absolute `Path=` are recorded. GUI apps launch
   detached with output appended to `/root/.hako/gui.log` inside the box.
   Hako boxes run apps as root, so GUI apps that reject root get a launch env
   prefix automatically (Zed: `env ZED_ALLOW_ROOT=true zeditor`); existing
   custom boxes are migrated on the next status check.
   Each row also carries `kind` / `kind_label`, `mode` / `mode_label` and a
   card `badge_label`: `Agent · TUI` (Hermes), `Agent · Web UI` (OpenClaw),
   `GUI app` (custom GUI), `TUI app` (custom terminal) or `Empty box`.
4. Icon: copies the package's icon out of the box (desktop `Icon=` or icon
   theme lookup in hicolor/Adwaita/pixmaps), converts it to a 256×256 PNG in
   `~/.local/state/hako/icons/<agent>.png`; if none exists, fetches the icon
   from the desktop `URL=` / package homepage with the same website discovery
   as Change icon…, and only then falls back to a monogram tile. The card shows
   the app icon; the launcher icon is that icon with the Hako badge composited
   on top.
5. Custom definition: `~/.local/state/hako/custom/<agent>.json` holds id, name,
   command, type (`tui`/`gui`), icon and package (named Empty boxes use the
   same folder as `empty-<slug>.json`). Removing the box deletes the
   definition, launcher and state icon, but keeps `~/Agents/custom-<pkg>`.

## Shared workspace

Each box gets an Incus disk device:

```
incus config device add <container> workspace disk source=~/Agents/<agent> path=/workspace
```

Hako then applies a default ACL (`setfacl`) granting the host uid and the
host uid that container root maps to (read from `/proc/self/uid_map` inside the
container, typically `1000000`) access to the folder and new files. If `setfacl`
is unavailable, the folder is `chmod 0777`. Nothing else from the host home is
mounted into a box.

## Launchers and icons

For every non-empty box Hako writes:

- `~/.local/bin/hako-<agent>` — runs `hako.py --attach <agent>` (TUI) or
  `--open <agent>` (GUI/dashboard). The wrapper carries `Managed by hako`.
- `~/.local/share/applications/hako-<agent>.desktop` — `Name=<Name> (Hako)`,
  `Icon=~/.local/share/icons/hako/<agent>.png`, `X-Hako-Managed=true`, and
  metadata keys `X-Hako-Agent`, `X-Hako-Container`, `X-Hako-Type`,
  `X-Incus-Container`. All container-sourced text is sanitized to one line
  before writing.
- The icon is the agent/app icon with `assets/badge.png` (the mint open-crate
  box-spirit tile) composited in the bottom right with ImageMagick.
- The Hako mark itself is an open mint crate with its cream lid hinged ajar and
  a small box spirit peeking over the front rim: `assets/badge.svg` →
  `badge.png` is the colored tile shown on the main page and composited on
  launchers, while `assets/bar-mark.svg` is the compact bold colored badge for
  the bar icon slot (a chunky tile, tilted lid, mint wall and two eye notches,
  sized with `BarIconButton` at ~10px; boxed count in `Style.font.bodySmall`;
  no blinking dot). Named Empty boxes keep the amber crate-with-prompt icon
  (`assets/agents/empty.png`) so they stay visually distinct from the Hako
  mark.
- Users can override any boxed card's icon: **Change icon…** (`e`) opens a
  dialog where you can choose a local PNG/SVG/JPG/WebP file or paste a full
  image URL / website URL. The dialog links to
  [dashboardicons.com](https://dashboardicons.com/) (opens in your browser) to
  find and copy full PNG/SVG links. Hako downloads and validates/converts the
  image (for a website it tries apple-touch-icon, `/apple-touch-icon.png`, icon
  links and the Google favicon service), stores a private PNG override under
  `~/.local/state/hako/icons/overrides/<id>-<hash>.png`, and refreshes the card
  plus the badged launcher icon for agent/app boxes. **Reset to default** inside
  the dialog removes the override and restores the original icon; there is no
  separate `E` shortcut. Named Empty boxes have no launcher, so only their card
  icon changes.
- Custom app boxes without a shipped package icon try their package homepage
  icon automatically with the same website discovery, then fall back to a
  monogram tile.
- **Rename & notes:** **Edit box info…** (`m`) edits display name, tagline,
  multi-line description/notes and (for app boxes) the validated launch command.
  Custom/Empty definitions are updated in `custom/<id>.json`; built-in overrides
  live in `meta/<id>.json` and disappear when reset to built-in values.
  Launchers/wrappers are rewritten with the new display name; the internal
  container and workspace names never change.
- **Profile resource limits:** **Settings** (`,` or header button) edits the
  shared `hako-agent` profile: RAM MiB (512..host RAM, default 4096), CPU cores
  (0 = unlimited), max processes (0 or 64..65536), swap allowed and start on
  boot. The profile applies the same **per-box** limit to every box using it
  (for example 3 GiB means each box gets a 3 GiB cap, not 3 GiB shared total);
  Hako has no per-box override UI. The dialog states this, shows profile usage,
  and can display the effective profile limits read-only. Changes are
  validated, saved to `settings.json`, applied through
  `_prepare_profile(force=True)` and inherited live by existing boxes where
  Incus supports it. Security isolation settings are not editable.
- Terminal windows (box shell, agent TUI, setup and host setup) use
  `TUI.hako.*` app IDs so Hyprland tags them `terminal` and Omarchy's
  `SUPER+C/V` universal clipboard sends terminal copy/paste chords. The
  profile and Empty box packages include `wl-clipboard` so `wl-copy` /
  `wl-paste` work inside boxes through the Wayland proxy; older boxes install
  it best-effort on first terminal open.

Hako only deletes desktop files/wrappers that contain its ownership markers.
On plugin updates the icon version file (`~/.local/state/hako/icons.version`)
triggers a refresh of launcher icons and extraction of custom card icons;
this release uses `ICON_VERSION = "4"`.

## Snapshots

Checkpoints are plain Incus snapshots:

- `c` → `incus snapshot create <box> checkpoint-<YYYYmmdd-HHMMSS>`
- `R` → stops the box if running, `incus snapshot restore <box> <name>`, starts
  it again.
- The checkpoint list in the detail drawer can restore or delete individual
  snapshots.

Snapshots capture the container filesystem, not `/workspace`.

## Host config import

`i` (**Copy host settings & keys**) is available for Hermes and OpenClaw when
`~/.hermes` or `~/.openclaw` exists. Hako streams a curated set of files with
`tar` into `/root` inside the box:

- Hermes: `config.yaml`, `.env`, `SOUL.md`, `USER.md`, `MEMORY.md`, `memories`,
  `skills`, `cron`, `plugins`, `sessions`, `state.db`, `projects.db` (excludes
  `hermes-agent`, `tools`, `bin`, `cache`, `logs`, `node_modules`, `browser`).
- OpenClaw: `openclaw.json`, `credentials`, `credentials.json`, `agents`,
  `memory`, `workspace`, `devices`, `identity`, `skills` (excludes `node_modules`,
  `logs`, `cache`, `browser`, `*.log`).

Existing files inside the box with the same names are replaced. The host
folder is not modified. After import the setup marker is written; OpenClaw's
gateway is ensured running.

## State and logs

| Path | Purpose |
|---|---|
| `~/.local/state/hako/` | Private state dir (`0700`) |
| `~/.local/state/hako/install.log` | UI job log (noise filtered, secrets redacted) |
| `~/.local/state/hako/install.full.log` | Full streaming log (secrets redacted) |
| `~/.local/state/hako/runtime/<id>.json` | Launcher paths, OpenClaw proxy port |
| `~/.local/state/hako/custom/<id>.json` | Custom box and named Empty box (`empty-<slug>.json`) definitions |
| `~/.local/state/hako/meta/<id>.json` | Display-name/tagline/description overrides for built-in boxes |
| `~/.local/state/hako/settings.json` | Profile resource limits from Settings |
| `~/.local/state/hako/icons/<id>.png` | Extracted app icons for custom box cards |
| `~/.local/state/hako/icons/overrides/<id>-<hash>.png` | User-chosen box icon overrides (Change icon…) |
| `~/.local/state/hako/icons.version` | Icon set version used to refresh launchers |
| `~/.local/state/hako/profile.sha256` | Rendered profile hash |

Log redaction replaces common secret patterns (API keys, GitHub/Slack/AWS
tokens, bearer tokens) with `[redacted]` before writing to disk or returning
them over RPC.

Next: [Agents and boxes](agents.md) · [Security model](security.md) ·
[Troubleshooting](troubleshooting.md)
