"""Run install.sh, or a script in its place, where it can reach nothing of this Mac.

Used by test_install_sh.py and by the acceptance run. Nobody runs install.sh by hand to try it: it has
Apple install its tools, and it installs a workspace and an app.

What keeps a run in:

- a home folder of its own, and an environment built from nothing: no variable of this session goes in;
- stand-ins for xcode-select, curl, git, python3, open, defaults and the rest of OUTSIDE, first on PATH and in the
  place of the full paths the script names. The copy that runs has only the lines of SEAMS replaced
  (`with_stand_ins`), and a line that is not there exactly once stops the run;
- macOS's own sandbox: no write anywhere in this account's home, /Applications or /Library, no network, and no start
  of the real programs the stand-ins stand for. A stand-in that is missing therefore fails, never falls through;
- a look at what is this account's own before and after (`Real`).
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import pwd
import select
import shutil
import signal
import subprocess
import termios
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "install.sh"
ACCOUNT_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()

# The lines of install.sh a test may replace: {name: the value the shipped script has}.
SEAMS = {
    "curl": "/usr/bin/curl",
    "xcode_select": "/usr/bin/xcode-select",
    "git": "/usr/bin/git",
    "python": "/usr/bin/python3",
    "apple_tools": "/Library/Developer/CommandLineTools",
    "wait_seconds": "1800",
    "poll_seconds": "5",
}
# Programs no run may start for real: each has a stand-in on PATH that writes its call down.
OUTSIDE = ("xcode-select", "curl", "open", "defaults", "osascript", "launchctl", "pluginkit", "lsregister", "claude", "cmux",
           "codex", "sudo", "brew")
REAL_PROGRAMS = ("/usr/bin/xcode-select", "/usr/bin/curl", "/usr/bin/open", "/usr/bin/defaults", "/usr/bin/osascript",
                 "/bin/launchctl", "/usr/bin/pluginkit", "/usr/bin/sudo", "/usr/bin/security",
                 "/System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister")


class Unsafe(Exception):
    """The run would not have been kept in, so it was not started."""


def with_stand_ins(text, values):
    """`text` with each `name=value` line of SEAMS replaced by the value in `values`; nothing else changes."""
    lines = text.split("\n")
    for name, value in values.items():
        want = "  %s=%s" % (name, SEAMS[name])
        at = [n for n, line in enumerate(lines) if line == want]
        if len(at) != 1:
            raise Unsafe("install.sh has the line %r %d times, not once" % (want.strip(), len(at)))
        lines[at[0]] = "  %s='%s'" % (name, str(value).replace("'", "'\\''"))
    return "\n".join(lines)


def profile():
    """The sandbox: what a run may not write, reach or start."""
    def quoted(path):
        return '"%s"' % str(path).replace("\\", "\\\\").replace('"', '\\"')
    closed = [ACCOUNT_HOME, "/Applications", "/Library", "/usr/local", "/opt"]
    return "\n".join(["(version 1)", "(allow default)",
                      "(deny file-write* %s)" % " ".join("(subpath %s)" % quoted(p) for p in closed),
                      "(deny network*)", "(allow network* (local unix-socket))", "(allow network-outbound (remote unix-socket))",
                      "(deny process-exec %s)" % " ".join("(literal %s)" % quoted(p) for p in REAL_PROGRAMS)])


class Real:
    """What of this account a run must leave as it is. Garrick's own files only, by size and time or hash: another program
    may write its own settings while a test runs."""

    @staticmethod
    def look():
        def mark(rel, whole=False):
            path = ACCOUNT_HOME / rel
            try:
                st = path.stat()
            except OSError:
                return None
            return hashlib.sha256(path.read_bytes()).hexdigest() if whole and path.is_file() else (st.st_ino, st.st_size, st.st_mtime_ns)
        return {rel: mark(rel, whole) for rel, whole in (
            ("Garrick/System/garrick-version.json", True), ("Garrick/AGENTS.md", True), ("Garrick-workspace", False),
            ("Applications/Garrick.app/Contents/Info.plist", True), ("Applications/Garrick.app/Contents/MacOS/Garrick", True),
            ("Library/Application Support/Garrick/garrick", False), (".config/cmux/sidebars", False))}

    @staticmethod
    def names(word):
        """Whether the account's own assistant settings hold `word`, the name of a test's folder."""
        try:
            return word in (ACCOUNT_HOME / ".claude" / "settings.json").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False


class Terminal:
    """A process on a terminal of its own, so that it can be answered, interrupted and hung up on."""

    def __init__(self, argv, env, cwd):
        self.text = ""
        self.fd, theirs = os.openpty()

        def attach():
            for s in (signal.SIGINT, signal.SIGQUIT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(s, signal.SIG_DFL)      # as in a Terminal window: a suite run in the background ignores Control-C
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
        self.proc = subprocess.Popen(argv, stdin=theirs, stdout=theirs, stderr=theirs, env=env, cwd=str(cwd),
                                     start_new_session=True, preexec_fn=attach)
        os.close(theirs)
        self.at = 0

    def _more(self, wait):
        if self.fd is None or not select.select([self.fd], [], [], wait)[0]:
            return False
        try:
            data = os.read(self.fd, 65536)
        except OSError:                      # Linux says so when the other side is closed
            data = b""
        if not data:
            return False
        self.text += data.decode("utf-8", "replace").replace("\r\n", "\n")
        return True

    def until(self, words, timeout=120):
        """Wait until the run has printed `words`, after what was already waited for."""
        end = time.monotonic() + timeout
        while words not in self.text[self.at:]:
            if time.monotonic() > end:
                raise AssertionError("%r was not printed in %d s:\n%s" % (words, timeout, self.text))
            if not self._more(0.2) and self.proc.poll() is not None and not self._more(0):
                raise AssertionError("the run ended (%s) before it printed %r:\n%s" % (self.proc.returncode, words, self.text))
        self.at = self.text.index(words, self.at) + len(words)
        return self

    def type(self, text):
        os.write(self.fd, text.encode())
        return self

    def interrupt(self):
        return self.type("\x03")

    def hang_up(self):
        """The window is closed: the terminal goes, and the shell in it passes the hang-up on to what it runs."""
        os.close(self.fd)
        self.fd = None
        os.killpg(self.proc.pid, signal.SIGHUP)
        return self

    def end(self, timeout=300):
        """The exit code, once the run is over. One that does not end is stopped, with what it started, and fails."""
        end = time.monotonic() + timeout
        while self.proc.poll() is None and time.monotonic() < end:
            if not self._more(0.2) and self.fd is None:
                time.sleep(0.05)
        late = self.proc.poll() is None
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)     # its own group, made above
        except OSError:
            pass
        code = self.proc.wait()
        while self._more(0):
            pass
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if late:
            raise AssertionError("the run did not end in %d s:\n%s" % (timeout, self.text))
        return code


STAND_IN = """#!/bin/sh
echo "%(name)s $*" >> '%(log)s'
%(body)s
"""
# As Apple's: -p names the tools' folder, or fails; --install only asks, and the tools come later (tools_come).
XCODE_SELECT = """case "$1" in
  -p) [ -f '%(at)s/tools-are-at' ] || { echo "xcode-select: error: unable to get active developer directory" >&2; exit 2; }
      cat '%(at)s/tools-are-at';;
  --install) echo "xcode-select: note: install requested for command line developer tools" >&2;;
  *) exit 9;;
