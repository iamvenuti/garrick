"""One install per test module, copied for each test (T1, 0.97.0).

A module whose tests each need a freshly installed workspace pays for the install once: `setUpModule` makes
the master, and each test gets a copy of it (`shutil.copytree`, symlinks kept as links), so each test still
has a workspace of its own and the same assertions run against it.

The copy is made at the very path the master was installed at, so every absolute path the installer
writes into the tree (git's config, the hooks, the assistants' settings, the status page's places) is
true in the copy too: the master is installed at that path, then moved aside, and each test's copy is
put back there and removed when the test ends.

No test may write the master. It is hashed whole when it is made and again when the module ends, and a
master that changed fails the module.

    SHARED = SharedInstall(make)           make(base) installs into base, as the test's own setUp did
    def setUpModule(): SHARED.make()
    def tearDownModule(): SHARED.close()   raises when a test wrote the master
    (a module that only imports the test case gets the master at its first copy; it still needs a tearDownModule,
     `from test_update import tearDownModule`, since Python 3.9 runs module cleanups only for a module that has one)
    base = SHARED.copy()                   in setUp: a fresh copy at the master's own path
    SHARED.release()                       in tearDown
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path


def tree_hash(root: Path) -> str:
    """A hash of every entry under root: its path, its kind, its mode, and its content or its link's target."""
    h = hashlib.sha256()
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            st = os.lstat(path)
            h.update(b"%s\0%o\0" % (rel.encode("utf-8", "surrogateescape"), st.st_mode))
            if stat.S_ISLNK(st.st_mode):
                h.update(os.readlink(path).encode("utf-8", "surrogateescape"))
            elif stat.S_ISREG(st.st_mode):
                with open(path, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        h.update(block)
            h.update(b"\0")
    return h.hexdigest()


class MasterChanged(AssertionError):
    pass


class SharedInstall:
    def __init__(self, make):
        self._make = make
        self.root = None       # holds the master and the place each copy goes
        self.base = None       # the path the master was installed at, and each test's copy is put at
        self.master = None
        self.digest = None

    def make(self) -> Path:
        # Nothing is kept until the master is whole (L1): a failed install leaves no name set, so the next copy tries
        # the install again and shows its own error, and close() has no master to check.
        root = Path(tempfile.mkdtemp(prefix="garrick-shared-")).resolve()
        base, master = root / "t", root / "master"
        try:
            base.mkdir()
            self._make(base)
            os.rename(base, master)
            digest = tree_hash(master)
        except BaseException:
            shutil.rmtree(root, ignore_errors=True)
            raise
        self.root, self.base, self.master, self.digest = root, base, master, digest
        return master

    def copy(self) -> Path:
        if self.master is None:
            # A module that imports another's test case (test_split takes test_update's Case) has no setUpModule for it:
            # the master is made at its first test. Its tearDownModule checks and removes it; on Python 3.11 and later the
            # cleanup below does it too, but Python 3.9 runs module cleanups only for a module with a tearDownModule (M1).
            self.make()
            unittest.addModuleCleanup(self.close)
        if os.path.lexists(self.base):          # a copy an earlier test left behind is never reused
            shutil.rmtree(self.base, ignore_errors=True)
        shutil.copytree(self.master, self.base, symlinks=True)
        return self.base

    def release(self):
        if self.base is not None:
            shutil.rmtree(self.base, ignore_errors=True)

    def check(self):
        """Raise when the master is no longer what was installed."""
        if self.master is not None and tree_hash(self.master) != self.digest:
            raise MasterChanged("a test wrote the shared master install at %s; each test must work in its own copy" % self.master)

    def close(self):
        try:
            self.check()
        finally:
            if self.root is not None:
                shutil.rmtree(self.root, ignore_errors=True)
            self.root = self.base = self.master = self.digest = None
