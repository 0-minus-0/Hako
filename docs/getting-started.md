# Getting started

Hako runs each AI agent (or any Arch app) in its own full Arch Linux machine
inside an [Incus](https://linuxcontainers.org/incus/) system container — or
builds you a named **Empty box** workbench. This page gets you from a fresh
Omarchy install to your first running box.

## Requirements

- **Omarchy 4.6+** (Arch Linux, Hyprland, Quickshell shell).
- **Incus** — the container engine, installed and configured manually using the
  steps below.
- **Host tools** (install manually with the packages below):
  - `incus` — container engine
  - `pacman` — package search on the host
  - `imagemagick` (`magick`) and `librsvg` (`rsvg-convert`) — launcher icon
    compositing and SVG conversion
  - `xdg-terminal-exec` — opening agent terminals and box shells
  - `desktop-file-utils` (`update-desktop-database`) — refreshing app launchers
  - `acl` (`setfacl` + `getfacl`) — required scoped ACLs for shared workspace
    permissions; Hako replaces the complete access/default ACL, verifies it
    and fails closed (folder stays `0700`) if ACL tools are missing or fail,
    never widening to `0777`
- **Disk / memory**: each box starts around 1–2 GiB on disk and defaults to a
  4 GiB per-box RAM cap (adjustable per box or for all boxes in **Settings**,
  `,`; the shared profile default applies the same limit to boxes without an
  override). A box is built from
  `images:archlinux/cloud` in about 30–90 seconds on a normal connection
  (Hermes adds a few minutes for its runtime).

## Manual host setup

**Hako never runs `sudo`, changes your machine, or uses a host setup script.**
Run these once per machine yourself with your normal administrator
confirmation, or let your AI agent guide you step by step.

1. **Install host packages:**

   ```bash
   omarchy pkg add incus imagemagick librsvg xdg-terminal-exec desktop-file-utils acl
   ```

   If `omarchy pkg add` is unavailable, install the same packages with
   `sudo pacman -S --needed ...` on a fully updated system.

2. **Give your account access to Incus.** `incus-admin` grants your desktop
   account full administrative control over the local Incus daemon —
   equivalent to root for its containers, profiles, storage and devices. Only
   join it after understanding that scope, or ask an administrator to prepare
   access instead:

   ```bash
   id -nG | tr ' ' '\n' | grep -x incus-admin || sudo usermod -aG incus-admin "$USER"
   ```

   If you were just added, **log out of Omarchy and back in once** so the
   group applies.

3. **Add root's subordinate ID range if missing** (needed for unprivileged
   Incus container idmaps):

   ```bash
   grep -qx 'root:1000000:1000000000' /etc/subuid || printf 'root:1000000:1000000000\n' | sudo tee -a /etc/subuid
   grep -qx 'root:1000000:1000000000' /etc/subgid || printf 'root:1000000:1000000000\n' | sudo tee -a /etc/subgid
   systemctl is-active --quiet incus.service && sudo systemctl restart incus.service
   ```

4. **Enable the Incus daemon socket:**

   ```bash
   sudo systemctl enable --now incus.socket
   ```

5. **Initialize Incus if it has no storage pool yet:**

   ```bash
   incus storage list
   # only if the list is empty:
   sudo incus admin init --minimal
   ```

6. **If UFW is active, allow only DHCP/DNS from the Incus bridge and keep
   forwarding separate:**

   ```bash
   sudo ufw status
   # only when it reports "Status: active":
   sudo ufw allow in on incusbr0 to any port 67 proto udp
   sudo ufw allow in on incusbr0 to any port 53 proto udp
   sudo ufw allow in on incusbr0 to any port 53 proto tcp
   sudo ufw route allow in on incusbr0
   sudo ufw route allow out on incusbr0
   ```

   Do not add a broad `ufw allow in on incusbr0` rule.

7. **Open or reopen Hako and press Recheck.** Hako imports the `hako-agent`
   profile automatically once Incus is reachable.

## Desktop access is opt-in

Boxes start with **no access** to your display, clipboard, audio or GPU. When a
box needs GUI or audio support, enable it explicitly:

- **Settings → This box → Enable desktop access…**, or open a GUI app and
  confirm the prompt.
- Hako explains the scope before enabling: apps in that box can connect to your
  Wayland/X11 session as your user, see and control windows and screen contents,
  use the shared clipboard, play/record audio and access the GPU.
- Only enable boxes you trust with that access; terminal-only agents and Empty
  boxes do not need it. You can turn it off again in **Settings → This box**.

## Install the plugin

