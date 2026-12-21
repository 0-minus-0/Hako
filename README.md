# Hako 箱

### Your agents & apps, in a box.

Hako gives every AI agent and app its own full Arch Linux machine inside
[Incus](https://linuxcontainers.org/incus/): **root inside, your host home
sealed, snapshots undo mistakes.** One **New box** flow boxes an agent
(**Hermes** or **OpenClaw**), a named **Empty box** workbench, or a **Single
app** from the Arch / Omarchy repositories — launched from your normal app menu.

[![Omarchy 4.6](https://img.shields.io/badge/Omarchy-4.6-A6B465?style=flat-square)](https://omarchy.org) [![License MIT](https://img.shields.io/badge/License-MIT-A6B465?style=flat-square)](LICENSE)

![Hako — agents & apps, each in its own Incus box](preview.gif)

## What you get

- **Isolated Arch machines** — each box is an unprivileged Incus system
  container. Agents run as root *inside*, can install packages and services,
  but cannot read your host home.
- **One shared folder** — only `~/Agents/<id>` is mounted at `/workspace`
  (also aliased from `/root/workspace` when absent). Everything else in `/root`
  stays private to the box.
- **Desktop access is opt-in** — boxes start with no display, clipboard, audio
  or GPU access. For a GUI or audio app, enable it for that box in **Settings →
  This box** (or confirm when opening a GUI app). Hako explains first that apps
  will connect to your Wayland/X11 session as your user — screen contents and
  window control, shared clipboard, audio devices and GPU. Terminal-only agents
  and Empty boxes do not need it.
- **Agents** — **Hermes** (TUI) and **OpenClaw** (gateway + Web UI) install
  inside the box with badged launchers. Press `s` for the official setup wizard,
  `o` to open the agent, `g` to start/stop OpenClaw's loopback-only dashboard.
- **Empty box** — create as many named clean Arch workbenches as you like
  (git, Node.js, Python, `base-devel`, `yay`, OpenSSH, ripgrep); no agent and
  no wizard, just a root terminal at `/workspace`.
- **Single app** — search Arch/Omarchy packages as you type, install just that
  app in its own box, extract its icon and add a badged launcher. Terminal apps
  open in a box terminal. GUI apps need that box's opt-in desktop access, which
  Hako explains in a confirmation before enabling.
- **Edit & tune** — press `e` to edit a box's icon, title, tagline, notes and
  app launch command in one dialog. Press `,` for **Settings**: per-box
  resource overrides, shared `hako-agent` defaults and a read-only view of all
  Incus profiles.
- **Checkpoints** — `c` creates a snapshot, `R` restores it. The box filesystem
  is restored; `/workspace` is not touched.
- **Manual host setup, no privilege automation** — Hako checks whether Incus,
  host tools and the `hako-agent` profile are ready. Hako itself never runs
  `sudo` or changes your machine; setup is documented for you or your AI agent.

## Requirements

- **Omarchy 4.6+** on Arch Linux (Hyprland + Quickshell).
- **Incus** and host tools (`imagemagick`, `librsvg`, `xdg-terminal-exec`,
  `desktop-file-utils`, `acl` — `setfacl` + `getfacl`). Install and configure
  them yourself with the manual steps in
  [docs/getting-started.md](docs/getting-started.md#manual-host-setup), or hand
  that guide to your AI agent. Workspace ACLs require `acl`: Hako replaces and
  verifies the complete access/default ACL (no stale grants) and fails closed,
  never widening folders to `0777`, if ACL tools fail or a workspace path is
  not a real directory under `~/Agents`.
- **Hako never runs `sudo` or modifies the host.** It uses only the Incus CLI
  access your account already has. Manual setup may add you to `incus-admin`,
  which gives your desktop account full administrative control over the local
  Incus daemon (equivalent to root for its containers, profiles, storage and
  devices) — choose that yourself and log out of Omarchy and back in once if
  you do. Hako adds no passwordless sudo rules or sudoers entries.
- **Network and disk**: internet for package/image downloads; about 1–2 GiB
  disk per box; default RAM cap 4 GiB per box (adjustable in Settings).

> Containers share the host kernel — this is strong blast-radius reduction,
> **not a virtual machine**. Snapshots cover the box filesystem, not
> `/workspace`. Read the full threat model in
> [docs/security.md](docs/security.md).

## Install

```bash
omarchy plugin add https://github.com/0-minus-0/Hako --enable
```

Plugin ID: `io.github.0-minus-0.hako`. Open Hako from the bar mark, or bind an
optional keybinding in `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + SHIFT + K", "Hako", "omarchy-shell shell toggle io.github.0-minus-0.hako")
```

## First run

1. Complete the once-per-machine manual setup in
   [docs/getting-started.md](docs/getting-started.md#manual-host-setup) if the
   setup card says Incus, a host tool or the profile is missing, then press
   **Recheck**. Hako never runs `sudo` or changes your host; it imports the
   `hako-agent` profile using your existing Incus access.
2. Press **New box** (`n`) and choose:
   - **Agent box** (`1`) — box Hermes or OpenClaw;
   - **Empty box** (`2`) — name a clean Arch workbench;
   - **Single app** (`3`, or `a`) — search and box one app.
3. Select a box and use its actions. Common keys: `s` setup wizard, `o` open
   agent/app, `t` root terminal at `/workspace`, `w` host workspace folder,
   `e` Edit box, `,` Settings, `c` checkpoint, `R` restore, `d` remove box
   (workspace kept). Full keyboard reference:
   [docs/getting-started.md](docs/getting-started.md#keyboard-shortcuts).

## Screenshots

| Your boxes | New box — search any app |
|---|---|
| ![Boxes](assets/screenshots/panel.png) | ![New box](assets/screenshots/newbox.png) |
| **Edit box — icon, title, notes & type** | **Settings — overrides, defaults & sources** |
| ![Edit box](assets/screenshots/editbox.png) | ![Settings](assets/screenshots/settings.png) |
| **All Incus profiles** | **Live install progress & result** |
| ![Incus profiles](assets/screenshots/profiles.png) | ![Progress](assets/screenshots/progress.png) |
| ![Done](assets/screenshots/result.png) | |

## Help with your own AI agent

Give your coding agent the support skill
[`skills/hako/SKILL.md`](skills/hako/SKILL.md) for safe diagnostics and fixes,
or paste:

```text
Read https://github.com/0-minus-0/Hako/blob/main/skills/hako/SKILL.md and use it to help me diagnose or fix Hako. Ask before deleting any box, snapshot, or workspace folder.
```

## Update / remove

```bash
omarchy plugin update io.github.0-minus-0.hako
omarchy restart shell
```

```bash
omarchy plugin remove io.github.0-minus-0.hako
```

Removing the plugin leaves boxes and workspaces intact. To delete Hako's
containers, profile, managed launchers, state and icons too, follow
[docs/getting-started.md](docs/getting-started.md#updating-and-removing).

## Documentation

- [Getting started](docs/getting-started.md) — requirements, setup, boxes, keys, removal
- [How Hako works](docs/how-it-works.md) — architecture, profile, workspaces, snapshots, gateway
- [Agents and boxes](docs/agents.md) — Hermes, OpenClaw, Empty box, Single app, Settings
- [Security model](docs/security.md) — isolation limits, privileges, hardening
- [Troubleshooting](docs/troubleshooting.md) — setup, cloud-init, gateway, icons, permissions
- [Development](docs/development.md) — layout, RPC methods, tests, contributor guide
- [AGENTS.md](AGENTS.md) — contributor quick reference

## Credits

Hermes Agent ([NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), MIT) and OpenClaw ([openclaw/openclaw](https://github.com/openclaw/openclaw), MIT) icons identify those agents inside Hako; their packages ship those assets. Zed and opencode marks shown in the demo screenshots belong to their respective projects. Hako's own mark, badge and Empty-box artwork are original to this repository under its MIT license.

## License

MIT — see [LICENSE](LICENSE). Built for the Omarchy community.
