"""files_in.py: the one way a file comes into the workspace, and the tools over it: `save_file`, `upload_link` and `file_link` (#1017, #951).

    save_file     a small file, with its content in the call
    upload_link   an address where the owner sends one larger file for one place
    file_link     an address that gives one file of `list_files` whole, as it is

**One way in.** Whatever brings a file, `Coming.take` lets it through or not. The connection may write in the zone and its switch for files is on,
the place is one that `list_files` finds by its name, the name is a plain file name, and the content is what the name says and does no
known harm (file_check.py, a process of its own). Then file_save.py, another process, asks the permission again under the zone's lock and
makes one new file and one commit. The bytes are never kept by the service: they stand in a private folder of the service until the file is saved
or refused, and go then.

**The record.** A save is an operation as every other change is, in the same store, so `status` gives its receipt: the name it got, the place, the
size, the SHA-256 and who wrote it. A file cannot carry the mark a note carries, so its origin stands in the receipt, in the record of what each
connection made (made.py) and in the words of the commit.

**The operation id** of `save_file` is the assistant's own. The same request sent again, also at the same moment, gives the first receipt; the same id
with another name, place or content is refused. Standard library only.
"""

from __future__ import annotations

import base64
import binascii
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import common, file_check, file_links, file_reach, file_text, files, reads, run_op, saves, true_name, writes

sys.dont_write_bytecode = True

VERB = file_reach.VERB
SAVER = Path(__file__).resolve().with_name("file_save.py")           # started by its path, and never imported here
INLINE = 90 * 1024                  # the most one call carries: base64 and the rest of the request stay under the 128 KB of limits.BODY_KB
MOST = file_check.FILE_LIMIT        # and the most an upload does
NAMES = ("save_file", "upload_link", "file_link")
WRITES = ("save_file", "upload_link")                            # what a connection that only reads does not list
HOW_LARGE = "about 90 KB"
OFF = file_reach.OFF
TOO_BIG = "That file is too large for one call, which takes %s. Nothing was saved. Call upload_link and give the owner the page: it takes a file of up to 25 MB." % HOW_LARGE
NOT_BASE64 = "content is the whole file in base64. Nothing was saved."
OTHER_CONTENT = "That operation id belongs to another file, name or place. Nothing was saved. Use a new one."
WAITING = "Nothing has arrived yet. The upload page works for ten minutes from when it was made."
ENDED = "The upload page has ended, and no file arrived. Nothing was saved. Ask for a new one."
GONE_FOLDER = "That place is not there any more, or it is no plain folder. No page was made."
TOO_MANY = "This connection has %d links open, which is the most at once. Each ends by itself in ten minutes." % file_links.OPEN
NO_ADDRESS = "Remote access has no address, so there is no link to give."


def off() -> dict:
    return common.refusal("files_off", OFF)


def unlisted(grant_id, reader=False) -> tuple:
    """The tools a connection does not list: all of them where its switch is off, and what saves where it only reads."""
    return (WRITES if reader else ()) if file_reach.switched_on(grant_id) else NAMES


def incoming(state=None) -> Path:
    return common.private_dir(Path(state or common.state_root()) / "incoming")


def standing(op) -> Path:
    """Where the bytes of one save stand until it is done: a file of its own in a private folder of its own."""
    return common.private_dir(incoming() / op) / "file"


def put_away(op) -> None:
    shutil.rmtree(str(incoming() / op), ignore_errors=True)


