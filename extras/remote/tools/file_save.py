"""file_save.py: the process that puts one checked file into its folder and into the zone's history (#1017).

    python3 file_save.py            one request as JSON on stdin; the answer is the operation's own record

files_in.py starts it, detached, once file_check.py has let the file through: a commit and its wall check can take minutes, and it lives on
when the service restarts. It holds `<id>.run` for the whole run, as run_op.py does, so that `status` can tell a slow save from one that died.

    under the zone's lock   it asks again whether this connection may (file_reach.py), finds the folder one step at a time without following a
                            link, and stops for a folder git leaves out, for a zone in the middle of a merge, and for one with no wall check
    the file                is written under a hidden name with the bytes whose SHA-256 the check saw, then given a free name by a hard link, which
                            never replaces anything. A name git still knows counts as taken.
    one commit              of that file only, by the workspace's own code for it (page_action.committing): what else is staged stays staged
    when it stops           the file goes again, and the record says why, in the wall's own sentence where it is the wall

What is about to be made is written in the record first, so a save that was killed is cleaned up by `do: settle`: it looks in the zone's
history for the commit that carries the operation's id, and only where there is none it removes the file, and only that file.

Standard library only, on the Python macOS ships.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import time
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import file_reach  # noqa: E402
import file_text  # noqa: E402
import made  # noqa: E402
import marks  # noqa: E402
import run_op  # noqa: E402
from file_reach import DENIED, FULL, NOT_WRITTEN, OPEN  # noqa: E402

KEEPS = "deliverables"
TRIES = 200
GONE_PLACE = "That place is not a folder of this zone any more, so nothing was saved."
LEFT_OUT = "That folder is left out of the zone's history, so nothing was saved there."
BUSY_ZONE = "The zone is in the middle of a merge or another change to its history. Nothing was saved. Finish that at the Mac, then try again."
NO_CHECK = "The zone's wall check would not run, so nothing was saved. Check the zone at the Mac."
NOT_TAKEN = "The zone's history did not take the file, so nothing was saved. Check the zone at the Mac."
TOO_SLOW = "The zone's wall check took too long, so nothing was saved. Try again later."
CHANGED = "The file changed on its way, so nothing was saved."
NO_NAME = "Too many files there have that name. Nothing was saved. Give another name."
BUSY = "Another change in this zone is still running, so nothing was saved. Try again in a moment."
STOPPED = "The save did not finish, and nothing was saved. Try again with a new operation id."
UNREAD = "The wall check did not read inside this file, and this connection also reaches a walled zone. Look at it at the Mac."
READ_INSIDE = (".csv", ".txt")      # what the wall check reads; of every other kind it reads the name alone
MIDDLE = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")


class Stop(Exception):
    """Why nothing was saved."""


def nfc(text) -> str:
    return unicodedata.normalize("NFC", text)


def load(ws: Path):
    """The workspace's own page action, whose lock and commit are used here, and its library."""
    sys.path[:0] = [str(ws / "System" / "status"), str(ws / "System" / "tools")]
    import garrick_lib as lib
    spec = importlib.util.spec_from_file_location("garrick_page_action", str(ws / "System" / "status" / "page_action.py"))
    pa = importlib.util.module_from_spec(spec)
    sys.modules["garrick_page_action"] = pa
    spec.loader.exec_module(pa)
    pa.VIA = pa.CALLER = "remote"
    return pa, lib


def size_said(n: int) -> str:
    return "%d bytes" % n if n < 1024 else "%d KB" % round(n / 1024) if n < 1024 * 1024 else "%.1f MB" % (n / 1024 / 1024)


