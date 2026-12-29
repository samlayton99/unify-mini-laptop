"""Saved commands and login schedules. All execution goes through runon."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import time

RUNON = Path(__file__).absolute().parents[1] / "utilities/runon"
ROOT = Path.home() / ".runon"
SAVED = ROOT / "saved"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def save(job):
    with tempfile.NamedTemporaryFile(dir=SAVED, delete=False) as stream:
        stream.write(json.dumps(job).encode())
    os.replace(stream.name, SAVED / (job["name"] + ".json"))


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Unknown saved job.")
    job = json.loads(path.read_text())
    if job["name"] != path.stem or not NAME.fullmatch(path.stem):
        raise ValueError("Check the exact job name.")
    return job


def execution_lock(name):
    fd = os.open(SAVED / (name + ".active"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    stream = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        stream.close()
        raise
    return stream


def status(job):
    ident = job["last_id"]
    if not ident:
        return "idle"
    result = ROOT / (ident + ".exit")
    if result.exists():
        return "succeeded" if result.read_text().strip() == "0" else "failed"
    try:
        with execution_lock(job["name"]):
            return "running" if time.time() < job.get("starting_until", 0) else "interrupted"
    except BlockingIOError:
        return "running"


def execute(name):
    # The lock lives with the actual command, independent of any tmux window name.
    if not NAME.fullmatch(name):
        raise ValueError("Invalid job name.")
    with execution_lock(name) as lock:
        job = read(SAVED / (name + ".json"))
        return subprocess.run(job["argv"], pass_fds=(lock.fileno(),),
                              stdin=subprocess.DEVNULL).returncode


def register(job):
    if not (job["daily"] or job["every"]):
        return
    label = "local.unify.runon." + job["name"]
    spec = {"Label": label, "ProgramArguments": [str(RUNON), "_tick", job["name"]]}
    if job["daily"]:
        hour, minute = map(int, job["daily"].split(":"))
        spec["StartCalendarInterval"] = {"Hour": hour, "Minute": minute}
    else:
        spec["StartInterval"] = job["every"] * 60
    folder = Path.home() / "Library/LaunchAgents"
    folder.mkdir(parents=True, exist_ok=True)
    plist = folder / (label + ".plist")
    data = plistlib.dumps(spec)
    if plist.exists():
        if plist.is_symlink() or plist.read_bytes() != data:
            raise ValueError("Refusing to replace a different LaunchAgent.")
    else:
        with plist.open("xb") as stream:
            stream.write(data)
    domain = f"gui/{os.getuid()}"
    if subprocess.run(["launchctl", "print", domain + "/" + label], capture_output=True).returncode:
        if subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True).returncode:
            raise ValueError("Saved paused. Log in on the mini and run runon resume NAME.")


def deploy(name, args):
    if "--" not in args:
        raise ValueError("Use -- before the command.")
    pos = args.index("--")
    argv = args[pos + 1:]
    if not argv or not argv[0]:
        raise ValueError("Supply a command.")
    if any(re.search(r"(?i)(?:--|_)(?:api[-_]?key|password|secret|token|access-token)(?:=|$)"
                     r"|(?:sk-|ghp_|github_pat_)\S{12,}|bearer\s+", s) for s in argv):
        raise ValueError("Keep credentials out of saved commands. Use local authentication.")
    parser = argparse.ArgumentParser(prog="runon deploy", allow_abbrev=False)
    schedule = parser.add_mutually_exclusive_group()
    schedule.add_argument("--daily")
    schedule.add_argument("--every", type=int)
    parser.add_argument("--allow-mcp", action="store_true")
    opts = parser.parse_args(args[:pos])
    if opts.daily is not None and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", opts.daily):
        raise ValueError("Use a daily time in HH:MM.")
    if opts.every is not None and not 1 <= opts.every <= (2**31 - 1) // 60:
        raise ValueError("Use a positive interval in minutes.")
    path = SAVED / (name + ".json")
    if path.exists() or path.is_symlink():
        raise ValueError("Job exists. Use runon start NAME or choose a different name.")
    job = dict(name=name, argv=argv, last_id=None, paused=True, **vars(opts))
    save(job)
    register(job)
    job["paused"] = False
    save(job)
    print("Saved", name)


def main(op, *args):
    if op == "_deploy":
        payload = sys.stdin.buffer.read()
        if not payload.endswith(b"\0"):
            raise ValueError("Incomplete command.")
        args = payload[:-1].decode().split("\0")
        op = "deploy"
    if op == "list":
        jobs = []
        for path in sorted(SAVED.glob("*.json")):
            job = read(path)
            job["status"] = status(job)
            jobs.append({key: job[key] for key in (
                "name", "paused", "daily", "every", "allow_mcp", "last_id", "status"
            )})
        if args:
            print(json.dumps({"jobs": jobs}))
        elif not jobs:
            print("No saved jobs.")
        else:
            for job in jobs:
                print(job["name"], "paused" if job["paused"] else job["status"], job["last_id"] or "-")
        return
    if not args or not NAME.fullmatch(args[0]):
        raise ValueError("Use a job name with letters, digits, hyphens or underscores.")
    name = args[0]
    if op == "deploy":
        return deploy(name, args[1:])
    if len(args) != 1 or op not in ("start", "trigger", "_tick", "pause", "resume"):
        raise ValueError("Expected one job name.")
    job = read(SAVED / (name + ".json"))
    if op in ("pause", "resume"):
        if op == "resume":
            register(job)
        job["paused"] = op == "pause"
        save(job)
        print("Paused" if job["paused"] else "Resumed", name)
        return
    if op == "trigger" and (job["paused"] or not job["allow_mcp"]):
        raise ValueError("Trigger not enabled.")
    if op == "_tick" and (job["paused"] or not (job["daily"] or job["every"])):
        return
    if status(job) == "running":
        if op == "_tick":
            return
        raise ValueError("Job is already running.")
    worker = [sys.executable, "-IB", str(Path(__file__).resolve()), "_execute", name]
    result = subprocess.run([RUNON, "_named", *worker], capture_output=True, text=True)
    ident = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"j[0-9-]+", ident):
        raise ValueError("Could not start the job. Check tmux on the mini.")
    job["last_id"] = ident
    job["starting_until"] = time.time() + 30
    save(job)
    if op == "trigger":
        print(json.dumps({"name": name, "status": "queued", "id": ident}))
    else:
        print(f"Started {ident}. Watch with runon tail {ident}")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if ROOT.is_symlink() or SAVED.is_symlink():
            raise ValueError("Use a private runon directory.")
        SAVED.mkdir(parents=True, exist_ok=True)
        ROOT.chmod(0o700)
        SAVED.chmod(0o700)
        if len(sys.argv) == 3 and sys.argv[1] == "_execute":
            sys.exit(execute(sys.argv[2]))
        with os.fdopen(os.open(SAVED / ".lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), "wb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            main(*sys.argv[1:])
    except (OSError, UnicodeError, KeyError, json.JSONDecodeError):
        sys.exit("Could not access the saved job or scheduler on this Mac.")
    except ValueError as exc:
        sys.exit(str(exc))
