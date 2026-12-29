"""The real scripts in two disposable homes. Nothing here opens a network socket."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class MacPair(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.mini = self.root / "mini"
        self.laptop = self.root / "laptop"
        for home in (self.mini, self.laptop):
            project = home / "Unify folder"
            project.mkdir(parents=True)
            for folder in ["lib", "utilities", "settings"]:
                shutil.copytree(SOURCE / folder, project / folder)
            shutil.copy2(SOURCE / "bootstrap.sh", project)
            (home / ".zshrc").write_text("preserve\n")
        self.stub("tmux", "exit 0")
        self.stub("launchctl", "exit 0")
        self.stub("ssh", '''
while [ "$1" = -o ]; do shift 2; done
[ "$1" != -T ] || shift
[ "$1" = fixture ]; shift
cd "$PEER"
export HOME="$PEER"
exec bash -c "$*"
''')
        self.call(self.mini, "bootstrap.sh", "mini")
        self.call(self.laptop, "bootstrap.sh", "laptop", data="fixture\n")
        self.left = self.laptop / "Unify folder/.private/preferences"
        self.right = self.mini / "Unify folder/.private/preferences"

    def stub(self, name, code):
        path = self.bin / name
        path.write_text("#!/bin/bash\nset -eu\n" + code + "\n")
        path.chmod(0o700)

    def call(self, home, *args, fail=False, data=""):
        env = dict(HOME=str(home), PEER=str(self.mini),
                   PATH=str(self.bin) + ":" + os.environ["PATH"])
        command, *rest = args
        run = subprocess.run([str(home / "Unify folder" / command), *rest],
                             cwd=home, text=True, capture_output=True, input=data,
                             timeout=15, env=env)
        self.assertEqual(bool(run.returncode), fail, run.stdout + run.stderr)
        return run.stdout

    def sync(self, **kwargs):
        return self.call(self.laptop, "utilities/setup-update", **kwargs)

    def test_installed_and_idempotent(self):
        for role in (self.mini, self.laptop):
            self.call(role, "bootstrap.sh", role.name)
            self.assertEqual((role / ".zshrc").read_text(), "preserve\n")
            self.assertEqual((role / ".local/share/unify-mini-laptop/current").resolve(), role / "Unify folder")
            cfg = role / "Unify folder/.private/machine.conf"
            self.assertEqual(cfg.stat().st_mode & 0o777, 0o600)
        self.assertTrue(json.loads(self.call(self.laptop, "utilities/fleet", "--json"))["session_available"])
        self.call(self.laptop, "bootstrap.sh", "mini", fail=True)
        self.call(self.laptop, "utilities/home", "kill", "main", fail=True)
        self.call(self.laptop, "utilities/home", "bad;name", fail=True)

    def test_settings_roundtrip_conflicts_and_retention(self):
        a, b = self.left / "style.md", self.right / "style.md"
        a.write_text("neutral")
        self.sync()
        self.assertEqual(b.read_text(), "neutral")
        b.write_text("brief")
        self.sync()
        self.assertEqual(a.read_text(), "brief")
        self.assertIn("neutral", [p.read_text() for p in (self.left.parent / "backups").iterdir()])
        a.write_text("version one")
        b.write_text("version two")
        self.sync(fail=True)
        self.assertEqual((a.read_text(), b.read_text()), ("version one", "version two"))
        a.unlink()
        self.sync()
        self.assertEqual(a.read_text(), "version two")
        self.assertTrue((self.left.parent / "sync.status").read_text().startswith("ok "))

    def test_sync_scope_and_credentials(self):
        (self.left / "notes.txt").write_text("password=" + "placeholder")
        self.sync(fail=True)
        self.assertFalse((self.right / "notes.txt").exists())
        (self.left / "notes.txt").write_text("safe text")
        (self.left / "bad.sh").write_text("exit 1")
        (self.left / "link.md").symlink_to(self.left / "notes.txt")
        (self.left / "credentials.txt").write_text("unshared")
        self.sync()
        self.assertEqual([p.name for p in self.right.iterdir()], ["notes.txt"])

    def test_existing_target_preserved_on_first_conflict(self):
        (self.left / "a.txt").write_text("left")
        (self.right / "a.txt").write_text("right")
        (self.right / "b.txt").write_text("later")
        self.sync(fail=True)
        self.assertFalse((self.left / "b.txt").exists())
        self.assertEqual((self.right / "a.txt").read_text(), "right")

    def test_config_is_never_executed(self):
        config = self.left.parent / "machine.conf"
        config.write_text('THIS_DEVICE=laptop\nPEER_TARGET=$(touch PROBE)\n')
        self.sync(fail=True)
        self.assertFalse((self.laptop / "PROBE").exists())
