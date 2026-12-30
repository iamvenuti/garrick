"""App cases of an update and the app that runs (update-01000, #906).

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. The app is the scratch one, its Info.plist on
disk is changed by the case and put back, and what opens an app is a stand-in. Nothing here posts a pointer or a key, or brings an app to the front.
"""
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import app_check_nopage as N
import app_check_settings as S

A = None          # tools/app_check.py, as the run loaded it


def attach(names):
    global A
    A = N._Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


class NewerOnDisk:
    """The scratch app's Info.plist as a later build writes it, while the app runs; put back at the end."""

    def __init__(self, app, version="9.9.9"):
        self.path = app / "Contents" / "Info.plist"
        self.was = self.path.read_bytes()
        info = plistlib.loads(self.was)
        assert info.get("GarrickBuilt") and "GarrickVersion" in info, "the build does not say which release it is of, or when it was built"
        self.version = info["GarrickVersion"]
        info.update(GarrickVersion=version, GarrickBuilt=info["GarrickBuilt"] + 60)
        self.path.write_bytes(plistlib.dumps(info))

    def back(self):
        self.path.write_bytes(self.was)


def case_about_says_the_app_was_updated_and_restart_holds_for_an_open_question(d, fx, base):
    """U1: with the app on disk the one that runs, About says nothing of it. With a newer build there, one line names the release, with *Restart*; while Ask holds an
    exchange the button says what to do first, and quits nothing. Also the design gate's seed: About with *Restart*."""
    S.need_screen()
    newer = None
    try:
        S.feed(d, S.seed(fx))
        S.view(d, "about")
        assert "set-label-restart" not in S.ax_wait(d, "set-rel-check"), "the app on disk is the one that runs, and About asks for a restart"
        newer = NewerOnDisk(d.app)
        S.feed(d, S.seed(fx))
        items = S.ax_wait(d, "set-restart")
        assert S.val(items, "set-label-restart") == "The older app is still running. Restart to use 9.9.9.", S.val(items, "set-label-restart")
        S.each_view(d, "about", lambda items: S.val(items, "set-label-restart") or 1 / 0, shot="About, with Restart")
        d.ask("restart", askopen=True, turn=True)
        S.press(d, "set-restart")
        items = S.ax_wait(d, "set-hint-restart")
        assert S.val(items, "set-hint-restart") == "Ask is open or working. Let it finish and close it, then restart.", S.val(items, "set-hint-restart")
        assert d.ask("restart")["restarts"] == 0, "Restart quit the app under an open question"
        d.ask("restart", askopen=False)
        S.press(d, "set-restart")
        d.wait(lambda: d.ask("restart")["restarts"] == 1, 10, "Restart to go ahead")
        newer.back()
        newer = None
        S.feed(d, S.seed(fx))
        d.wait(lambda: d.ask("restart")["line"] == "", 10, "the line to go")
    finally:
        if newer:
            newer.back()
        d.ask("restart", askopen=False)
        S.clean(d)


