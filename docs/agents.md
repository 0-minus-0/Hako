# Agents and boxes

Hako has three built-in cards and one dialog for adding anything else from the
Arch / Omarchy repositories.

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

### Empty box (workbench)

A box with **no agent** for editing files, building, experimenting and running
commands as root inside a disposable Arch machine.

- **Container**: `hako-empty`; workspace `~/Agents/empty`.
- **Packages installed explicitly on top of the profile base**:
  `base-devel`, `git`, `nodejs`, `npm`, `python`, `python-pip`, `yay`,
  `openssh`, `ripgrep`. The profile already provides `git`, `base-devel`,
  `curl`, `fzf`, `gum`, `jq`, `plocate`, `pulseaudio`, `mesa-utils`, `less`,
  `nano`, `which` and `yay`; the explicit install makes the workbench promise
  independent of profile changes.
- **Primary action**: **Open box terminal (root)** (`t` / Enter). Opens a
  terminal running `bash` at `/workspace` inside `hako-empty`.
- **Actions**: open box terminal, open workspace folder, checkpoint, restore
  last checkpoint, remove box (keeps workspace).
- **No setup wizard, no launcher, no agent open command.** Remove and rebuild
  it whenever you want a clean machine; keep files in `/workspace` or
  checkpoints.
- **Card icon**: `assets/agents/empty.png` (amber crate with terminal prompt).

If you need extra tools permanently, add them to `EMPTY_BOX_PACKAGES` in
`hako.py` (and rebuild the box) or install them ad hoc with `pacman -S` or
`yay -S` inside the box.

## Add any agent or app

Press `a` or select **Add any agent** to open the search dialog.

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

### Keyboard and mouse

| Input | Result |
|---|---|
| `↑` / `↓` | Move the highlight through suggestions |
| `Tab` | Fill the highlighted package name and close the list |
| `Enter` | Install the highlighted suggestion (if it starts with what you typed, or you moved the highlight) — otherwise try the exact typed package name |
| Single click on a suggestion | Fill the package name |
| Double click on a suggestion | Fill and install |
| `Esc` | Close the add dialog |
| `Tab` in the launch-command field | Return to the package field |
| `Enter` in the launch-command field | Submit |

If nothing matches, the dialog says so; pressing `Enter` still attempts the
exact name, and a backend error is shown under the fields.

### What gets built

- **Container**: `hako-custom-<slug>` (for example `hako-custom-btop`).
- **Install**: `pacman -S --noconfirm --needed <package>` inside the new box.
- **Launch command**: optional override; otherwise the package's `.desktop`
  `Exec=` if it resolves to an executable inside the box, else a binary matched
  from `pacman -Qlq <package>`. If no command is found the install fails with a
  clear error instead of guessing.
- **Type**: desktop entry without `Terminal=true` or a validated `.desktop`
  `Exec` → GUI (`--open`); otherwise TUI (`--attach`, opened in a terminal).
- **Icon**: extracted from the box into `~/.local/state/hako/icons/<box>.png`
  (or a monogram tile if none exists). The card uses this icon; the app-menu
  launcher uses it with the Hako badge.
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
