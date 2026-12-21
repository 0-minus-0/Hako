# Security model (honest version)

Hako is designed to reduce the blast radius of AI agents that can run arbitrary
commands. It is not a claim of perfect isolation. This page explains exactly
what is shared and what is not.

## What a box is

Each box is an **unprivileged Incus system container** built from
`images:archlinux/cloud`. The agent/app runs as **root inside the container**.
Container root maps to a subordinate host UID (for example `1000000`, read
from `/proc/self/uid_map`) through the user namespace; the process has no host
root and cannot read your host home.

Inside the box, the agent can:

- install/remove system packages (`pacman`, `yay`) and rewrite `/etc`;
- run systemd services and background daemons;
- install language toolchains, Electron apps, databases, browsers;
- break or delete its own filesystem — restore a checkpoint or rebuild the box.

Inside the box, the agent **can still**:

- reach the network (needed for model APIs and chat integrations);
- use host desktop session proxies **only if you explicitly opt that box in**
  to desktop access (off by default — see below);
- read and write everything in `/workspace`, which is your `~/Agents/<agent>`
  folder on the host (also accessible inside the box via the convenience
  symlink `/root/workspace -> /workspace`).

## What is shared with the host

| Surface | Scope |
|---|---|
| Workspace folder | Only `~/Agents/<agent>` is bind-mounted at `/workspace`, with the in-box symlink `/root/workspace -> /workspace` (created only when absent, never overwriting a real path). The rest of `/root` inside the container, the host home, SSH keys, browser profiles, credentials and other folders are **not** mounted. |
| Desktop access (opt-in, off by default) | The shared `hako-agent` profile defines **no** desktop devices. Only when you explicitly enable desktop session access for one box (after Hako's confirmation explains the scope) does Hako add reserved local `hako-desktop-gpu`, `hako-desktop-pulse`, `hako-desktop-wayland` and `hako-desktop-x11` devices bound to your user. Apps in that box can then see and control windows and screen contents, read/write the shared Wayland clipboard, use audio devices and access the GPU as your user. Terminal-only agents and Empty boxes do not need it; disable it again in Settings. |
| Network | The box has its own network stack and outbound network access through Incus. OpenClaw's dashboard proxy listens only on `127.0.0.1` on the host. |
| Kernel | All containers share the host kernel. |

**Desktop session access is opt-in.** A new box has no display, audio or GPU
devices. Enabling **Settings → This box → Enable desktop access…** (or
confirming when opening a GUI app with access off) stores an explicit per-box
flag and attaches reserved local Incus devices (`hako-desktop-gpu`,
`hako-desktop-pulse`, `hako-desktop-wayland`, `hako-desktop-x11`); Hako removes
them again when you disable it. Hako only treats a device as its own when the
reserved name/type/options match the expected spec or the device is recorded
in the box's `user.hako.desktop_devices` tracking key (so a previously managed
proxy is still recognized and removed after session/display endpoints change),
preserves unrelated local devices, never modifies or claims legacy generic
devices (`gpu`/`pulse`/`wayland`/`x11` — unresolved legacy devices are surfaced
with manual-removal guidance before enabling and when disabling/starting with
desktop off), and verifies/read-backs devices, flag and tracking after a failed
opt-in or disable, reporting partial cleanup instead of hiding leftover access.
Timed-out add commands are read back and removed only when the resulting device
exactly matches the attempted Hako spec. The confirmation warns that apps
inside the box then connect to your Wayland/X11 displays as your user —
including seeing/controlling windows and screen contents, shared clipboard,
audio devices and GPU access.

Workspace permissions are scoped: Hako verifies `~/Agents/<id>` is a real
directory owned by you directly under the real `~/Agents` root (rejecting
symlinks, non-directories and escapes), requires `setfacl` and `getfacl`,
replaces the complete access/default ACLs with access only for your host UID
and the container root's mapped subordinate UID (group/other denied), and
verifies the effective ACL rejects unexpected users, groups or masks. Before
starting a stopped box, Hako detaches any existing local `workspace` device
while the box is stopped and confirms from fresh host Incus state that the
device is gone and the box remains stopped, so the box cannot boot with an
unverified mount; the device is added back only after ACL verification. Any
workspace reconciliation failure triggers cleanup: a running box is stopped and
its stopped state is confirmed from host Incus data (the guest is never trusted
to attest mount state), then any local workspace device is removed while
stopped and absence is verified from refreshed host state. Cleanup failures
are reported instead of ignored; a `workspace` device inherited from an Incus
profile is rejected and cannot be detached locally. Missing or failing ACL
tools fail closed — Hako refuses to mount/open and leaves new folders at
`0700`, never `0777`. If the mapped container-root UID is unavailable, legacy
ACL grants are stripped and the folder stays host-only `0700` until the box is
running.

## Limitations to know

- **Not a virtual machine.** System containers share the Linux kernel with the
  host. A kernel exploit or a container escape could cross the boundary; Hako
  is strong protection against normal agent mistakes and data snooping, not a
  hostile-code prison. Use a VM or separate machine for truly untrusted code.
- **Snapshots do not include `/workspace`.** Restoring a checkpoint does not
  revert workspace files; copy valuable output out before you wreck the box.
- **The box is root inside by design.** Agents can and will modify their own
  system; that is the point. Keep secrets you do not want the agent to have out
  of `/workspace` and out of the box. Setup wizards and keys stay inside the
  box; Hako does not show keys in QML or write them to logs.
- **Desktop metadata from packages is untrusted input.** Hako sanitizes
  container-sourced names/comments to single lines and validates launch
  commands before writing `.desktop` files. Launchers are only overwritten or
  deleted when they carry Hako's ownership markers (`X-Hako-Managed=true`,
  `Managed by hako`). Hako refuses to delete files it did not create.
