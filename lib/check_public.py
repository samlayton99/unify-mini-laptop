#!/usr/bin/env python3
"""Offline review of candidate content. Never echo paths, values or Git errors."""
import argparse
from collections import Counter
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PATH = re.compile(
    r"(?i)(?:^|/)(?:\.private|\.ssh|\.env(?:\..*)?|[^/]*\.local|known_hosts.*|"
    r"authorized_keys.*|id_(?:rsa|ed25519|dsa|ecdsa).*|[^/]+\.(?:key|p12|pfx|pem|pub|ppk|pass|log|p8|ovpn|jks|keystore|der|crt|cer|asc|patch|diff|bundle))$"
    r"|(?:^|/)(?:\.netrc.*|\.npmrc|\.git-credentials.*|\.envrc|\.ssh.*|ssh[d]?_config.*|private-key.*)$"
    r"|(?:\.local\..*|\.(?:keychain.*|pubkey|mobileprovision|jwk[s]?|p7[bc]|pkcs.*|tfvars|db|sqlite.*|plist|plist.xml|age|kdbx|zip|tgz|tar(?:\.gz)?))$"
    r"|(?:^|/)(?:machine\.conf|credentials\.json|secrets\.[^/]+)$"
    r"|(?:^|/)(?:ssh|\.private|\.work|\.ssh|reports|backups|preferences|jobs)/"
)
RULES = {
    "key material": r"-----BEGIN (?:[A-Z0-9 ]+ )?(?:(?:PRIVATE|PUBLIC) KEY(?: BLOCK)?|CERTIFICATE)-----|---- BEGIN SSH[2] PUBLIC KEY ----"
                    r"|(?:ssh-|ecdsa-|sk-ssh-)[\w@.-]+\s+AAAA|SHA256:[A-Za-z0-9+/]{40,}"
                    r"|AGE-SECRET-KEY-[A-Za-z0-9]+|PuTTY-User-Key-File-[0-9]+|\|1\|[\w+/=]{24,}\|",
    "token": r"\b(?:sk-|ctx7sk-|gh[pousr]_|github_pat_|glpat-|xox[bpars]-|AIza|AKIA|ASIA|"
             r"sk_live_|rk_live_|npm_|hf_|pypi-|tskey-|ya29\.|shpat_|dop_v1_)[a-z0-9_-]{12,}"
             r"|\beyJ[\w-]{8,}\.[\w-]+\.[\w-]+|\b(?:bearer|basic) [\w/+.-]{12,}",
    "credential field": r"""(?:pass(?:word|wd|phrase)|api[_-]?key|secret|token|authorization|"""
                        r"""access[_-]?key|private[_-]?key|cookie)["']?\s*[:=]\s*["']?[\w+./-]{5,}"""
                        r"|[a-z]+://[^\s/@]+@|[?&](?:sig|key|access_token|signature|auth)=",
    "connection": r"^\s*(?:Host|HostName|IdentityFile|Proxy(?:Jump|Command)|ForwardAgent|"
                  r"LocalForward|RemoteForward|IdentitiesOnly|UserKnownHostsFile)\s+\S+"
                  r"|remote\.ssh\.|\b(?:ssh|vnc)://[\w\[]|ssh-remote\+[\w.-]"
                  r"|\b[\w.-]+@[\w.-]+:|\b[\w.-]+\.ts\.net\b|\b\w+:/Users/"
                  r"|(?:^|[;&|`])\s*(?:ssh|mosh|scp)\s+(?:-(?:[opijlf]\s+)?\S+\s+)*"
                  r"""["']?(?:[\w.-]+@)?[a-z0-9][\w.-]*(?:\s|$|`|["'])"""
                  r"|^(?:PRIMARY_TARGET|REMOTE_ROOT|SCREEN_URI|PEER_TARGET)=[A-Za-z0-9/_-]"
                  r"|(?:~|\$HOME)/\.ssh/(?:id_[\w.-]+|authorized_keys|known_hosts)\b"
                  r"|(?:^|\s)(?:[\w.-]+@)?[\w.-]+:[\w~/.-]+\.git\b"
                  r"|^\s*(?:Match\s+(?:user|host)|HostKeyAlias|BindAddress|IdentityAgent|ProxyUseFdpass)\s+\S+",
    "address": r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"
               r"|\b(?:[a-f0-9]{1,4}:){3,7}:[a-f0-9]+\b",
    "identity": r"/Users/[\w.-]+|[\w+.-]+@[\w.-]+\.[a-z]{2,}\b",
}
PATTERNS = {name: re.compile(pattern, re.I | re.M) for name, pattern in RULES.items()}


def git(*args, stdin=None):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, input=stdin,
                          check=True, env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1",
                                           "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}).stdout


def candidates(index):
    if git("ls-files", "-u", "-z"):
        raise ValueError
    if index:
        for record in git("ls-files", "--stage", "-z").split(b"\0"):
            if not record:
                continue
            header, path = record.split(b"\t", 1)
            mode, oid, _ = header.split()
            if mode not in (b"100644", b"100755"):
                raise ValueError
            yield os.fsdecode(path), git("cat-file", "blob", oid.decode())
    else:
        for raw in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0"):
            if not raw:
                continue
            path = ROOT / os.fsdecode(raw)
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError
            if path.exists():
                yield os.fsdecode(raw), path.read_bytes()


