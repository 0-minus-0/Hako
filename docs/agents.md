# Agents and boxes

Hako ships two built-in agents (**Hermes**, **OpenClaw**) and one **New box**
chooser that creates an **Agent box**, a named **Empty box** workbench, or a
**Single app** box (GUI or terminal) from the Arch / Omarchy repositories.

## Built-in cards

### Hermes (Nous Research)

- **Package**: `hermes-desktop` from the Omarchy repository.
- **Runtime**: the package's installer runs with the upstream commit/branch
  pinned from `/opt/hermes-desktop/resources/install-stamp.json` into
  `/root/.hermes`, `/usr/local/bin/hermes` and `/usr/local/lib/hermes-agent`.
- **Setup** (`s`): `cd /workspace && hermes setup` inside a terminal in the box.
  A marker `/root/.hako/setup-done` is written when the wizard exits.
- **Open** (`o`/Enter when configured): the `hermes` TUI in a terminal inside
  the box.
- **Host import** (`i`): copies host `~/.hermes` config, memory, skills, cron
  and sessions into the box (see [how it works](how-it-works.md#host-config-import)).
- **Launcher**: `Hermes (Hako)` in `SUPER + SPACE` / app grid.
- **Card icon**: `assets/agents/hermes.png`.

### OpenClaw

- **Package**: `openclaw` from the Omarchy repository; its local installer
  creates a private Node runtime under `/root/.openclaw`.
- **Setup** (`s`): `openclaw onboard --flow quickstart --skip-daemon
  --skip-ui` in a terminal inside the box. A watcher marks setup done as soon
  as `/root/.openclaw/openclaw.json` is written and stops the wizard.
- **Open** (`o`/Enter): starts the gateway if needed inside the box
  (`127.0.0.1:18789`, loopback only), publishes it through an Incus proxy
  device on a free host loopback port, reads the tokenised dashboard URL with
  `openclaw dashboard --json`, and opens it in your browser. The proxy is never
  exposed on the LAN.
- **Gateway** (`g`): start / stop the gateway. A live dot appears in the card
  and detail drawer when it is running.
- **Host import** (`i`): copies host `~/.openclaw` config, credentials, agents,
  memory, workspace, devices, identity and skills into the box, marks setup
  done and ensures the gateway is running.
- **Launcher**: `OpenClaw (Hako)`.
- **Card icon**: `assets/agents/openclaw.png`.

Session tokens are read from the box at open time and given to your browser;
they are never stored in QML state or written to Hako logs.

### Empty box (named workbench)

Empty boxes are created on demand — there is no fixed "Empty box" card. Open
**New box** (`n`) → **Empty box** (`2`), choose a name and press `Enter`.

- **Name rules**: 1–32 characters; first character letter or number; then
  letters, numbers, spaces, `.`, `_` or `-`; no `..`. The name is trimmed and
  slugged for paths/ids (e.g. `Build Env` → `empty-build-env`, `Data Lab` →
  `empty-data-lab`). Duplicate names/containers are rejected with an inline
  error.
- **Container**: `hako-empty-<slug>`; **workspace**:
  `~/Agents/empty-<slug>` ↔ `/workspace`; **definition**:
  `~/.local/state/hako/custom/empty-<slug>.json`. Create as many differently
  named Empty boxes as you like.
- **Packages installed explicitly on top of the profile base**:
  `base-devel`, `git`, `nodejs`, `npm`, `python`, `python-pip`, `yay`,
  `openssh`, `ripgrep`. The profile already provides `git`, `base-devel`,
  `curl`, `fzf`, `gum`, `jq`, `plocate`, `pulseaudio`, `mesa-utils`, `less`,
  `nano`, `which` and `yay`; the explicit install makes the workbench promise
  independent of profile changes.
- **Primary action**: **Open box terminal (root)** (`t` / Enter). Opens a
  terminal running `bash` at `/workspace` inside the box.
- **Actions**: open box terminal, open workspace folder, checkpoint, restore
  last checkpoint, remove box (keeps workspace).
- **No setup wizard, no launcher, no agent open command.** Remove and rebuild a
  box whenever you want a clean machine; keep files in `/workspace` or
  checkpoints.
- **Card icon**: `assets/agents/empty.png` (amber crate with terminal prompt).

If you need extra tools permanently, add them to `EMPTY_BOX_PACKAGES` in
`hako_core/config.py` (and rebuild the box) or install them ad hoc with
`pacman -S` or `yay -S` inside the box.

## New box chooser

Press **New box** in the boxes-grid header (or `n`) to open the single creation
dialog. It has three tabs and one primary action:

| Tab | Key | What it does |
|---|---|---|
| **Agent box** | `1` | Lists Hermes and OpenClaw with icons, taglines and boxed status. Pick an unboxed row (or `↑`/`↓` + `Enter`) to box it; already-boxed agents are disabled and marked *Already boxed*. |
| **Empty box** | `2` | Name field with live container/workspace preview, validation and inline errors. `Enter` builds the named workbench. |
| **Single app** | `3` | Package search + optional launch command override to box one GUI or terminal package. `Enter` boxes the highlighted suggestion (or exact typed name). |

Press `a` as a shortcut that opens the same dialog directly on **Single app**.
The dialog replaces the old separate Add and Empty dialogs, so there is only
one creation entry point. On success it closes, the progress overlay appears,
and the new box is selected when the job finishes.

### Keyboard and mouse

| Input | Result |
|---|---|
| `1` / `2` / `3` | Switch between Agent box, Empty box and Single app (always) |
| `←` / `→` | Cycle tabs from every mode. In a text field they move the caret while there is room, then switch tabs at the start/end; an empty field switches immediately |
| `Tab` | In Empty box: move to the next tab. In Single app: fill highlighted suggestion / move to launch-command field; from launch command, back to package field |
| `↑` / `↓` | Agent box: move between unboxed agents. Single app: move through suggestions |
| `Enter` | Primary action: box selected agent / create named Empty box / box app (in text fields it submits; in Single app with a selected suggestion it installs the suggestion when appropriate) |
| `Esc` | Close the dialog |
| Click / double-click | Tabs switch; agent row or its Box button boxes the agent; suggestion single-click fills, double-click fills and installs |

If both Hermes and OpenClaw already have boxes, the Agent box tab says so and
its primary action is disabled; use Empty box or Single app.

### Searching packages

- Type at least **two characters**; Hako debounces 180 ms and asks the backend
  to run `pacman -Ss` against the host's enabled repositories (`core`, `extra`,
  `multilib`, `omarchy`).
- The dialog lists up to **six** matches with package name, repo, version,
  `installed` flag and a one-line description. Search covers both package
  names and descriptions, so words like `browser`, `editor`, `music` or
  `terminal` work even if you do not know the exact package name.
- Ranking prefers exact names, then prefixes, then name/description word
  matches, with bonuses for curated `omarchy` packages and already-installed
  packages.
- **AUR is not searched.** If you need an AUR package later, install `yay`
  inside a box (it is preinstalled) or add a package that exists in the
  configured repos.

### What gets built

- **Container**: `hako-custom-<slug>` (for example `hako-custom-btop`).
- **Install**: `pacman -S --noconfirm --needed <package>` inside the new box —
  only that single package on top of the shared base.
- **Launch command**: optional override; otherwise Hako ranks the package's
  `.desktop` entries (preferring the real app over config/helper/NoDisplay
  entries), takes the first valid `Exec=` (field codes stripped), and falls
  back to a binary matched from `pacman -Qlq <package>` validated inside the box.
  If no command is found the install fails with a clear error instead of guessing.
  Known GUI apps that reject root get an `env` compatibility prefix (Zed →
  `env ZED_ALLOW_ROOT=true zeditor`); existing custom boxes are migrated when
  status refreshes.
- **Type**: desktop entry without `Terminal=true` → GUI (`--open`, launched as a
  background process with `StartupWMClass` recorded and output appended to
  `/root/.hako/gui.log`); otherwise TUI (`--attach`, opened in a terminal). The
  `.desktop` `Path=` working directory is used when it is a safe absolute path,
  otherwise `/workspace`. Cards and detail show the resulting kind indicator:
  `Agent · TUI`, `Agent · Web UI`, `GUI app`, `TUI app` or `Empty box`.
- **Icon**: extracted from the box into `~/.local/state/hako/icons/<box>.png`,
  else fetched automatically from the package desktop `URL=` / `pacman -Si`
  homepage (same website icon discovery as **Edit box…**), else a monogram
  tile. The card uses this custom override if one is set, otherwise this
  extracted/site icon; the app-menu launcher uses the effective icon with the
  Hako badge.
- **Launcher**: `<Name> (Hako)` with `.desktop` metadata and wrapper.
- **Definition**: saved to `~/.local/state/hako/custom/<box>.json`.

Removing a custom box deletes its container, launcher, wrapper, definition and
cached card icon, but keeps `~/Agents/custom-<pkg>`. Snapshots belong to the
container and are deleted with it — export anything valuable to the workspace
first.

## Working with boxes

### Terminals and workspaces

- `t` opens a **root terminal inside the selected box** at `/workspace`. This
  works for every boxed agent, including the Empty box.
- `w` opens the host side (`~/Agents/<agent>`) in your file manager.
- Both host user and container root can read/write `/workspace` thanks to ACLs
  applied when the box is created. `/workspace` is the canonical path;
  `/root/workspace -> /workspace` is a convenience alias created when absent
  so apps/file pickers starting in `$HOME` (`/root`) can find the workspace.
  `/root` otherwise stays private to the box. Hako never overwrites an
  existing real `/root/workspace` directory/file or different symlink.
- Opening a box (terminal, setup, agent/app open, gateway) checks and repairs
  the host folder, Incus `workspace` device (`source`/`path`), ACLs while
  running, and the `/root/workspace` alias. Raw `incus exec` starts in `/root`
  by Incus default; use `incus exec --cwd /workspace <box> -- bash` manually.
- **Desktop access is off by default.** For GUI/audio apps, the owner enables
  **Settings → This box → Enable desktop access…** (or confirms when opening a
  GUI app). Hako explains that apps in the box can then connect to the host
  Wayland/X11 session as the user — see/control windows and screen contents,
  shared clipboard, audio and GPU. Only enable boxes that need it and are
  trusted; terminal-only agents do not.
- **Clipboard:** box terminals use `TUI.hako.*` app IDs so Hyprland tags them
  as terminals and Omarchy's universal clipboard (`SUPER+C` / `SUPER+V`, or
  `Ctrl+Shift+C/V` directly) works with the host. A box with desktop access
  enabled also has `wl-clipboard`, so `wl-copy` / `wl-paste` work through its
  opt-in Wayland proxy.

