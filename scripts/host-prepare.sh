#!/bin/bash
# Hako host prepare — gets Incus ready on this PC.
# Opened from Hako's setup screen in a floating terminal.

set -uo pipefail

say() { printf '\n\033[1;36m▣ Hako\033[0m  %s\n' "$*"; }
ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
run() { printf '  \033[2m→ %s\033[0m\n' "$*"; "$@"; }
pause() { read -r -p "Press Enter to close this window…" _ || true; }

say "Getting this PC ready for boxed AI agents…"

packages=()
for entry in \
  "incus|incus" \
  "magick|imagemagick" \
  "rsvg-convert|librsvg" \
  "xdg-terminal-exec|xdg-terminal-exec" \
  "update-desktop-database|desktop-file-utils" \
  "setfacl|acl"; do
  cmd="${entry%%|*}"
  pkg="${entry##*|}"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    packages+=("$pkg")
  fi
done

if [ "${#packages[@]}" -gt 0 ]; then
  say "Installing missing host packages (${packages[*]}) — Incus and the tools Hako uses on this PC…"
  run sudo pacman -Sy --needed --noconfirm "${packages[@]}" || { say "Installing host packages failed. Close this window and check the error above."; pause; exit 1; }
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

# Group membership only applies to new logins; check both the account database
# and the groups this shell actually carries.
if ! id -nG "$USER" | tr ' ' '\n' | grep -qx incus-admin; then
  say "Adding $USER to the incus-admin group…"
  if sudo usermod -aG incus-admin "$USER"; then
    ok "Added $USER to incus-admin"
  fi
  NEED_RELOGIN=1
else
  NEED_RELOGIN=0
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

if [ "${NEED_RELOGIN:-0}" = "1" ]; then
  say "Almost there — log out of Omarchy and log back in once so the incus-admin group takes effect."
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
