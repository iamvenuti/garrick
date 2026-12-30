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
import py_compile
import re
import shutil
import subprocess
import sys
import tarfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))
import install  # noqa: E402
import update  # noqa: E402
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


def tree_entry(folder, version):
    """What release-hashes.json holds of the release at `folder`, made as update.py makes it from a tag."""
    blobs = update.copy_seen(folder)[0]
    blobs["VERSION"] = update.blob(update.version_parts((folder / "VERSION").read_bytes())[0])
    return {"commit": version[0], "date": version[1], "files": update.tree_digest(blobs)}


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
        before = real_band()                                            # the account's own, before and after every case
        self.addCleanup(lambda: self.assertEqual(before, real_band()))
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
        self.known = {}                                                 # the releases a later download records, by tag
        self.old_band()
        self.release()

    # ----- what stands on this computer

    def release(self, release=RELEASE, version=NEW):
        """The download of `release`, and the workspace's copy of its stamp and notes, as a sync brings them."""
        tree = self.base / ("tree-" + release) / "garrick"
        if not tree.is_dir():
            write_download(tree, release, version)
            record = tree / "release-hashes.json"           # as a real release records the ones before it
            hashes = json.loads(record.read_text(encoding="utf-8"))
            hashes["trees"].update(self.known)
            record.write_text(json.dumps(hashes), encoding="utf-8")
            self.known["v" + release] = tree_entry(tree, version)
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
        self.known["v0.199.0"] = tree_entry(self.kept, OLD)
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

    def app_process(self):
        return subprocess.Popen(self.sandbox() + [sys.executable, "-I", "-B", str(self.base / "app.py"), str(self.ws)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)

    def app_asks(self, request):
        p = self.app_process()
        out, err = p.communicate(json.dumps(request), timeout=600)
        r = subprocess.CompletedProcess(p.args, p.returncode, out, err)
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

SERVER = "f" * 32           # the id of the computer that ran the update
AUTO = {"verb": "band-update", "auto": True}


class Laptop(Computer):
    """The computer that got the workspace's files by sync: what the app asks at launch and at Refresh."""

    def setUp(self):
        super().setUp()
        self.ran_by(SERVER)

    def ran_by(self, computer):
        stamp = self.stamp()
        stamp.pop("updated_by", None)
        if computer is not None:
            stamp["updated_by"] = computer
        self.write_stamp(stamp)

    def my_id(self, text):
        folder = self.home / ".config" / "garrick"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "computer-id").write_text(text + "\n", encoding="utf-8")

    def launch(self):
        return self.app_asks(AUTO)

    def nothing_ran(self, reply, because=""):
        self.assertTrue(reply["ok"], reply)
        self.assertEqual("", reply["say"], reply)
        self.assertIn(because, reply.get("detail", ""))
        self.assertEqual([], self.asked())                              # no download, not even a question to GitHub
        self.assertEqual(OLD[0], self.band_commit())
        self.assertFalse((self.home / ".config" / "garrick" / "band-tried").exists())
        self.assertFalse((self.base / "jobs" / "page-actions.log").exists())


