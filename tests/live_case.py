"""What the read helper's tests share (no test of its own): a helper child process with its pipes, a workspace, a listing.

Everything is invented and in a temporary folder. The helper runs with a fake HOME and a jobs folder of its own, and the tests
read nothing of this Mac.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True

import contract_fixtures as cf  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
LIVE = REPO / "extras" / "status" / "live.py"
RUNNER = Path(__file__).resolve().parent / "live_audit_runner.py"
NOW = "2026-11-22T09:00:00"                       # the helper's clock in every test that does not move it


def env_for(home: Path, jobs: Path, **more) -> dict:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "GARRICK_JOBS_DIR": str(jobs),
           "GARRICK_LIVE_NOW": NOW, "PYTHONDONTWRITEBYTECODE": "1",
           "GARRICK_CMUX": str(home / "no-cmux-here")}      # the helper judges the desk (0.96.0, P6c): never by this Mac's cmux
    env.update({k: v for k, v in more.items() if v is not None})
    return env


LATER = 20.0        # more than live.MAX_GAP, the longest the helper waits before it builds for a second change


class Helper:
    """The helper as a child, driven at its pipes."""

    def __init__(self, ws: Path, home: Path, jobs: Path, hello=True, argv=None, **env):
        self.ws, self.messages, self.raw, self.rest = Path(ws), [], b"", b""
        self.q: "queue.Queue[dict]" = queue.Queue()
        self.proc = subprocess.Popen(argv or [sys.executable, "-B", str(LIVE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env_for(home, jobs, **env), bufsize=0)
        self.stderr = b""
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        if hello:
            self.send({"type": "hello", "protocol": 1, "workspace": str(self.ws), "jobs": str(jobs)})

    def _read(self):
        buf = b""
        while True:
            try:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
            except (OSError, ValueError):
                chunk = b""
            if not chunk:
                self.rest = buf          # what came after the last line feed: a line cut short
                self.q.put({"type": "closed"})
                return
            self.raw += chunk
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                msg = json.loads(line.decode("utf-8"))
                msg["_t"] = time.monotonic()           # when it arrived, as the test saw it
                self.messages.append(msg)
                self.q.put(msg)
            self.rest = buf

    def _read_err(self):
        try:
            for chunk in iter(lambda: os.read(self.proc.stderr.fileno(), 65536), b""):
                self.stderr += chunk
        except (OSError, ValueError):
            pass

    def send(self, obj) -> None:
        data = obj if isinstance(obj, bytes) else (json.dumps(obj) + "\n").encode("utf-8")
        self.proc.stdin.write(data)

    def get(self, timeout=10.0, pred=lambda m: True) -> dict:
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise AssertionError("no message in %.1f s; had %s" % (timeout, [(m.get("type"), m.get("name")) for m in self.messages]))
            try:
                msg = self.q.get(timeout=left)
            except queue.Empty:
                continue
            if pred(msg):
                return msg

    def doc(self, name, timeout=LATER, pred=lambda body: True) -> dict:
        return self.get(timeout, lambda m: m.get("type") == "doc" and m.get("name") == name and pred(m["body"]))

    def first_docs(self) -> dict:
        hello = self.get(pred=lambda m: m["type"] == "hello")
        docs = {}
        while len(docs) < 9:        # every document the helper sends first: menu, todo, jobs, check, work, sessions, launchers, inbox, waiting
            d = self.get(pred=lambda m: m["type"] == "doc")
            docs[d["name"]] = d
        return dict(docs, hello=hello)

    def close_input(self) -> None:
        try:
            self.proc.stdin.close()
        except OSError:
            pass

    def wait(self, timeout=10.0) -> int:
        return self.proc.wait(timeout)

    def kill(self) -> None:
        self.proc.kill()
        self.proc.wait(10)

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.close_input()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                pipe.close()
            except (OSError, ValueError):
                pass


def listing(*folders: Path) -> dict:
    """Every path under the folders, with its kind, size, mtime and a hash of a file's bytes: the before and after of a run."""
    out = {}
    for top in folders:
        for here, dirs, files in os.walk(top, followlinks=False):
            for name in dirs + files:
                p = Path(here) / name
                try:
                    st = p.lstat()
                    digest = hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else ""
                except OSError:
                    continue
                out[str(p)] = (st.st_mode, st.st_size, st.st_mtime_ns, digest)
    return out


def workspace(base: Path):
    """(workspace, fake home, jobs folder) under `base`."""
    base = Path(base).resolve()
    ws = cf.make(base / "w")
    home, jobs = base / "home", base / "jobs"
    home.mkdir()
    jobs.mkdir()
    return ws, home, jobs