class Coming:
    """The way in for one call of one connection."""

    def __init__(self, session, store=None):
        self.session = session
        self.w = writes.Writes(session, store)
        self.store = self.w.store

    # ------------------------------------------------------------ before anything is written

    def refused(self):
        """Why this connection may not send any file, or None."""
        if getattr(self.session, "kind", "") == "reader" or "write" not in self.session.classes:
            return common.refusal("read_only", common.READ_ONLY_SAY)
        return None if file_reach.switched_on(self.session.grant_id) else off()

    def place(self, place):
        """(the zone, the folders from it down to the place, its name, None), or the refusal last. Found as `list_files` finds it."""
        zone, full, why = reads.Reads(self.session).find_place(place)
        if zone is None:
            return None, None, "", why
        if not self.w.may_write(zone) or not file_reach.may(self.session, zone, True):
            return None, None, "", common.write_reach_refusal()
        bits = full.split("/")[1:]
        if not bits:
            return None, None, "", common.said(files.NAME_ONE)
        project, thread, why = true_name.place(self.w.ws / "Zones" / zone, *bits)
        if why:
            return None, None, "", common.said(why)
        return zone, [project, "Threads", thread] if thread else [project], "/".join(x for x in (zone, project, thread) if x), None

    def checked(self, path, name) -> dict:
        """What file_check.py says of a file that stands at `path`."""
        return files.in_a_process(files.WORKER.with_name("file_check.py"), Path(path).parent,
                                  lambda work: {"path": str(path), "name": name})

    # ------------------------------------------------------------ the one way in

    def begin(self, op, zone, digest, about) -> dict:
        """The record of a save that waits for its file or runs, in the form every operation has. The caller holds its lock."""
        rec = self.w.record(op, VERB, zone, {"place": about["place"]}, digest, {"would": "Save a file."})
        rec.update(state="running", started=time.time(), file=about)
        rec.pop("would")
        self.store.write(op, rec)
        return rec

    def take(self, rec, path, handle, wait=None) -> None:
        """A file that was let through goes to file_save.py, which lives on by itself. What it leaves unsettled is settled after it."""
        about = rec["file"]
        ask = dict(about, do="save", state=str(self.store.root.parent), op=rec["id"], workspace=str(self.w.ws), zone=rec["zone"], path=str(path),
                   grant=self.session.grant_id, short=rec["grant"], classes=sorted(self.session.classes), handle=handle, origin=rec["origin"], hash=rec["hash"])
        worker = started(ask)
        threading.Thread(target=after, args=(self.store, rec["id"], worker), daemon=True).start()

    def save(self, place, name, content, operation_id, handle=None):
        """`save_file`: the check first, then the record, then the save. A second call with the same id waits for the first one's lock."""
        why = self.refused()
        if why is not None:
            return why
        if not (isinstance(operation_id, str) and saves.ID.match(operation_id)):
            return writes.say("not_saved", saves.BAD_ID)
        clean, why = file_reach.clean_name(self.w.ws, name)
        if why:
            return writes.say("not_saved", why + " Nothing was saved.")
        if not isinstance(content, str) or not content.strip():
            return writes.say("not_saved", NOT_BASE64)
        if len(content) > INLINE * 4 // 3 + 4096:
            return writes.say("too_large", TOO_BIG)
        try:
            data = base64.b64decode("".join(content.split()), validate=True)
        except (binascii.Error, ValueError):
            return writes.say("not_saved", NOT_BASE64)
        if len(data) > INLINE:
            return writes.say("too_large", TOO_BIG)
        zone, parts, full, why = self.place(place)
        if why is not None:
            return why
        sha = hashlib.sha256(data).hexdigest()
        digest = writes.payload_hash(VERB, zone, {"place": parts, "name": clean, "sha256": sha})
        op = hashlib.sha256(("file:%s:%s" % (self.w.grant, operation_id)).encode("utf-8")).hexdigest()[:16]
        self.store.tidy()
        with self.store.locked(op):
            if self.store.exists(op):
                rec = self.store.read(op)
                if rec is None or rec.get("grant") != self.w.grant:
                    return writes.say("not_saved", "That operation id cannot be used. Nothing was saved. Use a new one.")
                if self.w.of_another_zone(rec):
                    return writes.say(common.OTHER_ZONE, common.OTHER_ZONE_SAY)
                if rec.get("hash") != digest:
                    return writes.say("changed", OTHER_CONTENT)
                return self.again(rec)
            path = standing(op)
            try:
                fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                got = self.checked(path, clean)
                if "say" in got:
                    put_away(op)
                    return writes.say("not_saved", got["say"] + " Nothing was saved.")
                rec = self.begin(op, zone, digest, {"place": parts, "name": clean, "sha256": sha, "size": len(data), "note": got.get("note", "")})
                self.take(rec, path, handle or self.session.new_handle())
            except OSError as e:
                put_away(op)
                words = file_reach.FULL if e.errno in (errno.ENOSPC, errno.EDQUOT) else file_reach.NOT_WRITTEN
                if self.store.exists(op):                           # the process did not start
                    ended(self.store, op, "refused", words)
                return writes.say("not_saved", words)
            return self.view(rec)

    def again(self, rec) -> dict:
        out = self.view(rec)
        if rec.get("finished"):
            made = time.strftime("%Y-%m-%d at %H:%M", time.localtime(float(rec.get("created") or 0)))
            out = dict(out, repeated=True, say="%s %s" % (out["say"], saves.EARLIER % made))
        return out

    def view(self, rec) -> dict:
        """The receipt as `status` gives it, with the facts of the file beside the words."""
        out, got = self.w.view(rec), rec.get("receipt") or {}
        if out["state"] == "saved":
            out.update((k, got[k]) for k in ("file", "place", "size", "sha256") if k in got)
        return out

    def look(self, op) -> dict:
        """How far a save is, for the runner's wait."""
        rec = self.store.read(op)
        return self.view(rec) if rec else writes.say("not_found", writes.NOT_FOUND)

    # ------------------------------------------------------------ an upload page

    def page(self, place, name=None) -> dict:
        """`upload_link`: an address for one file and one place, and the operation that waits for it."""
        why = self.refused()
        if why is not None:
            return why
        zone, parts, full, why = self.place(place)
        if why is not None:
            return why
        if name:                                                    # what the owner is about to send, where the chat knows it: refused before there is a link
            why = file_reach.clean_name(self.w.ws, name)[1]
            if why:
                return writes.say("not_saved", why + " No page was made.")
        try:
            walk, fd = file_text.way_in(str(self.w.ws), zone, parts)
            try:
                named = {"at": list(walk.place), "is": file_text.what_it_is(fd)}        # the save goes to this folder or to none
            finally:
                os.close(fd)
        except (file_text.Gone, OSError):
            return writes.say("not_saved", GONE_FOLDER)
        folder = file_text.folder_said(walk.place)
        links = file_links.LINKS
        if not links.base:
            return common.refusal("not_available", NO_ADDRESS)
        link = file_links.Link(file_links.IN, self.session, zone, self.session.new_handle(), place=parts, named=named)
        self.store.tidy()
        with self.store.locked(link.id):                            # the record first: a link that works always has one
            rec = self.w.record(link.id, VERB, zone, {"place": parts}, writes.payload_hash(VERB, zone, {"place": parts, "link": link.id}), {"would": "Save a file."})
            rec.pop("would")
            rec.update(state="waiting", file={"place": parts}, receipt={"ok": False, "say": WAITING})
            self.store.write(link.id, rec)
        url = links.make(link)
        if not url:
            finish(self.store, link.id, "refused", TOO_MANY)
            return common.refusal("too_many", TOO_MANY)
        return {"link": url, "operation_id": link.id, "place": full, "folder": folder, "minutes": file_links.SECONDS // 60,
                "say": "Give the owner this link, and say beside it, in the same message: \"The file goes to %s, in the folder %s.\" The page names no place, because whoever has the "
                       "link sees it, and it tells the owner to look for the place beside the link. It takes one file of up to 25 MB and works for ten minutes. Whoever has the link can use it, "
                       "so give it to nobody else. Ask for the status with this operation id to hear what arrived." % (full, folder)}

    def looked_at(self, path, given) -> tuple:
        """(the name it gets, what the check says) of a file that stands whole at `path`. Before the link is spent: a Mac that is busy uses up nothing."""
        clean, why = file_reach.clean_name(self.w.ws, given)
        return clean, {"say": why} if why else self.checked(path, clean)

    def arrived(self, link, path, clean, got) -> str:
        """The one file an upload page received, whole, at `path`, and what `looked_at` said of it: "" when it is on its way into the zone, else why not.
        The link is spent already, so whatever goes wrong here ends the record too."""
        try:
            return self.on_its_way(link, path, clean, got)
        except Exception as e:
            words = file_reach.FULL if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT) else file_reach.NOT_WRITTEN
            put_away(link.id)
            finish(self.store, link.id, "refused", words)
            return words

    def on_its_way(self, link, path, clean, got) -> str:
        op = link.id
        if "say" in got:
            put_away(op)
            finish(self.store, op, "refused", got["say"] + " Nothing was saved.")
            return got["say"]
        sha, size = hashlib.sha256(), 0
        with open(str(path), "rb") as f:
            for piece in iter(lambda: f.read(1024 * 1024), b""):
                sha.update(piece)
                size += len(piece)
        with self.store.locked(op):
            rec = self.store.read(op)
            if not rec or rec.get("state") != "waiting":
                put_away(op)
                return file_reach.DENIED
            if not link.what.get("named"):                          # a link that keeps no folder is a dead one
                put_away(op)
                ended(self.store, op, "refused", ENDED)
                return ENDED
            rec.update(state="running", started=time.time(), receipt=None,
                       file={"place": link.what["place"], "named": link.what["named"], "name": clean, "sha256": sha.hexdigest(), "size": size, "note": got.get("note", "")})
            self.store.write(op, rec)
            self.take(rec, path, link.handle)
        return ""


