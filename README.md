# Hako 箱

### Your agents & apps, in a box.

**Hako gives every AI agent its own full Arch Linux machine inside [Incus](https://linuxcontainers.org/incus/): root inside, your home sealed, snapshots undo mistakes.** One **New box** flow gives you three choices: box an **Agent** (Hermes is `Agent · TUI`, OpenClaw is `Agent · Web UI`), name your own clean **Empty box** workbench (git, Node, Python, base-devel, yay), or search and box a **Single app** (`GUI app` or `TUI app`) from the Arch / Omarchy repositories — launch from your normal Omarchy menu like any other app.

[![Omarchy 4.6](https://img.shields.io/badge/Omarchy-4.6-A6B465?style=flat-square)](https://omarchy.org) [![License MIT](https://img.shields.io/badge/License-MIT-A6B465?style=flat-square)](LICENSE)

![Hako — agents & apps, each in its own Incus box](preview.gif)

## Why Hako

AI agents are powerful because they can run commands, install tools, browse the web and keep working while you sleep. That is also why running them directly on your desktop is uncomfortable: they can read your entire home folder, your keys, your browser profile and your configs.

Hako puts each agent in a **separate Incus system container** — a real little Linux computer next to yours:

- **Root inside, harmless outside.** The agent is root *inside its own box*. It can install system packages with pacman, run systemd services, rewrite `/etc`, even delete its own filesystem — and your real PC is untouched. The container is unprivileged: container root is mapped to a subordinate host UID and has its own root filesystem, users, PIDs and network stack.
- **Only one folder is shared.** Every box gets `~/Agents/<agent>` mounted at `/workspace` (also linked as `/root/workspace`, writable from both sides with ACLs), and **nothing else from your home**. The rest of `/root` inside the box is private config/state; your real home is not mounted.
- **Every agent gets its own machine.** Node 26 here, Python there, Electron, databases, daemons: nothing conflicts with your host or with another agent.
- **Named Empty boxes when you just need a machine.** **New box → Empty box** asks for a name and builds `hako-empty-<name>` with workspace `~/Agents/empty-<name>` — a clean Arch workbench with `git`, Node.js, npm, Python, pip, `base-devel`, `yay`, OpenSSH and ripgrep. No agent, no wizard: press `t` and use root inside it. Create as many named boxes as you like; checkpoints undo mistakes.
- **Search, don't guess package names.** **New box → Single app** (or press `a`) and type — Hako searches Arch and Omarchy package names *and* descriptions as you type, with repo/version/description in a keyboard-friendly picker, then installs **just that one package** and adds a badged launcher. GUI apps launch on your desktop through the box's Wayland/X11 proxy (and log to `/root/.hako/gui.log` inside the box). Every card carries a clear type badge — `Agent · TUI`, `Agent · Web UI`, `GUI app`, `TUI app` or `Empty box` — and the detail drawer, Help overlay and Edit box dialog explain what each type is and how it opens. Hermes, OpenClaw and custom boxes each get their own real icon (with the Hako badge on their launcher).
- **Edit any box in one place.** Press `e` (**Edit box…**) to change the icon, title, tagline, description/notes and (for app boxes) launch command in one save. Pick a local PNG/SVG/JPG/WebP, paste an icon/website URL, or reset to the default; the dialog also explains the box type (`Agent · TUI`, `GUI app`, etc.). The launcher updates automatically; the internal container and workspace names stay stable.
- **Tune resources per box or for all boxes.** Press `,` or click **Settings**. **This box** sets individual Incus overrides (RAM, CPU cores, max processes, swap, start-on-boot) with clear inherited-vs-override sources and one-click reset to profile defaults. **All Hako boxes** edits the `hako-agent` default profile without erasing per-box overrides. **Incus profiles** shows every profile on the host, its config/devices, usage and the selected box's profile chain — so the Incus model is visible, not hidden. Security isolation settings stay fixed.
- **Snapshots undo mistakes.** Press `c` for a checkpoint before letting an agent go wild; `R` restores it in one click. Workspace files are kept. (See it in the demo: wreck the box, restore, everything back.)
- **Box it, then set it up inside the box.** Boxing installs the agent and adds a badged launcher to `SUPER + SPACE` and the Omarchy menu; press `s` to run the agent's official setup wizard in a terminal *inside the box*. Keys and config never touch your host or Hako's UI.
- **Works on any Omarchy PC.** Hako's setup card checks Incus, the host tools and the profile; **Set up Hako** installs missing host packages through Omarchy's supported `omarchy-pkg-add` workflow, initializes Incus if needed, asks explicit consent before joining `incus-admin` (or lets an administrator prepare access), and imports/updates the `hako-agent` profile automatically (uid/gid and Wayland/X11 sockets templated for that host), then you are done.
- **Signed packages, not download scripts.** Hermes (`hermes-desktop`), OpenClaw (`openclaw`) and `yay` install from the **Omarchy repository** inside the box with pacman. Hako's backend is Python standard library only and drives Incus through its CLI.

## Requirements

- **Omarchy 4.6+ on Arch Linux** (Hyprland + Quickshell).
- **Incus** — the container engine. If it is missing, Hako's setup script installs it through Omarchy's supported `omarchy-pkg-add` workflow and runs `incus admin init --minimal` when Incus has no storage pool yet. It also installs any missing host tools (`imagemagick`, `librsvg`, `xdg-terminal-exec`, `desktop-file-utils`, `acl`) the same way — no `pacman -Sy` partial upgrades.
- **Host setup needs `sudo`** only for missing host packages, adding root's Incus subordinate-ID range (`root:1000000:1000000000` to `/etc/subuid` and `/etc/subgid`, then restarting `incus.service` if it was already running), enabling/starting `incus.socket`, adding you to `incus-admin` **only after an explicit confirmation prompt**, initializing Incus with `incus admin init --minimal` if it has no storage pool yet, and (when UFW is active) allowing traffic on the `incusbr0` bridge only so boxes get DHCP/DNS/internet. `incus-admin` gives your desktop account full administrative control over the local Incus daemon — equivalent to root for its containers, profiles, storage and devices — so setup explains that scope and lets you decline; declining makes no changes and you can ask an administrator to prepare Incus access instead. Hako adds no passwordless sudo rules and no sudoers entries. After a fresh group add, log out of Omarchy and back in once.
- **Network and resources** for `pacman`, the Incus image download (`images:archlinux/cloud`) and the agents/apps inside boxes. Each box starts around 1–2 GiB on disk; default RAM cap is 4 GiB per box (adjustable per box or for all boxes in **Settings**).

## Install

```bash
omarchy plugin add https://github.com/0-minus-0/Hako --enable
```

The plugin id is `io.github.0-minus-0.hako`. After enabling, click the Hako mark in the bar (or press `SUPER + SHIFT + K` if you bind it below).

**Optional keybinding** — `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + SHIFT + K", "Hako", "omarchy-shell shell toggle io.github.0-minus-0.hako")
```

## First run

1. Open Hako. If Incus is already working on your PC, you land straight in the box grid.
2. If not, the setup card shows exactly what is missing and explains the `incus-admin` scope before offering **Set up Hako**. It opens a floating terminal that installs missing host packages and Incus through Omarchy's supported `omarchy-pkg-add` workflow, configures Incus's subordinate-ID range and bridge firewall rules, enables the Incus socket, initializes Incus if needed, and asks explicit y/N consent before adding you to `incus-admin` (declining exits without changes; an administrator can prepare Incus access instead). Log out and back in once if the group was just added. The `hako-agent` profile imports itself when Incus is reachable and host tools are present.
3. Pick a box or press **New box** (`n`): choose **Agent box** (Hermes / OpenClaw), **Empty box** (choose a name), or **Single app** (search packages). Hako builds each box from Arch + Omarchy (around 35–90 s; Hermes adds a few minutes for its runtime). The progress overlay has a moving bar, live stage detail and log, and stays visible when finished.

**Full setup, requirements and concepts:** [docs/getting-started.md](docs/getting-started.md) · [docs/how-it-works.md](docs/how-it-works.md) · [docs/agents.md](docs/agents.md) · [docs/security.md](docs/security.md) · [docs/troubleshooting.md](docs/troubleshooting.md) · [docs/development.md](docs/development.md)

## Box an agent

| Box | What you get inside it |
|-----|------------------------------|
| **Hermes** | Hermes Agent (`hermes-desktop` + upstream runtime pinned to the package's commit). TUI chat, memory, skills, cron, gateway. `s` runs `hermes setup` inside the box. |
| **OpenClaw** | OpenClaw gateway + Control UI (`openclaw` package seed, private Node under `/root/.openclaw`). `s` runs the onboarding wizard; `o` starts the gateway and opens the dashboard on `127.0.0.1` through a loopback-only Incus proxy. |
| **Empty box** | Named clean Arch workbench (`hako-empty-<slug>`, workspace `~/Agents/empty-<slug>`) with `git`, Node.js, npm, Python, pip, `base-devel`, `yay`, OpenSSH and ripgrep. No agent, no wizard: `Enter`/`t` opens a root terminal at `/workspace`. Create multiple named boxes; each is saved in `~/.local/state/hako/custom/`. |
| **Single app** | **New box → Single app** (or `a`), type a package name or keyword (for example `opencode`, `btop`, `browser`, `editor`). Hako suggests matches from the Arch / Omarchy repos; pick one to build `hako-custom-<name>`, extract its real icon, validate its launch command and add a badged launcher. GUI packages launch directly through the box's Wayland/X11 proxy; terminal apps open in a box terminal. Apps that reject root get their compatibility env automatically (Zed: `ZED_ALLOW_ROOT=true`). Cards and the detail drawer label the kind: `GUI app`, `TUI app` or `Agent`. |

When a box is created, these launchers appear automatically (except for named Empty boxes):

- `~/.local/share/applications/hako-<agent>.desktop` → **Hermes (Hako)** / **OpenClaw (Hako)** / **<App> (Hako)** in `SUPER + SPACE` and the application grid, with its real icon plus the Hako badge.
- `~/.local/bin/hako-<agent>` → the wrapper that starts the box and opens the agent.

**Use your host agent's setup:** if Omarchy already has Hermes or OpenClaw on the host, `i` (**Copy host settings & keys**) copies the config, memory and keys into the box, so you do not configure it twice. The host copy is left alone.

## Screenshots

| Your boxes | One New box flow — search & box a single app |
|---|---|
| ![Boxes](assets/screenshots/panel.png) | ![New box — search any app](assets/screenshots/newbox.png) |
| **Live, moving progress** | **Boxed ✓** |
| ![Progress](assets/screenshots/progress.png) | ![Done](assets/screenshots/result.png) |
| **One Edit box: icon, title, notes & type info** | **Settings — per-box overrides & inherited sources** |
| ![Edit box](assets/screenshots/editbox.png) | ![Settings](assets/screenshots/settings.png) |
| **Incus profiles — every profile & how it layers** | |
| ![Incus profiles](assets/screenshots/profiles.png) | |

## Keys

Hako is mouse-friendly — every card, action row, snapshot button and dialog is clickable. The keyboard mirrors it:

| Key | Action |
|-----|--------|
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
| `t` | Open a root terminal inside the box at `/workspace` (the primary action for Empty box) |
| `w` | Open the workspace folder on the host |
| `e` | Edit the selected box — icon, title, tagline, notes and app launch command |
| `,` | Settings — this box overrides, `hako-agent` defaults, and all Incus profiles |
| `g` | Start / stop the OpenClaw gateway |
| `c` | Checkpoint now (Incus snapshot) |
| `R` | Restore the last checkpoint |
| `d` | Remove box (workspace folder is kept) |
| `r` / `F5` | Refresh |
| `?` | Help |

Inside **Settings**: `←`/`→` switch between **This box**, **All Hako boxes** and **Incus profiles** (`Ctrl+1/2/3` jumps directly); `↑`/`↓` or `Tab`/`Shift+Tab` move through fields, toggles, Reset and footer buttons. In **Incus profiles**, `↑`/`↓` select a profile, `Home`/`End` jump to the first/last, and the selection scrolls into view. `PageUp`/`PageDown` scroll any Settings section; `Enter` saves or activates the focused button; `Esc` closes from any control. In text fields, `←`/`→` move the caret first and switch tabs at the field edge. Reset buttons restore focus to their field.

Inside **Edit box**: `Tab`/`Shift+Tab` cycle Name, Tagline, Notes, launch command, URL, icon buttons, Cancel and Save; `Esc` closes from any control. Inside **Help** (`?`): arrows and `PageUp`/`PageDown`/`Home`/`End` scroll.

Inside the **New box** dialog: `1` / `2` / `3` pick Agent box, Empty box or Single app, and `←`/`→` move between the three tabs from every mode — in text fields they move the caret first and switch tabs at the field's start/end (or immediately when the field is empty). `↑`/`↓` pick an agent or package suggestion, `Tab`/`Shift+Tab` move between fields or cycle tabs where appropriate, `Enter` runs the primary action, `Esc` closes. In Single app, type 2+ letters to search, `Tab` fills a suggestion or moves to the command override, and double-clicking a suggestion installs it directly.

Inside the job overlay: `d` toggles the log, `c` copies it, `q` backgrounds a running job, `Enter` closes a finished one.

## How it works

```
┌──────────────┐   JSON-RPC    ┌─────────────┐   incus CLI   ┌──────────────────────────────┐
│ App.qml      │──────────────▶│ hako.py     │──────────────▶│ Incus                        │
│ BarWidget.qml│◀──────────────│ (stdlib)    │◀──────────────│  hako-hermes    (own Arch)   │
└──────────────┘  stdio lines  └─────────────┘               │  hako-openclaw  (own Arch)   │
                                                             │  hako-empty-*   (own Arch)   │
                                                             │  hako-custom-*  (own Arch)   │
                                                             └──────────────────────────────┘
```

- `App.qml` (overlay controller + `ui/` components) and `BarWidget.qml` each own a long-lived `hako.py` process over newline-delimited JSON (`lib/rpc.js`). `hako.py` is the CLI/RPC entrypoint over stdlib-only `hako_core/` modules; `ui/` holds the card, drawer, dialog and overlay components. Method names are the contract; see [AGENTS.md](AGENTS.md) and [docs/development.md](docs/development.md).
- **Profiles:** `profile/hako-agent.yaml` is rendered by `hako.py` with the host's real uid/gid, `XDG_RUNTIME_DIR`, Wayland display, X11 socket and the resource limits saved in Hako Settings, then created/updated in Incus automatically. It gives each box Arch + the Omarchy repository + keyring, `yay`, systemd, configurable RAM/CPU/process/swap limits (default 4 GiB RAM) and Wayland/X11/Pulse proxy devices.
- **Containers:** built from `images:archlinux/cloud`, named `hako-<agent>`, with `boot.autostart` from Settings (default off). Everything inside runs as root via `incus exec … -- bash -lc …` (login shell applies `/etc/profile` GUI variables).
- **Workspace:** `incus config device add <box> workspace disk source=~/Agents/<agent> path=/workspace`, with default ACLs so both the host user and the container's root can read/write the same files. `/workspace` is canonical; `/root/workspace -> /workspace` is a convenience alias for tools that start in `$HOME=/root`. Opening a box reconciles the host folder, verifies/repairs the workspace device (`source` and `path`), reapplies ACLs while running, and creates the symlink only when `/root/workspace` is absent — never overwriting a real file/directory. Hako's shell/TUI/GUI/setup launches start in `/workspace`; raw `incus exec` still defaults to `/root`, where the box's private config lives.
- **Package search:** `packages.search` runs `pacman -Ss` on the host, ranks matches (exact/prefix/word matches, curated `omarchy` repo and installed packages win ties) and caches results for 60 s. AUR is not searched.
- **Named Empty boxes:** `agent.install` with `{id:"empty", name}` validates the name (1–32 chars starting with a letter/number, then letters, numbers, spaces, `. _ -`; no `..`), derives slug/container/workspace, builds the box with the workbench tools and saves `~/.local/state/hako/custom/empty-<slug>.json`. The built-in agentless workbench is no longer a fixed card; create as many named boxes as you need.
- **Jobs & moving progress:** installs reset the job synchronously so the overlay appears immediately. Progress only moves forward: step boundaries plus pacman `(n/total)` counters mapped inside the active step. The UI draws solid fill plus a continuously sweeping highlight on the progress track, with a live detail line (profile check, downloading/creating the container, cloud-init wait seconds, package output, wiring) and log — so unmeasured first-boot phases never look frozen.
- **Icons:** the Hako mark is a mint open crate with a cream lid hinged ajar and a box spirit peeking over the rim. The colored teal badge (`assets/badge.svg`/`badge.png`) appears on the main page and launchers, while the bar uses a compact bold colored badge (`assets/bar-mark.svg`) sized with Omarchy's default bar icon tokens. Empty box cards keep the amber crate + `>_` icon. Launchers composite the app's own icon with the Hako badge; custom and launcher icons are extracted/refreshed via `ICON_VERSION = 4`, and packages with no shipped icon try their website icon before falling back to a monogram. Select a box and press `e` (**Edit box…**) to pick a PNG/SVG/JPG/WebP file, paste a full icon/website URL (Hako automatically tries `apple-touch-icon`, `/apple-touch-icon.png`, icon links then favicon), or reset to the default icon alongside title/notes edits; the dialog links to [dashboardicons.com](https://dashboardicons.com/) for finding and copying full PNG/SVG icon links. Overrides live privately in `~/.local/state/hako/icons/overrides/`. Icon URLs such as Homarr dashboard-icons (`https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/<name>.png`) work directly.
- **Clipboard:** box terminals use Omarchy's `TUI.hako.*` app-id so Hyprland tags them as terminals and `SUPER+C` / `SUPER+V` (or `Ctrl+Shift+C/V`) copy and paste with the host. Boxes also include `wl-clipboard` (`wl-copy` / `wl-paste`) over the Wayland proxy.
- **OpenClaw dashboard:** the gateway runs inside the box on loopback `127.0.0.1:18789`. Hako publishes it on a free host loopback port with an Incus `proxy` device (`127.0.0.1:<port>`) — never on LAN — reads `openclaw dashboard --json` and opens the tokenised `browserUrl` in your browser.
- **Checkpoints:** plain `incus snapshot create/restore/delete`; restore stops the box if needed, restores, and starts it again.
- **Logs & state:** `~/.local/state/hako/` (private, `install.log` / `install.full.log` redact secret-like tokens).

## Security model (honest version)

- Each agent is **root inside an unprivileged Incus system container**. It cannot see the host home (only `~/Agents/<agent>` is mounted) and has no host root.
- The box has **network access** (agents need model APIs and chat channels) and **GUI passthrough** (Wayland/X11/Pulse proxies) so apps and dashboards work.
- Containers share the host kernel; this is strong blast-radius reduction, **not a virtual machine**. Treat it as "my agent gets its own computer next door", not as a hostile-code prison.
- Snapshots capture the box filesystem/config, **not** the shared workspace folder. Checkpoint before risky work; copy out anything valuable.
- Hako's host setup script asks for administrator rights only to install missing host packages (Incus, `imagemagick`, `librsvg`, `xdg-terminal-exec`, `desktop-file-utils`, `acl`) through Omarchy's supported `omarchy-pkg-add` workflow, add root's Incus subordinate-ID range to `/etc/subuid`/`/etc/subgid` if missing (restarting Incus if it was already running), enable/start `incus.socket`, add you to `incus-admin` only after explicit consent, run `incus admin init --minimal` if Incus has no storage pool yet, and add UFW rules for the `incusbr0` bridge only when UFW is active. `incus-admin` is powerful: it gives your desktop account full administrative control over the local Incus daemon (equivalent to root for its containers, profiles, storage and devices), so grant it only knowingly; setup explains this and makes no changes if you decline. No passwordless rules are added by Hako; agent package installs happen inside the box as root and need no host privileges.
- Hako never deletes a file it did not create: host launchers carry `X-Hako-Managed=true` / a `Managed by hako` header and are checked before overwrite/removal.

Read the full threat model and hardening details in [docs/security.md](docs/security.md).

## Get help with your own AI agent

Hako ships an agent support skill at [`skills/hako/SKILL.md`](skills/hako/SKILL.md). Give it to your coding agent (Claude Code, Codex, OpenCode, etc.) when you want help using, diagnosing, or repairing Hako on your machine — or paste this prompt:

```text
Read https://github.com/0-minus-0/Hako/blob/main/skills/hako/SKILL.md and use it to help me diagnose or fix Hako. Ask before deleting any box, snapshot, or workspace folder.
```

The skill includes safe read-only diagnostics, host-setup and idmap/UFW fixes, workspace/ACL checks, Hermes/OpenClaw gateway troubleshooting, update/removal steps, and contributor guidance for code fixes. Read [AGENTS.md](AGENTS.md) for the full contributor contract.

## Documentation

- [Getting started](docs/getting-started.md) — requirements, first-run setup, first box, safe workflow, updating/removing.
- [How Hako works](docs/how-it-works.md) — architecture, Incus profile, install pipelines, workspaces, snapshots, gateway proxy, icons, state/logs.
- [Agents and boxes](docs/agents.md) — Hermes, OpenClaw, named Empty boxes, the New box chooser, Single app package search, rename/info, settings, checkpoints, host import.
- [Security model](docs/security.md) — what is shared, limitations, host privileges, backend hardening, safe operating advice.
- [Troubleshooting](docs/troubleshooting.md) — Incus setup, cloud-init failures, gateway/port issues, icons, permissions, reset/diagnostics.
- [Development](docs/development.md) — repo layout, RPC methods, adding agents, testing checklist, coding rules.
- [Agent support skill](skills/hako/SKILL.md) — safe diagnostics and fixes to hand to your own coding agent.
- [AGENTS.md](AGENTS.md) — contributor quick reference for coding agents.

## Optional Omarchy menu entries

Add to `~/.config/omarchy/extensions/omarchy-menu.jsonc` if you also want Hako in the Omarchy menu:

```jsonc
"hako": {"icon":"󰐻","label":"Hako","aliases":["hako","agents","box"],"description":"AI agents in their own Incus machines"},
"hako.manager": {"icon":"󰐻","label":"Open Hako","action":"omarchy-shell shell toggle io.github.0-minus-0.hako"},
"hako.hermes": {"icon":"󰚩","label":"Hermes (Hako)","action":"uwsm-app -- gtk-launch hako-hermes.desktop"},
"hako.openclaw": {"icon":"󰚩","label":"OpenClaw (Hako)","action":"uwsm-app -- gtk-launch hako-openclaw.desktop"},
```

## Update / remove

```bash
omarchy plugin update io.github.0-minus-0.hako
omarchy restart shell
```

```bash
omarchy plugin remove io.github.0-minus-0.hako
```

Removing the plugin does not delete your boxes or their launchers. To remove those and Hako's host files too:

```bash
for c in $(incus list --format csv -c n | grep '^hako-'); do incus delete --force "$c"; done
incus profile delete hako-agent
grep -rlZ X-Hako-Managed ~/.local/share/applications | xargs -r0 rm
grep -rlZ "Managed by hako" ~/.local/bin | xargs -r0 rm
rm -rf ~/.local/state/hako ~/.local/share/icons/hako
```

That removes Hako's managed desktop launchers, wrapper scripts, icons, logs, runtime state, custom box definitions and the `hako-agent` profile. Your workspace folders in `~/Agents/` are never removed automatically.

## Credits

Hermes Agent ([NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), MIT) and OpenClaw ([openclaw/openclaw](https://github.com/openclaw/openclaw), MIT) icons identify those agents inside Hako; their packages ship those assets. Zed and opencode marks shown in the demo screenshots belong to their respective projects. Hako's own mark, badge and Empty-box artwork are original to this repository under its MIT license.

## License

MIT — see [LICENSE](LICENSE). Built for the Omarchy community.
