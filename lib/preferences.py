"""Reconcile just the selected text preferences. Never run their contents."""

import sys
import subprocess
import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

MAX_SETTING = 64 * 1024
EXTENSIONS = {".json", ".md", ".txt", ".toml", ".yaml", ".yml"}
# Defense in depth only. Users must choose files that do not contain secrets.
SENSITIVE_NAME = re.compile(
    r"credential|password|passwd|secret|token|cookie|keychain|keyring|private|"
    r"(?:^|[. _-])(?:auth|oauth|env|netrc|ssh|id_rsa|id_ed25519|id_ecdsa|"
    r"id_dsa|authorized_keys|known_hosts|api[_-]?key|key|pem|p12|pfx|pub|der)"
    r"(?:$|[. _-])", re.I)
SENSITIVE_DATA = re.compile(
    rb"-----BEGIN [^-\r\n]{0,48}KEY-----|---- BEGIN SSH[2] PUBLIC KEY ----|(?:ssh-|ecdsa-)[\w-]{1,80} [a-z0-9+/]{16}|"
    rb"(?:passw(?:or)?d|secret|token|api[_-]?key|access[_-]?key|authorization|"
    rb"private[_-]?key|cookie)[\"']?\s*[:=]|bearer\s+\S+|"
    rb"\b(?:gh[pousr]_|github_pat_|sk-|AKIA|ASIA|xox[baprs]-)[\w-]{16,}|"
    rb"://[^\s/:]{1,128}:[^\s/]{1,256}@", re.I)


def _allowed(name):
    return (isinstance(name, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,119}", name)
            and not name.endswith((" ", ".")) and name.lower() != "settings"
            and not SENSITIVE_NAME.search(name)
            and Path(name).suffix.lower() in EXTENSIONS)


def _folder(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Unsafe workspace folder")
    return path


def _entries(folder):
    for path in sorted(folder.iterdir()):
        if _allowed(path.name):
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                yield path, info.st_size


def _check(data, limit):
    if len(data) > limit:
        raise ValueError("File exceeds size limit")
    if SENSITIVE_DATA.search(data) or re.search(rb"(?im)^\s*(?:HostName|ProxyJump|IdentityFile|ForwardAgent|Host)\s+\S+", data):
        raise ValueError("Refusing possible credentials or key material")
    return data


def _read(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Choose a regular file without links")
        return _check(handle.read(limit + 1), limit)


def _write(path, data, replace=False):
    # A same-directory hard link atomically publishes new files without clobbering.
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".transfer-", delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        if replace:
            os.replace(temp.name, path)
        else:
            os.link(temp.name, path)
    except FileExistsError:
        raise ValueError("File already exists. Choose another name or destination") from None
    finally:
        Path(temp.name).unlink(missing_ok=True)


def _validate(settings):
    if not isinstance(settings, dict) or len(settings) > 128:
        raise ValueError("Expected at most 128 settings files")
    total = 0
    for name, text in settings.items():
        if not _allowed(name) or not isinstance(text, str) or "\0" in text:
            raise ValueError("Invalid settings file")
        total += len(_check(text.encode(), MAX_SETTING))
    if total > 1024 * 1024 or len({name.lower() for name in settings}) != len(settings):
        raise ValueError("Settings exceed 1 MiB or have conflicting names")
    return settings


def _snapshot(folder):
    settings = {}
    for path, _ in _entries(folder):
        settings[path.name] = _read(path, MAX_SETTING).decode()
        if len(settings) > 128:
            raise ValueError("Too many settings files")
    return _validate(settings)


def _hashes(settings):
    return {name: hashlib.sha256(text.encode()).hexdigest() for name, text in settings.items()}


def _preflight(folder, current, updates):
    merged = _validate(current | _validate(updates))
    for name in updates.keys() - current.keys():
        if os.path.lexists(folder / name):
            raise ValueError("A settings destination is occupied")
    return merged


def _apply(root, folder, updates, expected):
    current = _snapshot(folder)
    if _hashes(current) != expected:
        raise ValueError("Settings changed during sync. Retry")
    _preflight(folder, current, updates)
    for name, text in updates.items():
        path = folder / name
        if name in current:
            old = current[name].encode()
            backup = _folder(root / "backups")
            with tempfile.NamedTemporaryFile(dir=backup, suffix="-" + name, delete=False) as copy:
                copy.write(old)
                copy.flush()
                os.fsync(copy.fileno())
            if _read(path, MAX_SETTING) != old:
                raise ValueError("Settings changed during sync. Retry")
        _write(path, text.encode(), replace=name in current)


def _sync(root, call):
    folder = _folder(root / "preferences")
    local = _snapshot(folder)
    remote = _validate(call({"op": "sync", "action": "read"}).get("settings"))
    state = root / "settings-state.json"
    base = json.loads(_read(state, MAX_SETTING)) if os.path.lexists(state) else {}
    if not isinstance(base, dict):
        raise ValueError("Invalid settings history")
    left, right = _hashes(local), _hashes(remote)
    upload, download = {}, {}
    # Absence never propagates a deletion. Resolve all differences before writing.
    for name in sorted(local.keys() | remote.keys()):
        if left.get(name) == right.get(name):
            continue
        if name not in remote or (name in local and right[name] == base.get(name)):
            upload[name] = local[name]
        elif name not in local or left[name] == base.get(name):
            download[name] = remote[name]
        else:
            raise ValueError("Settings conflict. Reconcile differing copies and retry")
    merged = _preflight(folder, local, download)
    if upload:
        reply = call({"op": "sync", "action": "apply", "expected": right, "updates": upload})
        if reply.get("ok") is not True:
            raise ValueError("Remote settings update failed")
    _apply(root, folder, download, left)
    _write(state, json.dumps(_hashes(merged), sort_keys=True).encode(), replace=True)
    return {"ok": True, "uploaded": sorted(upload), "downloaded": sorted(download),
            "unchanged": len(merged) - len(upload) - len(download)}


def peer(request, root):
    folder = _folder(root / "preferences")
    if request.get("action") == "read":
        return {"settings": _snapshot(folder)}
    if request.get("action") == "apply":
        _apply(root, folder, request["updates"], request["expected"])
        return {"ok": True}
    raise ValueError("Unknown sync request")


def main(root, remote):
    def call(request):
        result = subprocess.run(remote, input=json.dumps(request).encode(), timeout=45,
                                capture_output=True)
        if result.returncode:
            raise ConnectionError
        return json.loads(result.stdout)

    fd = os.open(root / "sync.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb"):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if remote:
            result = _sync(root, call)
            print(f"Settings: {len(result['uploaded'])} sent, {len(result['downloaded'])} received.")
        else:
            print(json.dumps(peer(json.loads(sys.stdin.buffer.read(8 * 1024 * 1024)), root)))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main(Path(sys.argv[1]), sys.argv[2:])
    except (ConnectionError, subprocess.TimeoutExpired):
        print("Mini unavailable or settings refused. Check fleet and retry.", file=sys.stderr)
        sys.exit(3)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("Settings paused. Check both preferences folders for conflicting edits, "
              "unsupported files or private data.", file=sys.stderr)
        sys.exit(2)
