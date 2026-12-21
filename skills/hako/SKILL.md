---
name: hako
description: Understand, diagnose, or repair the Hako Omarchy plugin — isolated Incus system-container boxes for AI agents and single apps. Use when Hako will not open, host setup fails, a box install/cloud-init fails, a workspace is missing or unwritable, OpenClaw/Hermes setup or gateway misbehaves, launchers/icons are stale, or someone needs safe reset/update/removal instructions.
---

# Hako support skill

Hako (`io.github.0-minus-0.hako`) runs AI agents and single apps in isolated
**unprivileged Arch Linux Incus system containers** on Omarchy 4.6+. Each box
runs as root **inside the box**, shares only `~/Agents/<id>` at `/workspace`
(plus optional convenience symlink `/root/workspace -> /workspace`), and keeps
host home/config/SSH keys/browser profiles outside. Snapshots cover the box
filesystem, not `/workspace`.

Repository: <https://github.com/0-minus-0/Hako>

## Safety rules for the repairing agent

- **Do not delete user files, boxes, snapshots, or workspace folders without
  explicit user confirmation.** `~/Agents/*` is never removed automatically and
  boxes are deleted only with `incus delete --force <box>` or Hako's Remove.
- **Preserve ownership markers.** Hako-managed launchers/wrappers carry
  `X-Hako-Managed=true` (desktop files) or `Managed by hako` (wrappers). Never
  delete or overwrite files lacking those markers.
- **Do not weaken isolation** to fix a problem: no privileged containers, no
  host-home mounts, no `security.privileged=true`, no disabling idmap/AppArmor,
  no exposing the OpenClaw dashboard beyond `127.0.0.1`.
- **Desktop access is opt-in and off by default.** Do not tell a user a box
  already exposes display/clipboard/audio/GPU access and never enable it for
  them. For GUI/audio apps, explain that enabling desktop session access lets
  apps in that box connect to the host Wayland/X11 session as the user (see and
  control windows and screen contents, shared clipboard, audio devices and
  GPU), get explicit user confirmation, then use **Settings → This box → Enable
  desktop access…** or the GUI-open prompt. Terminal-only agents need no desktop
  access.
- **No passwordless sudo/sudoers entries**, no download-pipe-shell installers,
  and no arbitrary Incus config keys beyond Hako's documented resource limits.
- **Secrets stay in the box.** Do not ask users to paste API keys into chat,
  QML, or shell history; run agent setup wizards in a terminal inside the box.
  Logs redact common token patterns, but still ask the user to review before
  posting them publicly.
- **Back up / checkpoint first.** Before rebuilding a box, remind the user to
  keep work in `/workspace` and create a checkpoint (`c`) or copy out files.
- **Admin actions need the user's normal `sudo` confirmation.** Hako itself
  never runs `sudo` or changes the host. For manual setup or repair, show the
  user the exact commands and ask them to run them; never automate admin
  commands or install sudoers rules.

## What is where

| Path / object | Purpose |
|---|---|
| `~/.config/omarchy/plugins/io.github.0-minus-0.hako/` | Installed plugin (`hako.py`, `hako_core/`, `ui/`, `skills/hako/SKILL.md`); no host setup scripts |
| `~/.local/state/hako/install.log` | UI job log (noise filtered, secrets redacted) |
| `~/.local/state/hako/install.full.log` | Full job log (secrets redacted) |
| `~/.local/state/hako/settings.json` | Hako `hako-agent` profile defaults |
| `~/.local/state/hako/profile.sha256` | Last rendered profile hash |
| `~/.local/state/hako/custom/<id>.json` | Custom app and named Empty box definitions (`empty-<slug>.json`) |
| `~/.local/state/hako/meta/<id>.json` | Built-in agent edits (title, tagline, notes) |
| `~/.local/state/hako/runtime/<id>.json` | Launcher paths, proxy port, cached metadata |
| `~/.local/state/hako/icons/` | Extracted app icons and `overrides/` |
| `~/Agents/<id>` | Host side of `/workspace` (named Empty: `~/Agents/empty-<slug>`) |
| `~/.local/share/applications/hako-<id>.desktop` | Badged launcher (not created for named Empty boxes) |
| `~/.local/bin/hako-<id>` | Launcher wrapper |
| `~/.local/share/icons/hako/<id>.png` | Composited launcher icon |
| Incus profile `hako-agent` | Shared base system, repos, default limits; no desktop proxies |
| Incus containers `hako-hermes`, `hako-openclaw`, `hako-empty-<slug>`, `hako-custom-<slug>` | Boxes |

## First diagnostics (read-only)

Run these before changing anything:

