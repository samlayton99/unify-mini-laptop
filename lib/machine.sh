# Shared loader for the two Macs. Never evaluate the private file as shell code.
UNIFY_DIR="${UNIFY_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)}"
SETUP_PRIVATE="$UNIFY_DIR/.private"
export PATH="$UNIFY_DIR/utilities:$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
# Match the interpreter selected by bootstrap, including a minimal launchd PATH.
UNIFY_PYTHON=python3
for interpreter in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if [ -x "$interpreter" ]; then UNIFY_PYTHON="$interpreter"; break; fi
done
HOME_DEVICE=mini
THIS_DEVICE='' PRIMARY_TARGET='' PEER_TARGET='' REMOTE_ROOT='' SCREEN_URI=''
LINK_OPTIONS=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no
  -o ClearAllForwardings=yes -o ConnectTimeout=8 -o ServerAliveInterval=10
  -o ServerAliveCountMax=2 -o LogLevel=ERROR)

setup_device() {
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || { echo 'Invalid device selector' >&2; return 2; }
}
setup_error() {
  echo 'Private settings missing or invalid. Run bootstrap.sh from the installed folder.' >&2
  return 2
}
setup_require() {
  local field
  for field in "$@"; do
    [ -n "${!field}" ] || { setup_error; return 2; }
  done
}
setup_resolve() {
  local target="$1"
  case "$target" in
    mini|laptop)
      [ "$target" != "$THIS_DEVICE" ] || { echo 'Already on that Mac.' >&2; return 2; }
      target="$PEER_TARGET" ;;
  esac
  setup_device "$target" || return 2
  printf '%s\n' "$target"
}
setup_ssh() {
  if [ "$1" = -t ]; then
    shift
    setup_device "$1" || return 2
    command ssh "${LINK_OPTIONS[@]}" -t "$@"
  else
    setup_device "$1" || return 2
    command ssh "${LINK_OPTIONS[@]}" "$@"
  fi
}
setup_load() {
  local line file="$SETUP_PRIVATE/machine.conf"
  [ -n "$UNIFY_DIR" ] && [ ! -L "$SETUP_PRIVATE" ] && [ -O "$SETUP_PRIVATE" ] &&
    [ -f "$file" ] && [ ! -L "$file" ] && [ -O "$file" ] || return 2
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      ''|'#'*) ;;
      THIS_DEVICE=*) THIS_DEVICE="${line#*=}" ;;
      PEER_TARGET=*) PEER_TARGET="${line#*=}" ;;
      REMOTE_ROOT=*) REMOTE_ROOT="${line#*=}" ;;
      SCREEN_URI=*) SCREEN_URI="${line#*=}" ;;
      *) return 2 ;;
    esac
  done < "$file" || return 2
  case "$THIS_DEVICE" in
    laptop) setup_device "$PEER_TARGET" || return 2; PRIMARY_TARGET="$PEER_TARGET" ;;
    mini) [ -z "$PEER_TARGET" ] || setup_device "$PEER_TARGET" || return 2 ;;
    *) return 2 ;;
  esac
  [[ -z "$REMOTE_ROOT" || "$REMOTE_ROOT" =~ ^/[A-Za-z0-9_./-]+$ ]] || return 2
  case "$SCREEN_URI" in *'@'*|*'?'*|*'#'*) return 2 ;; ''|vnc://?*) ;; *) return 2 ;; esac
}
setup_load || { setup_error; exit 2; }
