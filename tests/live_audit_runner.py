"""Runs extras/status/live.py under an audit hook and says what it did (a test's tool, no test of its own).

    python3 live_audit_runner.py <live.py>

The helper runs as it does for the app, on the same pipes. When its input closes, this writes one line to standard error:
`AUDIT <json>`, with every event that writes, moves, removes or opens a socket, the processes it started, and whether
the page's module was loaded. A write is an `open` with a write, append, create or truncate mode or flag.
"""
import importlib.util
import json
import os
import sys

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
WRITING = {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.utime", "os.chmod", "os.chown", "os.truncate", "os.symlink",
           "os.link", "os.mkfifo", "os.mknod", "os.setxattr", "os.removexattr", "os.chflags", "os.lchmod", "os.chroot",
           "shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree", "shutil.move", "shutil.rmtree",
           "tempfile.mkstemp", "tempfile.mkdtemp", "os.replace", "os.unlink"}
writes, sockets, started = [], [], []


def hook(event, args):
    if event == "open":
        path, mode, flags = args
        text = mode if isinstance(mode, str) else ""
        if any(c in text for c in "wax+") or (isinstance(flags, int) and flags & WRITE_FLAGS):
            writes.append(["open", str(path), text, flags if isinstance(flags, int) else None])
    elif event in WRITING:
        writes.append([event, repr(args)[:200]])
    elif event.startswith("socket."):
        sockets.append(event)
    elif event == "subprocess.Popen":
        started.append(repr(args[1])[:120])


sys.addaudithook(hook)
spec = importlib.util.spec_from_file_location("garrick_live_audited", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
code = mod.main()
loaded = sorted(m for m in sys.modules if m in ("status", "garrick_status", "page_action", "outbox", "socket"))
sys.stderr.write("AUDIT " + json.dumps({"writes": writes, "sockets": sockets, "started": started, "loaded": loaded}) + "\n")
sys.stderr.flush()
os._exit(code)
