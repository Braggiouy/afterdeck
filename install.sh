#!/bin/sh
# Installs or updates the Afterdeck agent on a Mac from the latest release, and starts it at login:
#
#   curl -fsSL https://raw.githubusercontent.com/Braggiouy/afterdeck/main/install.sh | sh
#
# Run it again to update. To remove it (your settings in ~/.afterdeck stay):
#
#   curl -fsSL https://raw.githubusercontent.com/Braggiouy/afterdeck/main/install.sh | sh -s -- --uninstall
#
# AFTERDECK_VERSION=v1.4.2 installs that release instead of the latest.
set -eu

REPO=Braggiouy/afterdeck
APP="$HOME/Library/Application Support/Afterdeck"
LOG="${AFTERDECK_HOME:-$HOME/.afterdeck}/agent.log"

fail() {
  printf 'Afterdeck: %s\n' "$*" >&2
  exit 1
}

[ "$(uname -s)" = Darwin ] || fail "the agent runs on a Mac."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null ||
  fail "it needs Python 3.9 or later. Run   xcode-select --install   then run this again."

if [ "${1:-}" = --uninstall ]; then
  [ -d "$APP" ] || fail "it isn't installed in $APP."
  (cd "$APP" && python3 -m agent --uninstall)
  rm -rf "$APP"
  echo "Removed Afterdeck. Your settings and layout stay in ${AFTERDECK_HOME:-~/.afterdeck}."
  exit 0
fi

tag="${AFTERDECK_VERSION:-}"
if [ -z "$tag" ]; then
  # The latest release's page is where this address redirects to: .../releases/tag/v1.4.2
  tag=$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest") ||
    fail "could not reach GitHub."
  tag=${tag##*/}
fi
case "$tag" in
  v[0-9]*) ;;
  *) fail "could not find the latest release." ;;
esac

echo "Installing Afterdeck $tag in $APP"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/release.tar.gz" "https://github.com/$REPO/archive/refs/tags/$tag.tar.gz" ||
  fail "could not download $tag."
tar -xzf "$tmp/release.tar.gz" -C "$tmp" || fail "could not unpack $tag."
new=$(echo "$tmp"/afterdeck-*)
[ -f "$new/agent/__main__.py" ] || fail "$tag doesn't look like an Afterdeck release."
# The installed copy is only replaced once the new one is ready, so a failed download never leaves it broken.
mkdir -p "$(dirname "$APP")"
rm -rf "$APP.old"
[ ! -d "$APP" ] || mv "$APP" "$APP.old"
mv "$new" "$APP"
rm -rf "$APP.old"

# Start it at login, then show the addresses it prints once it's listening.
before=0
[ -f "$LOG" ] && before=$(wc -c < "$LOG")
(cd "$APP" && python3 -m agent --install)
echo "Waiting for the agent to start..."
i=0
until tail -c +$((before + 1)) "$LOG" 2>/dev/null | grep -q 'Add to Home Screen'; do
  i=$((i + 1))
  if [ "$i" -gt 30 ]; then
    tail -n 20 "$LOG" 2>/dev/null
    fail "the agent didn't start. Its log is above, and in $LOG."
  fi
  sleep 1
done
echo
tail -c +$((before + 1)) "$LOG" | sed -n '/^Afterdeck agent/,/Add to Home Screen/p'
echo
echo "  It now starts at login. Run this installer again to update."
