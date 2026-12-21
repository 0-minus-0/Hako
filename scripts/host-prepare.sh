#!/bin/bash
# Hako host prepare — gets Incus ready on this PC.
# Opened from Hako's setup screen in a floating terminal.

set -uo pipefail

say() { printf '\n\033[1;36m▣ Hako\033[0m  %s\n' "$*"; }
ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
run() { printf '  \033[2m→ %s\033[0m\n' "$*"; "$@"; }
pause() { read -r -p "Press Enter to close this window…" _ || true; }
confirm() {
  local reply
  printf '  %s [y/N] ' "$1"
  read -r reply || return 1
  case "$reply" in
    y|Y|yes|YES|Yes) return 0 ;;
    *) return 1 ;;
  esac
}

say "Getting this PC ready for boxed AI agents…"

target_user="${USER:-$(id -un)}"
NEED_RELOGIN=0
ADD_GROUP=0
GROUP_FAILED=0

# incus-admin grants full administrative control over the local Incus daemon.
# Check whether the account already has it (possibly waiting for a fresh login)
# and get an explicit choice before making any host changes.
account_in_group=0
if id -nG "$target_user" 2>/dev/null | tr ' ' '\n' | grep -qx incus-admin; then
  account_in_group=1
fi
session_in_group=0
if id -nG 2>/dev/null | tr ' ' '\n' | grep -qx incus-admin; then
  session_in_group=1
fi
if [ "$session_in_group" = "1" ]; then
  :
elif [ "$account_in_group" = "1" ]; then
  NEED_RELOGIN=1
else
  say "Hako needs your account to be able to talk to the local Incus daemon."
  say "incus-admin gives your desktop account full administrative control over the local Incus daemon — equivalent to root for its containers, profiles, storage and devices. Hako adds no passwordless sudo rules."
  say "You can decline and ask an administrator to add $target_user to incus-admin or prepare Incus access for you instead."
  if confirm "Add $target_user to the incus-admin group now? (you will log out and back in afterward)"; then
    ADD_GROUP=1
    NEED_RELOGIN=1
  else
    say "Cancelled — no changes were made. Ask an administrator to add $target_user to incus-admin or prepare Incus access, then reopen Hako."
    pause
    exit 0
  fi
fi

packages=()
for entry in \
  "incus|incus" \
  "magick|imagemagick" \
  "rsvg-convert|librsvg" \
  "xdg-terminal-exec|xdg-terminal-exec" \
  "update-desktop-database|desktop-file-utils" \
  "setfacl|acl" \
  "getfacl|acl"; do
  cmd="${entry%%|*}"
  pkg="${entry##*|}"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    packages+=("$pkg")
  fi
done

if [ "${#packages[@]}" -gt 0 ]; then
  say "Installing missing host packages (${packages[*]}) — Incus and the tools Hako uses on this PC…"
  if ! command -v omarchy-pkg-add >/dev/null 2>&1; then
    say "Omarchy's supported package helper 'omarchy-pkg-add' was not found."
    say "Update Omarchy first, or ask an administrator to install them manually on a fully updated system: sudo pacman -S --needed ${packages[*]}"
    pause
    exit 1
  fi
  run omarchy-pkg-add "${packages[@]}" || { say "Installing host packages failed. Close this window and check the error above."; pause; exit 1; }
  ok "Host packages installed"
else
  ok "Incus and host tools already installed"
fi

# Incus maps unprivileged container root through the host's root subordinate
# UID/GID range. Arch creates a range for the login user only, so add root's
# standard Incus range once; without it container creation fails with
# "System doesn't have a functional idmap setup".
subid_changed=0
ensure_root_subids() {
  local file="$1"
  if ! sudo grep -qx 'root:1000000:1000000000' "$file" 2>/dev/null; then
    say "Allowing unprivileged Incus containers (adding root's subordinate ID range to $file)…"
    printf 'root:1000000:1000000000\n' | sudo tee -a "$file" >/dev/null || {
      say "Could not update $file."
      pause
      exit 1
    }
    subid_changed=1
    ok "Updated $file"
  fi
}
ensure_root_subids /etc/subuid
ensure_root_subids /etc/subgid
if [ "$subid_changed" = "1" ] && systemctl is-active --quiet incus.service 2>/dev/null; then
  say "Restarting Incus to apply the subordinate ID ranges…"
  run sudo systemctl restart incus.service || true
fi

if ! systemctl is-enabled --quiet incus.socket 2>/dev/null || ! systemctl is-active --quiet incus.socket 2>/dev/null; then
  say "Enabling the Incus daemon socket…"
  run sudo systemctl enable --now incus.socket || true
  ok "Incus socket enabled"
fi

if [ "$ADD_GROUP" = "1" ]; then
  say "Adding $target_user to the incus-admin group…"
  if sudo usermod -aG incus-admin "$target_user"; then
    ok "Added $target_user to incus-admin"
  else
    GROUP_FAILED=1
    say "Could not add $target_user to incus-admin. Ask an administrator to add you or prepare Incus access, then reopen Hako."
  fi
fi

# A fresh Incus install has no storage pool or default profile yet. Initialize
# it through sudo so it is ready as soon as the incus-admin group takes effect.
storage="$(sudo incus storage list --format csv 2>/dev/null || true)"
if [ -z "$storage" ]; then
  say "Initializing Incus with its minimal defaults (storage pool + default profile)…"
  if run sudo incus admin init --minimal; then
    ok "Incus initialized"
  else
    say "Incus initialization did not finish — run 'sudo incus admin init --minimal' manually, then reopen Hako."
  fi
else
  ok "Incus already has a storage pool"
fi

# Omarchy ships UFW enabled with default-deny incoming/forwarding. Incus needs
# DHCP/DNS and forwarding on its own bridge only (never open the bridge to the
# LAN). Skip when UFW is absent or inactive; Incus manages its own nftables
# rules otherwise.
if command -v ufw >/dev/null 2>&1 && sudo ufw status 2>/dev/null | grep -q '^Status: active'; then
  say "Allowing Incus box traffic through UFW on incusbr0 only…"
  run sudo ufw allow in on incusbr0 >/dev/null || true
  run sudo ufw route allow in on incusbr0 >/dev/null || true
  run sudo ufw route allow out on incusbr0 >/dev/null || true
  ok "UFW allows incusbr0 (boxes get DHCP, DNS and internet; bridge stays LAN-private)"
fi

if [ "$GROUP_FAILED" = "1" ]; then
  say "Incus access still needs an administrator — ask them to add $target_user to incus-admin or prepare Incus access, then reopen Hako."
  pause
  exit 1
fi

if [ "${NEED_RELOGIN:-0}" = "1" ]; then
  say "Almost there — log out of Omarchy and log back in once so the incus-admin group takes effect in your login session."
  say "Then open Hako again (SUPER + SHIFT + K or the bar widget); the profile imports itself."
  pause
  exit 0
fi

if incus info >/dev/null 2>&1; then
  ok "Incus is ready"
  say "All set. Close this window — Hako imports its profile automatically the next time you open it."
else
  say "Incus still is not reachable from this login. Log out and back in once, then reopen Hako."
fi

pause