esac"""
# As /usr/bin/git and /usr/bin/python3: without the tools, a call opens Apple's window.
SHIM = """if [ ! -f '%(at)s/tools-are-at' ]; then echo "APPLE'S WINDOW OPENED by %(name)s" >> '%(log)s'; exit 1; fi
if [ -f '%(at)s/%(name)s-says' ]; then cat '%(at)s/%(name)s-says' >&2; exit "$(cat '%(at)s/%(name)s-code')"; fi
exec %(real)s "$@\""""
CURL = """out=''
while [ $# -gt 0 ]; do case "$1" in --output|-o) out="$2"; shift;; esac; shift; done
[ -f '%(at)s/curl-first' ] && . '%(at)s/curl-first'
[ -f '%(at)s/curl-code' ] && exit "$(cat '%(at)s/curl-code')"
[ -n "$out" ] && [ -f '%(at)s/download' ] || exit 22
cat '%(at)s/download' > "$out\""""


class Case:
    """One Mac in a folder: a home, a temporary folder, the stand-ins and what they wrote down."""

    def __init__(self, folder, home="home", script=None, tools=True):
        self.folder = Path(folder).resolve()
        if self.folder == ACCOUNT_HOME or ACCOUNT_HOME in self.folder.parents:
            raise Unsafe("%s is in this account's home" % self.folder)
        self.home, self.temp = self.folder / home, self.folder / "temp"
        self.bin, self.at, self.apple = self.folder / "bin", self.folder / "state", self.folder / "apple"
        self.log = self.folder / "calls.log"
        for d in (self.home, self.temp, self.bin, self.at):
            d.mkdir(parents=True, exist_ok=True)
        self.log.write_text("")
        self.script = SCRIPT.read_text(encoding="utf-8") if script is None else script
        self.waits = {"wait_seconds": 60, "poll_seconds": 1}
        fill = {"at": self.at, "log": self.log}
        for name in OUTSIDE:
            body = {"xcode-select": XCODE_SELECT, "curl": CURL}.get(name, "exit 0")
            self.stand_in(name, body % dict(fill, name=name) if "%(" in body else body)
        for name in ("git", "python3"):
            self.stand_in("shim-" + name, SHIM % dict(fill, name=name, real="/usr/bin/" + name))
        self.env = {"HOME": str(self.home), "TMPDIR": str(self.temp) + "/", "PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % self.bin,
                    "TERM": "dumb", "LANG": "en_US.UTF-8", "USER": "robin", "LOGNAME": "robin", "SHELL": "/bin/zsh",
                    "GARRICK_INSTALL_APP": "off", "GARRICK_NO_OUTSIDE": "1", "GARRICK_LSREGISTER": str(self.bin / "lsregister"),
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        if tools:
            self.tools_come()

    def stand_in(self, name, body):
        path = self.bin / name
        path.write_text(STAND_IN % {"name": name, "log": self.log, "body": body})
        path.chmod(0o755)

    def tools_come(self, names=("git", "python3"), at=None):
        """Apple's tools are on this Mac from now on."""
        where = Path(at or self.apple)
        (where / "usr" / "bin").mkdir(parents=True, exist_ok=True)
        for name in names:
            tool = where / "usr" / "bin" / name
            tool.write_text("#!/bin/sh\n")
            tool.chmod(0o755)
        (self.at / "tools-are-at").write_text(str(where) + "\n")

    def says(self, name, words, code):
        """The shim of git or python3 answers with an error of its own."""
        (self.at / (name + "-code")).write_text(str(code))
        (self.at / (name + "-says")).write_text(words + "\n")

    def download(self, data):
        """What the stand-in curl gives."""
        (self.at / "download").write_bytes(data)

    def copy(self):
        """The script as it runs here: the stand-ins' paths in the lines of SEAMS, and nothing else changed."""
        return with_stand_ins(self.script, dict({
            "curl": self.bin / "curl", "xcode_select": self.bin / "xcode-select", "git": self.bin / "shim-git",
            "python": self.bin / "shim-python3", "apple_tools": self.apple}, **self.waits))

    def ready(self):
        """Refuse a run that something would not keep in."""
        for name in OUTSIDE + ("shim-git", "shim-python3"):
            path = self.bin / name
            if not (path.is_file() and os.access(str(path), os.X_OK)):
                raise Unsafe("the stand-in for %s is missing" % name)
        if Path(self.env["HOME"]).resolve() == ACCOUNT_HOME or ACCOUNT_HOME in Path(self.env["HOME"]).resolve().parents:
            raise Unsafe("HOME is this account's own")
        if self.env.get("GARRICK_INSTALL_APP", "") == "":
            raise Unsafe("GARRICK_INSTALL_APP is not set")
        if self.env.get("GARRICK_NO_OUTSIDE") != "1":
            raise Unsafe("GARRICK_NO_OUTSIDE is not 1")
        if self.folder not in Path(self.env.get("TMPDIR") or "/").resolve().parents:
            raise Unsafe("TMPDIR is not in the test's folder")
        if not self.env["PATH"].startswith(str(self.bin) + ":"):
            raise Unsafe("the stand-ins are not first on PATH")

    def argv(self, args=(), text=None):
        """As a person runs it: /bin/bash -c "$(curl ...)" garrick ARGS, inside the sandbox."""
        self.ready()
        text = (self.copy() if text is None else text).rstrip("\n")
        return ["/usr/bin/sandbox-exec", "-p", profile(), "/bin/bash", "-c", text] + (["garrick", *map(str, args)] if args else [])

    def start(self, *args, text=None):
        return Terminal(self.argv(args, text), self.env, self.home)

    def pipe(self, data="", *args, text=None):
        """The same with no terminal; `data` is what comes in."""
        return subprocess.run(self.argv(args, text), env=self.env, cwd=str(self.home), input=data, capture_output=True,
                              text=True, timeout=120, start_new_session=True)

    def calls(self, name=None):
        lines = self.log.read_text().splitlines()
        return [l for l in lines if name is None or l.split(" ")[0] == name]

    def left(self):
        """Everything in the home folder and the temporary folder: [path]."""
        return sorted(str(p.relative_to(self.folder)) for top in (self.home, self.temp) for p in top.rglob("*"))

    def remove(self):
        shutil.rmtree(str(self.folder), ignore_errors=True)
