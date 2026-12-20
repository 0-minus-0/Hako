#!/bin/bash
# Regenerate the raster icons from the SVG sources.
# Requires: rsvg-convert (librsvg), magick (imagemagick).
#
# Usage: scripts/make-icons.sh

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
assets="$(dirname "$here")/assets"

command -v rsvg-convert >/dev/null 2>&1 || { echo "make-icons: rsvg-convert (librsvg) not found" >&2; exit 1; }

rsvg-convert -w 512 -h 512 "$assets/logo.svg"  -o "$assets/logo.png"
rsvg-convert -w 256 -h 256 "$assets/logo.svg"  -o "$assets/icon.png"
rsvg-convert -w 512 -h 512 "$assets/badge.svg" -o "$assets/badge.png"
rsvg-convert -w 512 -h 512 "$assets/agents/empty.svg" -o "$assets/agents/empty.png"

echo "make-icons: wrote logo.png, icon.png, badge.png, agents/empty.png"
