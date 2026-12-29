#!/bin/bash
# Finder entry point. Uses the same commands available to local agents.
set -u
cd "$(dirname "$0")" || exit 1
if [ ! -f .private/machine.conf ]; then ./bootstrap.sh || exit 1; fi
source lib/machine.sh
menu() {
  osascript - "$@" <<'APPLESCRIPT'
on run itemsList
    set picked to choose from list itemsList with title "Unify" with prompt "What would you like to do?" OK button name "Open" cancel button name "Done"
    if picked is false then return "Done"
    return item 1 of picked
end run
APPLESCRIPT
}
while true; do
  choices=("Check both Macs" "Open terminal" "Agent jobs" "Start a saved job" "Preferences folder" "Quick guide")
  if [ "$THIS_DEVICE" = laptop ]; then
    choices+=("Screen Sharing" "Sync settings now" "Receive a file")
  fi
  if [ -n "$PEER_TARGET" ]; then choices+=("Send a file" "Copy clipboard"); fi
  selected="$(menu "${choices[@]}")" || exit 1
  case "$selected" in
    "Check both Macs") smoke-test.sh ;;
    "Open terminal") home ;;
    "Screen Sharing") screen-home ;;
    "Send a file")
      file="$(osascript -e 'POSIX path of (choose file with prompt "Send this file to Downloads on the other Mac")')" && send "$file" ;;
    "Receive a file")
      read -r -p 'Item name in Downloads on the mini: ' file && send --get "$file" ;;
    "Copy clipboard") clip ;;
    "Agent jobs") runon status; runon list ;;
    "Start a saved job") runon list; read -r -p 'Job name: ' name && runon start "$name" ;;
    "Preferences folder") setup-update --folder ;;
    "Sync settings now") setup-update ;;
    "Quick guide") open docs/guide.html ;;
    *) exit 0 ;;
  esac
  read -r -p 'Press Enter for the menu. ' _ || exit 0
done
