# Troubleshooting

Start with the logs and state folder:

- `~/.local/state/hako/install.log` — what the UI shows (noise filtered,
  secrets redacted)
- `~/.local/state/hako/install.full.log` — full job output (secrets redacted)
- `~/.local/state/hako/` — runtime, custom definitions, icons, profile hash
- `incus list`, `incus info`, `incus profile show hako-agent`

The setup card (`system.status`) reports Incus presence, Incus reachability,
profile readiness and missing host tools; `ready` requires Incus to answer,
the `hako-agent` profile to be ready and no required host tools to be missing.

## Setup card says "setup needed"

Hako never runs `sudo` or changes your machine. Use the manual steps in
[Manual host setup](getting-started.md#manual-host-setup), then press
**Recheck** (`r`) on the setup card.

Quick diagnostics to see what is missing:

```bash
command -v incus magick rsvg-convert xdg-terminal-exec update-desktop-database setfacl getfacl
incus info
incus storage list
id -nG | tr ' ' '\n' | grep -x incus-admin || true
incus profile show hako-agent
```

1. Install missing packages manually on a fully updated system:

   ```bash
   omarchy pkg add incus imagemagick librsvg xdg-terminal-exec desktop-file-utils acl
   ```

   (or `sudo pacman -S --needed ...` with your own administrator confirmation).
2. Ensure your account can reach Incus. If you choose to join `incus-admin`
   — which gives full local Incus daemon administrative control — run
   `sudo usermod -aG incus-admin "$USER"` yourself, then **log out of Omarchy
   and back in**. An administrator can prepare access instead.
3. Add root's subordinate ID range if missing, enable the socket, and
   initialize Incus if it has no storage pool — commands are in
   [Manual host setup](getting-started.md#manual-host-setup).
4. Verify from a fresh terminal:
   ```bash
   id -nG | tr ' ' '\n' | grep incus-admin
   incus info
   incus storage list
   ```
5. If Incus is reachable but the profile failed, check the error in the setup
   card or run `incus profile show hako-agent`. Hako recreates/updates the
   profile automatically on the next open; you can force it by deleting the
   hash file and reopening:
   ```bash
   rm -f ~/.local/state/hako/profile.sha256
   omarchy-shell shell toggle io.github.0-minus-0.hako
   ```

### "Host tools" shows missing tools

Install them manually with:

```bash
omarchy pkg add imagemagick librsvg xdg-terminal-exec desktop-file-utils acl
```

Then press **Recheck** (`r`). `setfacl`/`getfacl` (`acl`) are required for
shared workspace ACLs; if missing, the setup card flags them and boxes fail
closed instead of widening permissions. Search (`packages.search`) needs
`pacman` (always present on Arch/Omarchy).

If a box creation fails with `System doesn't have a functional idmap setup`,
verify `/etc/subuid` and `/etc/subgid` contain `root:1000000:1000000000` and
restart Incus (`sudo systemctl restart incus.service`). If boxes start but have
no IPv4/DNS and UFW is active, check the scoped rules from
[Manual host setup](getting-started.md#manual-host-setup):

```bash
sudo ufw allow in on incusbr0 to any port 67 proto udp
sudo ufw allow in on incusbr0 to any port 53 proto udp
sudo ufw allow in on incusbr0 to any port 53 proto tcp
sudo ufw route allow in on incusbr0
sudo ufw route allow out on incusbr0
```

## A box install failed

Open the result overlay and press `d` if the log is hidden, or read
`~/.local/state/hako/install.log`. Common causes:

- **`cloud-init failed in hako-...`** — the container's first boot failed.
  Check what happened inside:
  ```bash
  incus exec hako-<id> -- cloud-init status --long
  incus exec hako-<id> -- tail -60 /var/log/cloud-init-output.log
  ```
  Then delete the failed container and retry from Hako:
  ```bash
  incus delete --force hako-<id>
  ```
  Also check that your host clock/network can reach `stable-mirror.omarchy.org`
  and `pkgs.omarchy.org`; cloud-init needs them to bootstrap.
- **Installing a package fails** — confirm the package exists on the host
  (`pacman -Ss <name>`). Hako searches the same repos. AUR-only packages are
  not in the search; use `yay` inside a box if needed.
- **`could not find a launch command for <pkg>`** — the package installed but
  Hako could not validate a `.desktop` `Exec=` or a binary. Delete the box,
  re-add the package, and fill in **Launch command override** (for example
  `fastfetch`). The override is validated inside the box before use.
- **Another box job is already running** — only one install runs at a time.
  Wait for the progress overlay to finish or background it (`q`).

If a container is left behind after a failed install, the card may show it as
boxed. Remove it with `d` (this deletes the container and keeps the workspace),
then box it again.

## OpenClaw dashboard or gateway problems

- **Dashboard shows a first-run/setup page** — run the setup wizard (`s`)
  first, or use **Copy host settings & keys** (`i`) if you already have
  OpenClaw configured on the host.
- **Gateway does not become ready** — inspect inside the box:
  ```bash
  incus exec hako-openclaw -- bash -lc 'pgrep -af openclaw-gateway; tail -50 /var/log/hako-gateway.log'
  ```
  Start/stop it from Hako with `g` (only shown while OpenClaw is running).
- **Port 18789 is busy on the host** — Hako asks Incus for a proxy device on
  `127.0.0.1:18789`; if that port is taken on the host, it picks a free
  loopback port and rewrites the dashboard URL. If the proxy device is stale:
  ```bash
  incus config device list hako-openclaw
  incus config device remove hako-openclaw hako-ui
  ```
  Then open the dashboard again (`o`). The proxy listens on loopback only.
- **Browser opens a blank/connection error page** — the gateway may still be
  starting; wait a few seconds and retry `o`, or check the gateway log above.

## Setup wizard does not finish / setup marker issues

- Hermes: the wizard runs `hermes setup`; the setup-done marker
  `/root/.hako/setup-done` is written when the command exits. If you close the
  terminal early, run **Re-run setup wizard** (`s`) again.
- OpenClaw: the watcher marks setup done when
  `/root/.openclaw/openclaw.json` is newer than its start marker
  (`/tmp/hako-setup-start`) and then stops the wizard. If the terminal was
  closed before finishing, run `s` again. You can also mark it done manually
  after configuring:
  ```bash
  incus exec hako-openclaw -- bash -lc 'mkdir -p /root/.hako && touch /root/.hako/setup-done'
  ```
- **Copy host settings & keys** requires `~/.hermes` or `~/.openclaw` on the
  host. For Hermes it copies `config.yaml`, `.env`, `SOUL.md`, `USER.md`,
  `MEMORY.md`, `memories`, `skills`, `cron`, `plugins`, `sessions`, `state.db`
  and `projects.db`; for OpenClaw it copies `openclaw.json`, credentials,
  `agents`, `memory`, `workspace`, `devices`, `identity` and `skills`. Large
  code/runtime folders are excluded. If nothing matches, Hako reports “nothing
  to import”.

## Empty box name rejected or already exists

Empty box names must be 1–32 characters: the first character must be a letter
or number, followed by letters, numbers, spaces or `. _ -`; `..` is not
allowed. Hako slugs the name for ids and paths (`Build Env` → `empty-build-env`;
the New box dialog previews the resulting container and workspace).

- `an empty box named "..." already exists` — a definition or container for
  that slug is already present. Choose another name, or remove the existing
  box in Hako (`d`, workspace kept) before creating a new one with that name.
- If a failed/abandoned install left an unreferenced container or definition
  behind, remove it only if you created it:
  ```bash
  incus delete --force hako-empty-<slug>
  rm -f ~/.local/state/hako/custom/empty-<slug>.json
  ```
  The workspace `~/Agents/empty-<slug>` is never deleted automatically.

## Where is the workspace? Why does a shell start at `/root`?

- The shared folder inside every box is `/workspace`, mounted from
  `~/Agents/<agent>` on the host. Hako's box terminal, Empty box open,
  TUI/GUI agents, setup wizards and dashboard gateway start in `/workspace`.
- A convenience symlink `/root/workspace -> /workspace` is created on install
  and when opening older boxes, so file pickers/tools that start in
  `$HOME` (`/root`) can reach the same files. It is only a symlink: the rest of
  `/root` stays private to the box, and `HOME` is not moved.
- Raw `incus exec <box> -- bash` starts in `/root` because that is Incus's
  default working directory, not a Hako setting. Use
  `incus exec --cwd /workspace <box> -- bash` or `cd /workspace`. Opening the
  box from Hako reconciles the workspace device, ACLs and symlink.
- If `/root/workspace` already existed as a real file/directory or a symlink to
  somewhere else, Hako leaves it untouched. Move/remove it yourself, then
  reopen the box to create the alias.

## Workspace permissions

`~/Agents/<agent>` should be writable both by your host user and by container
root. Hako applies ACLs using the host uid that container root maps to. If
files created inside the box show as UID `1000000` on the host, that is
expected; ACL entries should still let you edit/delete them.

Opening a box also verifies the host folder is a real directory owned by you
directly under the real `~/Agents` root (symlinks/escapes are rejected),
requires `setfacl`/`getfacl`, verifies the Incus `workspace` device points to
`~/Agents/<agent>` at `/workspace`, repairs a missing/mismatched device, and
replaces the complete access/default ACLs while the container is running,
verifying the effective ACL and rejecting unexpected grants. A stopped box
with an existing workspace device has that device detached while stopped and
verified absent from host state before `incus start`, then re-added only after
ACL verification. A mismatched device on a running box is repaired by stopping
it, confirming host-reported `stopped`, detaching, restarting, and reconciling.
If reconciliation fails, Hako stops the box and confirms its stopped state from
host Incus data, removes any local workspace device and verifies absence from
fresh host state (never trusting guest-reported mount state), and reports
cleanup errors. Hako never widens a folder to `0777`: missing/failing ACL tools
fail closed and the folder stays `0700`; when the container is stopped or its
mapped UID cannot be read, legacy ACL grants are removed and the folder is kept
host-only `0700`.

To re-apply permissions for a box (example: named Empty box
`hako-empty-scratch` / `empty-scratch`), first confirm the folder is a real
directory owned by you and read the mapped root UID:

```bash
# inspect
getfacl -n -p ~/Agents/empty-scratch
incus config device show hako-empty-scratch
# replace the complete access/default ACLs manually (substitute the second column of uid_map for UID 1000000):
setfacl --set="u::rwx,u:$USER:rwx,u:1000000:rwx,g::---,m::rwx,o::---" ~/Agents/empty-scratch
setfacl -d --set="u::rw-,u:$USER:rw-,u:1000000:rw-,g::---,m::rw-,o::---" ~/Agents/empty-scratch
getfacl -n -p ~/Agents/empty-scratch
```

The exact subordinate UID comes from
`incus exec hako-empty-scratch -- cat /proc/self/uid_map` (second column of the
first line).

## Launchers, icons, or new logo look stale

- Hako refreshes launcher icons and custom card icons once per icon version
  (currently icon version 4: the box-spirit mark — mint open crate, cream lid
  ajar, peeking eyes). If your app menu still shows an old icon, refresh the
  desktop database and restart the shell:
  ```bash
  update-desktop-database ~/.local/share/applications
  touch ~/.local/share/applications/hako-*.desktop
  omarchy restart shell
  ```
- Check that launchers exist and carry Hako markers:
  ```bash
  ls ~/.local/share/applications/hako-*.desktop
  ls ~/.local/share/icons/hako/
  ls ~/.local/state/hako/icons/
  ```
- If a custom box card shows a generic letter tile, Hako could not find an
  icon for that package inside the container; the monogram is the fallback.
  For a custom box built before icon extraction was added, icon refresh runs
  automatically when the box is running and Hako opens; otherwise remove and
  recreate the box.
- **Custom card shows the Hako badge instead of the app icon**: the box was
  probably built with an older Hako version while stopped. Start it, reopen
  Hako, and the icon refresh should extract the app icon.

## Clipboard in box terminals

- **Copy/paste with the host** in a Hako terminal: use Omarchy's universal
  clipboard (`SUPER+C` / `SUPER+V`) or the terminal shortcuts directly
  (`Ctrl+Shift+C` / `Ctrl+Shift+V`, or `Ctrl+Insert` / `Shift+Insert`).
  Hako launches terminal windows with app IDs `TUI.hako.*` so Hyprland's
  terminal tag matches them and universal copy/paste sends the terminal chords.
- If universal paste still acts like plain `Ctrl+V`, check the window's tags:
  ```bash
  hyprctl clients -j | jq '.[] | select(.class | startswith("TUI.hako")) | {class, tags}'
  ```
  `terminal*` must be in `tags`. Close old terminal windows and reopen them
  after updating Hako; managed TUI launchers are rewritten automatically on the
  next Hako refresh.
- **`wl-copy` / `wl-paste` inside a box**: new boxes install `wl-clipboard` from
  the profile / Empty box package list. Older boxes get it installed
  best-effort in the background the first time you open a terminal. To check
  or install manually:
  ```bash
  incus exec <box> -- bash -lc 'command -v wl-paste || pacman -S --needed wl-clipboard'
  ```
  Then, for a box with **desktop access enabled** (off by default), `wl-paste`
  inside the box reads the host clipboard and `wl-copy` writes to it through the
  box's opt-in Wayland proxy (for example
  `printf test | incus exec <box> -- wl-copy`).

## Editing a box (icon, title and notes)

- **Edit box…** (`e`) is available only on boxed cards (boxed Hermes,
  OpenClaw, custom apps and named Empty boxes). The unified dialog edits the
  icon, title, tagline, description/notes and (for app boxes) launch command,
  and shows what the box type means. The icon section accepts a local
  PNG/SVG/JPG/WebP file (max 4 MB), a full image URL / website URL, or
  **Reset** to the original icon. Use its clickable
  [dashboardicons.com](https://dashboardicons.com/) link to open the icon
  library and copy a PNG or SVG link. Choosing/resetting updates the preview;
  **Save changes** commits everything together.
- For a **website URL** Hako fetches the page and tries:
  1. `<link rel="apple-touch-icon">`
  2. `<origin>/apple-touch-icon.png`
  3. `<link rel="icon">` links
  4. `https://www.google.com/s2/favicons?domain=<host>&sz=256`

  If none produces a supported PNG/SVG/JPG/WebP, paste a direct image URL.
  [Dashboard Icons](https://dashboardicons.com/) is the easiest source; copy a
  CDN form such as
  `https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons/png/<name>.png`
  (for example `notion.png`, `pi-coding-agent.png`). Transient CDN 403/429/5xx
  responses are retried once automatically.
- Package boxes with no shipped icon also try their desktop `URL=` / package
  homepage icon automatically before falling back to a monogram tile.
- If **Choose image file…** does not open, check that `omarchy-file-select` and
  the desktop portal are available:
  `command -v omarchy-file-select; systemctl --user status xdg-desktop-portal`.
- **Reset to default** in the dialog removes the override file from
  `~/.local/state/hako/icons/overrides/` and restores the original icon. If the
  launcher icon looks stale, refresh the desktop database and restart the shell:
  `update-desktop-database ~/.local/share/applications && omarchy restart shell`.
- Invalid URLs, downloads over 4 MB, unsupported images or unreachable sites
  show an inline error in the dialog and leave the previous icon untouched.

## Plugin / UI issues

- **Overlay does not open** — verify the shell sees the plugin:
  ```bash
  omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
  omarchy restart shell
  omarchy-shell shell toggle io.github.0-minus-0.hako
  ```
  For local development, copy the checkout into the plugin folder and run
  `omarchy restart shell`.
- **New box → Single app does not show suggestions** — type at least two
  characters and wait ~200 ms (debounce). If the error says “package search
  failed”, check that `pacman -Ss btop` works in a terminal (sync/repair repos).
  The dialog still lets you press `Enter` to try the exact typed name.
- **Keys do nothing in the New box dialog** — `←`/`→` always move between
  Agent box, Empty box and Single app: in a text field they edit the caret first
  and switch tabs when the caret is at the field's start/end (empty fields
  switch immediately). `1`/`2`/`3` jump straight to a tab from anywhere. While
  a text field is focused it owns typing: in Single app `↑`/`↓` choose
  suggestions, `Tab` fills the suggestion or moves to the command override,
  `Enter` installs, `Esc` closes. In Empty box, `Tab` moves to the next tab and
  `Enter` creates. In Agent box, `↑`/`↓` pick an agent; `Enter` runs the
  primary action and `Esc` closes. After closing focus returns to the grid.
- **Progress bar during container creation** — the solid fill advances at step
  boundaries and with pacman counters; a highlight sweeps continuously across
  the track during phases without a percentage, and the detail line shows
  what is happening (image download/container creation, then
  `First boot: waiting for cloud-init… Ns` updating every ~5 s, then package
  output and wiring). If it still looks stuck for several minutes, check
  `~/.local/state/hako/install.log` and
  `incus exec <box> -- cloud-init status --long`; remember only one job runs
  at a time.

## Editing, profile limits and single GUI apps

- **Edit a box** — select a boxed card and press `e` (**Edit box…**). Icon,
  title, tagline, description/notes and (for app boxes) launch command are
  saved together. Saving refreshes the card, detail drawer and badged launcher;
  Cancel changes nothing. The internal container and workspace folder keep
  their names; edit the title back to the built-in value to remove a built-in
  override file.
- **Per-box resource limits** — press `,` or click **Settings → This box**.
  RAM (MiB), CPU cores (1..host cores), max processes (64..65536), swap and
  start on boot can be overridden for the selected box. Every field shows
  whether it is inherited from `hako-agent` (or Incus default) or a box
  override; **Reset** removes that override and returns to the inherited value.
  Overrides are stored as local Incus config on the instance and apply after
  profiles; **Save box** applies with rollback on error. Check with
  `incus config show <box> | grep -E 'limits\.|boot.autostart'` (local
  overrides) or `incus config show --expanded <box> | grep limits`.
- **Default profile limits** — **Settings → All Hako boxes** edits the shared
  `hako-agent` profile defaults saved in `~/.local/state/hako/settings.json`:
  RAM (MiB), CPU cores (`0` = unlimited), max processes (`0` = unlimited),
  swap and start on boot. These defaults apply per box to every box without an
  override; changing them never clears per-box overrides. **Reset defaults**
  restores 4 GiB RAM, unlimited CPU/processes, swap on and autostart off.
- **All Incus profiles** — **Settings → Incus profiles** lists every profile on
  the host, with role (`Hako managed`, `Incus default`, `Other profile`),
  instance usage, config keys and devices, plus the selected box's profile
  chain. Only `hako-agent` defaults and per-box local overrides are editable
  from Hako; other profiles are read-only. Invalid values show an inline error
  and leave the profile or box unchanged. Security isolation keys are fixed.
- **Single GUI app does not appear or desktop access is off** — boxes have no
  display/audio/GPU access by default. Enable **Settings → This box → Enable
  desktop access…** (or confirm when opening the GUI app); Hako explains first
  that apps in the box can see and control windows and screen contents through
  Wayland/X11, use the shared clipboard, audio devices and GPU as your user.
  Only enable trusted boxes; disable it again in Settings. Then open its
  launcher again and inspect output inside the box:
  `incus exec <box> -- cat /root/.hako/gui.log`. Edit its launch command via
  `e` (for example extra flags a browser needs in a container). Apps that
  explicitly refuse to run as root (such as Zed:
  `Error: Running Zed as root or via sudo is unsupported`) need their
  documented override, for example `ZED_ALLOW_ROOT=true zeditor` (Hako adds
  this automatically for Zed on install and migrates existing custom boxes).
  A box with desktop access enabled proxies Wayland, X11, PulseAudio and the
  GPU; it does not run a full desktop session, so apps that require desktop
  portals, a system tray or keyring may need flags or may not work.
- **Desktop access reports a reserved device conflict or partial cleanup** —
  Hako manages only local devices whose reserved names (`hako-desktop-gpu`,
  `hako-desktop-pulse`, `hako-desktop-wayland`, `hako-desktop-x11`) and
  type/options match what it created; it preserves unrelated devices. Legacy
  generic `gpu`/`pulse`/`wayland`/`x11` devices are never modified or removed —
  if Hako reports `unresolved legacy desktop device(s)`, the device looks like
  an older Hako desktop proxy/GPU device (possibly with old session endpoints);
  inspect it with `incus config device show <box>` and remove it manually (for
  example `incus config device remove <box> <name>`) if you do not need it. Hako
  only reports desktop access removed after no managed or legacy desktop devices
  remain attached. If enabling reports `not managed by Hako`, inspect the named
  device with `incus config device show <box>`; rename/remove it yourself only
  if it is not needed, then retry. If enabling/disabling reports `partial cleanup`, Hako
  read back the box state and names the devices or flag still active — retry
  disabling, and inspect with `incus config device show <box>` and
  `incus config get <box> user.hako.desktop_access` and
  `incus config get <box> user.hako.desktop_devices`; do not delete devices you
  did not create for Hako. Hako tracks managed device names in
  `user.hako.desktop_devices` so old-endpoint proxies remain removable after
  `WAYLAND_DISPLAY`/`DISPLAY`/runtime directory changes.

## Resetting Hako state

This does **not** delete your boxes or workspaces unless you remove containers
explicitly.

```bash
# refresh runtime state/icons/profile hash/logs
rm -rf ~/.local/state/hako
omarchy restart shell

# delete all Hako containers (workspaces in ~/Agents stay)
for c in $(incus list --format csv -c n | grep '^hako-'); do incus delete --force "$c"; done

# delete the Incus profile
incus profile delete hako-agent
```

## Getting diagnostic info

For bug reports, include:

```bash
omarchy --version
incus version
incus list --format csv -c n,s | grep '^hako-'
python3 -m unittest discover -s tests -v   # from the repo
tail -80 ~/.local/state/hako/install.full.log  # check for secrets first
omarchy plugin validate ~/.config/omarchy/plugins/io.github.0-minus-0.hako
```

Logs already redact common token patterns, but review before posting.

Next: [Development](development.md) · [Security model](security.md)
