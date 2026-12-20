# How Hako works

Hako is an Omarchy shell plugin: a QML overlay and bar widget talk to a small
stdlib-only Python backend over newline-delimited JSON, and the backend drives
Incus through its CLI.

```
┌────────────────────┐   JSON lines   ┌──────────────┐   incus CLI   ┌──────────────────────┐
│ App.qml (overlay)  │───────────────▶│ hako.py      │──────────────▶│ Incus daemon         │
│ BarWidget.qml      │◀───────────────│ stdlib only  │◀──────────────│  hako-hermes         │
└────────────────────┘  stdin/stdout  └──────────────┘               │  hako-openclaw       │
                                     ▲     │                         │  hako-empty          │
                                     │     ├── pacman -Ss (search)   │  hako-custom-<pkg>   │
                                     │     ├── tar pipe (host import)└──────────────────────┘
                                     │     └── image compositing (magick/rsvg)
                       ~/.local/share/applications, ~/.local/bin, ~/.local/state/hako, ~/Agents
```

## Plugin layout

| File | Role |
|---|---|
| `manifest.json` | Marketplace manifest (`io.github.0-minus-0.hako`, `bar-widget` + `overlay`) |
| `App.qml` | Overlay: setup card, card grid, detail drawer, add/search dialog, progress overlay, help, confirm dialogs |
| `BarWidget.qml` | Hako mark, boxed count, pulsing dot when any box runs; click toggles the overlay |
| `lib/rpc.js` | QML side of the JSON-RPC bridge (one bridge process per component) |
| `hako.py` | Backend: validation, Incus calls, jobs, package search, icons, launchers, snapshots |
| `profile/hako-agent.yaml` | Incus profile template rendered for the current host |
| `assets/` | Hako logo/badge, agent icons (Hermes, OpenClaw, Empty box), screenshots |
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
   dedicated thread; the UI polls `install.status` and `log.tail`.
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
   `__RUNTIME_DIR__`, `__WAYLAND_DISPLAY__`, `__X11_SOCKET__`.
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
- **Resources**: `limits.memory: 4GiB`.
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

- Containers are named `hako-hermes`, `hako-openclaw`, `hako-empty`, and
  `hako-custom-<package>`, all under a `hako-` prefix.
- Every container starts with `boot.autostart=false`; Hako starts it when you
  open the agent or terminal.
- New containers are launched with `incus launch images:archlinux/cloud <name>
  -p default -p hako-agent -c boot.autostart=false`, then Hako waits for
  `cloud-init status` to report `done` (up to 15 minutes).
- Install jobs update a single job structure protected by a lock. Job states:
  `Preparing → Container: <name> → Installing <name> | Installing base tools →
  Wiring launcher | Wiring workspace`. Progress, detail line, live log and
  redacted full log (`install.log`, `install.full.log`) are written under
  `~/.local/state/hako/`.
- Only one install job runs at a time; the UI shows the overlay with steps and
  log and keeps it visible after completion until dismissed.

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

A box with no agent. Hako explicitly installs:

`base-devel git nodejs npm python python-pip yay openssh ripgrep`

(then touches `/root/.hako/setup-done`). It has no setup wizard, no CLI/agent
launcher and no app-menu entry. Its primary action is **Open box terminal
(root)** (`t`/Enter), which runs `bash -lc "cd /workspace && exec bash"` in a
terminal. Workspaces, snapshots, restore and removal use the same machinery as
every other box.

### Any Arch / Omarchy package (custom boxes)

1. Search: `packages.search` runs `pacman -Ss --color never` on the host with
   `LC_ALL=C`, parses repo/name/version/`[installed]` and descriptions, and
   ranks results (exact name, prefix, name/description word matches, with a
   bonus for curated `omarchy` repo packages and installed packages).
   Queries are 2–40 lowercase characters (`a-z 0-9 @ _ + . -`), escaped so
   regex characters are literal, cached for 60 seconds, and return at most 12
   rows (UI asks for 6).
2. Install: `pacman -S --noconfirm --needed <package>` inside the new box.
3. Command detection: reads the package's `.desktop` file `Exec=` when valid,
   otherwise resolves binaries from `pacman -Qlq <package>` and validates with
   `command -v` / `test -x` inside the box. A user-supplied override is also
   validated before use.
4. Icon: copies the package's icon out of the box (desktop `Icon=` or icon
   theme lookup in hicolor/Adwaita/pixmaps), converts it to a 256×256 PNG in
   `~/.local/state/hako/icons/<agent>.png`, or falls back to a monogram tile.
   The card shows the app icon; the launcher icon is that icon with the Hako
   badge composited on top.
5. Custom definition: `~/.local/state/hako/custom/<agent>.json` holds id, name,
   command, type (`tui`/`gui`), icon and package. Removing the box deletes the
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
- The icon is the agent icon with `assets/badge.png` composited in the bottom
  right with ImageMagick.

Hako only deletes desktop files/wrappers that contain its ownership markers.
On plugin updates the icon version file (`~/.local/state/hako/icons.version`)
triggers a refresh of launcher icons and extraction of custom card icons.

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
| `~/.local/state/hako/custom/<id>.json` | Custom box definitions |
| `~/.local/state/hako/icons/<id>.png` | Extracted app icons for custom box cards |
| `~/.local/state/hako/icons.version` | Icon set version used to refresh launchers |
| `~/.local/state/hako/profile.sha256` | Rendered profile hash |

Log redaction replaces common secret patterns (API keys, GitHub/Slack/AWS
tokens, bearer tokens) with `[redacted]` before writing to disk or returning
them over RPC.

Next: [Agents and boxes](agents.md) · [Security model](security.md) ·
[Troubleshooting](troubleshooting.md)
