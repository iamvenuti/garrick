"""The band's update as the app starts it (#898, #1056): the whole step, in a home of its own.

The app sends `band-update` to System/status/page_action.py, which runs System/tools/release.py, which downloads the
release the workspace runs and runs its update with --band. Here the workspace is a real install, HOME is a folder
of the test's own, and the download is a stand-in that serves this repository's own files (no network). On a Mac the
whole chain also runs under sandbox-exec, which refuses any write to the account's real assistant settings, band and
app, and any network. The hashes of the real band and settings are compared before and after.

    python3 -m unittest test_band_app      (from tests/)
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))
import install  # noqa: E402
from shared_install import SharedInstall  # noqa: E402
from test_update import case_env, install_example  # noqa: E402

SHARED = SharedInstall(install_example)

RELEASE = "0.200.0"                          # the release the server updated the workspace to
NEW = ("bbbb222", "2026-12-30")              # its commit and date
OLD = ("aaaa111", "2026-11-01")              # what the band on this computer still is
BAND = "extras/mods/garrick-band"

# The download's stand-in, loaded by every Python the chain starts (PYTHONPATH): urlopen answers from a folder of ZIPs
# and records each URL asked. Anything it has no file for fails as an unreachable network does.
STAND_IN = """\
import io, os, urllib.error, urllib.request


def urlopen(request, *args, **kwargs):
    url = getattr(request, "full_url", request)
    with open(os.environ["STAND_IN_LOG"], "a") as f:
        f.write(url + "\\n")
    path = os.path.join(os.environ["STAND_IN_DIR"], url.rsplit("/", 1)[-1])
    if os.path.exists(os.environ["STAND_IN_DIR"] + "/offline") or not os.path.isfile(path):
        raise urllib.error.URLError("no network in this test")
    with open(path, "rb") as f:
        return io.BytesIO(f.read())


urllib.request.urlopen = urlopen
"""

# What the app is to page_action.py: its own bundle is what page_route() checks, and no test builds one for this.
APP = """\
import sys
ws = sys.argv[1]
sys.path.insert(0, ws + "/System/status")
import page_action
page_action.page_route = lambda ws: True
sys.exit(page_action.main(["--workspace", ws, "--via", "page"]))
"""


def setUpModule():
    SHARED.make()


def tearDownModule():
    SHARED.close()


def account_home():
    return install.account_home()


def digest(path):
    """A hash of a file, or of every file under a folder; "" when there is nothing."""
    path = Path(path)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    h = hashlib.sha256()
    found = False
    for f in sorted(path.rglob("*")) if path.is_dir() else []:
        if f.is_file():
            found = True
            h.update(str(f.relative_to(path)).encode("utf-8", "surrogateescape") + b"\0" + f.read_bytes())
    return h.hexdigest() if found else ""


def real_band():
    """The account's own assistant settings, the band its settings name and the copy an install keeps, each as a hash.
    Read only, and nothing else of the account's home."""
    home = account_home()
    settings = home / ".claude" / "settings.json"
    found = {"settings": digest(settings), "kept": digest(home.joinpath(*install.KEPT_RELEASE, BAND))}
    try:
        value = json.loads(settings.read_text(encoding="utf-8"))["env"]["CLAUDE_CODE_PLUGIN_DIRS"]
    except (OSError, ValueError, KeyError, TypeError):
        return found
    for entry in re.split(r"[:,]", value):
        if entry.rstrip("/").endswith("garrick-band"):
            found[entry] = digest(Path(os.path.expanduser(entry.replace("~", str(home), 1))))
    return found


def files_of_repo():
    """This repository's files, the ones git would ship and the new ones not yet committed."""
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-co", "--exclude-standard", "-z"],
                            capture_output=True, check=True).stdout.decode("utf-8", "surrogateescape")
    return [f for f in listed.split("\0") if f and (REPO / f).is_file() and not (REPO / f).is_symlink()]


def version_text(commit, date):
    return "# Which Garrick\ncommit: %s\ndate: %s\n" % (commit, date)


def changelog(release):
    return "# Changelog\n\n## [%s] - 2026-12-30\n\n- A change.\n" % release


def write_download(dest, release, version):
    """A Garrick download of `release` at the folder `dest`: this repository's files with a VERSION and a CHANGELOG."""
    for rel in files_of_repo():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, target)
    (dest / "VERSION").write_text(version_text(*version), encoding="utf-8")
    (dest / "CHANGELOG.md").write_text(changelog(release), encoding="utf-8")