ASK_IT = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import update
update.APP_QUIT_WAIT, update.APP_OPEN_WAIT = 12, 2
print(json.dumps(update.restart_app(Path(sys.argv[2]))))
"""


# What the report says of an app that stays: one the script saw at work, and one that was asked and refused by itself
STAYED = ("To do: Quit Garrick and open it again to run ", "To do: Garrick was asked to quit and has not closed yet.")


def case_an_update_asks_the_app_to_quit_and_it_stays_for_an_open_question_or_dialog(d, fx, base):
    """U1, with macOS's own osascript on the scratch app: the update's one polite request. The app stays while Ask holds an exchange, and while a dialog is open; with
    nothing open it quits, and a stand-in for `open` gets the app's own folder. A second app elsewhere is not asked."""
    log = fx.home / "opened.log"
    opener = fx.home / "open"
    opener.write_text("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\n" % log, encoding="utf-8")
    opener.chmod(0o755)
    # A home of the run's own that holds the app: from any other, the update does not reach it.
    env = dict(fx.env, HOME=str(fx.base), GARRICK_OSASCRIPT="/usr/bin/osascript", GARRICK_OPEN=str(opener))

    def update(app=None):
        r = subprocess.run([sys.executable, "-B", "-c", ASK_IT, str(A.ROOT), str(app or d.app)], env=env, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr[-600:]
        return json.loads(r.stdout.strip().splitlines()[-1])

    assert update(fx.base / "elsewhere" / "Garrick.app") == "", "an app in another folder was asked"
    d.ask("restart", askopen=True, turn=True)
    said = update()
    assert said.startswith(STAYED) and d.proc.poll() is None, "with an exchange open: %s" % said
    d.ask("restart", askopen=False)
    d.ask("restart", dialog=True)
    d.wait(lambda: d.ask("restart")["held"].startswith("A dialog is open"), 10, "the dialog")
    said = update()
    assert said.startswith(STAYED) and d.proc.poll() is None, "with a dialog open: %s" % said
    d.ask("restart", dialog=False)
    d.wait(lambda: d.ask("restart")["held"] == "", 10, "the dialog to close")
    said = update()
    d.proc.wait(timeout=10)
    assert d.proc.returncode == 0, "the app did not quit by itself: %s, %s" % (d.proc.returncode, said)
    assert log.read_text(encoding="utf-8").splitlines() == ["-g %s --args --after-update" % d.app], log.read_text(encoding="utf-8")
    assert said.startswith("To do: Open Garrick to run "), said          # the stand-in opens nothing, and the report says so


def app_built_from(app):
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes()).get("GarrickAppHash", "")


class NewerSources:
    """The workspace's app folder as a sync from the server leaves it: a later source, and, with `recorded`, the version stamp the
    update there wrote for it. Put back at the end."""

    def __init__(self, fx, recorded):
        sys.path.insert(0, str(A.ROOT / "template" / "System" / "tools"))
        import app_hash
        folder = fx.ws / "System" / "status" / "app"
        self.paths = [folder / "AppNotice.swift", fx.ws / "System" / "garrick-version.json"]
        self.was = [p.read_bytes() for p in self.paths]
        with self.paths[0].open("a", encoding="utf-8") as f:
            f.write("// a later release\n")
        self.hash = app_hash.source_hash(folder)
        if recorded:
            stamp = json.loads(self.was[1])
            stamp["app_hash"] = self.hash
            self.paths[1].write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")

    def back(self):
        for path, data in zip(self.paths, self.was):
            path.write_bytes(data)


def behind_app(d, fx):
    """A copy of the scratch app, which the case may have built again, started asking whether it is older than its code."""
    folder = fx.base / "behind"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(d.app, folder / "Garrick.app", symlinks=True)
    env = dict(fx.env)
    fx.env.update(GARRICK_APP_BEHIND="1", GARRICK_SWIFT_OPT="-Onone")
    try:
        d2 = A.Drive(folder / "Garrick.app", fx, fx.base / "behind.log", live=True)
    finally:
        fx.env.clear()
        fx.env.update(env)
    return d2


def case_an_older_app_builds_itself_after_one_refresh(d, fx, base):
    """#933: the folder is newer and is what the last update recorded. One Refresh, and the app has built itself from it, with no update run here,
    and asks #906's relaunch once. A stand-in for the relaunch is the drive's count, so nothing is opened."""
    newer, d2 = None, None
    try:
        d2 = behind_app(d, fx)
        A.native_ready(d2)
        was = app_built_from(d2.app)
        assert was, "the build does not say what it was built from"
        newer = NewerSources(fx, recorded=True)
        assert newer.hash != was
        d2.ask("headact", do="refresh")
        d2.wait(lambda: app_built_from(d2.app) == newer.hash, 420, "the app to build itself from the newer folder")
        d2.wait(lambda: d2.ask("restart")["restarts"] == 1, 30, "the app to ask for its relaunch")
        assert d2.ask("notice")["sentence"] == "", "a line stayed after the build: %r" % d2.ask("notice")["sentence"]
    finally:
        if d2:
            d2.close()
        if newer:
            newer.back()
        shutil.rmtree(fx.base / "behind", ignore_errors=True)


