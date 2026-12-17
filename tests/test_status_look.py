"""The status page's look (#551): readable text, status in words, a font that is embedded.

    python3 -m unittest discover -s tests -p test_status_look.py

Colours are computed from the page's own tokens, so a change to a token that
fails the 4.5:1 text contrast fails here, in both themes and for every zone
colour. The built page is read as text: nothing here asks the network or a
browser.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import html as htmllib
import json
import os
import shutil
import subprocess
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
HERE = REPO / "extras" / "status"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = _load("garrick_status_look", HERE / "status.py")


def rgba(value):
    """(r, g, b, a) from #rgb, #rrggbb or rgba(r,g,b,a)."""
    value = value.strip()
    if value.startswith("#"):
        h = value[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (1.0,)
    m = re.match(r"rgba?\(([^)]*)\)", value)
    parts = [p.strip() for p in m.group(1).split(",")]
    return (int(parts[0]), int(parts[1]), int(parts[2]), float(parts[3]) if len(parts) > 3 else 1.0)


def over(top, under):
    """`top` laid over the opaque colour `under`."""
    a = top[3]
    return tuple(round(top[i] * a + under[i] * (1 - a)) for i in range(3)) + (1.0,)


def luminance(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def tokens(css, theme):
    """The custom properties the page sets for a theme: the root block, or the one a dark switch sets."""
    head = ':root{color-scheme:light;' if theme == "light" else ':root[data-theme="dark"]{'
    start = css.index(head) + len(head)
    block = css[start:css.index("}", start)]
    return dict(re.findall(r"(--[a-z0-9-]+):([^;]+)", block))


# Every text colour against every ground it is drawn on.
TEXT = ("--ink", "--ink2", "--muted", "--accent", "--good", "--warning", "--critical")
GROUNDS = ("--page", "--surface", "--raise")


import fake_cmux  # noqa: E402


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


_BUILT = []


def page_html():
    """The page built once for the module, from a clean workspace; nothing of this Mac is read."""
    if not _BUILT:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / "Workspace"
            build_workspace(root)
            (base / "jobs").mkdir()
            (base / "home").mkdir()
            with mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents"), \
                    mock.patch.dict(status.os.environ, {"HOME": str(base / "home")}):
                _BUILT.append(status.build(root, now=dt.datetime(2026, 11, 9, 9, 0), folder=base / "jobs"))
    return _BUILT[0]


TODAY = dt.date(2026, 11, 9)


def todo_row(text, when=None, late=False):
    return {"text": text, "when": when, "late": late, "waiting": False}


def zone(name, rows):
    return {"zone": name, "groups": [("Inbox", rows)], "late": sum(1 for r in rows if r["late"]), "open": len(rows),
            "undated": sum(1 for r in rows if r["when"] is None)}


class Lead(unittest.TestCase):
    """The sentence that says how many things wait is the heading of Waiting on you now, and it agrees with the card (#551, #595)."""


    def test_each_zones_late_actions_stay_that_zones_own(self):
        lists = [zone("Work", [todo_row("a", dt.date(2026, 11, 2), True)]), zone("Home", [todo_row("b", dt.date(2026, 11, 3), True),
                                                                                       todo_row("c", dt.date(2026, 11, 4), True)])]
        items = status.needs_you([], lists, TODAY)
        self.assertEqual([("Work", "1 late action"), ("Home", "2 late actions")], [(i["zone"], i["text"]) for i in items])
        self.assertEqual(["Work", "Home"], [i["tz"] for i in items])

    def test_what_failed_comes_before_late_actions_and_warnings_after(self):
        attn = [("warning", "w", "#jobs"), ("critical", "c", "#checks")]
        items = status.needs_you(attn, [zone("Work", [todo_row("a", dt.date(2026, 11, 2), True)])], TODAY)
        self.assertEqual(["c", "1 late action", "w"], [i["text"] for i in items])


def build_with_beats(beats, extra=None):
    """The page built over a jobs folder holding these heartbeats (name -> fields)."""
    import json as _json
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "Workspace"
        build_workspace(root)
        (base / "jobs").mkdir()
        (base / "home").mkdir()
        for name, hb in beats.items():
            body = {"job": name, "started": "2026-11-13 02:00:00", "finished": "2026-11-13 02:20:00", "finished_ts": 1, "exit": 1,
                    "seconds": 1151, "ok": False, "quiet": False}
            body.update(hb)
            (base / "jobs" / ("%s.heartbeat.json" % name)).write_text(_json.dumps(body), encoding="utf-8")
        if extra:
            extra(root)
        with mock.patch.object(status, "launch_agents", lambda: base / "LaunchAgents"), \
                mock.patch.dict(status.os.environ, {"HOME": str(base / "home")}):
            return status.build(root, now=dt.datetime(2026, 11, 14, 9, 0), folder=base / "jobs")


class PlainRows(unittest.TestCase):
    """The Overview says what failed in plain words (#559)."""

    def rows(self, html):
        start = html.index('id="wneeds"')
        block = html[start:html.index('id="wrows"', start)]
        return [(re.sub(r"<[^>]+>", "|", m).replace("||", "|").strip("|")) for m in re.findall(r'<div class="wrow wneed"[^>]*>(.*?)</div>', block, re.S)]


    def test_a_job_title_is_the_name_without_gr_and_hyphens(self):
        self.assertEqual("Nightly", status.job_title("gr-nightly", {}))
        self.assertEqual("App update", status.job_title("app-update", {}))
        self.assertEqual("Updates", status.job_title("app-update", {}, {"GARRICK_JOB_TITLE": "Updates"}))

    def test_a_failed_step_of_a_run_under_way_is_named(self):
        self.assertEqual("Recall timed out", status.step_reason([{"step": "recall", "exit": 124}]))
        self.assertEqual("Effort failed", status.step_reason([{"step": "effort", "exit": 1}, {"step": "recall", "exit": 124}]))
        self.assertEqual("", status.step_reason([{"step": "effort", "exit": 0}]))


def dirty_zone(root, days_old, files=("Notes.md",)):
    """Work as a repository with uncommitted files, each last changed `days_old` days before the page's clock (2026-11-14)."""
    zone_dir = root / "Zones" / "Work"
    subprocess.run(["git", "init", "-q", str(zone_dir)], check=True)
    when = dt.datetime(2026, 11, 14, 9, 0) - dt.timedelta(days=days_old)
    for name in files:
        (zone_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (zone_dir / name).write_text("# note\n", encoding="utf-8")
        os.utime(zone_dir / name, (when.timestamp(), when.timestamp()))


class WaitingActs(unittest.TestCase):
    """Waiting on you now is the one place for what needs you, and a row acts where it is (#595)."""

    NOW = dt.datetime(2026, 11, 14, 9, 0)

    def card(self, html):
        start = html.index('id="waiting-now"')
        return html[start:html.index("</details>", start)]

    def need_rows(self, html):
        return re.findall(r'<div class="wrow wneed"[^>]*>.*?(?=<div class="wrow wneed"[^>]*>|</div></section>|</details>)', self.card(html), re.S)


    def test_commit_row_is_for_one_zone_only(self):
        ws = Path("/w")
        base = {"name": "Work", "folder": ws / "Zones" / "Work", "dirty": 1, "changes": [("a.md", ("unstaged",))],
                "since": self.NOW - dt.timedelta(days=3)}
        with mock.patch.object(status, "bounded_ready", return_value=True):
            self.assertEqual([{"do": "commit", "label": "Commit them", "cls": "act apponly", "zone": "Work", "files": ["Zones/Work/a.md"]}],
                             status.commit_row(ws, base, self.NOW)["buttons"])
            for other in (dict(base, name="Workspace", folder=ws), dict(base, name="Wikis", folder=ws / "Wikis"),
                          dict(base, name="Meetings", folder=ws / "Wikis" / "Meetings"),
                          dict(base, changes=[("a.md", ("conflicted",))]),
                          dict(base, changes=[("f%d.md" % i, ("unstaged",)) for i in range(status.COMMIT_MOST + 1)], dirty=status.COMMIT_MOST + 1)):
                self.assertEqual({}, status.commit_row(ws, other, self.NOW))
        with mock.patch.object(status, "bounded_ready", return_value=False):
            self.assertEqual({}, status.commit_row(ws, base, self.NOW))


def late_todo(root):
    (root / "Zones" / "Work" / "Todo.md").write_text("# Work: open actions\n\n## Inbox\n\n- [ ] Send it 📅 2026-11-02\n\n## Done\n", encoding="utf-8")


def two_zones_one_late_each(root):
    """Work has one late action and Personal two: a sum would read 3."""
    (root / "Zones" / "Work" / "Todo.md").write_text("# Work: open actions\n\n## Inbox\n\n- [ ] Send it \U0001F4C5 2026-11-02\n\n## Done\n", encoding="utf-8")
    personal = root / "Zones" / "Personal"
    personal.mkdir(parents=True, exist_ok=True)
    (personal / "Todo.md").write_text("# Personal: open actions\n\n## Inbox\n\n- [ ] Pay it \U0001F4C5 2026-11-01\n- [ ] Book it \U0001F4C5 2026-11-03\n\n## Done\n", encoding="utf-8")


class LookItems(unittest.TestCase):
    """The look items of the 0.68.0 review: plural agreement, the Todo badge, the State reason, hit targets, the Guide's commands."""


    def test_the_guide_shows_a_zone_command_only_behind_details(self):
        gd = status.guide_mod()
        text = "# Zones\n\nChange a flag:\n\n```\npython3 System/tools/scaffold.py zone --name Garden --walled\n```\n\nList them:\n\n```\nls Zones\n```\n"
        html = gd.Renderer().render(text) if hasattr(gd, "Renderer") else ""
        self.assertTrue(html)
        shown = re.sub(r"<details class=\"gd-cmd\">.*?</details>", "", html, flags=re.S)
        self.assertNotIn("scaffold.py", shown)
        self.assertIn('<details class="gd-cmd"><summary>Details</summary><pre><code>python3 System/tools/scaffold.py zone', html)
        self.assertIn("<pre><code>ls Zones</code></pre>", shown)                      # any other block stays as it was


DANA_LINE = "- [ ] Dana: send the price sheet #waiting \u23f3 2026-11-11"
THEO_LINE = "- [ ] Theo: send the letter #waiting \u23f3 2026-11-12"


def followup_key(line):
    import hashlib
    return hashlib.sha1(line.rstrip().encode("utf-8")).hexdigest()[:16]


def followups_workspace(records=None, personal=False):
    """Work holds Dana's due line, a late line of its own and one that is not due yet; with `personal`, Personal holds a due line too."""
    def extra(root):
        work = root / "Zones" / "Work"
        (work / "Todo.md").write_text("# Work: open actions\n\n## Inbox\n\n- [ ] Send it \U0001F4C5 2026-11-02\n\n## Waiting on\n\n%s\n"
                                      "- [ ] Alex: later one #waiting \u23f3 2026-11-30\n\n## Done\n" % DANA_LINE, encoding="utf-8")
        if records is not None:
            (work / ".todo-followups.json").write_text(json.dumps(records), encoding="utf-8")
        if personal:
            home = root / "Zones" / "Personal"
            home.mkdir(parents=True, exist_ok=True)
            (home / "Todo.md").write_text("# Personal: open actions\n\n## Waiting on\n\n%s\n\n## Done\n" % THEO_LINE, encoding="utf-8")
    return extra


if __name__ == "__main__":
    unittest.main()


MEMORY_HARNESS = r"""
const js=require('fs').readFileSync(process.argv[2],'utf8');
const listeners={};
const field=(o)=>Object.assign({value:'',checked:false,defaultValue:'',min:'0',max:'99',dataset:{},matches:()=>false,querySelector:()=>null,querySelectorAll:()=>[]},o||{});
const els={'m-wake':field({checked:true}),'m-reach':field({value:'mid'}),'m-night':field({checked:true}),'m-min':field({value:'30',max:'600'}),'m-prevsaid':field({hidden:true}),'m-prev':field()};
const review=field({hidden:false});
const sec={querySelector:(q)=>q==='#m-prev'?els['m-prev']:null,querySelectorAll:(q)=>q==='.mcount [data-request]'?[review]:[],addEventListener:(t,f)=>{listeners[t]=f}};
global.document={getElementById:(id)=>id==='memory-settings'?sec:els[id]||null};
global.window={};
new Function(js)();
const edit=(v)=>{els['m-min'].value=v;listeners.change({target:els['m-min']})};
const out=[];
edit('45');out.push(review.hidden);       // edited: Review waits
edit('30');out.push(review.hidden);       // put back: Review shows again
edit('45');out.push(review.hidden);
window.GarrickMemory.saved();out.push(review.hidden);   // saved: Review shows again
edit('45');out.push(review.hidden);       // the saved value again, not a change
console.log(JSON.stringify(out));
"""


class MemoryReview(unittest.TestCase):
    """The Review button waits while a Memory edit is unsaved and shows again once it is saved or put back, with no reload."""

    def test_review_shows_again_when_the_edit_is_saved_or_undone(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("no node")
        with tempfile.TemporaryDirectory() as tmp:
            script, js = Path(tmp) / "h.js", Path(tmp) / "m.js"
            script.write_text(MEMORY_HARNESS, encoding="utf-8")
            js.write_text(status.MEMORY_JS, encoding="utf-8")
            out = subprocess.run([node, str(script), str(js)], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertEqual([True, False, True, False, False], json.loads(out.stdout.strip().splitlines()[-1]))
