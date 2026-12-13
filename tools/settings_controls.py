#!/usr/bin/env python3
"""The controls of the page's Settings dialog against the controls of the app's Settings window, one list for each of the eight sections (a development tool, not shipped).

    python3 tools/settings_controls.py                       # a scratch app of this tree on a fixture workspace; its page and its window
    python3 tools/settings_controls.py --app-from v0.93.0    # the window of that release's app (its own tree, built as it shipped)
    python3 tools/settings_controls.py --page PAGE --window-json FILE     # two lists already made
    python3 tools/settings_controls.py --dump FILE           # write the lists, to read again with --window-json

The page's list is read from its DOM: every visible control of the dialog's section (its folds opened, its help buttons counted apart), named as the row names it. The window's list
is read from the drive's accessibility tree (`settingsax`), each fold pressed open. A control is matched by the words of its name (case, quotes and spaces aside) and its class: a menu,
a field, or a press (a box, a radio, a button). The tool prints each section's differences and exits 1 when the page has a control the window lacks. A control the window has and
the page lacks is printed too, as a note: the window draws a few rows of the app's own.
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
import render  # noqa: E402
import settings_pairs as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# The page's controls of one section, in the order the dialog draws them. A control of the page's help ("?") is counted apart; the zone pickers' hidden swatches are not controls.
PAGE_LIST = """
(function(id){var s=document.getElementById(id);if(!s)return null;
s.querySelectorAll('details').forEach(function(d){d.open=true});
function vis(e){return !!(e.offsetWidth||e.offsetHeight||e.getClientRects().length)}
function text(e){return (e.textContent||'').replace(/\\s+/g,' ').trim()}
function rowname(e){var r=e.closest('.srow,.mkrow,.zrow,.gkrow,.slab');var sl=r&&(r.classList.contains('slab')?r:r.querySelector('.slab'));
 if(!sl)return '';var sp=sl.querySelector('label>span')||sl.querySelector('b')||sl,m='';
 sp.childNodes.forEach(function(n){if(n.nodeType===3)m+=n.textContent;else if(n.tagName!=='SMALL'&&n.tagName!=='INPUT')m+=n.textContent});return m.replace(/\\s+/g,' ').trim()}
var out=[],help=0;
s.querySelectorAll('input,select,textarea,button,summary,a.setlink,a.act').forEach(function(e){
 if(!vis(e))return;
 if(e.classList.contains('qhelp')){help++;return}
 var t=e.tagName.toLowerCase(),cls=t==='select'?'menu':(t==='textarea'||(t==='input'&&['text','number','time','search'].indexOf(e.type)>=0))?'field':'press';
 if(e.closest('.zswatches,.zpal,[role=listbox]'))return;
 var name=e.getAttribute('aria-label')||'';
 if((!name||name==='on')&&e.closest('label')&&t==='input'){var lb=e.closest('label').cloneNode(true);lb.querySelectorAll('small,input,select').forEach(function(x){x.remove()});name=text(lb)}
 if(!name||name==='on')name=(t==='button'||t==='a'||t==='summary')?text(e):rowname(e);
 if(!name)name=e.placeholder||text(e)||e.id;
 if(e.classList.contains('zbtn'))cls='menu';
 out.push({cls:cls,kind:t==='input'?e.type:t,name:name})});
return {controls:out,help:help}})(%s)
"""


def page_list(page):
    cdp, session, close = P.shell(1100, 2600, "light", page, None)
    try:
        P.open_dialog(cdp, session, dict(P.APP, hotkey=""))        # the scratch app has no menu shortcut set, so its window has no Clear beside the field: the page is told the same
        return {key: P.ev(cdp, session, PAGE_LIST % json.dumps(sid)) for key, sid, _ in P.SECTIONS}
    finally:
        close()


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
        S.view(d, P.WINDOW_ID[key], 980, 1400, False)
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


def compare(page, window, aliases=None):
    """(missing, extra): the page's controls the window has no match for, and the window's the page has none for, by section. Matching is one to one, in order."""
    missing, extra = {}, {}
    for key in page:
        want = [(c["cls"], norm(c["name"]), c["name"]) for c in (page[key] or {}).get("controls", [])]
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
        want_help = (page[key] or {}).get("help", 0)
        if window_help < want_help:
            missing[key].append("help: the page has %d \"?\" buttons, the window %d" % (want_help, window_help))
    return missing, extra


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--page")
    ap.add_argument("--window-json")
    ap.add_argument("--app-from", metavar="REF")
    ap.add_argument("--dump", metavar="FILE")
    ap.add_argument("--section", nargs="*", default=[])
    a = ap.parse_args(argv)
    sections = [s for s in P.SECTIONS if not a.section or s[0] in a.section]
    if a.window_json:
        lists = json.loads(Path(a.window_json).read_text())
        window = lists["window"]
        page = page_list(a.page) if a.page else lists["page"]       # a page named here is read again, so the page side can be tried on a window list already made
    else:
        import app_check
        import app_check_settings as S
        base = Path(tempfile.mkdtemp(prefix="garrick-controls-"))
        try:
            fx = app_check.Fixture(base)
            fx.install()
            P.full_lists(fx)
            page = page_list(a.page or str(fx.page))
            if a.app_from:
                import app_compare
                tree = app_compare.archive_tree(a.app_from, base / "old-tree")
                # that release's own drive file already has the Settings commands (`settingsax`, `settingsact`): nothing is laid over it
                app = app_compare.build(tree, fx.ws, base / "old-app", base, "old")
            else:
                app = fx.build_app(base / "app")
            app_check.refuse_unless_scratch(app)
            d = app_check.Drive(app, fx, base / "app.log")
            S.attach({"CASES": [], "Cannot": app_check.Cannot})
            try:
                doc = S.seed(fx)
                doc["channels"]["telegram"]["state"] = "off"          # the fixture's page has Telegram not set up: the window is shown the same state
                S.feed(d, doc)
                window = window_list(d, S, sections)
            finally:
                S.clean(d)
                d.close()
        finally:
            shutil.rmtree(base, ignore_errors=True)
    if a.dump:
        Path(a.dump).write_text(json.dumps({"page": page, "window": window}, indent=1))
    missing, extra = compare({k: page.get(k) for k, _, _ in sections}, window)
    bad = 0
    for key, _sid, _ in sections:
        print("== %s: the page has %d controls, the window %d" % (P.NAMES[key], len((page.get(key) or {}).get("controls", [])), len(window.get(key, []))))
        for line in missing.get(key, []):
            print("   MISSING in the window: " + line)
            bad += 1
        for line in extra.get(key, []):
            print("   note, only in the window: " + line)
    print("%d control(s) the page has and the window lacks" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