```bash
omarchy --version
incus version
incus info
incus list --format csv -c n,s | grep '^hako-' || true
incus profile show hako-agent
incus storage list
id -nG "$USER" | tr ' ' '\n' | grep -x incus-admin || true
grep -E '^root:1000000:1000000000$' /etc/subuid /etc/subgid || true
systemctl is-enabled incus.socket; systemctl is-active incus.socket
command -v ufw >/dev/null && systemctl is-active ufw || true
```

Check Hako readiness without opening the UI:

```bash
H="$HOME/.config/omarchy/plugins/io.github.0-minus-0.hako/hako.py"
printf '%s\n' '{"id":"1","method":"system.status","params":{}}' \
  | python3 "$H" | python3 -m json.tool | head -80
```

Useful checks:

```bash
omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
tail -80 ~/.local/state/hako/install.log
tail -80 ~/.local/state/hako/install.full.log
```

`system.status` reports `ready`, `incus_present`, `incus_ok`, `profile_ok`,
`tools_missing` and the active job. `ready` is true only when Incus answers,
`hako-agent` is ready and no required host tool is missing. Required host tools:
`incus`, `pacman`, `magick`, `rsvg-convert`, `xdg-terminal-exec`,
`update-desktop-database`, `setfacl`, `getfacl` (`acl` package).

## Common problems and fixes

### Setup card says setup needed / Incus missing or unreachable

Hako never runs `sudo`, changes the host, or uses a setup script. The setup
card only shows the checklist and **Recheck** (`r`). Manual setup is documented
in `docs/getting-started.md#manual-host-setup`; give the user the steps they
need and ask them to run admin commands with their own confirmation:

1. **Install host packages** (user runs; fully updated system):
   ```bash
   omarchy pkg add incus imagemagick librsvg xdg-terminal-exec desktop-file-utils acl
   ```
   If `omarchy pkg add` is unavailable, use
   `sudo pacman -S --needed ...` (never `pacman -Sy`).
2. **Give the user's account Incus access.** Explain first that `incus-admin`
   gives the desktop account full administrative control over the local Incus
   daemon — equivalent to root for Incus containers, profiles, storage and
   devices. Only with the user's explicit agreement:
   ```bash
   sudo usermod -aG incus-admin "$USER"
   ```
   Then the user must **log out of Omarchy and back in once**. An administrator
   can prepare Incus access instead.
3. **Add root's subordinate ID range if missing** (avoid duplicate lines):
   ```bash
   grep -qx 'root:1000000:1000000000' /etc/subuid || printf 'root:1000000:1000000000\n' | sudo tee -a /etc/subuid
   grep -qx 'root:1000000:1000000000' /etc/subgid || printf 'root:1000000:1000000000\n' | sudo tee -a /etc/subgid
   systemctl is-active --quiet incus.service && sudo systemctl restart incus.service
   ```
4. **Enable the Incus daemon socket:**
   ```bash
   sudo systemctl enable --now incus.socket
   ```
5. **Initialize Incus only if there is no storage pool:**
   ```bash
   incus storage list
   # only if empty:
   sudo incus admin init --minimal
   ```
6. **If UFW is active**, add only scoped bridge rules (DHCP/DNS inbound,
   separate forwarding; never broad `ufw allow in on incusbr0`):
   ```bash
   sudo ufw status
   # only when active:
   sudo ufw allow in on incusbr0 to any port 67 proto udp
   sudo ufw allow in on incusbr0 to any port 53 proto udp
   sudo ufw allow in on incusbr0 to any port 53 proto tcp
   sudo ufw route allow in on incusbr0
   sudo ufw route allow out on incusbr0
   ```
7. Reopen Hako and press **Recheck** (`r`). Hako imports `hako-agent`
   automatically when Incus answers.

If `create` fails with `System doesn't have a functional idmap setup`, verify
the `root:1000000:1000000000` lines in both files and restart Incus.

### Profile failed or did not refresh

Hako re-renders and re-imports `hako-agent` on each `system.status` when the
template/host values/resources hash changes. To force it:

```bash
rm -f ~/.local/state/hako/profile.sha256
omarchy-shell shell toggle io.github.0-minus-0.hako
```

Inspect with `incus profile show hako-agent`. Missing profile config after
updating host uid/gid, runtime dir or display values is fixed by the forced
refresh; broken custom Incus edits should be undone by restoring Hako's profile
template rendering, not by weakening security keys.

### Box install / cloud-init failed

Read `~/.local/state/hako/install.log` first. For `cloud-init failed in ...`:

```bash
incus exec <box> -- cloud-init status --long
incus exec <box> -- tail -60 /var/log/cloud-init-output.log
```

Confirm host network/DNS can reach `stable-mirror.omarchy.org` and
`pkgs.omarchy.org`. After inspecting, delete only the failed box with user
confirmation (`incus delete --force <box>`), keep the workspace, and retry from
Hako. Only one install job runs at a time; wait or background the overlay with
`q`.

