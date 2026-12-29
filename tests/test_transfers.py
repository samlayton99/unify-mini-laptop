"""Local-only tests of both directions. No real devices or account settings."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
RSYNC = shutil.which("rsync")
KEY = "-----BEGIN " + "PRIVATE KEY-----"


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.peer = self.home / "peer"
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for root in (self.home, self.peer):
            (root / "Downloads").mkdir(parents=True)
        self.repo = self.home / "mock install"
        for path in ("utilities/send", "utilities/clip", "lib/machine.sh"):
            target = self.repo / path
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(SOURCE / path, target)
        self.config = self.repo / ".private" / "machine.conf"
        self.config.parent.mkdir(mode=0o700)
        self.config.write_text("THIS_DEVICE=laptop\nPEER_TARGET=fixture\n")
        self.config.chmod(0o600)
        self.env = {"HOME": str(self.home), "PEER": str(self.peer),
                    "UNIFY_DIR": str(self.repo), "RSYNC": RSYNC or "/usr/bin/false",
                    "PATH": str(self.bin) + ":" + os.environ["PATH"]}
        # The native rsync speaks over pipes to another local process.
        self.stub("ssh", '''cd "$PEER"
while [ "$1" = -o ]; do shift 2; done
[ "$1" = fixture ]; shift
if [ "$1" = rsync ]; then shift; exec "$RSYNC" "$@"; fi
exec "${SHELL_FOR_TEST:-bash}" -c "$*"''')
        self.stub("rsync", '''[ "$3" = -e ]
[ "${4#ssh }" != "$4" ]
exec "$RSYNC" "$1" "$2" -e "$HOME/bin/ssh ${4#ssh }" "${@:5}"''')
        self.stub("scp", "exit 1")
        self.stub("osascript", "exit 1")
        self.stub("pbpaste", 'cat "$HOME/clipboard"')
        self.stub("pbcopy", 'cat > "$PEER/clipboard"')

    def stub(self, name, body):
        p = self.bin / name
        p.write_text('#!/bin/bash\nset -e\ntouch "$HOME/attempt"\n' + body + '\n')
        p.chmod(0o700)

    def tool(self, *args):
        return subprocess.run(["bash", str(self.repo / "utilities" / args[0]), *args[1:]],
                              env=self.env, cwd=self.home, capture_output=True,
                              text=True, timeout=15)

    @unittest.skipUnless(RSYNC, "requires local rsync")
    def test_send_and_receive_literal_names_without_overwriting(self):
        src = self.home / "-a:b c"
        src.write_text("first")
        result = self.tool("send", src.name, "fixture")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("fixture", result.stdout)
        name = "today's notes $(touch unexpected)"
        (self.peer / "Downloads" / name).write_text("second")
        result = self.tool("send", "--from", "fixture", src.name, name)
        self.assertEqual(result.returncode, 0, result.stderr)
        for root in (self.home, self.peer):
            self.assertFalse((root / "unexpected").exists())
        self.assertEqual((self.home / "Downloads" / name).read_text(), "second")
        src.write_text("replacement")
        self.assertNotEqual(self.tool("send", src.name).returncode, 0)
        self.assertEqual((self.peer / "Downloads" / src.name).read_text(), "first")
        (self.peer / "Downloads" / src.name).write_text("changed")
        self.assertNotEqual(self.tool("send", "--from", "fixture", src.name).returncode, 0)
        self.assertEqual((self.home / "Downloads" / src.name).read_text(), "first")

    @unittest.skipUnless(RSYNC, "requires local rsync")
    def test_defaults_and_roles(self):
        self.env["SHELL_FOR_TEST"] = shutil.which("zsh") or "bash"
        (self.home / "a").write_text("A")
        (self.home / "b").mkdir()
        (self.home / "b/note").write_text("B")
        (self.home / "c").write_text("C")
        for args in [("a",), ("b/", "c", "mini"), ("--get", "a", "b", "c")]:
            result = self.tool("send", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
        for item in ("a", "b/note", "c"):
            self.assertEqual((self.home / "Downloads" / item).read_bytes(), (self.home / item).read_bytes())

    def test_last_file_never_becomes_an_unintended_device(self):
        for name in ("report", "other"):
            (self.home / name).write_text(name)
        result = self.tool("send", "report", "other")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("report", "other"):
            self.assertEqual((self.peer / "Downloads" / name).read_text(), name)

    def test_bad_inputs_never_reach_transport(self):
        for command in [("send", "--from", "fixture", "../outside"),
                        ("send", "--from", "-option", "report"), ("send", "--get", "."),
                        ("send", "--get", "/outside"), ("send", "same", "same", "fixture"),
                        ("clip", "-option"), ("clip", "laptop"), ("clip", "two", "args")]:
            with self.subTest(command=command):
                self.assertNotEqual(self.tool(*command).returncode, 0)
                self.assertFalse((self.home / "attempt").exists())

    def test_reject_private_files_and_links_in_both_directions(self):
        for root in (self.home, self.peer / "Downloads"):
            (root / "notes.txt").write_text(KEY)
            (root / "project").mkdir()
            (root / "project/.env").write_text("private")
            (root / "link").symlink_to(root / "notes.txt")
            (root / "credentials.json").write_text("{}")
        for item in ("notes.txt", "project", "link", "credentials.json"):
            self.assertNotEqual(self.tool("send", item).returncode, 0)
            self.assertFalse((self.home / "attempt").exists())
        for item in ("notes.txt", "project", "link", "credentials.json"):
            self.assertNotEqual(self.tool("send", "--get", item).returncode, 0)
        self.assertFalse(any((self.home / "Downloads").iterdir()))

    def test_clipboard(self):
        text = "today's notes $(touch unexpected)\n"
        for args in [(), ("mini",), ("fixture",)]:
            (self.home / "clipboard").write_text(text)
            result = self.tool("clip", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("fixture", result.stdout)
            self.assertEqual((self.peer / "clipboard").read_text(), text)
        for bad in ("", KEY):
            (self.home / "clipboard").write_text(bad)
            self.assertNotEqual(self.tool("clip").returncode, 0)
            self.assertEqual((self.peer / "clipboard").read_text(), text)

    def test_reverse_clip_image_with_mock_pasteboards(self):
        self.config.write_text("THIS_DEVICE=mini\nPEER_TARGET=fixture\n")
        self.env["SHELL_FOR_TEST"] = shutil.which("zsh") or "bash"
        self.stub("osascript", r'''if [ "$#" = 5 ]; then
  cat "$5" > "$PEER/clipboard"
else
  file="${4#*d.writeToFileAtomically(\"}"
  file="${file%%\"*}"
  [[ "$file" = /tmp/clip-out.* ]]
  printf 'image\0bytes' > "$file"
fi''')
        result = self.tool("clip")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("image", result.stdout)
        self.assertEqual((self.peer / "clipboard").read_bytes(), b"image\0bytes")

    def test_unconfigured_reverse_peer(self):
        self.config.write_text("THIS_DEVICE=mini\nPEER_TARGET=\n")
        for args in [("clip",), ("send", "--get", "report")]:
            self.assertNotEqual(self.tool(*args).returncode, 0)
            self.assertFalse((self.home / "attempt").exists())