# ---------------------------------------------------------------- a file that goes out

def link_out(session, id):
    """`file_link`: an address that gives one file whole, with the size and the SHA-256 of what it will give."""
    if not file_reach.switched_on(session.grant_id):
        return off()
    zone, got = files.Files(session).whole(id)
    if got.get("gone"):
        return common.said(common.NOT_GIVEN)
    if "say" in got:
        return common.said(got["say"])
    links = file_links.LINKS
    if not links.base:
        return common.refusal("not_available", NO_ADDRESS)
    link = file_links.Link(file_links.OUT, session, zone, session.new_handle(), file=str(id), sha256=got["sha256"], size=got["size"], name=got["file"])
    url = links.make(link)
    if not url:
        return common.refusal("too_many", TOO_MANY)
    return common.seen({"link": url, "file": got["name"], "size": got["size"], "sha256": got["sha256"], "minutes": file_links.SECONDS // 60,
                        "say": "Give the owner this link to %s, %s. It works for ten minutes and for %d downloads. Whoever has the link can use it, so give it to nobody else."
                               % (got["name"], files.size_said(got["size"]), file_links.DOWNLOADS)}, zone, id)


def copy_of(link):
    """(the bytes a download link gives, open and already without a name on the disk; None) for the very file the link was made for, or (None, why): "gone"
    for one that this connection may not have any more or that changed, else words."""
    session = file_links.LINKS.session(link)
    held = []

    def take(work, got):
        if got.get("sha256") == link.what["sha256"] and got.get("size") == link.what["size"]:
            held.append(open(str(work / "whole"), "rb"))            # its folder goes now, and the bytes stay for as long as this is open
    if session is None:
        return None, "gone"
    _, got = files.Files(session).whole(link.what["file"], take)
    return (held[0], None) if held else (None, got.get("say") or "gone")


