#!/usr/bin/env python3
"""
The cases of Settings since 0.116.0 (#1072): what a section keeps in front, what stands under *More choices*, and what is said nowhere on the page.
"""

import contextlib
import copy
import io
import json
import re
import sys
import tempfile
from pathlib import Path
from unittest import mock

import app_check_settings as S

SECTIONS = ("launchers", "ask", "notify", "memory", "walls", "remote", "look", "about")
MORE = tuple(s for s in SECTIONS if s != "walls")
MOST = 7                # rows before More choices, the zones' list and the connections' cards apart
FOLDS = ["more-" + s for s in MORE] + ["graph-colours", "reach-g1", "rg-answers", "rg-list", "writes-g1"]


def attach(names):
    S.A = S.A or S._Names(names)
    names["CASES"].extend((name, S.traced(case)) for name, case in CASES)


def untouched(fx):
    """The document of a person who changed nothing: every value the helper gives a default for stands on it."""
    doc = S.seed(fx, graph={})
    for key, row in doc["values"]["of"].items():
        path = key.split(".")
        at = S.PLACES.get(key) or ((path[0], "settings") + tuple(path[1:]) if path[0] in ("memory", "notifications", "channels") else tuple(path))
        if key == "resume-in":
            continue
        here = doc
        for k in at[:-1]:
            here = here.setdefault(k, {})
        here[at[-1]] = copy.deepcopy(row["default"])
    doc["channels"]["held"] = []
    doc["remote"] = S.remote_view("off", requests=[], grants=[], pairing={"waiting": False, "locked": False, "request": ""})
    doc["read_guard"]["state"].update({"mode": "off", "would": {}, "services": []})
    return S.with_values(doc)


# What a helper of any age can put in a line: a folder, a command, a key's name. None of it may reach the page.
UGLY = "Run `python3 System/tools/check.py --all` in /Users/dana/Garrick/System/status. See ~/Library/Logs/garrick.log."


def states(fx):
    """(name, document): everything a section can show that a seed can make."""
    mine = S.seed(fx)
    yield "nothing changed", untouched(fx)
    yield "everything changed", mine
    band = copy.deepcopy(mine)
    band["release"].update(stale=["The Garrick band that your settings name (/Users/dana/garrick-release/extras/mods/garrick-band) is from 3b61b83 of 2026-10-01; the workspace runs "
                                  "0.94.0. Run `git -C /Users/dana/garrick-release pull`."], report="Added 2 allow rules to .claude/settings.json.")
    band["channels"]["telegram"] = {"state": "stopped", "said": UGLY, "last": ""}
    yield "a band to update and Telegram stopped", band
    steps = [{"key": "software", "done": False, "text": "The service software is installed", "note": UGLY}]
    for name, status, over in (("paused", "paused", {}), ("a fault", "on", {"steps": steps, "requests": []}),
                               ("an address of one's own", "off", {"address": {"adapter": "own", "url": "https://mcp.birch.example"}}),
                               ("on with an address of one's own", "on", {"address": {"adapter": "own", "url": "https://mcp.birch.example"}}),
                               ("refused", "off", {"refusal": UGLY})):
        doc = copy.deepcopy(mine)
        doc["remote"] = S.remote_view(status, **over)
        yield "Remote access " + name, doc
    for mode in ("off", "warn", "enforce"):
        doc = copy.deepcopy(mine)
        doc["read_guard"]["state"]["mode"] = mode
        yield "Walls " + mode, doc


def rows_before_more(items, section):
    """The rows a person meets before More choices: the labels of the section's rows, but the zones and what is inside the fold."""
    line = items["set-fold-more-" + section]["y"] if "set-fold-more-" + section in items else 10 ** 6
    return [i for i, it in items.items() if i.startswith("set-label-") and it["y"] < line and not i.startswith(("set-label-zone-", "set-label-wall-", "set-label-svc-"))]


def case_each_section_has_at_most_seven_rows_in_front(d, fx, base):
    """#1072: in every state a seed can make, a section has at most seven rows before *More choices*, and *More choices* is shut until it is opened."""
    S.need_screen()
    try:
        for name, doc in states(fx):
            S.feed(d, doc, folds=[])
            for section in SECTIONS:
                S.view(d, section, 1280, 1400)
                items = S.ax_wait(d, "set-heading")
                if section in MORE and not (section == "remote" and (not doc["remote"].get("installed") or doc["remote"].get("status") == "paused" or doc["remote"].get("refusal"))):
                    assert S.val(items, "set-fold-more-" + section) == "0", (name, section)
                front = rows_before_more(items, section)
                assert len(front) <= MOST, "%s, %s: %d rows before More choices: %s" % (name, section, len(front), front)
    finally:
        S.clean(d)


NOT_ON_THE_PAGE = (("a path", re.compile(r"(?<![\w:/.])(?:~|\.{0,2})/[\w.][^\s]*")), ("a file of Garrick's", re.compile(r"\b(?:System|Wikis|Zones)/|\.(?:json|py|sh|swift|plist|md|log)\b")),
                   ("a command", re.compile(r"`|\b(?:python3|git|launchctl|brew|npm|curl|swift)\s+[-\w/]")), ("a port", re.compile(r"\bport\s+\d|localhost|127\.0\.0\.1|:\d{4,5}\b")))


