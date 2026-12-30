"""App cases of 0.114.0's Finder branch (finder-01140, #1055): the link that names files, and what the app says when a file did not reach the session.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. No link is sent through macOS and nothing is
opened: the drive's `finderlink` reads a link as the app does, and `reply` hands the app an answer of page_action.py. No pointer and no key is posted.
With GARRICK_F1_SHOTS set to a folder, the window is drawn there with each sentence, for the design gate.
"""
import json
import os
import plistlib
import shutil
import time
from pathlib import Path
from urllib.parse import quote

import app_check_nopage as N

A = None          # tools/app_check.py, as the run loaded it
OPENS = {"verb": "open", "files": ["Sources/Offer.pdf"]}


def attach(names):
    global A
    A = N._Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def token(d):
    with open(Path(d.app) / "Contents" / "Info.plist", "rb") as f:
        return plistlib.load(f)["GarrickLinkToken"]


def link(folder, files, secret):
    e = lambda s: quote(str(s), safe="")
    return "garrick://open?app=claude&folder=%s&files=%s&t=%s" % (e(folder), ",".join(map(e, files)), e(secret))


def said(d):
    return d.ask("shared")["feedback"]


def stays(d, sentence):
    """The sentence is in the line under the head, drawn, until it is closed: a toast is drawn in Explore alone."""
    N.tabs_on(d)
    d.wait(lambda: d.ask("notice")["shown"], 10, "the line under the head")
    got = d.ask("notice")
    assert got["sentence"] == sentence and got["height"] > 0, got


def draw(d, name):
    """The window with the sentence on screen, at the window's least width and at 1280, light and dark, only where a run asks for pictures."""
    to = os.environ.get("GARRICK_F1_SHOTS")
    if not to:
        return
    Path(to).mkdir(parents=True, exist_ok=True)
    N.tabs_on(d)
    d.ask("todoact", do="tab", tab="overview")
    for width in (A.WIDTH_LEAST, 1280):
        for dark in (False, True):
            d.ask("size", width=width, height=900, dark=dark)
            time.sleep(1)
            assert d.ask("snapshot", path=str(Path(to) / ("%s-%d-%s.png" % (name, width, "dark" if dark else "light")))).get("ok"), "no picture of the window"


def work(d, fx):
    """A project of the fixture, resolved, with a file of the case's own in its Sources."""
    A.wait_helper(d)
    folder = Path(A.first_project(d, fx)[2]).resolve()
    mine = folder / "Sources" / "Finder case"
    mine.mkdir(parents=True, exist_ok=True)
    (mine / "Offer.pdf").write_text("x", encoding="utf-8")
    return folder, mine


def case_a_link_with_files_is_read_and_one_bad_file_refuses_it(d, fx, base):
    """The app reads the files of a link with its own token, names them in the session's words, and refuses the whole link for one file that was swapped
    for a symlink that leads out, moved, or belongs to another place. A link without the token is not read. Fails on v0.113.0, which has no `finderlink`."""
    folder, mine = work(d, fx)
    try:
        good, t = "Sources/Finder case/Offer.pdf", token(d)
        ask = lambda files, secret=t, **kw: d.ask("finderlink", url=link(folder, files, secret), **kw)
        got = ask([good], say=True)
        assert got["read"] and got["files"] == [good] and got["folder"] == str(folder) and got["why"] == "", got
        assert got["words"].startswith("open %s. I chose a file in it: %s." % (folder.name, json.dumps(good))), got
        assert got["words"].endswith("Ask me what to do with the file, and change nothing before I answer."), got
        assert said(d)["sentence"] == got["line"] and json.dumps(good) in got["line"] and "quoted text" not in got["line"], (said(d), got)
        draw(d, "opened-with-a-file")
        assert not ask([good], secret="0" * 32)["read"], "a link with another token was read"
        (mine / "Offer.pdf").unlink()
        (mine / "Offer.pdf").symlink_to(fx.ws / "System" / "rules.md")
        (mine / "Second.pdf").write_text("x", encoding="utf-8")
        got = ask([good], say=True)
        assert got["why"].startswith("Garrick cannot pass on that file: ") and got["why"].endswith("Nothing was opened."), got
        assert said(d)["sentence"] == got["why"], said(d)
        stays(d, got["why"])
        draw(d, "a-bad-file")
        got = ask(["Sources/Finder case/Second.pdf", good])
        assert got["why"].startswith("Garrick cannot pass on one of those files: "), got
        for bad in ("../../Todo.md", "/etc/hosts", ".git/config", "gone.pdf"):
            assert ask([bad])["why"], "%s was taken" % bad
    finally:
        shutil.rmtree(mine, ignore_errors=True)


def case_a_tab_that_did_not_take_the_file_says_why(d, fx, base):
    """The refusal of page_action.py for a tab in the middle of a turn, handed to the app: the line on screen is its sentence and the desk's words are the detail."""
    folder, mine = work(d, fx)
    try:
        for n, name in ((1, "The file was not passed on"), (2, "The files were not passed on")):
            band = name + ": the tab in cmux is in the middle of a turn. Wait until it ends, then choose %s in Finder again." % ("it" if n == 1 else "them")
            d.ask("reply", request=dict(OPENS, folder=str(folder), files=["a.pdf", "b.pdf"][:n]),
                  said={"ok": False, "say": "Pricing is mid-turn; brought it forward and sent nothing", "plain": {"code": "files", "say": band, "next": "", "band": band}})
            f = said(d)
            assert f["sentence"] == band and f["ok"] is False and "mid-turn" in f["detail"], f
            stays(d, band)
            draw(d, "not-passed-on-%d" % n)
        d.ask("noticeact", do="close")
        assert d.ask("notice")["sentence"] != band, "the cross left the line there"
    finally:
        shutil.rmtree(mine, ignore_errors=True)


OLDER = '''import json, sys
q = json.loads(sys.stdin.read())
print(json.dumps({"ok": False, "say": "open takes no files field"} if "files" in q else {"ok": True, "say": "Opened Pricing: a new tab in Work"}))
'''


def case_an_older_action_script_opens_the_folder_and_says_the_file_was_left_out(d, fx, base):
    """A page_action.py from before 0.114.0 refuses `files` by name: the app asks once more without them, and says that they were left out."""
    folder, mine = work(d, fx)
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    try:
        script.write_text(A.STAND_IN_HEAD + OLDER, encoding="utf-8")
        d.ask("act", request=dict(OPENS, folder=str(folder)))
        d.wait(lambda: "older than the app" in said(d)["sentence"], 30, "the folder to open without the file (now %s)" % said(d))
        assert said(d)["sentence"] == ("Opened Pricing: a new tab in Work. The file was not passed on: this workspace's Garrick is older than the app. "
                                       "Update it, then choose it in Finder again."), said(d)
        stays(d, said(d)["sentence"])
        draw(d, "older-script")
        d.ask("act", request={"verb": "open", "folder": str(folder)})
        d.wait(lambda: said(d)["sentence"] == "Opened Pricing: a new tab in Work", 30, "a plain open to say nothing of files (now %s)" % said(d))
    finally:
        script.write_text(original, encoding="utf-8")
        shutil.rmtree(mine, ignore_errors=True)


CASES = [
    ("Finder, a link with files is read and one bad file refuses it", case_a_link_with_files_is_read_and_one_bad_file_refuses_it),
    ("Finder, a tab that did not take the file says why", case_a_tab_that_did_not_take_the_file_says_why),
    ("Finder, an older action script opens the folder and says the file was left out", case_an_older_action_script_opens_the_folder_and_says_the_file_was_left_out),
]
