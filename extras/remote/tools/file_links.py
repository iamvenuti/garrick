"""file_links.py: the links that take one file out of the workspace, or one file into it (#951, #1017).

A link is the only thing of Garrick's that works without a sign-in, so it is small in every way: 32 random bytes, of which only the digest is
kept, good for ten minutes, for one file or one place, and a few open at once for each connection. The links are kept in the memory of the
service and nowhere else, so a restart ends them all.

**It is asked at each use, never remembered.** `alive` takes the owner's settings as they stand: the service is on, the grant is there, its reach
is the one the link was made under (the chat's own handle says so), the owner changed no setting since (`kept_now`), so a pause or a zone turned off ends it however short it was, the zone may still be read, and written for a file that comes in, and
the switch for files is on. A watcher asks the same every second for as long as there is a link, so one that died stays dead, also
when the owner turns the thing on again.

`find` gives None for a link that is wrong, old, used up or dead, and never says which. Standard library only.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import sys
import threading
import time

from . import file_reach

sys.dont_write_bytecode = True

SECONDS = 600                       # how long a link is good for
OPEN = 5                            # links of one connection at once
DOWNLOADS = 5                       # times a file is sent from one link; one that breaks off counts
ATTEMPTS = 5                        # uploads begun on one link; one that breaks off leaves it open
SECRET = re.compile(r"[A-Za-z0-9_-]{43}\Z")
OUT, IN = "file", "upload"          # the two kinds, and the first part of their addresses
MOST = {OUT: DOWNLOADS, IN: ATTEMPTS}


class Link:
    """One link: what it is for and who asked for it. Its secret is not here."""

    def __init__(self, kind, session, zone, handle, **what):
        self.kind, self.zone, self.handle = kind, zone, handle
        self.ws, self.grant, self.classes = session.workspace, session.grant_id, tuple(session.classes)
        self.id, self.what = what.pop("id", None) or secrets.token_hex(8), what
        self.uses, self.busy = 0, False
        self.kept = file_reach.kept_now(self.grant)                 # before the link is there: a pause, or a change of a zone, from here on ends it
        self.until = self.until_by_the_machine = 0.0


class Links:
    def __init__(self):
        self.lock = threading.Lock()
        self.start("", lambda: False)

    def start(self, base, active, clock=time.time, ended=None):
        """For the start of the service: no link is open. `active()` says whether it may serve, `ended(link)` is told of a link that ended unused."""
        with self.lock:
            self.base, self.active, self.clock = str(base or "").rstrip("/"), active, clock
            self.ended = ended or (lambda link: None)
            self.kept, self.watcher = {}, None

    @staticmethod
    def digest(secret) -> str:
        return hashlib.sha256(str(secret).encode("utf-8", "replace")).hexdigest()

    def session(self, link):
        """The Session behind a link as it stands now, or None for a link that is dead."""
        try:
            if not self.active() or self.clock() >= link.until or time.monotonic() >= link.until_by_the_machine or link.kept != file_reach.kept_now(link.grant):
                return None
            session = file_reach.session_now(link.ws, link.grant, link.classes, link.handle)
            return session if file_reach.may(session, link.zone, link.kind == IN) else None
        except Exception:
            return None

    def make(self, link) -> str:
        """The address of a new link, or "" where the connection has as many open as it may."""
        secret = secrets.token_urlsafe(32)
        self.sweep()
        with self.lock:
            if not self.base or sum(1 for k in self.kept.values() if k.grant == link.grant) >= OPEN:
                return ""
            link.until, link.until_by_the_machine = self.clock() + SECONDS, time.monotonic() + SECONDS
            self.kept[self.digest(secret)] = link
            if self.watcher is None:
                self.watcher = threading.Thread(target=self.watch, args=(self.kept,), daemon=True)
                self.watcher.start()
        return "%s/%s/%s" % (self.base, link.kind, secret)

    def find(self, kind, secret):
        """The link, alive now and not in use, or None. One that is found dead is gone from here on."""
        if not isinstance(secret, str) or not SECRET.match(secret):
            return None
        with self.lock:
            link = self.kept.get(self.digest(secret))
        if link is None or link.kind != kind:
            return None
        if self.session(link) is None:
            self.drop(link)
            return None
        return None if link.busy or link.uses >= MOST[kind] else link

    def known(self, kind, secret) -> bool:
        """Whether an address is one of a link that is kept: one digest and one look, and nothing of the settings. For the count of requests alone."""
        if not isinstance(secret, str) or not SECRET.match(secret):
            return False
        link = self.kept.get(self.digest(secret))
        return link is not None and link.kind == kind

    def take(self, link) -> bool:
        """Count one use, before anything is sent or received, so that no two take the last one."""
        with self.lock:
            if link not in self.kept.values() or link.busy or link.uses >= MOST[link.kind]:
                return False
            link.uses += 1
            link.busy = link.kind == IN
            return True

    def sent(self, link) -> None:
        """A download has its copy: from here its use is gone, and the last one ends the link."""
        if link.uses >= DOWNLOADS:
            self.spend(link)

    def without(self, link) -> dict:
        for key in [k for k, v in self.kept.items() if v is link]:
            del self.kept[key]
        return self.kept

    def give_back(self, link, used=True) -> None:
        """An upload that broke off leaves the link open, for as many as it may have. `used` is False where this Mac was busy: that use does not count."""
        with self.lock:
            link.busy = False
            link.uses -= 0 if used else 1
        if link.kind == IN and link.uses >= ATTEMPTS:
            self.drop(link)

    def spend(self, link) -> bool:
        """End a link that did its work. True for the one that ended it."""
        with self.lock:
            there = link in self.kept.values()
            self.without(link)
        return there

    def drop(self, link) -> None:
        """End a link that did not: what waits for it is told."""
        if self.spend(link):
            try:
                self.ended(link)
            except Exception:
                pass

    def sweep(self) -> None:
        with self.lock:
            links = list(self.kept.values())
        for link in links:
            if self.session(link) is None:
                self.drop(link)

    def watch(self, kept) -> None:
        while True:
            time.sleep(1)
            self.sweep()
            with self.lock:
                if self.kept is not kept:                           # another service began
                    return
                if not kept:
                    self.watcher = None
                    return


LINKS = Links()
