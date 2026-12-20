# Agents and boxes

Hako ships two built-in agents (**Hermes**, **OpenClaw**) and one **New box**
chooser that creates an **Agent box**, a named **Empty box** workbench, or an
**Any app** box from the Arch / Omarchy repositories.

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

### OpenClaw (OpenClaw Foundation)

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
  slugged for paths/ids (e.g. `Tool Test` → `empty-tool-test`, `build-env` →
  `empty-build-env`). Duplicate names/containers are rejected with an inline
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
`hako.py` (and rebuild the box) or install them ad hoc with `pacman -S` or
`yay -S` inside the box.

## New box chooser

Press **New box** in the boxes-grid header (or `n`) to open the single creation
dialog. It has three tabs and one primary action:

| Tab | Key | What it does |
|---|---|---|
| **Agent box** | `1` | Lists Hermes and OpenClaw with icons, taglines and boxed status. Pick an unboxed row (or `↑`/`↓` + `Enter`) to box it; already-boxed agents are disabled and marked *Already boxed*. |
| **Empty box** | `2` | Name field with live container/workspace preview, validation and inline errors. `Enter` builds the named workbench. |
| **Any app** | `3` | Package search + optional launch command override. `Enter` boxes the highlighted suggestion (or exact typed name). |

Press `a` as a shortcut that opens the same dialog directly on **Any app**.
The dialog replaces the old separate Add and Empty dialogs, so there is only
one creation entry point. On success it closes, the progress overlay appears,
and the new box is selected when the job finishes.

### Keyboard and mouse

| Input | Result |
|---|---|
| `1` / `2` / `3` | Switch between Agent box, Empty box and Any app (always) |
| `←` / `→` | Cycle tabs from every mode. In a text field they move the caret while there is room, then switch tabs at the start/end; an empty field switches immediately |
| `Tab` | In Empty box: move to the next tab. In Any app: fill highlighted suggestion / move to launch-command field; from launch command, back to package field |
| `↑` / `↓` | Agent box: move between unboxed agents. Any app: move through suggestions |
| `Enter` | Primary action: box selected agent / create named Empty box / box app (in text fields it submits; in Any app with a selected suggestion it installs the suggestion when appropriate) |
| `Esc` | Close the dialog |
| Click / double-click | Tabs switch; agent row or its Box button boxes the agent; suggestion single-click fills, double-click fills and installs |

If both Hermes and OpenClaw already have boxes, the Agent box tab says so and
its primary action is disabled; use Empty box or Any app.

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
- **Install**: `pacman -S --noconfirm --needed <package>` inside the new box.
- **Launch command**: optional override; otherwise the package's `.desktop`
  `Exec=` if it resolves to an executable inside the box, else a binary matched
  from `pacman -Qlq <package>`. If no command is found the install fails with a
  clear error instead of guessing.
- **Type**: desktop entry without `Terminal=true` or a validated `.desktop`
  `Exec` → GUI (`--open`); otherwise TUI (`--attach`, opened in a terminal).
- **Icon**: extracted from the box into `~/.local/state/hako/icons/<box>.png`,
  else fetched automatically from the package desktop `URL=` / `pacman -Si`
  homepage (same website icon discovery as **Change icon…**), else a monogram
  tile. The card uses this custom override if one is set, otherwise this
  extracted/site icon; the app-menu launcher uses the effective icon with the
  Hako badge.
- **Launcher**: `<Name> (Hako)` with `.desktop` metadata and wrapper.
- **Definition**: saved to `~/.local/state/hako/custom/<box>.json`.

Removing a custom box deletes its container, launcher, wrapper, definition and
cached card icon, but keeps `~/Agents/custom-<pkg>` and any snapshots? Snapshots
belong to the container and are deleted with it — export anything valuable to
the workspace first.

## Working with boxes

### Terminals and workspaces

- `t` opens a **root terminal inside the selected box** at `/workspace`. This
  works for every boxed agent, including the Empty box.
- `w` opens the host side (`~/Agents/<agent>`) in your file manager.
- Both host user and container root can read/write `/workspace` thanks to ACLs
  applied when the box is created.
- **Clipboard:** box terminals use `TUI.hako.*` app IDs so Hyprland tags them
  as terminals and Omarchy's universal clipboard (`SUPER+C` / `SUPER+V`, or
  `Ctrl+Shift+C/V` directly) works with the host. Every box also has
  `wl-clipboard`, so `wl-copy` / `wl-paste` work inside the box through the
  Wayland proxy.

### Changing a box icon

Select any boxed agent, custom app or Empty box and press `e` (**Change
icon…**) — or choose the action in the detail drawer. The dialog offers:

- **Choose image file…** — opens Omarchy's file chooser for a PNG, SVG, JPG/JPEG
  or WebP image (max 4 MB).
- **Full image link or website URL** — paste a full direct image URL (for example
  `https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/notion.png`) or a
  website such as `https://notion.so`. Find icons and copy a full PNG/SVG link
  from the dialog's clickable [dashboardicons.com](https://dashboardicons.com/)
  link (it opens in your browser). For a website Hako tries the page's
  `<link rel="apple-touch-icon">`, then `/apple-touch-icon.png`, then icon links,
  then the Google favicon service (256 px). If none yields a valid image, paste
  a direct PNG/SVG/JPG/WebP URL.
- **Reset to default** — shown in the dialog when an override exists; removes
  the override and restores the original icon. There is no separate `E` shortcut.

Hako validates and converts the icon into a private PNG under
`~/.local/state/hako/icons/overrides/<box>-<hash>.png`, updates the card and
(for agent/app boxes) rebuilds the launcher icon with the Hako badge. Empty
boxes only update their card icon because they have no launcher. Removing a box
also cleans up its override.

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
