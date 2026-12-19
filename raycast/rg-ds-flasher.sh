#!/bin/bash

# Raycast Script Command for RG DS Flasher.
# Add this folder (raycast/ inside the repo) under Raycast Settings > Extensions > Script Commands.
#
# Required parameters:
# @raycast.schemaVersion 1
# @raycast.title RG DS Flasher
# @raycast.mode silent
#
# Optional parameters:
# @raycast.icon rg-ds-flasher.png
# @raycast.packageName RG DS
# @raycast.description Flash, repair, back up and load games onto the RG DS microSD card

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$HOME/Library/Logs/rgds-flasher.log"

# Raycast runs scripts with a minimal PATH, so look for uv where its installers put it.
UV="$(command -v uv 2>/dev/null)"
for candidate in "$HOME/.local/bin/uv" /opt/homebrew/bin/uv /usr/local/bin/uv; do
  [ -z "$UV" ] && [ -x "$candidate" ] && UV="$candidate"
done
if [ -z "$UV" ]; then
  echo "uv not found. Install it with: brew install uv"
  exit 1
fi

# Start in the background so Raycast closes straight away. The first launch also creates the
# environment (uv sync), which takes a few seconds. If the app is already running, this just
# reopens its window.
mkdir -p "$(dirname "$LOG")"
cd "$REPO" || exit 1
nohup "$UV" run --quiet --project "$REPO" rgds-flasher >>"$LOG" 2>&1 &
disown

echo "Opening RG DS Flasher"
