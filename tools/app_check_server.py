"""App cases of 0.111.0's daily branch (daily-01110, D1, #931): the row that says a laptop copy had no sign of the home server.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. The app's own read helper reads the seeded
sign and draws the row; the case reads the rows through the drive. No pointer and no key is posted. With GARRICK_D1_SHOTS set to a folder, the
Overview is drawn there with the row, light and dark, at the window's least width and at 1280, for the design gate.
"""
import datetime as dt
import importlib.util
import json
import os
import time

import app_check_nopage as N
import app_check_rests as R

A = None          # tools/app_check.py, as the run loaded it


def attach(names):
    global A
    A = N._Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def sign_words(fx, at):
    """The sentence the workspace's own server_sign.py gives for a sign of that time."""
    spec = importlib.util.spec_from_file_location("garrick_case_server_sign", str(fx.ws / "System" / "tools" / "server_sign.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.said({"state": "old", "at": at})


def leave(path, at):
    """A sign as the sync brings it: whole, by a rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".case")
    stamp = dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tmp.write_text(json.dumps({"server": "birch-server", "at": stamp, "job": "gr-backup"}) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def case_an_old_sign_of_the_home_server_is_one_row_until_a_new_one_comes(d, fx, base):
    """D1 (#931): on a laptop copy whose last sign of the home server is 50 hours old, *Waiting on you now* has one row, "No sign of the home server
    since <time>", with what to do in two lines under it and no button; a sign from the future takes it away (unknown is no alarm), the old one brings it back, and a fresh one
    ends it, each as the file arrives and with no Refresh. Fails on v0.110.0, which has no such row."""
    d.close()
    sign = fx.ws / "System" / "generated" / "server-sign.json"
    had = sign.read_bytes() if sign.exists() else None
    zone, box, undo = R._roaming(fx)
    d1 = None
    old = int(time.time()) - 50 * 3600
    try:
        leave(sign, old)
        words = sign_words(fx, old)
        d1 = N.again(d, fx, "server-sign")
        N.tabs_on(d1)
        rows = lambda: [l for l in d1.ask("worklist", rows=True)["rows"] if "home server" in l]
        d1.wait(lambda: rows(), 60, "the row for the home server")
        got = rows()
        assert len(got) == 1 and words in got[0] and got[0].rstrip().endswith("|"), got          # no button: nothing to open says more
        lines = d1.ask("worklist", rows=True)["rows"]
        under = lines[lines.index(got[0]) + 1:][:2]
        assert "note: The server may have stopped" in under[0] and "then at the sync" in under[0], under
        assert "note: For a planned stop, ask your assistant" in under[1], under
        shots = os.environ.get("GARRICK_D1_SHOTS")
        if shots:
            os.makedirs(shots, exist_ok=True)
            d1.ask("todoact", do="tab", tab="overview")
            for width in (A.WIDTH_LEAST, 1280):
                for dark in (False, True):
                    d1.ask("size", width=width, height=900, dark=dark)
                    time.sleep(1)
                    d1.ask("snapshot", path=os.path.join(shots, "server-sign-%d-%s.png" % (width, "dark" if dark else "light")))
        leave(sign, time.time() + 9 * 3600)
        d1.wait(lambda: not rows(), 30, "no row for a sign from the future")
        leave(sign, old)
        d1.wait(lambda: rows(), 30, "the row again")
        leave(sign, time.time() - 60)
        d1.wait(lambda: not rows(), 30, "the row gone with a fresh sign")
    finally:
        if d1:
            d1.close()
        undo()
        if had is None:
            sign.unlink(missing_ok=True)
        else:
            sign.write_bytes(had)


CASES = [
    ("D1: an old sign of the home server is one row until a new one comes", case_an_old_sign_of_the_home_server_is_one_row_until_a_new_one_comes),
]
