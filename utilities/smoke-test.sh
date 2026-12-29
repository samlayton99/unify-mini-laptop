#!/bin/bash
# Readiness check without creating sessions, transferring files or changing settings.
set -eu
U="$(cd "$(dirname "$0")" && pwd -P)"
source "$U/../lib/machine.sh"
for file in "$U"/*; do
  case "$file" in */agent-bridge) continue ;; esac
  bash -n "$file"
done
if ! command -v "$UNIFY_PYTHON" >/dev/null; then
  echo 'Python 3 is required.' >&2; exit 1
fi
echo 'Local commands are installed.'
"$U/fleet"
if ! "$U/fleet" --json 2>/dev/null | "$UNIFY_PYTHON" -IB -c '
import json, sys
try:
    data = json.load(sys.stdin)
    if not data["ready"] or not data["session_available"]:
        raise ValueError
    print("Terminal sessions available.")
    print("Schedules available." if data["scheduled_jobs_available"] else
          "Log in on the mini before scheduling.")
except (ValueError, KeyError, TypeError):
    sys.exit("Check the mini installation, tmux and private access.")
'; then exit 1; fi
"$U/home" ls >/dev/null 2>&1
echo 'Ready. Start with home or runon status.'