- **Edit box commits validated metadata and icons together.** Name/tagline/
  description are control-character stripped and length-limited (60/140/800);
  app launch commands are length-limited and checked inside the box before
  saving. Icon files/URLs go through format/size validation and conversion.
  One save writes metadata + icon + launcher transactionally and rolls back on
  failure. Display names change only card/launcher text; container IDs,
  workspace paths and mounts never change. Built-in overrides use private JSON
  under `meta/` and are removed when reset.
- **Resource settings use whitelisted schemas only, at two scopes.** Profile
  defaults (`hako-agent`) accept memory MiB (512..host RAM), CPU cores (0..host
  CPUs), max processes (0 or 64..65536), memory swap and boot autostart.
  Per-box overrides accept RAM 512..host RAM, CPU cores 1..host CPUs, max
  processes 64..65536, swap and autostart via local Incus config keys
  (`limits.memory`, `limits.cpu`, `limits.processes`, `limits.memory.swap`,
  `boot.autostart`); `null` unsets to inherit. No arbitrary Incus config keys
  are accepted. All other Incus profiles are listed read-only in Settings.
  Security settings (`security.privileged=false`, idmap, devices, host mounts)
  remain fixed in the read-only profile template. Resource limits reduce
  accidental resource exhaustion but are not an isolation boundary;
  swap/autostart only affect scheduling/lifecycle.
- **Container-sourced, user-chosen and URL-fetched icons are copied in.**
  Icons are validated by format magic and size (max 4 MB; SVG scripts,
  entities and external references rejected) before conversion with
  `rsvg-convert` / ImageMagick into `~/.local/state/hako/icons/` or the private
  `overrides/` folder (mode 0600). Local files must be regular non-symlink
  files. Icon URLs accept only http/https (bare domains become https), reject
  credentials/whitespace and revalidate redirects; downloads have 10 s timeouts
  and 4 MB caps. Only HTML pages and images are accepted from icon fetches.

## Host privileges and manual setup

- **Hako runs as your normal desktop user and never invokes `sudo`, `pkexec`,
  or a host setup script.** The plugin never installs packages, edits `/etc`,
  changes groups, enables systemd units, or modifies firewall rules. It only
  uses the `incus` CLI with the access your account already has (including
  rendering/importing the `hako-agent` profile) and host tools already
  installed.
- **Manual setup is run by you** (or guided by your AI agent with your own
  administrator confirmation) using
  [getting-started.md](getting-started.md#manual-host-setup):
  - install missing host packages through Omarchy's supported `omarchy pkg add`
    workflow (or `pacman -S --needed` on a fully updated system), never
    `pacman -Sy` partial upgrades;
  - add root's subordinate ID range (`root:1000000:1000000000`) to
    `/etc/subuid` and `/etc/subgid` if missing, enable `incus.socket`, and
    initialize Incus if it has no storage pool;
  - optionally join `incus-admin` — see the trust boundary below — and log out
    and back in once if newly added, or ask an administrator to prepare access;
  - if UFW is active, allow only the bridge services Incus needs (`ufw allow
    in on incusbr0 to any port 67 proto udp`, port `53` UDP/TCP) and keep
    forwarding separate (`ufw route allow in/out on incusbr0`) — never a broad
    `ufw allow in on incusbr0` rule.
- **`incus-admin` is an administrative trust boundary.** Membership gives your
  desktop account full administrative control over the local Incus daemon —
  equivalent to root for Incus containers, profiles, storage and devices
  (including mounting host paths). Joining it is your manual choice; Hako
  boxes themselves remain unprivileged containers, but this host-side control
  is separate from the in-box root boundary.
- Hako adds **no passwordless rules** and no `sudoers` entries.
- Agent/app package installation happens **inside the box** as container root
  and requires no host privileges.
- Hako does not use download-and-pipe-shell installers. Built-in agents install
  from signed Omarchy repository packages with `pacman`; custom boxes use
  `pacman` inside the box.

## Backend hardening

- **Stdlib-only Python** (`hako.py`); no third-party packages.
- **Strict validation** on everything crossing the RPC bridge:
  - agent ids `^[a-z0-9][a-z0-9._-]{0,48}$`
  - package names `^[a-z0-9@_+][a-z0-9@_+.-]{0,79}$` (no leading `-`)
  - snapshots `^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$`
  - containers `^hako-[a-z0-9][a-z0-9._-]{0,48}$`
  - search queries 2–40 chars of `a-z0-9@_+.-`
- **Subprocess hygiene**: `stdin=DEVNULL` unless piping tar data; timeouts on
  all calls.
- **Ownership markers**: generated `.desktop` and wrapper files carry markers
  and are never deleted without them. Built-in agent files are checked before
  removal; icons are only written into Hako's icon dirs.
- **Search validation**: queries are escaped as literal regexes for
  `pacman -Ss`, run with `LC_ALL=C`, timeout 20 s, cached for 60 s with a
  bounded cache.
- **Log redaction**: API keys / tokens matching known patterns are replaced
  with `[redacted]` in both the UI log and full log.
- **Log noise filtering**: known harmless cloud-init/pacman noise lines are
  hidden from the UI log; errors remain visible.
- **Private state**: `~/.local/state/hako` is `0700`; logs and state files are
  created with `0600`.

## Safe operating advice

1. Keep only files the agent should see in `~/Agents/<agent>`.
2. Give agents their own keys inside the box (via their setup wizard), not your
   host-wide credentials.
3. Checkpoint before risky work (`c`).
4. Treat `/workspace` files and agent outputs as normal untrusted files.
5. For hostile or untrusted code, use a VM or separate user account instead of
   a shared-kernel container.

Next: [Troubleshooting](troubleshooting.md) · [How Hako works](how-it-works.md)