For `could not find a launch command for <pkg>`, the package installed but no
valid `.desktop` `Exec=` or binary was found. Delete/recreate that custom box
with an explicit **Launch command override** (for example `fastfetch`) or run
it from an Empty box terminal.

### Workspace missing, read-only, or shell starts in `/root`

`/workspace` is the canonical mount of `~/Agents/<id>`. `/root/workspace ->
/workspace` is only a convenience symlink created when absent; Hako never
replaces a real file/directory or a different symlink. Raw `incus exec` starts
in `/root`; Hako-launched shells/agents start in `/workspace`.

Inspect:

```bash
incus config device show <box>
getfacl ~/Agents/<id>
incus exec <box> -- ls -ld /workspace /root/workspace
incus exec <box> -- cat /proc/self/uid_map
```

Hako requires `setfacl` and `getfacl` (`acl` package) and a real
`~/Agents/<id>` directory owned by the current user directly under the real
`~/Agents` root (symlinks, non-directories and paths escaping the root are
rejected). Open the box from Hako (or press `t`/`o`) to verify the host folder,
reconcile the `workspace` device (`type=disk`, `source=<verified path>`,
`path=/workspace`), replace the complete access/default ACLs with
`setfacl --set` (host uid + mapped container root uid only, group/other `---`)
while running, verify the effective ACL with `getfacl -n -p` (unexpected
entries rejected), and create the `/root/workspace` alias. Before starting a
stopped box Hako detaches any existing local `workspace` device while stopped
and verifies from fresh host Incus state that it is gone and the box remains
stopped, then re-adds it only after ACL verification. A mismatched device on a
running box is repaired by stopping it, confirming host-reported `stopped`,
detaching, restarting, and reconciling. If ACL tools are missing or fail, Hako
fails closed and the folder stays `0700` — never `0777`; no mount is added when
preparation fails. On reconciliation failure Hako stops the box and confirms
its stopped state from host Incus data, removes any local workspace device and
verifies absence from fresh host state (never trusting guest-reported mount
state), and reports cleanup failures; a profile-inherited `workspace` device is
rejected and cannot be detached locally. If the mapped root UID is unavailable
(container stopped or uid map unreadable), Hako strips legacy ACL and default
grants and leaves the folder host-only `0700`. If an existing `/root/workspace`
is a real file/directory or wrong symlink, leave it alone and tell the user;
they must move/remove it before the alias can be created.

To repair manually, first confirm the workspace folder is a real directory
owned by the user (not a symlink) and get the mapped root UID from
`incus exec <box> -- cat /proc/self/uid_map` (second column of the first line):

```bash
setfacl --set="u::rwx,u:$USER:rwx,u:<mapped-uid>:rwx,g::---,m::rwx,o::---" ~/Agents/<id>
setfacl -d --set="u::rw-,u:$USER:rw-,u:<mapped-uid>:rw-,g::---,m::rw-,o::---" ~/Agents/<id>
getfacl -n -p ~/Agents/<id>
```

### GUI app will not open / desktop access is off

Boxes have no display, audio or GPU access by default. For GUI/audio apps, have
the user enable **Settings → This box → Enable desktop access…** or confirm the
GUI-open prompt. Explain first that apps in the box will connect to the host
Wayland/X11 session as the user — seeing/controlling windows and screen
contents, shared clipboard, audio devices and GPU — and only enable boxes they
trust. Check state with:

```bash
incus config get <box> user.hako.desktop_access
incus config device show <box>
```

Disabling in Settings removes the owned local `hako-desktop-gpu`,
`hako-desktop-pulse`, `hako-desktop-wayland` and `hako-desktop-x11` devices
again; Hako tracks managed names in `user.hako.desktop_devices` so devices are
still recognized if the session/display endpoints changed. Unrelated local
devices are preserved. Legacy generic `gpu`/`pulse`/`wayland`/`x11` devices are
never modified: if Hako reports `unresolved legacy desktop device(s)`, inspect
with `incus config device show <box>` and tell the user to remove any unwanted
legacy device manually (for example
`incus config device remove <box> <name>`); Hako will not report access
removed until they are gone. Terminal-only agents and Empty boxes do not need
desktop access. If an enable/disable reports partial cleanup, check
`incus config device show <box>`, `user.hako.desktop_access` and
`user.hako.desktop_devices`, then retry disabling; never delete local devices
that Hako does not own.

### Hermes or OpenClaw setup / gateway

- Hermes setup: press `s` (runs `cd /workspace && hermes setup` in a box
  terminal). Marker `/root/.hako/setup-done` is written when the wizard exits.
- OpenClaw setup: press `s` (runs `openclaw onboard --flow quickstart
  --skip-daemon --skip-ui` in a box terminal). A watcher marks setup done when
  `/root/.openclaw/openclaw.json` is written and stops the wizard.