class Save:
    def __init__(self, ask: dict):
        self.ask, self.state, self.op = ask, Path(ask["state"]), ask["op"]
        self.ws, self.zone = Path(os.path.realpath(ask["workspace"])), ask["zone"]
        self.zdir = self.ws / "Zones" / self.zone
        self.path = self.state / "operations" / (self.op + ".json")
        self.pa, self.lib = load(self.ws)
        self.kept = False

    def record(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def keep(self, **more) -> None:
        run_op.write(self.path, dict(self.record(), **more))

    def end(self, state: str, say: str, **more) -> None:
        rec = dict(self.record(), state=state, receipt=dict(more, ok=state == "saved", say=say[:900]), finished=time.time())
        for word in ("fields", "would", "leaves"):
            rec.pop(word, None)
        run_op.write(self.path, rec)

    # ------------------------------------------------------------ the folder

    def folders(self):
        """The places a file may go, the best first: the thread's own Deliverables, the project's, then the place itself."""
        place = list(self.ask["place"])
        yield place, True
        if len(place) > 1:
            yield place[:1], True
        yield place, False

    def folder(self):
        """(the parts of the folder from the zone, the folder open, its Walk)."""
        for place, deliverables in self.folders():
            try:
                walk = file_text.Walk(str(self.ws), self.zone, place, self.lib)
                fd = walk.folder()
            except file_text.Gone:
                raise Stop(GONE_PLACE)
            if not deliverables:
                return walk, fd
            try:
                found = [n for n in os.listdir(fd) if nfc(n).casefold() == KEEPS]
            finally:
                os.close(fd)
            for name in found:
                try:
                    inner = file_text.Walk(str(self.ws), self.zone, place + [name], self.lib)
                    return inner, inner.folder()
                except file_text.Gone:
                    continue                                        # a link, a file, or a repository of its own: not a folder of this zone
        raise Stop(GONE_PLACE)

    def git(self, *args) -> bytes:
        return made.git(self.zdir, *args)

    def calm(self) -> None:
        """Whether the zone's history can take a commit of one file now."""
        if self.pa.commit_refusal(self.zdir):
            raise Stop(NO_CHECK)
        said = self.git("rev-parse", "--absolute-git-dir").decode("utf-8", "surrogateescape").strip()
        if not said:
            raise Stop(NO_CHECK)
        if any(os.path.lexists(os.path.join(said, name)) for name in MIDDLE):
            raise Stop(BUSY_ZONE)

    def taken(self, walk, fd) -> set:
        """The names in the folder, on the disk and in the history, as a disk that ignores case tells them apart."""
        rel = "/".join(walk.place) + "/"
        names = set(os.listdir(fd))
        for raw in self.git("ls-files", "-z", "--", rel).split(b"\0"):
            path = raw.decode("utf-8", "surrogateescape")
            if nfc(path).startswith(nfc(rel)):
                names.add(nfc(path)[len(nfc(rel)):].split("/")[0])
        return {nfc(n).casefold() for n in names}

    @staticmethod
    def names(name: str):
        stem, ending = os.path.splitext(name)
        yield name
        numbered = re.search(r"-v(\d{1,3})\Z", stem)
        n, stem = (int(numbered.group(1)), stem[:numbered.start()]) if numbered else (1, stem)
        for more in range(n + 1, n + TRIES):
            yield "%s-v%d%s" % (stem, more, ending)

    # ------------------------------------------------------------ the file

    def write(self, fd: int, hidden: str) -> None:
        """The checked bytes, under a hidden name that is new."""
        sha, size = hashlib.sha256(), 0
        src = os.open(self.ask["path"], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(src, "rb") as given:
            out = os.open(hidden, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
            with os.fdopen(out, "wb") as f:
                while True:
                    piece = given.read(1024 * 1024)
                    if not piece:
                        break
                    sha.update(piece)
                    size += len(piece)
                    f.write(piece)
                f.flush()
                os.fsync(f.fileno())
                os.fchmod(f.fileno(), 0o644)
        if sha.hexdigest() != self.ask["sha256"] or size != self.ask["size"]:
            raise Stop(CHANGED)

    def place(self, walk, fd) -> str:
        """Gives the file its name, and says which. `leaves` in the record names what is there before it is there."""
        hidden = ".garrick-%s.part" % self.op
        leaves = {"folder": list(walk.place), "hidden": hidden, "name": "", "sha256": self.ask["sha256"]}
        self.keep(leaves=leaves)
        try:
            self.write(fd, hidden)
            taken = self.taken(walk, fd)
            for name in self.names(self.ask["name"]):
                if nfc(name).casefold() in taken:
                    continue
                self.keep(leaves=dict(leaves, name=name))
                try:
                    os.link(hidden, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)       # fails where the name is there: nothing is ever replaced
                    return name
                except FileExistsError:
                    continue
            self.keep(leaves=leaves)
            raise Stop(NO_NAME)
        finally:
            self.gone(fd, hidden)

    @staticmethod
    def gone(fd: int, name: str, sha256: str = "") -> None:
        """Removes one file of this save from the open folder, and only it: one that has other bytes by now is somebody's and stays."""
        try:
            if sha256:
                f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
                with os.fdopen(f, "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() != sha256:
                        return
            os.unlink(name, dir_fd=fd)
        except OSError:
            pass

    # ------------------------------------------------------------ the two requests

    def allowed(self) -> bool:
        a = self.ask
        return file_reach.may(file_reach.session_now(self.ws, a["grant"], a["classes"], a["handle"]), self.zone, True)

    def run(self) -> None:
        with self.pa.zone_lock(self.zdir):
            if not self.allowed():
                raise Stop(DENIED)
            self.calm()
            walk, fd = self.folder()
            try:
                if walk.ignored([(self.ask["name"],)]):
                    raise Stop(LEFT_OUT)
                name = self.place(walk, fd)
                rel = "/".join(walk.place + (name,))
                try:
                    if not walk.in_zone((name,)) or walk.ignored([(name,)]):
                        raise Stop(LEFT_OUT)
                    if not self.allowed():                          # a save waits for the lock, and the owner may have changed something meanwhile
                        raise Stop(DENIED)
                    commit = self.commit(rel, name, walk)
                except BaseException:
                    self.gone(fd, name, self.ask["sha256"])
                    self.pa.unstage_after_lock(self.zdir, ":(literal)" + rel)
                    raise
                self.kept = True                                    # from here it is saved, whatever fails after it
                self.saved(commit, rel)
            finally:
                os.close(fd)

    def commit(self, rel: str, name: str, walk) -> str:
        a, o = self.ask, self.ask["origin"]
        where = "/".join(walk.place)
        ops = self.pa.ops_lib(self.ws)
        trailer = ops.trailers(self.op, a["hash"]) if ops is not None else "Garrick-Op: %s" % self.op
        message = "%s: file %s in %s\n\n%s\n\n%s" % (self.zone, name, where, self.origin(o, name), trailer)
        code, why = self.pa.committing(self.zdir, ":(literal)" + rel, message)
        commit = self.commit_of()
        if code != 0 and not commit:
            if code is None:
                raise Stop(TOO_SLOW)
            if self.pa.WALL_IN.search(why) or run_op.wall_words(why):
                raise Stop(self.pa.wall_refusal(self.ws) or run_op.WALL_SAYS)
            raise Stop(self.pa.LOCK_REFUSAL if why.startswith(self.pa.LOCK_REFUSAL) else NOT_TAKEN)
        return commit

    def commit_of(self) -> str:
        """The one commit whose last words carry this operation's id, or ""."""
        out = self.git("log", "--format=%H%x00%B%x01", "--fixed-strings", "--grep", "Garrick-Op: " + self.op).decode("utf-8", "replace")
        for one in out.split("\x01"):
            sha, _, body = one.strip().partition("\0")
            if re.search(r"(?m)^Garrick-Op: %s$" % self.op, body.strip().split("\n\n")[-1]):
                return sha
        return ""

    def saved(self, commit: str, rel: str) -> None:
        a = self.ask
        folder, name = rel.rsplit("/", 1)
        bits = folder.split("/")
        where = " / ".join(bits[:1] + (bits[2:] if bits[1:2] == ["Threads"] else bits[1:]))
        note = " " + a["note"] if a.get("note") else ""
        made.remember_file(self.state, {"workspace": str(self.ws), "zone": self.zone, "grant": a["short"], "id": self.op}, commit, rel, a["sha256"])
        self.end("saved", "Saved as \"%s\" in %s, %s. %s, SHA-256 %s. %s%s" % (name, self.zone, where, size_said(a["size"]), a["sha256"], self.origin(a["origin"], name), note),
                 commit=commit, file=name, place=where, sha256=a["sha256"], size=a["size"])

    @staticmethod
    def origin(o: dict, name: str) -> str:
        """Who wrote it, as a note says it. Where a note says that the connection also reaches a walled zone, a file that the wall check does not read inside says that too."""
        if o.get("outside") and os.path.splitext(name)[1].lower() not in READ_INSIDE:
            return "%s %s" % (marks.line(dict(o, outside=False)), UNREAD)
        return marks.line(o)

    def settle(self) -> None:
        """A save whose process died: done where the history says so, else taken away again."""
        rec = self.record()
        if rec.get("state") not in OPEN:
            return
        with self.pa.zone_lock(self.zdir):
            commit, leaves = self.commit_of(), rec.get("leaves") or {}
            if commit:
                files = made.git(self.zdir, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z", commit).decode("utf-8", "surrogateescape").split("\0")
                self.saved(commit, made.spelled(self.zdir, files[0]))
                return
            gd = self.git("rev-parse", "--absolute-git-dir").decode("utf-8", "surrogateescape").strip()
            if gd and os.path.lexists(os.path.join(gd, "index.lock")) and time.time() - float(rec.get("started") or 0) < 600:
                raise Stop("")                                      # a commit may be running still: the next look settles it
            if leaves:
                try:
                    fd = file_text.Walk(str(self.ws), self.zone, leaves["folder"], self.lib).folder()
                except file_text.Gone:
                    fd = None
                if fd is not None:
                    self.gone(fd, leaves["hidden"])
                    if leaves.get("name"):
                        rel = "/".join(list(leaves["folder"]) + [leaves["name"]])
                        if not self.git("ls-tree", "-z", "HEAD", "--", rel):
                            self.gone(fd, leaves["name"], leaves["sha256"])
                            self.pa.unstage_after_lock(self.zdir, ":(literal)" + rel)
                    os.close(fd)
            self.end("refused", STOPPED)


def refused(save: Save, e: Exception) -> None:
    if isinstance(e, Stop):
        say = str(e)
    elif isinstance(e, save.pa.Refused):
        say = BUSY
    elif isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
        say = FULL
    else:
        say = NOT_WRITTEN
    save.end("refused", say)


def settled(ask: dict) -> int:
    save = Save(ask)
    try:
        save.settle()
    except (Stop, save.pa.Refused):
        return 1
    return 0


def done(ask: dict) -> int:
    save = Save(ask)
    try:
        if save.record().get("state") == "running":
            save.run()
    except Exception as e:
        if save.kept:
            return 1                                                # in the history already: `settle` says so
        refused(save, e)
    finally:
        try:
            os.unlink(ask["path"])
            os.rmdir(os.path.dirname(ask["path"]))
        except OSError:
            pass
    return 0


def main() -> int:
    ask = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    folder = Path(ask["state"]) / "operations"
    if not re.fullmatch(r"[0-9a-f]{16}", ask["op"]):
        return 2
    run = os.open(str(folder / (ask["op"] + ".run")), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(run, fcntl.LOCK_EX | (fcntl.LOCK_NB if ask["do"] == "settle" else 0))
        return settled(ask) if ask["do"] == "settle" else done(ask)
    except BlockingIOError:
        return 0                                                    # it is alive
    finally:
        os.close(run)


if __name__ == "__main__":
    sys.exit(main())