def case_an_app_built_already_offers_the_restart_and_builds_nothing(d, fx, base):
    """#933: the build on disk is already the folder's and the restart has not been made. A Refresh asks the restart and compiles nothing:
    a mark written into the build's Info.plist is still there."""
    newer, d2 = None, None
    try:
        d2 = behind_app(d, fx)
        A.native_ready(d2)
        newer = NewerSources(fx, recorded=True)
        plist = d2.app / "Contents" / "Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info.update(GarrickAppHash=newer.hash, CaseMark="kept")
        plist.write_bytes(plistlib.dumps(info))
        d2.ask("headact", do="refresh")
        d2.wait(lambda: d2.ask("restart")["restarts"] == 1 or plistlib.loads(plist.read_bytes()).get("CaseMark") != "kept", 420, "the restart or a build")
        time.sleep(3)
        assert plistlib.loads(plist.read_bytes()).get("CaseMark") == "kept", "it built again what was built already"
        assert d2.ask("restart")["restarts"] == 1, "no restart was asked"
    finally:
        if d2:
            d2.close()
        if newer:
            newer.back()
        shutil.rmtree(fx.base / "behind", ignore_errors=True)


def case_an_older_app_says_the_command_where_the_folder_is_not_what_was_recorded(d, fx, base):
    """#933: the folder is newer and no update recorded it, as with a sync that has not finished. One Refresh: one line with the command, no
    build and no relaunch."""
    newer, d2 = None, None
    try:
        d2 = behind_app(d, fx)
        A.native_ready(d2)
        was = app_built_from(d2.app)
        assert d2.ask("notice")["sentence"] == "", "a line is shown though the app is built from the folder: %r" % d2.ask("notice")["sentence"]
        newer = NewerSources(fx, recorded=False)
        d2.ask("headact", do="refresh")
        d2.wait(lambda: d2.ask("notice")["sentence"] != "", 30, "the line with the command")
        said = d2.ask("notice")
        assert "older than its code" in said["sentence"] and "make-app.sh" in said["sentence"] and said["shown"], said
        d2.wait(lambda: d2.ask("notice")["height"] >= 70, 10, "room for the whole command, which wraps")
        if os.environ.get("APP_CHECK_BEHIND_SHOT"):          # the line at the window's least width
            d2.ask("drag", width=200)
            time.sleep(1)
            d2.ask("snapshot", path=os.environ["APP_CHECK_BEHIND_SHOT"])
        time.sleep(5)
        assert app_built_from(d2.app) == was and d2.ask("restart")["restarts"] == 0, "it built from a folder that no update recorded"
    finally:
        if d2:
            d2.close()
        if newer:
            newer.back()
        shutil.rmtree(fx.base / "behind", ignore_errors=True)


class RecordingHelper:
    """System/status/page_action.py in the workspace given a few lines that write down a band-update it is asked, and the HOME it is asked in, and
    answer it, so that no case here runs the band's step: the step itself is tested whole, in a home of its own, by tests/test_band_app.py. Put back at the end."""

    def __init__(self, fx):
        self.path = fx.ws / "System" / "status" / "page_action.py"
        self.log = fx.base / "helper-asked.jsonl"
        self.was = self.path.read_bytes()
        self.log.unlink(missing_ok=True)
        home = Path(fx.env["HOME"]).resolve()
        assert fx.base.resolve() in home.parents, "the case's HOME is not the case's own: %s" % home
        self.home = home
        # The helper stays whole, so the window draws from it; only a band-update run of it as a program is written down and answered here.
        hook = (
            "if __name__ == '__main__' and '--via' in sys.argv:\n"
            "    import io\n"
            "    said = sys.stdin.read()\n"
            "    if '\"band-update\"' in said:\n"
            "        with open(%r, 'a') as f: f.write(json.dumps({'home': os.environ.get('HOME'), 'request': json.loads(said)}) + '\\n')\n"
            "        print(json.dumps({'ok': True, 'say': '', 'detail': ''}))\n"
            "        raise SystemExit(0)\n"
            "    sys.stdin = io.StringIO(said)\n\n" % str(self.log))
        text = self.was.decode("utf-8")
        end = 'if __name__ == "__main__":\n    sys.exit(main())'
        assert text.count(end) == 1
        self.path.write_text(text.replace(end, hook + end), encoding="utf-8")

    def asked(self):
        said = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        assert all(Path(x["home"]).resolve() == self.home for x in said), "the app asked in another home: %s" % said
        return [x["request"] for x in said if x["request"].get("verb") == "band-update"]

    def back(self):
        self.path.write_bytes(self.was)


