#!/bin/bash
# Keep only one timer, on the laptop. Generate the per-user paths locally.
set -euo pipefail
umask 077
source "$(dirname "$0")/../lib/machine.sh"
[ "$THIS_DEVICE" = laptop ] || { echo "Run setup-update on your laptop." >&2; exit 2; }
exec "$UNIFY_PYTHON" -IB - "${1:---enable}" <<'PY'
import os, plistlib, subprocess, sys
from pathlib import Path

if sys.platform != "darwin":
    sys.exit("Settings automation requires macOS.")
label = "local.unify-mini-laptop.settings"
home = Path.home()
folder = home / "Library/LaunchAgents"
folder.mkdir(mode=0o700, parents=True, exist_ok=True)
plist = folder / (label + ".plist")
program = home / ".local/share/unify-mini-laptop/current/utilities/setup-update"
spec = plistlib.dumps({"Label": label, "ProgramArguments": [str(program)],
                        "StartInterval": 900, "RunAtLoad": True})
domain = f"gui/{os.getuid()}"
target = f"{domain}/{label}"

def ctl(*args):
    return subprocess.run(["/bin/launchctl", *args], capture_output=True, timeout=15).returncode == 0

if plist.is_symlink() or (plist.exists() and plist.read_bytes() != spec):
    sys.exit("An existing timer differs. Refusing to replace it.")
loaded = ctl("print", target)
if loaded and not plist.exists():
    sys.exit("This timer name is already in use.")
if sys.argv[1] == "--enable":
    if not plist.exists():
        with plist.open("xb") as out:
            out.write(spec)
    if not loaded and not ctl("bootstrap", domain, str(plist)):
        sys.exit("Could not load the timer. Log in locally and try again.")
    print("Settings will sync at login and every 15 minutes while the laptop is awake.")
elif sys.argv[1] == "--disable":
    if loaded and not ctl("bootout", target):
        sys.exit("Cannot stop the timer.")
    plist.unlink(missing_ok=True)
    print("Timer disabled. Both copies of your settings are intact.")
else:
    sys.exit("Choose --enable or --disable.")
PY