class TestTheStepRuns(Laptop):
    def workspace_files(self):
        """Every file of the workspace but git's own, so that one the step adds is seen."""
        return sorted(str(p.relative_to(self.ws)) for p in self.ws.rglob("*") if p.is_file() and not {".git", "__pycache__"} & set(p.parts))

    def test_a_stamp_that_arrived_by_sync_beside_an_older_band_brings_the_band_up_to_date(self):
        files = self.workspace_files()
        reply = self.launch()
        self.assertEqual("The Garrick band is up to date. New Claude Code sessions show it.", reply["say"], reply)
        self.assertEqual(NEW[0], self.band_commit())
        self.assertEqual(["https://github.com/iamvenuti/garrick/archive/refs/tags/v%s.zip" % RELEASE], self.asked())     # and nothing else
        self.assertEqual(files, self.workspace_files())                                      # nothing is added in the workspace
        self.assertIn("band-update", (self.base / "jobs" / "page-actions.log").read_text())   # it ran, so it is in the record
        again = self.launch()
        self.assertEqual("", again["say"], again)                                        # nothing left to do
        self.assertEqual(1, len(self.downloads_asked()))

    def test_no_network_keeps_the_old_band_and_is_tried_once_until_a_later_update(self):
        (self.downloads / "offline").write_text("")
        reply = self.launch()
        self.assertFalse(reply["ok"], reply)
        self.assertEqual("band-download", reply["plain"]["code"] if isinstance(reply.get("plain"), dict) else reply.get("failure"), reply)
        self.assertEqual(OLD[0], self.band_commit())
        asked = list(self.asked())
        (self.downloads / "offline").unlink()
        self.assertIn("tried for Garrick %s" % RELEASE, self.launch()["detail"])       # a second launch: not again
        self.assertEqual(asked, self.asked())
        self.release("0.201.0", ("cccc333", "2026-12-31"))                              # a later update arrives
        self.ran_by(SERVER)
        self.launch()
        self.assertEqual("cccc333", self.band_commit())
        self.assertEqual(["v0.200.0.zip", "v0.201.0.zip"], self.downloads_asked())
        self.launch()
        self.assertEqual(2, len(self.downloads_asked()))

    def test_two_launches_at_once_run_it_once(self):
        both = [self.app_process(), self.app_process()]
        replies = [json.loads(p.communicate(json.dumps(AUTO), timeout=600)[0]) for p in both]
        self.assertEqual(1, len(self.downloads_asked()), replies)
        self.assertEqual(1, len([r for r in replies if r["say"]]), replies)

    def own_download(self):
        """A download of the release before that the person keeps and points the settings at, not the install's copy."""
        top = self.base / "kept-by-me" / "garrick"
        write_download(top, "0.199.0", OLD)
        (self.downloads / "v0.199.0.zip").write_bytes(zipped(top))
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(top / BAND)}}), encoding="utf-8")
        return top

    def test_a_download_changed_by_hand_is_left_as_it_is_and_tried_once(self):
        top = self.own_download()
        mine = top / BAND / "hooks" / "register.tsx"
        mine.write_text("// mine\n", encoding="utf-8")
        reply = self.launch()
        self.assertEqual("", reply["say"], reply)
        self.assertIn("kept them to protect your changes", reply["detail"], reply)
        self.assertEqual("// mine\n", mine.read_text(encoding="utf-8"))
        asked = len(self.asked())
        self.launch()
        self.assertEqual(asked, len(self.asked()))

    def asides(self):
        return [p for p in self.kept.parent.iterdir() if p.name != self.kept.name]

    def left_alone(self, why):
        """The app's own step, on a kept copy it may not replace: nothing moved, nothing said, the reason kept, the old band's line to stay."""
        before = digest(self.kept)
        reply = self.launch()
        self.assertEqual("", reply["say"], reply)
        self.assertIn("The Garrick kept at %s was left as it is: " % self.kept, reply["detail"], reply)
        self.assertIn(why, reply["detail"], reply)
        self.assertEqual(before, digest(self.kept))
        self.assertEqual([], self.asides())
        self.assertEqual(OLD[0], self.band_commit())
        self.assertIn("tried for Garrick %s" % RELEASE, self.launch()["detail"])      # once a release all the same

    def test_the_apps_own_step_leaves_a_kept_copy_changed_by_hand(self):
        (self.kept / BAND / "hooks" / "register.tsx").write_text("// mine\n", encoding="utf-8")
        self.left_alone("may hold changes of yours")

    def test_the_apps_own_step_leaves_a_kept_copy_with_a_file_of_your_own(self):
        (self.kept / "extras" / "mine.txt").write_text("mine\n", encoding="utf-8")
        self.left_alone("may hold changes of yours")

    def test_the_apps_own_step_leaves_a_kept_copy_it_cannot_check(self):
        (self.kept / "VERSION").write_text(version_text("dddd444", "2026-10-01"), encoding="utf-8")
        before = digest(self.kept)
        reply = self.launch()
        self.assertEqual("", reply["say"], reply)
        self.assertIn("cannot tell whether you changed it", reply["detail"], reply)
        self.assertEqual(before, digest(self.kept))
        self.assertEqual([], self.asides())

    def test_the_button_moves_a_changed_kept_copy_aside_with_the_change_as_at_an_update(self):
        (self.kept / BAND / "hooks" / "register.tsx").write_text("// mine\n", encoding="utf-8")
        reply = self.app_asks({"verb": "band-update"})
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(NEW[0], self.band_commit())
        self.assertEqual(["// mine\n"], [(p / BAND / "hooks" / "register.tsx").read_text(encoding="utf-8") for p in self.asides()])

    def test_a_kept_copy_an_install_made_of_a_real_release_is_brought_up_to_date(self):
        archive = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "v0.113.0"], capture_output=True)
        if archive.returncode:
            self.skipTest("this clone has no v0.113.0 tag")
        download = self.base / "download-0113"
        download.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            tar.extractall(str(download))
        shutil.rmtree(str(self.kept))
        install.copy_garrick(download, self.kept)                       # as put_kept_release() copies a download
        (self.kept / "extras" / ".DS_Store").write_bytes(b"\0\0\0\1Bud1" + bytes(64))
        py_compile.compile(str(self.kept / "install.py"))               # and what Python leaves beside a module it loads
        self.assertTrue(list((self.kept / "__pycache__").glob("install.*.pyc")))
        reply = self.launch()
        self.assertEqual("The Garrick band is up to date. New Claude Code sessions show it.", reply["say"], reply)
        self.assertEqual(NEW[0], self.band_commit())

    def older_without_the_flag(self, path):
        text = subprocess.run(["git", "-C", str(REPO), "show", "v0.113.0:" + path], capture_output=True)
        if text.returncode:
            self.skipTest("this clone has no v0.113.0 tag")
        self.assertNotIn(b"--if-unchanged", text.stdout)
        return text.stdout

    def nothing_replaced(self):
        (self.kept / BAND / "hooks" / "register.tsx").write_text("// mine\n", encoding="utf-8")
        before = digest(self.kept)
        reply = self.launch()
        self.assertFalse(reply["ok"], reply)
        self.assertEqual(before, digest(self.kept))
        self.assertEqual([], self.asides())

    def test_a_workspace_release_tool_that_does_not_know_the_flag_replaces_nothing(self):
        (self.ws / "System" / "tools" / "release.py").write_bytes(self.older_without_the_flag("template/System/tools/release.py"))
        self.nothing_replaced()

    def test_a_download_whose_update_does_not_know_the_flag_replaces_nothing(self):
        tree = self.base / ("tree-" + RELEASE) / "garrick"
        (tree / "update.py").write_bytes(self.older_without_the_flag("update.py"))
        (self.downloads / ("v%s.zip" % RELEASE)).write_bytes(zipped(tree))
        self.nothing_replaced()