# ---------------------------------------------------------------- the process that saves, and what follows it

def started(ask):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "GARRICK_JOBS_DIR", "GARRICK_REMOTE_HOME", "GIT_CONFIG_GLOBAL",
                                      "GIT_CONFIG_NOSYSTEM", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL") if k in os.environ}
    p = subprocess.Popen([run_op.python(), "-B", str(SAVER)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True, env=env, cwd=ask["workspace"])
    try:
        p.stdin.write(json.dumps(ask).encode("utf-8"))
        p.stdin.close()
    except OSError:
        pass                                                        # it ended at once: `after` settles the record
    return p


def after(store, op, worker) -> None:
    worker.wait()
    for _ in range(5):
        rec = store.read(op)
        if not rec or rec.get("state") not in file_reach.OPEN:
            break
        settle(store, rec)
        time.sleep(1)
    put_away(op)


def settle(store, rec) -> None:
    """A save whose process is gone, by the zone's own history: done, or taken away again (file_save.Save.settle)."""
    about = rec.get("file") or {}
    if "name" not in about or store.worker_alive(rec["id"]):
        return
    try:
        started(dict(about, do="settle", state=str(store.root.parent), op=rec["id"], workspace=rec["workspace"], zone=rec["zone"], path="", short=rec["grant"],
                     origin=run_op.origin_of(rec), hash=rec["hash"])).wait(120)
    except (OSError, subprocess.SubprocessError):
        pass


def ended(store, op, state, words) -> None:
    """The end of a record that nothing else will end. The caller holds its lock."""
    rec = store.read(op)
    if rec and rec.get("state") in ("waiting", "running"):
        rec.update(state=state, receipt={"ok": False, "say": words}, finished=time.time())
        store.write(op, rec)


def finish(store, op, state, words) -> None:
    with store.locked(op):
        ended(store, op, state, words)


def link_ended(link) -> None:
    """What waits for an upload page that ended with nothing is told so."""
    if link.kind == file_links.IN:
        finish(writes.Store(), link.id, "refused", ENDED)


def clear_left_over() -> None:
    """For the start of the service, when no link is open: what an upload that was cut off left behind goes, a page that waited has ended, and a save
    that was cut off is settled, beside the service because it may wait for the zone. A save that still runs, in its own process, is left alone."""
    store, cut_off = writes.Store(), []
    for rec in list(store.all()):
        if rec.get("verb") != VERB:
            continue
        if rec.get("state") == "waiting":
            finish(store, rec["id"], "refused", ENDED)
        elif rec.get("state") in file_reach.OPEN:
            cut_off.append(rec)
    for left in incoming().iterdir():
        if re.fullmatch(r"[0-9a-f]{16}", left.name) and store.worker_alive(left.name):
            continue
        shutil.rmtree(str(left), ignore_errors=True) if left.is_dir() and not left.is_symlink() else left.unlink()
    threading.Thread(target=lambda: [settle(store, rec) for rec in cut_off], daemon=True).start()