### Editing a box: icon, title, notes and command

Press `e` (**Edit box — icon, title & notes…**) on any boxed card or choose it
in the detail drawer. One dialog edits everything in one save:

- **Icon** — preview plus **Choose image…** (PNG, SVG, JPG/JPEG or WebP, max
  4 MB), **Icon or website URL** (full image URL or a website such as
  `https://notion.so`), or **Reset** to the original icon. The dialog links to
  [dashboardicons.com](https://dashboardicons.com/) for finding icon links.
  For a website Hako tries `<link rel="apple-touch-icon">`, then
  `/apple-touch-icon.png`, then icon links, then the Google favicon service;
  otherwise paste a direct PNG/SVG/JPG/WebP URL.
- **Title** — required display name shown on the card, detail title and
  launcher (`<Name> (Hako)`).
- **Tagline** — short subtitle on the card and launcher comment.
- **Description / notes** — multi-line notes shown at the top of the detail
  drawer (up to 800 characters).
- **Launch command** — app boxes only; validated inside the box before saving.

The dialog also explains the box's type (`Agent · TUI`, `Agent · Web UI`,
`GUI app`, `TUI app`, `Empty box`). Choosing a file or resetting the icon only
prepares a preview: **Save changes** commits metadata, command and icon
together, rewrites the launcher once, and rolls back metadata/icons/launcher
if validation or Incus fails. Cancel leaves the box untouched. Custom and
Empty boxes update `~/.local/state/hako/custom/<id>.json`; built-in
Hermes/OpenClaw overrides live in `~/.local/state/hako/meta/<id>.json` and are
removed when fields match the built-in values again. Icon overrides are stored
privately at `~/.local/state/hako/icons/overrides/<box>-<hash>.png`. The
internal `id`, container name, workspace folder and snapshots never change.
There is no separate `m` action.

