#!/bin/bash
# Hako host prepare — gets Incus ready on this PC.
# Opened from Hako's setup screen in a floating terminal.

set -uo pipefail

say() { printf '\n\033[1;36m▣ Hako\033[0m  %s\n' "$*"; }
ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
run() { printf '  \033[2m→ %s\033[0m\n' "$*"; "$@"; }

say "Getting this PC ready for boxed AI agents…"

if ! command -v incus >/dev/null 2>&1; then
  say "Incus is not installed yet — installing it now (it is the engine that runs the boxes)."
  run sudo pacman -Sy --needed --noconfirm incus || { say "Installing Incus failed. Close this window and check the error above."; read -r -p "Press Enter to close…" _; exit 1; }
  ok "Incus installed"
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

if [ "${NEED_RELOGIN:-0}" = "1" ] || ! incus info >/dev/null 2>&1; then
  if [ "${NEED_RELOGIN:-0}" = "1" ]; then
    say "Almost there — log out of Omarchy and log back in once so the incus-admin group takes effect."
    say "Then open Hako again (SUPER + SHIFT + K or the bar widget); the profile imports itself."
    read -r -p "Press Enter to close this window…" _
    exit 0
  fi
  if [ "$(id -u)" = "0" ]; then
    say "Initializing Incus with the minimal defaults…"
    incus admin init --minimal || true
  else
    say "Incus answered, but this user cannot reach the daemon yet. Try logging out and back in."
    read -r -p "Press Enter to close this window…" _
    exit 1
  fi
fi

if incus info >/dev/null 2>&1; then
  ok "Incus is ready"
  say "All set. Close this window — Hako imports its profile automatically the next time you open it."
else
  say "Incus still is not reachable. Log out and back in once, then reopen Hako."
fi

read -r -p "Press Enter to close this window…" _
