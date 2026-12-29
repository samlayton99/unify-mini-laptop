#!/bin/bash
# Install the current checkout for one Mac. Never replace existing dotfiles.
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
REPO="$(cd "$(dirname "$0")" && pwd -P)"
STATE="$REPO/.private"
BASE="$HOME/.local/share/unify-mini-laptop"
CURRENT="$BASE/current"
role="${1:-}"
fail() { echo "$1" >&2; exit 1; }
ask() { local a; read -r -p "$1 [y/N] " a || return 1; [[ "$a" = y || "$a" = Y ]]; }
private_dir() {
  [ ! -L "$1" ] || fail 'Refusing a linked setup directory.'
  mkdir -p "$1"
  [ -O "$1" ] || fail 'This directory belongs to another account.'
  chmod 700 "$1"
}
if [ -z "$role" ]; then
  echo "Choose this Mac's role. Start with the mini."
  read -r -p "Type mini or laptop: " role
fi
case "$role" in mini|laptop) ;; *) fail 'Use ./bootstrap.sh mini or ./bootstrap.sh laptop.' ;; esac
[ "$#" -le 1 ] || fail 'Enter connection details privately when prompted.'
[ "$EUID" -ne 0 ] || fail 'Run setup as your normal login account.'
case "$REPO/" in
  "$HOME"/Desktop/*|"$HOME"/Documents/*|"$HOME"/Library/Mobile\ Documents/*|"$HOME"/Library/CloudStorage/*)
    fail 'Move this checkout outside cloud folders before pairing.' ;;
esac
if ! python3 -IB -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  fail 'Install Python 3.9 or newer, reopen Terminal, and retry. See README.md.'
fi
if [ "$role" = mini ] && ! command -v tmux >/dev/null; then
  if command -v brew >/dev/null && ask 'Install tmux with Homebrew so jobs can keep running?'; then
    brew install tmux
  else fail 'Install tmux on the mini, then run setup again.'; fi
fi
if [ -d "$REPO/.git" ]; then
  git -C "$REPO" check-ignore -q .private/ || fail 'Private directory must be ignored.'
  tracked="$(git -C "$REPO" ls-files -- .private)"
  [ -z "$tracked" ] || fail 'Private state is tracked. Resolve this before pairing.'
fi
private_dir "$BASE"
if [ -L "$CURRENT" ]; then
  [ "$(readlink "$CURRENT")" = "$REPO" ] || fail 'A different checkout is already active. See the recovery guide.'
elif [ -e "$CURRENT" ]; then
  fail 'An existing folder occupies the launcher location.'
fi
private_dir "$STATE"
private_dir "$STATE/preferences"
conf="$STATE/machine.conf"
[ ! -L "$conf" ] || fail 'Configuration cannot be a link.'
if [ -e "$conf" ]; then
  [ -O "$conf" ] && [ -f "$conf" ] || fail 'Cannot safely use existing configuration.'
  chmod 600 "$conf"
  source "$REPO/lib/machine.sh"
  [ "$THIS_DEVICE" = "$role" ] || fail 'Existing machine role differs. No change made.'
  echo 'Kept your private settings.'
else
  peer=""
  if [ "$role" = laptop ]; then
    echo 'Use the connection already verified by you or your administrator.'
    read -r -p 'Private connection name for the mini: ' peer
    [ -n "$peer" ] || fail 'Read docs/private-configuration.md before pairing.'
  elif [ -t 0 ]; then
    read -r -p 'Optional return connection to the laptop (Enter to skip): ' peer
  fi
  if [ -n "$peer" ]; then
    [[ "$peer" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || fail 'Use a plain local alias only.'
    ssh -o StrictHostKeyChecking=yes -o BatchMode=yes -o ForwardAgent=no -o ClearAllForwardings=yes \
      -o ConnectTimeout=8 "$peer" true >/dev/null 2>&1 ||
      fail 'No verified connection. See docs/private-configuration.md. No keys were changed.'
  fi
  (set -C; printf 'THIS_DEVICE=%s\nPEER_TARGET=%s\nREMOTE_ROOT=\nSCREEN_URI=\n' "$role" "$peer" > "$conf")
fi
[ -L "$CURRENT" ] || ln -s "$REPO" "$CURRENT"
# Keep the shared shell fragment local. Only a deliberate setup run refreshes it.
zsh -nf "$REPO/settings/shared.zsh"
fragment="$(mktemp "$STATE/.path.XXXXXX")"
cp "$REPO/settings/shared.zsh" "$fragment"
mv -f "$fragment" "$STATE/shared.zsh"
line='[ ! -f "$HOME/.local/share/unify-mini-laptop/current/.private/shared.zsh" ] || source "$HOME/.local/share/unify-mini-laptop/current/.private/shared.zsh"'
if [ -t 0 ] && ! grep -qF "$line" "$HOME/.zshrc" 2>/dev/null &&
   ask 'Make the commands available in new Terminal windows?'; then
  [ ! -L "$HOME/.zshrc" ] || fail 'Linked shell profile preserved. Use the menu or utilities directly.'
  if [ -f "$HOME/.zshrc" ]; then
    backup="$(mktemp "$STATE/profile.XXXXXX")"
    cp "$HOME/.zshrc" "$backup"
  fi
  printf '\n%s\n' "$line" >> "$HOME/.zshrc"
fi
if [ "$role" = laptop ] && [ -t 0 ] &&
   ask 'Sync only the dedicated preferences folder every 15 minutes?'; then
  "$REPO/utilities/setup-update" --enable
fi
echo 'Installed. Use Unify.command at any time. See docs/guide.html for a local guide.'
exec "$REPO/utilities/smoke-test.sh"
