import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "HOME": tmp.name}
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "example@local")
        self.script = self.repo / "lib/check_public.py"
        self.script.parent.mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / "lib/check_public.py", self.script)
        self.file = self.repo / "demo"
        self.file.write_text("safe")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.bad = "ghp_" + "Q" * 35

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env,
                              check=True, capture_output=True).stdout.strip()

    def scan(self, *args, fail=False, input=None):
        cmd = ["python3", "-B", str(self.script), *args]
        result = subprocess.run(cmd, cwd=self.repo, env=self.env, input=input, capture_output=True)
        self.assertNotIn(self.bad.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode != 0, fail)

    def test_history_includes_deleted_secrets(self):
        self.scan("--history")
        self.file.write_text(self.bad)
        self.git("commit", "-qam", "sensitive")
        self.file.write_text("safe")
        self.git("commit", "-qam", "restored")
        self.scan("--index")
        self.scan("--history", fail=True)

    def test_tag_annotation_and_names(self):
        self.git("tag", "-a", "example", "-m", self.bad)
        self.scan("--history", fail=True)

    def test_nonbranch_refs(self):
        self.git("update-ref", "refs/review/" + self.bad, "HEAD")
        self.scan("--history", fail=True)

    def test_tag_points_to_unrelated_blob(self):
        self.file.write_text(self.bad)
        blob = self.git("hash-object", "-w", "demo")
        self.git("tag", "example", blob)
        self.scan("--history", fail=True)

    def test_reused_blob_under_private_path(self):
        private = self.repo / ".private"
        private.mkdir()
        (private / "other").write_bytes(self.file.read_bytes())
        self.git("add", ".private")
        self.git("commit", "-qm", "new directory")
        self.scan("--history", fail=True)

    def test_unreferenced_outgoing_commit_and_destination(self):
        root = self.git("rev-parse", "HEAD")
        oid = self.git("commit-tree", "HEAD^{tree}", "-m", self.bad)
        def row(tip, ref):
            return b"HEAD " + tip + b" refs/heads/" + ref + b" " + b"0" * 40 + b"\n"
        self.scan("--pre-push", input=row(root, b"main"))
        self.scan("--pre-push", input=row(oid, b"main"), fail=True)
        self.scan("--pre-push", input=row(root, self.bad.encode()), fail=True)
        self.scan("--pre-push", input=b"", fail=True)

    def test_install_is_idempotent_and_uses_the_index(self):
        self.scan("--install")
        self.scan("--install")
        hooks = self.repo / ".git/hooks"
        self.assertTrue(os.access(hooks / "pre-push", os.X_OK))
        self.file.write_text(self.bad)
        self.git("add", "demo")
        self.file.write_text("safe")
        result = subprocess.run([str(hooks / "pre-commit")], cwd=self.repo, env=self.env,
                                capture_output=True)
        self.assertNotIn(self.bad.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode, 1)

    def test_install_preserves_existing_hooks(self):
        hook = self.repo / ".git/hooks/pre-push"
        hook.write_text("existing")
        self.scan("--install", fail=True)
        self.assertEqual(hook.read_text(), "existing")
        self.assertFalse((hook.parent / "pre-commit").exists())

    def test_custom_hook_path_refused(self):
        self.git("config", "core.hooksPath", "custom")
        self.scan("--install", fail=True)
        self.assertFalse((self.repo / ".git/hooks/pre-push").exists())

    def test_binary_and_connection_fields(self):
        for content in [b"\xff", b"PRIMARY_TARGET=" + b"fixture", b"ssh " + b"-o BatchMode=yes fixture"]:
            with self.subTest(length=len(content)):
                self.file.write_bytes(content)
                self.scan(fail=True)

    def test_public_key_text_in_each_surface(self):
        for text in ("-----BEGIN " + "PUBLIC KEY-----", "---- BEGIN " + "SSH2 PUBLIC KEY ----"):
            self.file.write_text(text)
            self.scan(fail=True)
            self.git("add", "demo")
            self.scan("--index", fail=True)
            self.git("commit", "-qm", "fixture")
            self.scan("--history", fail=True)

    def test_commit_identity_is_checked(self):
        self.git("config", "user.email", self.bad + "@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "ordinary")
        self.scan("--history", fail=True)