### Profile settings and resource limits

![Settings — this box, defaults and all Incus profiles](../assets/screenshots/settings.png)

Press `,` or click **Settings** in the header. Settings has three tabs:

- **This box** edits per-box overrides for the selected card: RAM limit (MiB,
  512..host RAM), CPU cores (1..host CPUs), max processes (64..65536), allow
  swap and start on boot. Every field shows its source — **Inherited from
  `hako-agent` profile** (or Incus default) or **Box override**. Editing a
  field creates a local override; **Reset** removes just that override and
  restores the inherited value, while **Reset all box overrides** clears all
  five. Overrides live in the instance's local Incus config
  (`limits.memory`, `limits.cpu`, `limits.processes`, `limits.memory.swap`,
  `boot.autostart`), so Incus applies them after profiles and memory/CPU/
  process limits take effect live where supported. A box-local CPU or
  process limit must be a positive value; use Reset to return to the profile
  default (the profile's `0` means unlimited). Use 65536 processes for no
  practical per-box cap.
- **All Hako boxes** edits the shared `hako-agent` default profile: RAM
  (default 4096 MiB), CPU cores (`0` = unlimited), max processes (`0` =
  unlimited or 64..65536), swap and boot autostart. These are defaults for
  every Hako box that inherits them — a 3 GiB setting gives each box its own
  3 GiB cap, not a shared pool. Saving here updates `hako-agent` and never
  erases per-box overrides; the dialog shows how many boxes inherit all
  defaults and how many have overrides. **Reset defaults** restores 4 GiB RAM,
  unlimited CPU/processes, swap on, autostart off.
- **Incus profiles** explains the Incus model and lists **every** profile on
  the host (not only `hako-agent`): `default` (Incus system profile),
  `hako-agent` (Hako-managed), and any other profiles, with role, instance
  count/list, config keys and devices. Selecting a profile shows its full
  summary and the `incus profile show` command. The selected box's profile
  chain (for example `default → hako-agent`) and whether local overrides apply
  last are shown above the list. Only `hako-agent` defaults and per-box
  overrides are editable; other profiles are read-only.

Settings defaults are validated and saved privately to
`~/.local/state/hako/settings.json`; the backend re-renders `hako-agent` and
rolls back on Incus failure. `settings.update_box` validates and applies
local overrides with rollback on failure. Security-critical profile keys stay
fixed and are not exposed.

**Settings keyboard:** `←`/`→` switch tabs from the tab bar or any button/control (`Ctrl+1/2/3` jumps directly); in a text field `←`/`→` moves the caret first and switches tabs at the start/end. `↑`/`↓` or `Tab`/`Shift+Tab` move through fields, toggles, Reset and footer buttons; in **Incus profiles** `↑`/`↓` chooses a profile, `Home`/`End` jump to first/last, and the list scrolls the selection into view. `PageUp`/`PageDown` scroll the section, `Enter` saves or activates the focused button, and `Esc` closes from any focused control. Reset buttons return focus to their field after disappearing. The **Edit box** dialog has a full `Tab`/`Shift+Tab` chain across fields, icon buttons, Cancel and Save, with `Esc` from everywhere; **Help** (`?`) scrolls with arrows, `PageUp`/`PageDown`, `Home`/`End`.

### Checkpoints

- `c` creates a checkpoint named `checkpoint-<YYYYmmdd-HHMMSS>` (Incus
  snapshot).
- `R` restores the latest checkpoint after confirmation. The box is stopped,
  restored and restarted if it was running.
- Each snapshot row in the detail drawer has **Restore** and delete buttons.
- Snapshots cover the box filesystem; `/workspace` is not reverted. A box can
  have multiple checkpoints; the most recent four are listed in the drawer.

### Host config import

`i` copies host settings & keys for Hermes or OpenClaw into the box, replacing
files with the same names inside the box. The host folder is never modified.
The action is only shown when `~/.hermes/config.yaml` or
`~/.openclaw/openclaw.json` (or the folder) exists.

### Removing a box

`d` asks for confirmation, then removes the container, launcher, wrapper,
cached icons and custom definition. The workspace folder is kept. The card
returns to "not boxed" so you can rebuild it later.

## App-menu launchers and Omarchy menu

Boxed agents get launchers in `~/.local/share/applications/hako-<agent>.desktop`
and wrappers in `~/.local/bin/hako-<agent>`. Optional entries for the Omarchy
menu (`~/.config/omarchy/extensions/omarchy-menu.jsonc`) are shown in the
README.

Next: [How Hako works](how-it-works.md) · [Security model](security.md) ·
[Troubleshooting](troubleshooting.md)
