"""The controls of the app's Settings window against the controls of the last release's window, one list for each of the eight sections (a development tool, not shipped).

    python3 tools/settings_controls.py                       # a scratch app of this tree and one of the last tag, on one fixture workspace
    python3 tools/settings_controls.py --against v0.97.0     # the window of that release's app (its own tree, built as it shipped)
    python3 tools/settings_controls.py --window-json FILE    # two lists already made
    python3 tools/settings_controls.py --dump FILE           # write the lists, to read again with --window-json

Until 0.98.0 the reference was the page's Settings dialog, read from its DOM. No build writes a page since then (P7l), so the
reference is the last release's window, read the same way as this tree's: from the drive's accessibility tree (`settingsax`),
each fold pressed open. A control is matched by the words of its name (case, quotes and spaces aside) and its class: a menu, a
field, or a press (a box, a radio, a button). The tool prints each section's differences and exits 1 when the last release's
window has a control this window lacks. A control only this window has is printed too, as a note: a row a release adds.
"""
import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent

# The eight sections: (key, the page's old id, the name), the window's identifier of each, and its name.
SECTIONS = [("opening", "launcher-settings", "Opening work"), ("ask", "ask-settings", "Ask"), ("notify", "notify-settings", "Notifications"),
            ("memory", "memory-settings", "Older pages"), ("walls", "walls-settings", "Walls"), ("remote", "remote-settings", "Remote access"),
            ("look", "look-settings", "Look"), ("about", "about-settings", "About")]
WINDOW_ID = {"opening": "launchers", "ask": "ask", "notify": "notify", "memory": "memory", "walls": "walls", "remote": "remote", "look": "look", "about": "about"}
NAMES = {key: name for key, _, name in SECTIONS}


def full_lists(fx):
    """The lists the last review of each wiki wrote, so that Older pages shows its Full list in both windows."""
    folder = fx.ws / "System" / "generated" / "fade"
    folder.mkdir(parents=True, exist_ok=True)
    for wiki in ("Meetings", "Knowledge"):
        (folder / ("%s.md" % wiki)).write_text("# Older pages in %s\n\nNothing here is real: a fixture's list.\n" % wiki, encoding="utf-8")


def as_reference(rows):
    """One section of a window's list in the shape compare() reads as the reference: its controls, and its "?" buttons counted apart."""
    return {"controls": [{"cls": r["cls"], "name": r["name"]} for r in rows if not r["ident"].startswith("set-help-")],
            "help": sum(1 for r in rows if r["ident"].startswith("set-help-"))}


def klass(role):
    if role == "AXPopUpButton":
        return "menu"
    if role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"):
        return "field"
    return "press"


def window_list(d, S, sections):
    """Each section's controls as the accessibility tree has them: every element with an identifier of ours that can be set or pressed."""
    out = {}
    for key, _sid, _ in sections:
        S.view(d, WINDOW_ID[key], 980, 1400, False)
        items = S.ax_wait(d, "set-heading")
        for ident in sorted(i for i in items if i.startswith("set-fold-")):         # every fold open, so that what is in it is counted
            if S.val(items, ident) == "0":
                S.press(d, ident)
        time.sleep(0.4)
        items = S.ax(d)
        rows = []
        for ident, it in sorted(items.items(), key=lambda kv: (kv[1]["y"], kv[1]["x"])):
            if it["role"] in ("AXStaticText", "AXHeading", "AXGroup", "AXScrollArea", "AXSplitGroup", "AXImage") or it["w"] <= 0:
                continue
            if ident.startswith(("set-nav-", "set-foot", "set-heading")):
                continue
            rows.append({"ident": ident, "cls": klass(it["role"]), "role": it["role"], "name": it["label"] or it["value"] or ident, "x": it["x"], "y": it["y"]})
        out[key] = rows
    return out


STOP = {"for", "the", "a", "an", "to", "of", "it", "its", "show", "cards", "me"}


def norm(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("’", "'")).strip()


def words(text):
    """The words of a name, without the small ones: two names match when the words of one are all in the other."""
    return {w for w in norm(text).split() if w not in STOP}