AUTO = {"verb": "band-update", "auto": True}


def case_an_app_that_is_current_asks_the_helper_about_the_band_at_launch_and_refresh(d, fx, base):
    """#1056: at launch and at Refresh, an app as new as its folder asks band-update with auto, and no other way; the helper decides."""
    helper, d2 = RecordingHelper(fx), None
    try:
        d2 = behind_app(d, fx)
        A.native_ready(d2)
        d2.wait(lambda: helper.asked() == [AUTO], 30, "the ask at launch")
        time.sleep(2)
        d2.ask("headact", do="refresh")
        d2.wait(lambda: helper.asked() == [AUTO, AUTO], 30, "the ask at Refresh")
    finally:
        if d2:
            d2.close()
        helper.back()
        shutil.rmtree(fx.base / "behind", ignore_errors=True)


def case_an_app_that_waits_or_rebuilds_asks_nothing_about_the_band(d, fx, base):
    """#1056: the band's step never runs at the same time as the app's own rebuild, and not while a sync has not finished."""
    helper, d2, newer = RecordingHelper(fx), None, None
    try:
        d2 = behind_app(d, fx)
        A.native_ready(d2)
        d2.wait(lambda: helper.asked() == [AUTO], 30, "the ask at launch")
        newer = NewerSources(fx, recorded=False)
        d2.ask("headact", do="refresh")
        d2.wait(lambda: d2.ask("notice")["sentence"] != "", 30, "the line with the command")
        time.sleep(5)
        assert helper.asked() == [AUTO], "asked while the folder is not what the update recorded: %s" % helper.asked()
        newer.back()
        newer = NewerSources(fx, recorded=True)
        d2.ask("headact", do="refresh")
        d2.wait(lambda: app_built_from(d2.app) == newer.hash, 420, "the app to build itself")
        d2.wait(lambda: d2.ask("restart")["restarts"] == 1, 30, "the app to ask for its relaunch")
        time.sleep(3)
        assert helper.asked() == [AUTO], "asked while the app built itself: %s" % helper.asked()
    finally:
        if d2:
            d2.close()
        if newer:
            newer.back()
        helper.back()
        shutil.rmtree(fx.base / "behind", ignore_errors=True)


CASES = [
    ("U1: About says the app was updated, and Restart holds for an open question", case_about_says_the_app_was_updated_and_restart_holds_for_an_open_question),
    ("U1: an update asks the app to quit, and it stays for an open question or dialog", case_an_update_asks_the_app_to_quit_and_it_stays_for_an_open_question_or_dialog),
    ("A1: an app older than a folder the update recorded builds itself after one Refresh and asks its relaunch", case_an_older_app_builds_itself_after_one_refresh),
    ("A1: an app already built from the folder offers the restart and builds nothing", case_an_app_built_already_offers_the_restart_and_builds_nothing),
    ("A1: an app older than a folder no update recorded says the command and builds nothing", case_an_older_app_says_the_command_where_the_folder_is_not_what_was_recorded),
    ("B1: an app as new as its folder asks about the band at launch and at Refresh", case_an_app_that_is_current_asks_the_helper_about_the_band_at_launch_and_refresh),
    ("B1: an app that waits or builds itself asks nothing about the band", case_an_app_that_waits_or_rebuilds_asks_nothing_about_the_band),
]
