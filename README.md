# Hako 箱

### Your agents, in a box.

**Hako gives every AI agent its own full Arch Linux machine inside [Incus](https://linuxcontainers.org/incus/): root inside, your home sealed, snapshots undo mistakes.** Box Hermes, OpenClaw, a clean **Empty box** workbench (git, Node, Python, base-devel, yay), or any Arch / Omarchy package — search as you type, launch from your normal Omarchy menu like any other app.

[![Omarchy 4.6](https://img.shields.io/badge/Omarchy-4.6-A6B465?style=flat-square)](https://omarchy.org) [![License MIT](https://img.shields.io/badge/License-MIT-A6B465?style=flat-square)](LICENSE)

![Hako — your agents, in a box](preview.gif)

## Why Hako

AI agents are powerful because they can run commands, install tools, browse the web and keep working while you sleep. That is also why running them directly on your desktop is uncomfortable: they can read your entire home folder, your keys, your browser profile and your configs.

Hako puts each agent in a **separate Incus system container** — a real little Linux computer next to yours:

- **Root inside, harmless outside.** The agent is root *inside its own box*. It can install system packages with pacman, run systemd services, rewrite `/etc`, even delete its own filesystem — and your real PC is untouched. The container is unprivileged: container root is mapped to a subordinate host UID and has its own root filesystem, users, PIDs and network stack.
- **Only one folder is shared.** Every box gets `~/Agents/<agent>` mounted at `/workspace` (writable from both sides with ACLs), and **nothing else from your home**. Your real home is not mounted.
- **Every agent gets its own machine.** Node 26 here, Python there, Electron, databases, daemons: nothing conflicts with your host or with another agent.
- **Empty box when you just need a machine.** A clean Arch workbench with `git`, Node.js, npm, Python, pip, `base-devel`, `yay`, OpenSSH and ripgrep — no agent, no setup wizard. Press `t` and use root inside it to edit files, build or test anything. Checkpoints undo mistakes.
- **Search, don't guess package names.** Press `a` and type — Hako searches Arch and Omarchy package names *and* descriptions as you type, with repo/version/description in a keyboard-friendly picker. Hermes, OpenClaw and custom boxes each get their own real icon (with the Hako badge on their launcher).
- **Snapshots undo mistakes.** Press `c` for a checkpoint before letting an agent go wild; `R` restores it in one click. Workspace files are kept. (See it in the demo: wreck the box, restore, everything back.)
- **One click to use.** Box it → the agent's official setup wizard opens in a terminal *inside the box* → Hako adds a badged launcher to `SUPER + SPACE` and the Omarchy menu. Keys and config never touch your host or Hako's UI.
- **Works on any Omarchy PC.** Hako's setup card checks Incus and prepares it: installs/initializes it once, adds you to `incus-admin`, imports/updates the `hako-agent` profile automatically (uid/gid and Wayland/X11 sockets templated for that host), then you are done.
- **Signed packages, not download scripts.** Hermes (`hermes-desktop`), OpenClaw (`openclaw`) and `yay` install from the **Omarchy repository** inside the box with pacman. Hako's backend is Python standard library only and drives Incus through its CLI.

## Install

```bash
omarchy plugin add https://github.com/0-minus-0/hako --enable
```

The plugin id is `io.github.0-minus-0.hako`. After enabling, click the Hako mark in the bar (or press `SUPER + SHIFT + K` if you bind it below).

**Optional keybinding** — `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + SHIFT + K", "Hako", "omarchy-shell shell toggle io.github.0-minus-0.hako")
```

## First run

1. Open Hako. If Incus is already working on your PC, you land straight in the box grid.
2. If not, the setup card shows exactly what is missing and offers **Set up Hako**. It opens a floating terminal that installs/initializes Incus and adds you to `incus-admin` (log out and back in once if the group was just added). The `hako-agent` profile imports itself when Incus is reachable.
3. Pick **Hermes**, **OpenClaw** or **Empty box** and press `Enter` (`b`) to box it. The first box creates an Arch + Omarchy container (a minute or two) and installs the agent inside it. The progress overlay with live log stays visible when finished.

**Full setup, requirements and concepts:** [docs/getting-started.md](docs/getting-started.md) · [docs/how-it-works.md](docs/how-it-works.md) · [docs/agents.md](docs/agents.md) · [docs/security.md](docs/security.md) · [docs/troubleshooting.md](docs/troubleshooting.md) · [docs/development.md](docs/development.md)

## Box an agent

| Box | What you get inside it |
|-----|------------------------------|
| **Hermes** | Hermes Agent (`hermes-desktop` + upstream runtime pinned to the package's commit). TUI chat, memory, skills, cron, gateway. `s` runs `hermes setup` inside the box. |
| **OpenClaw** | OpenClaw gateway + Control UI (`openclaw` package seed, private Node under `/root/.openclaw`). `s` runs the onboarding wizard; `o` starts the gateway and opens the dashboard on `127.0.0.1` through a loopback-only Incus proxy. |
| **Empty box** | A clean Arch workbench with `git`, Node.js, npm, Python, pip, `base-devel`, `yay`, OpenSSH and ripgrep. No agent, no wizard: `Enter`/`t` opens a root terminal at `/workspace`; workspace, checkpoints and remove work like every other box. |
| **Any agent / app** | Press `a` and type a package name or keyword (for example `opencode`, `btop`, `browser`, `editor`). Hako suggests matches from the Arch / Omarchy repos; pick one to build `hako-custom-<name>`, extract its real icon, validate its launch command and add a badged launcher. |

When a box is created, these launchers appear automatically (except for the Empty box):

- `~/.local/share/applications/hako-<agent>.desktop` → **Hermes (Hako)** / **OpenClaw (Hako)** / **<App> (Hako)** in `SUPER + SPACE` and the application grid, with its real icon plus the Hako badge.
- `~/.local/bin/hako-<agent>` → the wrapper that starts the box and opens the agent.

**Use your host agent's setup:** if Omarchy already has Hermes or OpenClaw on the host, `i` (**Copy host settings & keys**) copies the config, memory and keys into the box, so you do not configure it twice. The host copy is left alone.

## Screenshots

| Your boxes | Search & add | Boxed ✓ |
|---|---|---|
| ![Boxes](assets/screenshots/panel.png) | ![Search packages](assets/screenshots/search.png) | ![Done](assets/screenshots/result.png) |

## Keys

Hako is mouse-friendly — every card, action row, snapshot button and dialog is clickable. The keyboard mirrors it:

| Key | Action |
|-----|--------|
| `←↑↓→` / `h j k l` | Move between boxes |
| `Tab` | Switch boxes ↔ actions panel (or complete a suggestion in the add dialog) |
| `Enter` | Main action of the selected box / run the focused action |
| `Esc` | Back to boxes, then close |
| `q` | Hide (keep state) |
| `a` | Add any agent or app — type to search packages |
| `b` | Box the selected agent (install) |
| `s` | Run its setup wizard inside the box |
| `o` | Open the agent — TUI, dashboard or app |
| `i` | Copy host agent settings & keys into the box |
| `t` | Open a root terminal inside the box (the primary action for Empty box) |
| `w` | Open the workspace folder on the host |
| `g` | Start / stop the OpenClaw gateway |
| `c` | Checkpoint now (Incus snapshot) |
| `R` | Restore the last checkpoint |
| `d` | Remove box (workspace folder is kept) |
| `r` / `F5` | Refresh |
| `?` | Help |

Inside the add dialog: type 2+ letters, `↑`/`↓` choose a suggestion, `Tab` fills it, `Enter` installs it (or the exact typed name), `Esc` closes. Double-click a suggestion to install it directly.

Inside the job overlay: `d` toggles the log, `c` copies it, `q` backgrounds a running job, `Enter` closes a finished one.

## How it works

```
┌──────────────┐   JSON-RPC    ┌─────────────┐   incus CLI   ┌──────────────────────────────┐
│ App.qml      │──────────────▶│ hako.py     │──────────────▶│ Incus                        │
│ BarWidget.qml│◀──────────────│ (stdlib)    │◀──────────────│  hako-hermes    (own Arch)   │
└──────────────┘  stdio lines  └─────────────┘               │  hako-openclaw  (own Arch)   │
                                                             │  hako-empty     (own Arch)   │
                                                             │  hako-custom-*  (own Arch)   │
                                                             └──────────────────────────────┘
```

- `App.qml` (overlay) and `BarWidget.qml` each own a long-lived `hako.py` process over newline-delimited JSON (`lib/rpc.js`). Method names are the contract; see [AGENTS.md](AGENTS.md) and [docs/development.md](docs/development.md).
- **Profiles:** `profile/hako-agent.yaml` is rendered by `hako.py` with the host's real uid/gid, `XDG_RUNTIME_DIR`, Wayland display and X11 socket, then created/updated in Incus automatically. It gives each box Arch + the Omarchy repository + keyring, `yay`, systemd, a 4 GiB memory cap and Wayland/X11/Pulse proxy devices.
- **Containers:** built from `images:archlinux/cloud`, named `hako-<agent>`, `boot.autostart=false`. Everything inside runs as root via `incus exec … -- bash -lc …` (login shell applies `/etc/profile` GUI variables).
- **Workspace:** `incus config device add <box> workspace disk source=~/Agents/<agent> path=/workspace`, with default ACLs so both the host user and the container's root can read/write the same files.
- **Package search:** `packages.search` runs `pacman -Ss` on the host, ranks matches (exact/prefix/word matches, curated `omarchy` repo and installed packages win ties) and caches results for 60 s. AUR is not searched.
- **Icons:** the Hako mark is an open box with a terminal prompt (`assets/logo.svg`); launchers composite the app's own icon with the Hako badge. Custom box icons are extracted from the box into `~/.local/state/hako/icons/` and refreshed automatically by icon-set version.
- **OpenClaw dashboard:** the gateway runs inside the box on loopback `127.0.0.1:18789`. Hako publishes it on a free host loopback port with an Incus `proxy` device (`127.0.0.1:<port>`) — never on LAN — reads `openclaw dashboard --json` and opens the tokenised `browserUrl` in your browser.
- **Checkpoints:** plain `incus snapshot create/restore/delete`; restore stops the box if needed, restores, and starts it again.
- **Logs & state:** `~/.local/state/hako/` (private, `install.log` / `install.full.log` redact secret-like tokens).

## Security model (honest version)

- Each agent is **root inside an unprivileged Incus system container**. It cannot see the host home (only `~/Agents/<agent>` is mounted) and has no host root.
- The box has **network access** (agents need model APIs and chat channels) and **GUI passthrough** (Wayland/X11/Pulse proxies) so apps and dashboards work.
- Containers share the host kernel; this is strong blast-radius reduction, **not a virtual machine**. Treat it as "my agent gets its own computer next door", not as a hostile-code prison.
- Snapshots capture the box filesystem/config, **not** the shared workspace folder. Checkpoint before risky work; copy out anything valuable.
- Hako's host setup script asks for administrator rights only to install/initialize Incus and add you to `incus-admin`. No passwordless rules are added by Hako; agent package installs happen inside the box as root and need no host privileges.
- Hako never deletes a file it did not create: host launchers carry `X-Hako-Managed=true` / a `Managed by hako` header and are checked before overwrite/removal.

Read the full threat model and hardening details in [docs/security.md](docs/security.md).

## Documentation

- [Getting started](docs/getting-started.md) — requirements, first-run setup, first box, safe workflow, updating/removing.
- [How Hako works](docs/how-it-works.md) — architecture, Incus profile, install pipelines, workspaces, snapshots, gateway proxy, icons, state/logs.
- [Agents and boxes](docs/agents.md) — Hermes, OpenClaw, Empty box, custom packages, package search, checkpoints, host import.
- [Security model](docs/security.md) — what is shared, limitations, host privileges, backend hardening, safe operating advice.
- [Troubleshooting](docs/troubleshooting.md) — Incus setup, cloud-init failures, gateway/port issues, icons, permissions, reset/diagnostics.
- [Development](docs/development.md) — repo layout, RPC methods, adding agents, testing checklist, coding rules.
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

Removing the plugin does not delete your boxes. To remove those too:

```bash
for c in $(incus list --format csv -c n | grep '^hako-'); do incus delete --force "$c"; done
incus profile delete hako-agent
grep -rl X-Hako-Managed ~/.local/share/applications | xargs -r rm
```

Your workspace folders in `~/Agents/` are never removed automatically.

## License

MIT — see [LICENSE](LICENSE). Built for the Omarchy community.