- OpenClaw dashboard: `o` starts the gateway on loopback `127.0.0.1:18789`,
  publishes it through Incus proxy device `hako-ui` on a free host loopback
  port, reads the tokenized dashboard URL with `openclaw dashboard --json`, and
  opens the browser. Never expose it beyond `127.0.0.1`.
- Gateway not ready / retry: inspect
  `incus exec hako-openclaw -- bash -lc 'pgrep -af openclaw-gateway; tail -50 /var/log/hako-gateway.log'`.
  Hako retries transient SQLite-maintenance exits for up to 120 s. Restart from
  Hako with `g` (shown while OpenClaw is running).
- Stale/conflicting proxy device:
  `incus config device list <box>` then
  `incus config device remove <box> hako-ui`; reopen with `o` and Hako picks a
  free loopback port. Confirm inside the box that the dashboard listens on
  loopback only.
- Copy host settings & keys (`i`) requires `~/.hermes` or `~/.openclaw` on the
  host and copies only known config/state entries, leaving host files untouched.
  If no match, it reports nothing to import.

### Launchers, icons or bar widget look stale

```bash
update-desktop-database ~/.local/share/applications
touch ~/.local/share/applications/hako-*.desktop
omarchy restart shell
```

Check `~/.local/share/applications/hako-*.desktop` carries
`X-Hako-Managed=true`, and wrappers carry `Managed by hako`. Hako refreshes
launcher icons/custom card icons once per icon version on `system.status`; on a
custom box with no discoverable icon, the monogram tile is the intended
fallback. Icon overrides live under `~/.local/state/hako/icons/overrides/`;
**Edit box…** (`e`) previews and saves changes transactionally.

### Plugin / UI issues / update

```bash
omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
omarchy plugin update io.github.0-minus-0.hako
omarchy restart shell
omarchy-shell shell toggle io.github.0-minus-0.hako
```

For local development from a checkout, copy the files into
`~/.config/omarchy/plugins/io.github.0-minus-0.hako`, run
`omarchy plugin validate` on that folder, then `omarchy restart shell`. If
`journalctl --user` shows QML warnings, check
`omarchy-shell shell rescanPlugins` and `omarchy plugin list --json`. Do not
start a second Quickshell process.

### Safe reset / removal (confirm with user first)

Removing the plugin leaves containers and workspaces alone. To fully remove
Hako-managed boxes/files, confirm and then run:

```bash
omarchy plugin remove io.github.0-minus-0.hako
for c in $(incus list --format csv -c n | grep '^hako-'); do incus delete --force "$c"; done
incus profile delete hako-agent
grep -rlZ X-Hako-Managed ~/.local/share/applications | xargs -r0 rm
grep -rlZ "Managed by hako" ~/.local/bin | xargs -r0 rm
rm -rf ~/.local/state/hako ~/.local/share/icons/hako
```

`~/Agents/*` is never deleted automatically; snapshots are deleted with their
container. Resetting only `~/.local/state/hako` recreates runtime state/hash/logs
but does not delete boxes or workspaces.

## If code changes are needed

Only edit the plugin for real bugs after reproducing and confirming with the
user. Repository layout:

- `hako.py` — thin stdlib-only CLI/JSON-RPC entrypoint
- `hako_core/config.py` — paths, catalog, defaults, tool list, constants
- `hako_core/common.py` — validation, subprocess/Incus helpers, private state, logs/redaction
- `hako_core/profiles.py` — host resources, profile rendering/import, profiles & overrides
- `hako_core/containers.py` — Incus containers, snapshots, workspace device/ACL/alias
- `hako_core/icons.py` / `apps.py` / `launchers.py` / `agents.py` / `installs.py` / `runtime.py` / `rpc.py`
- `App.qml`, `BarWidget.qml`, `ui/` — Quickshell UI (Qt 6.12-safe, plain-text by default)
- `profile/hako-agent.yaml`, `tests/test_hako.py`
- Contributor contract: `AGENTS.md` and `docs/development.md`

Validate a fix:

```bash
python3 -B -m unittest discover -s tests
omarchy plugin validate .
# copy this checkout into ~/.config/omarchy/plugins/io.github.0-minus-0.hako
omarchy restart shell
omarchy-shell shell summon io.github.0-minus-0.hako '{}'
```

Keep backend Python standard-library only and continue driving Incus through its
CLI. Never add host setup scripts, plugin-invoked `sudo`/host changes,
download-pipe-shell installers, passwordless sudo rules, unvalidated container
metadata, host-home mounts, or non-managed file deletion. For diagnostics in a
bug report, include Omarchy/Incus versions, plugin validation output and
relevant redacted logs — ask the user to review logs before posting them
publicly.
