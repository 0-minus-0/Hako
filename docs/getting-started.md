# Getting started

Hako runs each AI agent (or any Arch app) in its own full Arch Linux machine
inside an [Incus](https://linuxcontainers.org/incus/) system container. This
page gets you from a fresh Omarchy install to your first running box.

## Requirements

- **Omarchy 4.6+** (Arch Linux, Hyprland, Quickshell shell).
- **Incus** — the container engine. Hako's setup card installs and initializes
  it for you if it is missing.
- **Host tools** (checked by the setup card):
  - `incus` — container engine
  - `pacman` — package search on the host
  - `imagemagick` (`magick`) and `librsvg` (`rsvg-convert`) — launcher icon
    compositing and SVG conversion
  - `xdg-terminal-exec` — opening agent terminals and box shells
  - `desktop-file-utils` (`update-desktop-database`) — refreshing app launchers
  - `acl` (`setfacl`) — shared workspace permissions; Hako falls back to `0777`
    if `setfacl` is missing
- **Disk / memory**: each box starts around 1–2 GiB on disk and is capped at
  4 GiB RAM. A box is built from `images:archlinux/cloud` in about 30–90
  seconds on a normal connection (Hermes adds a few minutes for its runtime).

## Install the plugin

```bash
omarchy plugin add https://github.com/0-minus-0/hako --enable
```

The plugin id is `io.github.0-minus-0.hako`. Enable the **Hako** bar widget
from the Omarchy bar settings if it is not already on the bar, or just open the
overlay from a terminal:

```bash
omarchy-shell shell toggle io.github.0-minus-0.hako
```

**Optional keybinding** — `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + SHIFT + K", "Hako", "omarchy-shell shell toggle io.github.0-minus-0.hako")
```

For development from a local checkout, use `scripts/install-local.sh` instead;
it copies the repo into `~/.config/omarchy/plugins/io.github.0-minus-0.hako`
and restarts the shell.

## First run

1. **Open Hako.** Click the Hako mark on the bar (or use your keybinding).
2. **Setup card** — if Incus is missing or not reachable, Hako shows a checklist:
   - Incus installed
   - Incus reachable
   - Machine profile ready
   - Host tools
   
   Press **Set up Hako** (`Enter` or `s`). A floating terminal runs
   `scripts/host-prepare.sh`, which:
   - installs `incus` with `pacman` if needed,
   - enables `incus.socket`,
   - adds you to the `incus-admin` group,
   - initializes Incus with `incus admin init --minimal` if it has no storage
     pool yet.
   
   If you were just added to `incus-admin`, **log out of Omarchy and back in
   once** so the group applies, then reopen Hako. Hako creates or updates the
   `hako-agent` Incus profile automatically when Incus answers.
3. **Main view.** You will see built-in cards for **Hermes**, **OpenClaw** and
   **Empty box**, plus **Add any agent** (and any boxes you already created).

## Your first box

- **Empty box** (fastest — no agent): select it and press `Enter`/`b`. Hako
  builds `hako-empty`, installs the base workbench tools (`git`, Node.js, npm,
  Python, pip, `base-devel`, `yay`, `openssh`, `ripgrep`), shares
  `~/Agents/empty` as `/workspace`, and makes **Open box terminal** the primary
  action. Press `Enter` or `t` to open a root shell inside it.
- **Hermes / OpenClaw**: select a card and press `Enter`/`b`. The first boot
  creates the Arch container, installs the agent package from the Omarchy
  repository, and adds a badged launcher to your app menu (`SUPER + SPACE`).
  After boxing, run the setup wizard (`s`) in a terminal inside the box.
- **Any Arch / Omarchy package**: press `a`, type at least two letters, and
  pick a suggestion (search covers package names and descriptions). Press
  `Enter` to install the highlighted/exact package, or double-click a
  suggestion. Hako creates `hako-custom-<package>`, installs it, detects a
  launch command and icon, and adds a launcher.

The install progress overlay shows every stage and a live log. It stays open
when finished (`Enter` closes, `d` toggles the log, `c` copies it, `q`
backgrounds a running job).

## What you have after setup

| Location | What it is |
|---|---|
| `hako-hermes`, `hako-openclaw`, `hako-empty`, `hako-custom-*` | Incus containers (one per box) |
| `~/Agents/<agent>` | Host folder shared with the box at `/workspace` |
| `~/.local/share/applications/hako-<agent>.desktop` | Badged app launcher (`<Name> (Hako)`) |
| `~/.local/bin/hako-<agent>` | Wrapper that starts the box and opens the agent |
| `~/.local/share/icons/hako/<agent>.png` | Launcher icon (app icon + Hako badge) |
| `~/.local/state/hako/` | Private logs, runtime state, custom box defs, icons, profile hash |
| Incus profile `hako-agent` | Rendered from `profile/hako-agent.yaml` for this host |

The Empty box deliberately gets **no app-menu launcher** — open it from Hako
with `t` or `Enter`.

## A safe workflow

1. Box the agent and finish its setup wizard.
2. Press `c` to create a checkpoint (Incus snapshot) before letting it work.
3. If the agent breaks its own machine, press `R` to restore the checkpoint.
   Your shared workspace folder is untouched by snapshots.
4. Keep work products in `/workspace` (`~/Agents/<agent>`), which survives
   restores and box removal.

## Updating and removing

```bash
omarchy plugin update io.github.0-minus-0.hako
omarchy restart shell
```

```bash
omarchy plugin remove io.github.0-minus-0.hako
```

Removing the plugin leaves your boxes running and your workspaces intact. To
delete the containers too:

```bash
for c in $(incus list --format csv -c n | grep '^hako-'); do incus delete --force "$c"; done
incus profile delete hako-agent
grep -rl X-Hako-Managed ~/.local/share/applications | xargs -r rm
```

`~/Agents/*` is never deleted automatically. Remove host state you no longer
want with `rm -rf ~/.local/state/hako ~/.local/share/icons/hako` and remove the
wrappers in `~/.local/bin/hako-*`.

Next: [How Hako works](how-it-works.md) · [Agents and boxes](agents.md) ·
[Security model](security.md) · [Troubleshooting](troubleshooting.md)
