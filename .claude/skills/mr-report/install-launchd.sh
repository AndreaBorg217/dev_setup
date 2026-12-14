#!/bin/bash
# Install the mr-report launchd agents so they load at every login.
# Re-run after editing either plist in this directory.
set -euo pipefail

SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENTS_DIR="$HOME/Library/LaunchAgents"
DOMAIN="gui/$(id -u)"

mkdir -p "$AGENTS_DIR"

# The directory and old symlinks were root-owned; launchd only loads user agents the user owns.
if [ "$(stat -f '%Su' "$AGENTS_DIR")" != "$USER" ]; then
	sudo chown "$USER" "$AGENTS_DIR"
fi

for label in com.andrea.mr-report com.andrea.mr-report-weekly; do
	target="$AGENTS_DIR/$label.plist"

	launchctl bootout "$DOMAIN/$label" 2>/dev/null || true
	rm -f "$target"
	cp "$SOURCE_DIR/$label.plist" "$target"
	chmod 644 "$target"

	launchctl bootstrap "$DOMAIN" "$target"
	launchctl enable "$DOMAIN/$label"
	echo "Loaded $label"
done