def zipped(folder):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, "garrick/" + str(f.relative_to(folder)))
    return out.getvalue()


class Computer(unittest.TestCase):
    """A computer whose workspace says it runs RELEASE, and whose band is the one from before it."""

    def setUp(self):
        self.base = SHARED.copy()
        self.addCleanup(SHARED.release)
        self.ws = self.base / "ws"
        self.home = self.base / "home"
        self.downloads = self.base / "downloads"
        self.downloads.mkdir()
        self.kept = self.home.joinpath(*install.KEPT_RELEASE)
        self.log = self.base / "asked.log"
        stand = self.base / "stand-in"
        stand.mkdir()
        (stand / "sitecustomize.py").write_text(STAND_IN, encoding="utf-8")
        claude = self.base / "bin" / "claude"
        claude.parent.mkdir()
        claude.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        claude.chmod(0o755)
        (self.base / "app.py").write_text(APP, encoding="utf-8")
        self.env = case_env(self.base)
        for name in ("GARRICK_NO_OUTSIDE", "GARRICK_CMUX", "GARRICK_HOME", "GARRICK_HARNESS", "CMUX_SURFACE_ID"):
            self.env.pop(name, None)
        self.env.update(GARRICK_CLAUDE=str(claude), GARRICK_INSTALL_APP="off", GARRICK_JOBS_DIR=str(self.base / "jobs"),
                        PYTHONPATH=str(stand), STAND_IN_DIR=str(self.downloads), STAND_IN_LOG=str(self.log))
        self.release()
        self.old_band()

    # ----- what stands on this computer

    def release(self, release=RELEASE, version=NEW):
        """The download of `release`, and the workspace's copy of its stamp and notes, as a sync brings them."""
        tree = self.base / ("tree-" + release) / "garrick"
        if not tree.is_dir():
            write_download(tree, release, version)
        (self.downloads / ("v%s.zip" % release)).write_bytes(zipped(tree))
        (self.ws / "System" / "garrick-changelog.md").write_text(changelog(release), encoding="utf-8")
        stamp = self.stamp()
        stamp.update(commit=version[0], date=version[1])
        self.write_stamp(stamp)

    def stamp(self):
        return json.loads((self.ws / "System" / "garrick-version.json").read_text(encoding="utf-8"))

    def write_stamp(self, data):
        (self.ws / "System" / "garrick-version.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def old_band(self):
        """The copy an install keeps, of the release before, and the settings line that names its band."""
        write_download(self.kept, "0.199.0", OLD)
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(self.kept / BAND)}}), encoding="utf-8")

    # ----- the app

    def sandbox(self):
        """sandbox-exec, where this Mac has it: no write to the account's own assistant, band or app, and no network."""
        if sys.platform != "darwin" or not shutil.which("sandbox-exec"):
            return []
        home = account_home()
        denied = " ".join('(subpath "%s")' % (home / name) for name in (".claude", ".codex", ".config", "Library", "Applications", "Garrick"))
        profile = "(version 1)(allow default)(deny file-write* %s)(deny network*)" % denied
        return ["sandbox-exec", "-p", profile]

    def app_asks(self, request):
        r = subprocess.run(self.sandbox() + [sys.executable, "-I", "-B", str(self.base / "app.py"), str(self.ws)],
                           input=json.dumps(request), capture_output=True, text=True, env=self.env, timeout=600)
        try:
            return json.loads(r.stdout)
        except ValueError:
            self.fail("no reply: %s %s" % (r.stdout, r.stderr))

    def asked(self):
        return self.log.read_text().splitlines() if self.log.is_file() else []

    def downloads_asked(self):
        return [u.rsplit("/", 1)[1] for u in self.asked() if u.endswith(".zip")]

    def band_commit(self):
        return (self.kept / "VERSION").read_text(encoding="utf-8").split("commit: ")[1].split()[0]


class TestTheStepStaysInItsHome(Computer):
    def test_the_apps_band_update_reaches_no_home_but_its_own(self):
        before = real_band()
        reply = self.app_asks({"verb": "band-update"})
        self.assertTrue(reply["ok"], reply)
        self.assertEqual("The Garrick band is up to date. New Claude Code sessions show it.", reply["say"], reply)
        self.assertEqual(NEW[0], self.band_commit())                    # the band of this home was brought up to date
        self.assertEqual(["v%s.zip" % RELEASE], self.downloads_asked())
        self.assertEqual(before, real_band())                           # and the account's was not touched


if __name__ == "__main__":
    unittest.main()