def case_no_section_shows_a_path_a_command_a_port_or_a_key(d, fx, base):
    """Decision 15 of #1072: with every fold open, no text of any section in any state a seed can make holds a path, a command, a port or the name of a key. What an
    update must name (the files it will commit, the walls step, the relay's permission) is in the cases of the update."""
    S.need_screen()
    keys = {k for k in S.seed(fx)["values"]["of"] if "-" in k.split(".")[0]} | {"read-guard", "read-guard-cross-zone", "connector-tools", "connector-tools-skip", "garrick-settings"}
    named = re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % "|".join(sorted(map(re.escape, keys))))
    bad = []
    try:
        for name, doc in states(fx):
            S.feed(d, doc, folds=FOLDS)
            for section in SECTIONS:
                S.view(d, section, 1280, 1400)
                items = S.ax_wait(d, "set-heading")
                for ident, it in items.items():
                    for said in {str(it["value"]), str(it["label"])}:
                        for what, find in NOT_ON_THE_PAGE + (("a key", named),):
                            if find.search(said):
                                bad.append("%s, %s, %s shows %s: %r" % (name, section, ident, what, said[:160]))
        assert not bad, "%d texts: %s" % (len(bad), "\n".join(bad[:20]))
    finally:
        S.clean(d)


LINKS = (("launch-cmux", "launchers", "set-launch-note"), ("menu-dictation", "ask", "set-menu-dictation"), ("n-morning", "notify", "set-n-morning"), ("m-wake", "memory", "set-m-wake"),
         ("graph-place", "look", "set-graph-place"), ("graph-meeting", "look", "set-graph-color-meeting"), ("usage-on", "about", "set-usage-on"), ("nt-release", "about", "set-nt-release"),
         ("m-related", "launchers", "set-m-related"), ("rg-on", "walls", "set-label-rg-on"))


def case_a_link_to_a_row_opens_the_fold_it_stands_in(d, fx, base):
    """#1072: a link lands on its row wherever the row is now, also in a closed fold; and *More choices* opens and shuts from its own control."""
    S.need_screen()
    try:
        for row, section, shows in LINKS:
            S.feed(d, S.seed(fx), folds=[])
            S.view(d, "walls" if section != "walls" else "ask")
            d.ask("settingsact", do="open", text=row)
            items = S.ax_wait(d, shows)
            assert S.state(d)["section"] == section, "%s opened %s" % (row, S.state(d)["section"])
        S.feed(d, S.seed(fx), folds=[])
        for section in MORE:
            S.view(d, section)
            ident = "set-fold-more-" + section
            if section == "remote":
                continue
            assert S.val(S.ax_wait(d, ident), ident) == "0"
            S.press(d, ident)
            assert S.val(S.ax(d), ident) == "1", section
            S.press(d, ident)
            assert S.val(S.ax(d), ident) == "0", section
        assert S.sent(d) == [], "opening a fold is a setting"
    finally:
        S.clean(d)


def case_more_choices_says_what_differs_and_a_row_goes_back_to_its_default(d, fx, base):
    """#1072 and its decision 9: with nothing changed no section says anything of a default. A value changed inside the fold is named on its closed line, and the row says
    that it differs, never who chose it; *Put back the default* sends the row's own key with no value, and the page is as it was."""
    S.need_screen()
    try:
        S.feed(d, untouched(fx), folds=[])
        for section in SECTIONS:
            S.view(d, section, 1280, 1400)
            items = S.ax_wait(d, "set-heading")
            said = [i for i in items if i.startswith(("set-note-more-", "set-differs-", "set-default-"))]
            own = {"set-note-more-says-launchers", "set-note-more-says-ask"}           # the app's own choices, which a case before may have left
            assert not set(said) - own, "%s speaks of a default with nothing changed: %s" % (section, said)
        S.view(d, "memory", 1280, 1400)
        S.more(d, "memory", "set-m-wake")
        S.press(d, "set-m-wake")
        assert S.sent(d) == [S.change("memory.wake", False)]
        items = S.ax_wait(d, "set-default-m-wake")
        assert S.txt(items["set-differs-m-wake"]) == "This differs from Garrick's default.", items["set-differs-m-wake"]
        S.press(d, "set-fold-more-memory")
        items = S.ax_wait(d, "set-note-more-says-memory")
        assert S.txt(items["set-note-more-says-memory"]).startswith("Not Garrick's default: "), items["set-note-more-says-memory"]
        assert "chose" not in S.shown(items).lower().replace("you choose", ""), "the page says who chose it"
        S.more(d, "memory", "set-default-m-wake")
        S.press(d, "set-default-m-wake")
        assert S.sent(d) == [S.change("memory.wake", None)], S.sent(d, clear=False)
        items = S.ax(d)
        assert S.on(items, "set-m-wake") and "set-differs-m-wake" not in items
        S.feed(d, S.older(S.seed(fx)), folds=[])                            # a helper that does not know the defaults: nothing is said of them
        for section in SECTIONS:
            S.view(d, section, 1280, 1400)
            items = S.ax_wait(d, "set-heading")
            said = [i for i in items if i.startswith(("set-differs-", "set-default-"))]
            assert not said, "%s speaks of a default it was not told: %s" % (section, said)
    finally:
        S.clean(d)