def compare(reference, window, aliases=None):
    """(missing, extra): the reference's controls the window has no match for, and the window's the reference has none for, by section.
    Matching is one to one, in order. The reference is the last release's window (as_reference()); until 0.98.0 it was the page's dialog."""
    missing, extra = {}, {}
    for key in reference:
        want = [(c["cls"], norm(c["name"]), c["name"]) for c in (reference[key] or {}).get("controls", [])]
        have = [(w["cls"], norm(w["name"]), w) for w in window.get(key, [])]
        used = set()
        lack = []
        for cls, n, raw in want:
            hit = None
            for i, (wc, wn, _) in enumerate(have):
                if i in used or wc != cls:
                    continue
                a, b = words(n), words(wn)
                if wn == n or (a and b and (a <= b or b <= a)):
                    hit = i
                    break
            if hit is None:
                lack.append("%s: %s" % (cls, raw))
            else:
                used.add(hit)
        missing[key] = lack
        extra[key] = ["%s: %s (%s)" % (have[i][0], have[i][2]["name"], have[i][2]["ident"]) for i in range(len(have)) if i not in used and not have[i][2]["ident"].startswith("set-help-")]
        window_help = sum(1 for _, _, w in have if w["ident"].startswith("set-help-"))
        want_help = (reference[key] or {}).get("help", 0)
        if window_help < want_help:
            missing[key].append("help: the last release has %d \"?\" buttons, this window %d" % (want_help, window_help))
    return missing, extra


def read_window(fx, base, sections, ref=None):
    """The Settings window's list of a scratch app on the fixture: this tree's, or with `ref` that release's, built from its own tree."""
    import app_check
    import app_check_settings as S
    tag = ref or "head"
    if ref:
        import app_compare
        tree = app_compare.archive_tree(ref, base / ("tree-" + tag))
        # that release's own drive file already has the Settings commands (`settingsax`, `settingsact`): nothing is laid over it
        app = app_compare.build(tree, fx.ws, base / ("app-" + tag), base, tag)
    else:
        app = fx.build_app(base / "app-head")
    app_check.refuse_unless_scratch(app)
    d = app_check.Drive(app, fx, base / ("app-%s.log" % tag))
    S.attach({"CASES": [], "Cannot": app_check.Cannot})
    try:
        doc = S.seed(fx)
        doc["channels"]["telegram"]["state"] = "off"          # Telegram not set up in either window
        S.feed(d, doc)
        return window_list(d, S, sections)
    finally:
        S.clean(d)
        d.close()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--against", metavar="REF", help="the release whose window is the reference (default: the last tag)")
    ap.add_argument("--window-json", help="two lists already made: {\"reference\": ..., \"window\": ...}")
    ap.add_argument("--dump", metavar="FILE")
    ap.add_argument("--section", nargs="*", default=[])
    a = ap.parse_args(argv)
    sections = [s for s in SECTIONS if not a.section or s[0] in a.section]
    if a.window_json:
        lists = json.loads(Path(a.window_json).read_text())
        reference, window = lists["reference"], lists["window"]
    else:
        import app_check
        import app_compare
        base = Path(tempfile.mkdtemp(prefix="garrick-controls-"))
        try:
            fx = app_check.Fixture(base)
            fx.install()
            full_lists(fx)
            reference = read_window(fx, base, sections, a.against or app_compare.last_tag())
            window = read_window(fx, base, sections)
        finally:
            shutil.rmtree(base, ignore_errors=True)
    if a.dump:
        Path(a.dump).write_text(json.dumps({"reference": reference, "window": window}, indent=1))
    missing, extra = compare({k: as_reference(reference.get(k, [])) for k, _, _ in sections}, window)
    bad = 0
    for key, _sid, _ in sections:
        print("== %s: the last release's window has %d controls, this one %d" % (NAMES[key], len(reference.get(key, [])), len(window.get(key, []))))
        for line in missing.get(key, []):
            print("   MISSING in this window: " + line)
            bad += 1
        for line in extra.get(key, []):
            print("   note, only in this window: " + line)
    print("%d control(s) the last release's window has and this one lacks" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