class TestTheStepWaits(Laptop):
    def test_the_computer_that_ran_the_update_does_nothing(self):
        """One computer, and the home server itself."""
        self.my_id(SERVER)
        self.nothing_ran(self.launch(), "this computer ran")

    def test_a_stamp_that_names_no_computer_is_unknown_and_nothing_runs(self):
        self.ran_by(None)
        self.nothing_ran(self.launch(), "no record says which computer")

    def test_an_id_that_does_not_read_is_unknown_and_nothing_runs(self):
        self.my_id("not an id")
        self.nothing_ran(self.launch(), "own id does not read")

    def test_a_sync_half_done_waits_and_runs_once_it_is_whole(self):
        page = self.ws / "System" / "status" / "app" / "StatusApp.swift"
        whole = page.read_bytes()
        page.write_bytes(whole[:len(whole) // 2])
        self.nothing_ran(self.launch(), "not all what the last update recorded")
        page.write_bytes(whole)
        self.launch()
        self.assertEqual(NEW[0], self.band_commit())

    def test_a_band_switched_off_is_left_alone(self):
        (self.ws / "System" / "garrick-settings.json").write_text('{"band": false}\n', encoding="utf-8")
        self.nothing_ran(self.launch(), "switched off")

    def test_without_claude_code_nothing_runs(self):
        shutil.rmtree(self.home / ".claude")
        self.env.pop("GARRICK_CLAUDE")
        self.nothing_ran(self.launch(), "not older")


class TestTheUpdateSaysWhichComputerRanIt(Computer):
    def update_on_the_server(self):
        """The home server's own update, in a home of its own, to the download of the newer release."""
        server = self.base / "server-home"
        server.mkdir()
        env = dict(self.env, HOME=str(server))
        tree = self.base / ("tree-" + RELEASE) / "garrick"
        r = subprocess.run(self.sandbox() + [sys.executable, str(tree / "install.py"), "--update", str(self.ws), "--apply"],
                           capture_output=True, text=True, env=env, timeout=600)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        return server

    def test_the_laptop_runs_it_after_the_servers_update_arrives_and_the_server_does_not(self):
        server = self.update_on_the_server()
        written = (server / ".config" / "garrick" / "computer-id").read_text(encoding="ascii").strip()
        self.assertEqual(written, self.stamp()["updated_by"])
        self.assertRegex(written, "^[0-9a-f]{32}$")
        here = self.env
        self.env = dict(here, HOME=str(server))
        self.assertIn("this computer ran", self.app_asks(AUTO)["detail"])
        self.env = here                                                                    # the laptop: the same files, its own home
        reply = self.app_asks(AUTO)
        self.assertEqual("The Garrick band is up to date. New Claude Code sessions show it.", reply["say"], reply)
        self.assertEqual(NEW[0], self.band_commit())


if __name__ == "__main__":
    unittest.main()
