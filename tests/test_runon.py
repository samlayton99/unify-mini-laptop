"""Two local fixtures. No live scheduler, login shell, or remote connections."""
import fcntl
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid

SOURCE = Path(__file__).resolve().parents[1]


class RunonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.install = self.home / ".local/share/unify-mini-laptop/current"
        for folder in ("lib", "utilities", ".private"):
            (self.install / folder).mkdir(parents=True)
        for name in ("utilities/runon", "lib/schedule.py", "lib/machine.sh"):
            shutil.copy(SOURCE / name, self.install / name)
        self.conf = self.install / ".private/machine.conf"
        self.conf.write_text("THIS_DEVICE=mini\n")
        self.conf.chmod(0o600)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.env = dict(HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}")
        self.stub("ssh", 'touch "$HOME/transport"; exec bash -c "${!#}"')
        self.stub("tmux", '''
case "$1" in
  new-window) bash -c "${!#}" ;;
  list-windows) cat "$HOME/windows" ;;
esac''')
        self.stub("sleep", "exit 0")
        self.stub("taskpolicy", 'shift; exec "$@"')
        self.stub("launchctl", '[ "$1" = bootstrap ]; touch "$HOME/loaded"')

    def stub(self, name, script):
        f = self.bin / name
        f.write_text("#!/bin/bash\nset -e\n" + script + "\n")
        f.chmod(0o700)

    def call(self, *args, fail=False):
        res = subprocess.run([self.install / "utilities/runon", *args], cwd=self.home,
                             text=True, capture_output=True, timeout=8, env=self.env)
        self.assertEqual(res.returncode != 0, fail, res.stderr)
        return res.stdout

    def test_one_off_and_legacy_device(self):
        for prefix in ([], ["fixture"]):
            text = "test $(touch unexpected)"
            ident = self.call(*prefix, "--", "printf", "%s", text).split()[1]
            self.assertIn(text, self.call(*prefix, "logs", ident))
            self.assertFalse((self.home / "unexpected").exists())
            self.assertEqual((self.home / ".runon" / (ident + ".sh")).stat().st_mode & 0o777, 0o600)

    def test_laptop_defaults_and_trigger(self):
        self.conf.write_text("THIS_DEVICE=laptop\nPEER_TARGET=fixture\n")
        self.call("trigger", "example", "extra", fail=True)
        self.call("tail", "$(date)", fail=True)
        self.assertFalse((self.home / "transport").exists())
        self.call("--", "echo demo")
        self.assertTrue((self.home / "transport").exists())
        self.call("deploy", "example", "--allow-mcp", "--", "echo", "$(touch unexpected)")
        self.call("deploy", "example", "--", "false", fail=True)
        trigger = json.loads(self.call("trigger", "example"))
        ident = trigger["id"]
        self.assertIn("$(touch unexpected)", self.call("logs", ident))
        data = self.call("list", "--json")
        self.assertNotIn("unexpected", data)
        self.assertEqual(json.loads(data)["jobs"][0]["status"], "succeeded")
        self.call("pause", "example")
        self.call("trigger", "example", fail=True)
        self.call("resume", "example")
        self.call("start", "example")
        self.assertFalse((self.home / "unexpected").exists())

    def test_execution_lock_survives_missing_window(self):
        self.call("deploy", "report", "--allow-mcp", "--", "/bin/echo", "OK")
        saved = self.home / ".runon/saved"
        path = saved / "report.json"
        job = json.loads(path.read_text())
        job["last_id"] = "j123"
        path.write_text(json.dumps(job))
        with (saved / "report.active").open("w") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            self.call("trigger", "report", fail=True)
            self.assertEqual(json.loads(self.call("list", "--json"))["jobs"][0]["status"], "running")
        self.assertEqual(json.loads(self.call("list", "--json"))["jobs"][0]["status"], "interrupted")

    def test_launch_agent_invokes_runon(self):
        self.call("deploy", "daily", "--daily", "07:05", "--", "echo", "daily fixture")
        self.assertTrue((self.home / "loaded").exists())
        plist = next((self.home / "Library/LaunchAgents").glob("*.plist"))
        spec = plistlib.loads(plist.read_bytes())
        self.assertEqual(spec["StartCalendarInterval"], {"Hour": 7, "Minute": 5})
        self.assertEqual(spec["ProgramArguments"][1:], ["_tick", "daily"])
        self.call("trigger", "daily", fail=True)
        self.call("pause", "daily")
        self.call("_tick", "daily")
        self.assertFalse((self.home / ".runon/logs").exists())
        self.call("resume", "daily")
        self.call("_tick", "daily")
        self.assertTrue((self.home / ".runon/logs").is_dir())
        self.call("deploy", "other", "--every", "10", "--", "false")
        other = plist.parent / "local.unify.runon.other.plist"
        self.assertEqual(plistlib.loads(other.read_bytes())["StartInterval"], 600)

    def test_reject_bad_inputs(self):
        for args in [("bad", "--every", "0"), ("bad", "--daily", "24:00"),
                     ("bad", "--every", "5", "--daily", "12:00"), ("../x",)]:
            self.call("deploy", *args, "--", "echo", fail=True)
        self.call("deploy", "test", "--", "echo", "--api-key", fail=True)
        self.assertEqual(json.loads(self.call("list", "--json")), {"jobs": []})

    @unittest.skipUnless(os.getenv("UNIFY_TEST_TMUX") and shutil.which("tmux"),
                         "set UNIFY_TEST_TMUX=1 for a private tmux server")
    def test_isolated_tmux(self):
        server = [shutil.which("tmux"), "-L", "runon-" + uuid.uuid4().hex, "-f", "/dev/null"]
        self.env["SHELL"] = "/bin/bash"
        self.stub("tmux", 'exec ' + " ".join(server) + ' "$@"')
        self.addCleanup(subprocess.run, server + ["kill-server"], env=self.env, capture_output=True)
        self.call("deploy", "example", "--", "/bin/echo", "hello fixture")
        ident = self.call("start", "example").split()[1].rstrip(".")
        for _ in range(50):
            if (self.home / ".runon" / (ident + ".exit")).exists():
                break
            time.sleep(0.1)
        self.assertIn("hello fixture", self.call("logs", ident))
        self.assertEqual(json.loads(self.call("list", "--json"))["jobs"][0]["status"], "succeeded")
