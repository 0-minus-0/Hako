#!/bin/bash
# Copy the plugin from this repo into the Omarchy plugins directory and reload
# the shell. Intended for development: the repo is the canonical source.
#
# Usage: scripts/install-local.sh

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(dirname "$here")"
dest="${HOME}/.config/omarchy/plugins/io.github.0-minus-0.hako"

fail() { echo "install-local: $*" >&2; exit 1; }

[[ -f "$repo/manifest.json" ]] || fail "manifest.json not found in $repo"

mkdir -p "$dest/lib" "$dest/assets/agents" "$dest/profile" "$dest/scripts"
for f in manifest.json App.qml BarWidget.qml hako.py; do
  cp -f "$repo/$f" "$dest/$f"
done
rm -rf "$dest/hako_core" "$dest/ui"
cp -R "$repo/hako_core" "$dest/hako_core"
cp -R "$repo/ui" "$dest/ui"
cp -f "$repo/lib/rpc.js" "$dest/lib/"
cp -f "$repo"/assets/*.png "$repo"/assets/*.svg "$dest/assets/"
cp -f "$repo"/assets/agents/*.png "$repo"/assets/agents/*.svg "$dest/assets/agents/"
cp -f "$repo"/profile/hako-agent.yaml "$dest/profile/"
cp -f "$repo"/scripts/host-prepare.sh "$dest/scripts/"

rm -rf "$dest/__pycache__" "$dest/hako_core/__pycache__"

if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin validate "$dest"
  omarchy restart shell
  echo "install-local: Hako copied to $dest and shell restarted."
else
  echo "install-local: Hako copied to $dest (omarchy CLI not found; restart the shell manually)." >&2
fi