```bash
omarchy plugin add https://github.com/0-minus-0/Hako --enable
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

For development from a local checkout, copy the repository into
`~/.config/omarchy/plugins/io.github.0-minus-0.hako` and run
`omarchy restart shell`.

## First run

1. **Open Hako.** Click the Hako mark on the bar (or use your keybinding).
2. **Setup card** — if Incus or a host tool is missing or not reachable, Hako
   shows a checklist:
   - Incus installed
   - Incus reachable
   - Machine profile ready
   - Host tools

   Hako never runs `sudo` or changes your machine and has no automatic setup
   action. Complete [Manual host setup](#manual-host-setup) yourself (or with
   your AI agent), then press **Recheck** (`r`). Hako creates or updates the
   `hako-agent` Incus profile automatically when Incus answers.
3. **Main view.** You will see the built-in cards for **Hermes** and
   **OpenClaw** plus any boxes you already created. The **New box** button at
   the top right of the boxes grid (`n`) opens the single creation chooser:
   - **Agent box** — Hermes or OpenClaw (already-boxed agents show
     *Already boxed*),
   - **Empty box** — a named clean Arch workbench, no agent,
   - **Single app** — search Arch / Omarchy packages to box one GUI or terminal app.

## Your first box

- **Empty box** (fastest — no agent): open **New box** (`n`), choose
  **Empty box** (`2`), type a name (1–32 letters, numbers, spaces or `._-`,
  starting with a letter/number, no `..`), and press `Enter`. Hako previews the
  container `hako-empty-<slug>` and workspace `~/Agents/empty-<slug>` as you
  type, rejects duplicate names, installs the base workbench tools (`git`,
  Node.js, npm, Python, pip, `base-devel`, `yay`, `openssh`, `ripgrep`) and
  makes **Open box terminal** the primary action. Press `Enter` or `t` to open
  a root shell inside it. Create as many named Empty boxes as you like; each
  saves its definition under `~/.local/state/hako/custom/`.
- **Agent box (Hermes / OpenClaw)**: open **New box** → **Agent box** and pick
  Hermes or OpenClaw, or select an unboxed built-in card and press
  `Enter`/`b`. The first boot creates the Arch container, installs the agent
  package from the Omarchy repository, and adds a badged launcher to your app
  menu (`SUPER + SPACE`). After boxing, run the setup wizard (`s`) in a terminal
  inside the box.
- **Single app**: open **New box** → **Single app** (`3`, or press `a` to jump
  straight there), type at least two letters, and pick a suggestion (search
  covers package names and descriptions). Press `Enter` to install the
  highlighted/exact package, or double-click a suggestion. Hako creates
  `hako-custom-<package>`, installs just that package, detects a launch command
  and icon, and adds a badged launcher. GUI apps open through the box's opt-in
  desktop access (off by default — Hako explains the scope and asks before
  enabling it); terminal apps open in a box terminal. Cards and the detail
  drawer label the box kind (`Agent · TUI`, `Agent · Web UI`, `GUI app`,
  `TUI app`, `Empty box`), and the detail drawer, Help (`?`) and Edit box
  dialog explain what each type means and how it opens. Because boxes run apps
  as root, Hako automatically adds documented root overrides for apps that
  need them (Zed uses `ZED_ALLOW_ROOT=true`).
- **Edit & tune:** select any boxed card and press `e` to edit its icon, title,
  tagline, description/notes and (for app boxes) launch command in one dialog.
  Press `,` for **Settings**: **This box** sets per-box RAM/CPU/processes/swap/
  autostart overrides (with explicit Inherit vs Box override sources and
  Reset); **All Hako boxes** edits the `hako-agent` default profile without
  erasing box overrides; **Incus profiles** shows every profile on the host,
  its config/devices/usage and the selected box's profile chain. In Settings,
  `←`/`→` switch sections; `↑`/`↓` or `Tab`/`Shift+Tab` move between controls;
  in **Incus profiles**, `↑`/`↓` select a profile; `PageUp`/`PageDown` scroll;
  `Esc` closes from any control.

The install progress overlay shows every stage, a live detail line and log,
and a progress bar that keeps moving — a solid fill for measured steps plus a
sweeping highlight for phases without a percentage (image download, container
creation and first-boot cloud-init waiting). It stays open when finished
(`Enter` closes, `d` toggles the log, `c` copies it, `q` backgrounds a running
job). The newly created box is selected automatically when the job completes.

## What you have after setup

| Location | What it is |
|---|---|
| `hako-hermes`, `hako-openclaw`, `hako-empty-<name>`, `hako-custom-*` | Incus containers (one per box) |
| `~/Agents/<agent>` | Host folder shared with the box at `/workspace` (also linked as `/root/workspace` inside the box) |
| `~/.local/share/applications/hako-<agent>.desktop` | Badged app launcher (`<Name> (Hako)`) |
| `~/.local/bin/hako-<agent>` | Wrapper that starts the box and opens the agent |
| `~/.local/share/icons/hako/<agent>.png` | Launcher icon (app icon + Hako badge) |
| `~/.local/state/hako/` | Private logs, runtime state, custom box defs (including `custom/empty-<slug>.json`), icons, profile hash |
| Incus profile `hako-agent` | Rendered from `profile/hako-agent.yaml` for this host; defaults for all Hako boxes |
| Box local Incus config | Per-box overrides for `limits.memory`, `limits.cpu`, `limits.processes`, `limits.memory.swap`, `boot.autostart` from Settings → This box |

Hako opens terminals and agents at the canonical `/workspace` path. Incus's
raw `incus exec` default is `/root` (the box's private config home); the
`/root/workspace -> /workspace` symlink makes the shared folder reachable from
home-based file pickers too. Use `incus exec --cwd /workspace <box> -- bash`
for manual commands.

Named Empty boxes deliberately get **no app-menu launcher** — open one from
Hako with `t` or `Enter`.

## A safe workflow

1. Box the agent and finish its setup wizard.
2. Press `c` to create a checkpoint (Incus snapshot) before letting it work.
3. If the agent breaks its own machine, press `R` to restore the checkpoint.
   Your shared workspace folder is untouched by snapshots.
4. Keep work products in `/workspace` (`~/Agents/<agent>`, also linked as
   `/root/workspace` inside the box), which survives restores and box removal.

## Keyboard shortcuts

Hako is mouse-friendly — every card, action row, snapshot button and dialog is
clickable. The keyboard mirrors it.

| Key | Action |
|---|---|
| `←↑↓→` / `h j k l` | Move between boxes |
| `Tab` | Switch boxes ↔ actions panel (or complete a suggestion in New box → Single app) |
| `Enter` | Main action of the selected box / run the focused action |
| `Esc` | Back to boxes, then close |
| `q` | Hide (keep state) |
| `n` | New box — choose Agent box, Empty box, or Single app |
| `a` | New box → Single app (package search shortcut) |
| `b` | Box the selected agent (install) |
| `s` | Run its setup wizard inside the box |
| `o` | Open the agent — TUI, dashboard or app |
| `i` | Copy host agent settings & keys into the box |
| `t` | Open a root terminal inside the box at `/workspace` (primary action for Empty box) |
| `w` | Open the workspace folder on the host |
| `e` | Edit the selected box — icon, title, tagline, notes and app launch command |
| `,` | Settings — this box overrides, `hako-agent` defaults, and all Incus profiles |
| `g` | Start / stop the OpenClaw gateway |
| `c` | Checkpoint now (Incus snapshot) |
| `R` | Restore the last checkpoint |
| `d` | Remove box (workspace folder is kept) |
| `r` / `F5` | Refresh |
| `?` | Help |

Inside **Settings**: `←`/`→` switch between **This box**, **All Hako boxes**
and **Incus profiles** (`Ctrl+1/2/3` jumps directly); `↑`/`↓` or `Tab`/
`Shift+Tab` move through fields, toggles, Reset and footer buttons. In
**Incus profiles**, `↑`/`↓` select a profile, `Home`/`End` jump to the
first/last, and the selection scrolls into view. `PageUp`/`PageDown` scroll any
Settings section; `Enter` saves or activates the focused button; `Esc` closes
from any control. In text fields, `←`/`→` move the caret first and switch tabs
at the field edge. Reset buttons restore focus to their field.

Inside **Edit box**: `Tab`/`Shift+Tab` cycle Name, Tagline, Notes, launch
command, URL, icon buttons, Cancel and Save; `Esc` closes from any control.
Inside **Help** (`?`): arrows and `PageUp`/`PageDown`/`Home`/`End` scroll.

Inside the **New box** dialog: `1` / `2` / `3` pick Agent box, Empty box or
Single app, and `←`/`→` move between the three tabs from every mode — in text
fields they move the caret first and switch tabs at the field's start/end (or
immediately when the field is empty). `↑`/`↓` pick an agent or package
suggestion, `Tab`/`Shift+Tab` move between fields or cycle tabs where
appropriate, `Enter` runs the primary action, `Esc` closes. In Single app, type
2+ letters to search, `Tab` fills a suggestion or moves to the command
override, and double-clicking a suggestion installs it directly.

Inside the job overlay: `d` toggles the log, `c` copies it, `q` backgrounds a
running job, `Enter` closes a finished one.

## Optional Omarchy menu entries

Add to `~/.config/omarchy/extensions/omarchy-menu.jsonc` if you also want Hako
in the Omarchy menu:

```jsonc
"hako": {"icon":"󰐻","label":"Hako","aliases":["hako","agents","box"],"description":"AI agents in their own Incus machines"},
"hako.manager": {"icon":"󰐻","label":"Open Hako","action":"omarchy-shell shell toggle io.github.0-minus-0.hako"},
"hako.hermes": {"icon":"󰚩","label":"Hermes (Hako)","action":"uwsm-app -- gtk-launch hako-hermes.desktop"},
"hako.openclaw": {"icon":"󰚩","label":"OpenClaw (Hako)","action":"uwsm-app -- gtk-launch hako-openclaw.desktop"},
```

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
grep -rlZ X-Hako-Managed ~/.local/share/applications | xargs -r0 rm
grep -rlZ "Managed by hako" ~/.local/bin | xargs -r0 rm
rm -rf ~/.local/state/hako ~/.local/share/icons/hako
```

That removes Hako's managed desktop launchers, wrapper scripts, icons, logs,
runtime state, custom box definitions and the `hako-agent` profile.
`~/Agents/*` is never deleted automatically.

Next: [How Hako works](how-it-works.md) · [Agents and boxes](agents.md) ·
[Security model](security.md) · [Troubleshooting](troubleshooting.md)