def classify(name, data):
    flags = set()
    if PRIVATE_PATH.search(name):
        flags.add("private path")
    if b"\0" in data:
        flags.add("binary")
    try:
        text = name + "\n" + data.decode("utf-8")
    except UnicodeError:
        flags.add("binary")
        text = name
    flags.update(label for label, pattern in PATTERNS.items() if pattern.search(text))
    return flags


def history(push=False):
    """Scan reachable objects once. Walk each root tree to catch reused private paths."""
    if (git("rev-parse", "--is-shallow-repository").strip() != b"false" or
            (ROOT / ".git/info/grafts").exists()):
        raise ValueError
    tips = set()
    for row in git("for-each-ref", "--format=%(objectname) %(refname)").splitlines():
        oid, ref = row.split(b" ", 1)
        tips.add(oid)
        yield "ref", os.fsdecode(ref), b""
    if push:
        received = False
        for row in sys.stdin.buffer:
            local, oid, remote, _ = row.split()
            if not re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", oid) or not int(oid, 16):
                raise ValueError
            received = True
            tips.add(oid)
            yield "ref", os.fsdecode(local), b""
            yield "ref", os.fsdecode(remote), b""
        if not received:
            raise ValueError
    ids = git("rev-list", "--objects", "--no-object-names", "--all", "HEAD", "--stdin",
              stdin=b"\n".join(sorted(tips)) + b"\n")
    data = BytesIO(git("cat-file", "--batch", stdin=ids))
    roots = set(tips)
    trees = set()
    for expected in ids.splitlines():
        oid, kind, size = data.readline().split()
        content = data.read(int(size))
        if oid != expected or len(content) != int(size) or data.read(1) != b"\n":
            raise ValueError
        if kind == b"tree":
            trees.add(oid)
            continue
        if kind in (b"commit", b"tag"):
            roots.add(content.split(b"\n", 1)[0].split(b" ")[1])
        # A public author address is standard Git metadata. Keep scanning the
        # header for key / connection material and scan the entire message.
        if kind in (b"commit", b"tag"):
            header, _, message = content.partition(b"\n\n")
            for line in header.splitlines():
                if line.startswith((b"author ", b"committer ", b"tagger ")):
                    yield "attribution", "", line
            content = message + b"\n" + b"\n".join(
                line for line in header.splitlines()
                if not line.startswith((b"author ", b"committer ", b"tagger ")))
        yield kind.decode("ascii"), "", content

    seen = set()
    for root in roots & trees:
        for entry in git("ls-tree", "-r", "-z", root.decode()).split(b"\0"):
            if not entry:
                continue
            header, raw = entry.split(b"\t", 1)
            if header.split()[0] not in (b"100644", b"100755"):
                raise ValueError
            if raw not in seen:
                seen.add(raw)
                yield "path", os.fsdecode(raw), b""


def install():
    """Install only local default hooks. Never replace an existing hook."""
    git_dir = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir").strip()))
    hooks = git_dir / "hooks"
    if (git_dir != ROOT / ".git" or git_dir.is_symlink() or hooks.is_symlink() or
            b"core.hookspath" in git("config", "--list", "--name-only", "-z").lower().split(b"\0")):
        raise ValueError
    hooks.mkdir(exist_ok=True)
    pending = {}
    for name, flag in (("pre-commit", "--index"), ("pre-push", "--pre-push")):
        path = hooks / name
        script = f'#!/bin/sh\ntest -f lib/check_public.py || exit 1\nexec python3 -B lib/check_public.py {flag}\n'
        if path.is_symlink():
            raise ValueError
        if path.exists():
            if not path.is_file() or path.read_text() != script or not os.access(path, os.X_OK):
                raise ValueError
        else:
            pending[path] = script
    for path, script in pending.items():
        with path.open("x") as f:
            f.write(script)
            os.fchmod(f.fileno(), 0o700)
    print("Local commit and push checks installed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--index", action="store_true", help="check the complete staged tree")
    group.add_argument("--history", action="store_true", help="check every reachable local ref and object")
    group.add_argument("--pre-push", action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--install", action="store_true", help="install local publication checks")
    args = parser.parse_args()
    if args.install:
        install()
        return 0
    counts, issues = Counter(), Counter()
    if args.history or args.pre_push:
        records = history(args.pre_push)
    else:
        records = (("file", n, b) for n, b in candidates(args.index))
    for kind, name, data in records:
        counts[kind] += 1
        flags = classify(name, data)
        if kind == "attribution" and "identity" in flags:
            # Review visible Git authors separately. Never suppress a key,
            # token, connection detail, message or file content match.
            flags.discard("identity")
            counts["email to review"] += 1
        issues.update(flags)
    if not counts:
        raise ValueError
    print("Checked", ", ".join(f"{total} {kind}(s)" for kind, total in sorted(counts.items())))
    for kind, total in sorted(issues.items()):
        print(f"{kind}: {total}")
    return int(bool(issues))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, RecursionError, subprocess.SubprocessError):
        sys.exit("Publication check failed. Inspect Git state or existing hooks locally.")
