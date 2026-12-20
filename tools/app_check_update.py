"""App cases of an update and the app that runs (update-01000, #906).

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. The app is the scratch one, its Info.plist on
disk is changed by the case and put back, and what opens an app is a stand-in. Nothing here posts a pointer or a key, or brings an app to the front.
"""
import json
import plistlib
import subprocess
import sys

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
        assert S.val(items, "set-label-restart") == "Garrick was updated. Restart to use 9.9.9.", S.val(items, "set-label-restart")
        S.each_view(d, "about", lambda items: S.val(items, "set-label-restart") or 1 / 0, shot="About, with Restart")
        d.ask("restart", askopen=True, turns=1)
        S.press(d, "set-restart")
        items = S.ax_wait(d, "set-hint-restart")
        assert S.val(items, "set-hint-restart") == "Ask is open or working. Let it finish and close it, then restart.", S.val(items, "set-hint-restart")
        assert d.ask("restart")["restarts"] == 0, "Restart quit the app under an open question"
        d.ask("restart", askopen=False, turns=0)
        S.press(d, "set-restart")
        d.wait(lambda: d.ask("restart")["restarts"] == 1, 10, "Restart to go ahead")
        newer.back()
        newer = None
        S.feed(d, S.seed(fx))
        d.wait(lambda: d.ask("restart")["line"] == "", 10, "the line to go")
    finally:
        if newer:
            newer.back()
        d.ask("restart", askopen=False, turns=0)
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
    d.ask("restart", askopen=True, turns=1)
    said = update()
    assert said.startswith(STAYED) and d.proc.poll() is None, "with an exchange open: %s" % said
    d.ask("restart", askopen=False, turns=0)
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


CASES = [
    ("U1: About says the app was updated, and Restart holds for an open question", case_about_says_the_app_was_updated_and_restart_holds_for_an_open_question),
    ("U1: an update asks the app to quit, and it stays for an open question or dialog", case_an_update_asks_the_app_to_quit_and_it_stays_for_an_open_question_or_dialog),
]
