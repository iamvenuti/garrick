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


def fronts(d):
    """Each time the app brought its window forward with a reason (#1064): a driven app writes it down and stays where it is."""
    return d.ask("notice").get("front") or []


def came(d, sentence):
    assert fronts(d)[-1:] == ["front:" + sentence], (fronts(d), sentence)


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
        came(d, got["why"])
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
            came(d, band)
            draw(d, "not-passed-on-%d" % n)
        d.ask("noticeact", do="close")
        assert d.ask("notice")["sentence"] != band, "the cross left the line there"
    finally:
        shutil.rmtree(mine, ignore_errors=True)


KEPT = "The %s not passed on: the tab in cmux %s"
REASONS = {"busy": "is in the middle of a turn.", "question": "is waiting on a question.", "draft": "has text in its prompt box."}


def case_every_refusal_of_a_file_brings_the_window_forward(d, fx, base):
    """#1064. Each reason, with one file and with two; cmux that lets nobody in; and an accepted file, or an open without one, which leave the window
    where it is. Fails on v0.114.0, which leaves it behind cmux."""
    folder, mine = work(d, fx)
    ask = lambda reply, files=("a.pdf",): d.ask("reply", request=dict({"verb": "open", "folder": str(folder)}, **({"files": list(files)} if files else {})), said=reply)
    refused = lambda say, code="files": {"ok": False, "say": "the desk's words", "plain": {"code": code, "say": say, "next": "", "band": say}}
    try:
        for files, start in ((("a.pdf",), "file was"), (("a.pdf", "b.pdf"), "files were")):
            for why in REASONS.values():
                band = KEPT % (start, why)
                ask(refused(band), files)
                stays(d, band)
                came(d, band)
        closed = "cmux does not let Garrick open tabs yet."
        ask(refused(closed, "cmux-closed"))
        stays(d, closed)
        came(d, closed)
        band = KEPT % ("file was", REASONS["busy"])
        ask(refused(band))
        stays(d, band)                             # and cmux's own line, still open, does not hide it
        n = len(fronts(d))
        ask({"ok": True, "say": "Accepted by Pricing in Work"})
        ask({"ok": True, "say": "Opened Pricing: a new tab in Work"}, ())
        ask({"ok": False, "say": "Pricing is mid-turn; brought it forward and sent nothing"}, ())
        assert len(fronts(d)) == n, fronts(d)[n:]
    finally:
        d.ask("noticeact", do="close")
        shutil.rmtree(mine, ignore_errors=True)


SLOW = '''import json, sys, time
q = json.loads(sys.stdin.read())
busy = q["files"][0].endswith("Busy.pdf")
time.sleep(0.5 if busy else 5 if q["files"][0].endswith("Late.pdf") else 1.5)
say = "The file was not passed on: the tab in cmux is in the middle of a turn."
print(json.dumps({"ok": False, "say": "mid-turn", "plain": {"code": "files", "say": say, "next": "", "band": say}} if busy else {"ok": True, "say": "Accepted by Pricing"}))
'''


def two_works(d, fx):
    """The fixture's project and a thread in it, each with files of the case's own, and an action script that refuses Busy.pdf in half a second, takes
    Late.pdf after five and any other after one and a half; and what puts it all back."""
    folder, mine = work(d, fx)
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    other = folder / "Threads" / "Finder case"

    def undo():
        script.write_text(original, encoding="utf-8")
        d.ask("noticeact", do="close")
        shutil.rmtree(other, ignore_errors=True)
        shutil.rmtree(mine, ignore_errors=True)
    other.mkdir(parents=True)
    (other / "Finder case.md").write_text("x", encoding="utf-8")
    for f in (other / "Terms.pdf", other / "Late.pdf", mine / "Busy.pdf"):
        f.write_text("x", encoding="utf-8")
    script.write_text(A.STAND_IN_HEAD + SLOW, encoding="utf-8")
    return folder, other, undo


def case_a_file_taken_late_leaves_cmux_in_front(d, fx, base):
    """L1 of the 0.115.0 review: the tab takes its file more than three seconds after it was sent, when the person may be typing in cmux. The window does not
    come over it: the reason is said again, which is a notification where Garrick is not in front, and it stands under the head."""
    folder, other, undo = two_works(d, fx)
    why = "The file was not passed on: the tab in cmux is in the middle of a turn."
    try:
        n, t = len(fronts(d)), token(d)
        d.ask("finderlink", url=link(folder, ["Sources/Finder case/Busy.pdf"], t), send=True)
        d.ask("finderlink", url=link(other, ["Late.pdf"], t), send=True)
        d.wait(lambda: said(d)["sentence"] == why, 10, "the refusal (now %s)" % said(d))
        seq = said(d)["seq"]
        d.wait(lambda: said(d)["sentence"] == "Accepted by Pricing", 30, "the late file to be taken (now %s)" % said(d))
        assert fronts(d)[n:] == ["front:" + why], "the window came over cmux after a late answer: %s" % fronts(d)[n:]
        assert said(d)["seq"] == seq + 2, "the reason was not said again before the answer: %s after %s" % (said(d), seq)
        stays(d, why)
    finally:
        undo()


def case_a_file_taken_after_another_was_refused_leaves_the_reason_in_front(d, fx, base):
    """#1064. Files of two pieces of work sent together: one is refused, then a tab takes the other and cmux comes in front. Garrick's window comes back, so
    the reason is seen. A file sent after the reason was shown is a new choice, and cmux stays in front."""
    folder, other, undo = two_works(d, fx)
    try:
        n, t = len(fronts(d)), token(d)
        d.ask("finderlink", url=link(folder, ["Sources/Finder case/Busy.pdf"], t), send=True)
        d.ask("finderlink", url=link(other, ["Terms.pdf"], t), send=True)
        d.wait(lambda: said(d)["sentence"] == "Accepted by Pricing", 30, "the second file to be taken (now %s)" % said(d))
        assert len(fronts(d)) == n + 2 and len(set(fronts(d)[n:])) == 1, fronts(d)[n:]
        stays(d, "The file was not passed on: the tab in cmux is in the middle of a turn.")
        d.ask("finderlink", url=link(other, ["Terms.pdf"], t), send=True)
        time.sleep(5)
        assert len(fronts(d)) == n + 2, "a file sent after the reason was seen brought the window back"
    finally:
        undo()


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
        came(d, said(d)["sentence"])
        n = len(fronts(d))
        draw(d, "older-script")
        d.ask("act", request={"verb": "open", "folder": str(folder)})
        d.wait(lambda: said(d)["sentence"] == "Opened Pricing: a new tab in Work", 30, "a plain open to say nothing of files (now %s)" % said(d))
        assert len(fronts(d)) == n, "a plain open brought Garrick's window over cmux"
    finally:
        script.write_text(original, encoding="utf-8")
        shutil.rmtree(mine, ignore_errors=True)


CASES = [
    ("Finder, a link with files is read and one bad file refuses it", case_a_link_with_files_is_read_and_one_bad_file_refuses_it),
    ("Finder, a tab that did not take the file says why", case_a_tab_that_did_not_take_the_file_says_why),
    ("Finder, every refusal of a file brings the window forward", case_every_refusal_of_a_file_brings_the_window_forward),
    ("Finder, a file taken after another was refused leaves the reason in front", case_a_file_taken_after_another_was_refused_leaves_the_reason_in_front),
    ("Finder, a file taken late leaves cmux in front", case_a_file_taken_late_leaves_cmux_in_front),
    ("Finder, an older action script opens the folder and says the file was left out", case_an_older_action_script_opens_the_folder_and_says_the_file_was_left_out),
]