OWN = {"notifications": {"tell": {"needs-you": False, "job-failed": False}, "after": 7, "quiet": {"on": True, "from": "21:30", "to": "06:45"}, "morning": "each"},
       "memory": {"wake": False, "reach": "working", "related": False, "pins": {"todo": False}}, "ask": False, "tidy": "ask", "graph-place": "window"}


def flat(data, at=""):
    return {k: v for key, one in data.items() for k, v in (flat(one, at + key + ".") if isinstance(one, dict) else {at + key: one}).items()}


def case_the_last_releases_app_in_settings_writes_no_default_over_a_choice(d, fx, base):
    """#1072, an app from before on this core (run with --app-from the last release): its controls send the whole section they stand in, this tree's page_action.py
    saves it, and of what the person had chosen only the pressed row is another value after it. A connection's switch it cannot turn on: it says no word of a warning read."""
    S.need_screen()
    sys.path.insert(0, str(S.ROOT / "extras" / "status"))
    import page_action
    try:
        with tempfile.TemporaryDirectory(dir=str(fx.base)) as made:
            ws = Path(made) / "ws"
            (ws / "System" / "tools").mkdir(parents=True)
            for f in (S.ROOT / "template" / "System" / "tools").glob("*.py"):
                (ws / "System" / "tools" / f.name).write_bytes(f.read_bytes())
            (ws / "System" / "context.md").write_bytes((fx.ws / "System" / "context.md").read_bytes())
            for wiki in ("Meetings", "Knowledge"):
                (ws / "Wikis" / wiki / "wiki").mkdir(parents=True)
            kept = ws / "System" / "garrick-settings.json"

            def saved(req):
                out = io.StringIO()
                with mock.patch.object(page_action, "page_route", return_value=True), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(req))), contextlib.redirect_stdout(out):
                    page_action.main(["--workspace", str(ws), "--via", "page"])
                return json.loads(out.getvalue())
            doc = S.seed(fx)
            n = doc["notifications"]["settings"]
            n["tell"].update(OWN["notifications"]["tell"])
            n["after"], n["quiet"], n["morning"] = 7, dict(OWN["notifications"]["quiet"]), "each"
            mem = doc["memory"]["settings"]
            mem.update({k: OWN["memory"][k] for k in ("wake", "reach", "related")})
            for section, ident, moved in (("notify", "set-nt-finished", "notifications.tell.finished"), ("notify", "set-n-quiet", "notifications.quiet.on"),
                                          ("memory", "set-m-wake", "memory.wake"), ("memory", "set-mem-wiki-Knowledge", "memory.wikis.Knowledge")):
                kept.write_text(json.dumps(OWN), encoding="utf-8")
                S.feed(d, doc)
                S.view(d, section, 1280, 1400)
                if ident not in S.ax_wait(d, "set-heading"):
                    S.press(d, "set-fold-memory-more")
                S.press(d, ident)
                got = S.sent(d)
                assert len(got) == 1 and "change" not in got[0], "the older app sent %s" % got
                said = saved(got[0])
                assert said["ok"], (ident, said)
                now, before = flat(json.loads(kept.read_text(encoding="utf-8"))), flat(OWN)
                lost = {k: (v, now.get(k)) for k, v in before.items() if now.get(k) != v and k != moved}
                assert not lost, "%s in the older app also changed %s" % (ident, lost)
            S.feed(d, S.seed(fx, remote=S.sessions_view()))
            S.view(d, "remote", 1280, 1400)
            S.ax_wait(d, "set-remote-sessions-g1")
            S.press(d, "set-remote-sessions-g1")
            assert not any("acknowledged" in r for r in S.sent(d)), "the older app says that a warning was read"
    finally:
        S.clean(d)


case_the_last_releases_app_in_settings_writes_no_default_over_a_choice.seed = "overview"
case_the_last_releases_app_in_settings_writes_no_default_over_a_choice.app_from = True


CASES = [
    ("Settings, the last release's app writes no default over a choice", case_the_last_releases_app_in_settings_writes_no_default_over_a_choice),
    ("Settings, each section has at most seven rows before More choices", case_each_section_has_at_most_seven_rows_in_front),
    ("Settings, no section shows a path, a command, a port or a key", case_no_section_shows_a_path_a_command_a_port_or_a_key),
    ("Settings, a link to a row opens the fold it stands in", case_a_link_to_a_row_opens_the_fold_it_stands_in),
    ("Settings, More choices says what differs, and a row goes back to its default", case_more_choices_says_what_differs_and_a_row_goes_back_to_its_default),
]
