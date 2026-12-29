"""The Guide's own page (0.95.0, P4): guide.py writes System/generated/guide.html, which the Mac app shows in a window of its own.

    cd tests && python3 -m unittest test_guide_page

The page holds what the status page's Guide tab holds, and nothing more: the same pages, the same contents and the same script. It has no
bridge to the app, so nothing in it can ask for a change. It is written whole or not at all.
"""
from __future__ import annotations

import importlib.util
import os
import json
import re
import shutil
import signal
import time
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "extras" / "status" / "guide.py"
SCREENS = ("overview", "todo", "context", "status", "ask", "explore", "settings", "menu-bar")     # the App, screen by screen (#957)
EVERYDAY = ("open-and-wrap", "actions", "calls-and-mail", "find", "correct")
SPLIT = "extras/status-page.md"                                                                     # the page the App's text was on, now a pointer


def load():
    spec = importlib.util.spec_from_file_location("guide_under_test", str(GUIDE))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# A window of two parts, one page each: `use` says apple, `adv` says pear. Each step gives [Advanced is open, Use Garrick is hidden, Advanced is hidden].
FOLD_HARNESS = r"""
var src=JSON.parse(process.argv[1]),typed,location={hash:''},window={scrollY:0,scrollTo:function(){}},localStorage={getItem:function(){return null},setItem:function(){}};
function cls(){var has={};return{toggle:function(n,on){has[n]=!!on},contains:function(n){return !!has[n]},add:function(n){has[n]=true}}}
function part(name,word){var p={id:'guide-'+name,tagName:'ARTICLE',hidden:false,children:[{tagName:'P',textContent:word}]};
var a={textContent:name,setAttribute:function(){},removeAttribute:function(){}};
var li={dataset:{p:p.id},hidden:false,classList:cls(),firstElementChild:a,querySelectorAll:function(){return[]},closest:function(){return li.details}};
var sec={hidden:false,querySelector:function(){return li.hidden?null:li}};return{page:p,li:li,sec:sec}}
var use=part('use','apple'),adv=part('adv','pear'),toc={classList:cls()},none={hidden:true};
var details={open:false,querySelector:function(){return adv.li.classList.contains('on')?adv.li:null}};use.li.details=null;adv.li.details=details;
var q={value:'',addEventListener:function(n,f){if(n==='input')typed=f}};
var box={insertAdjacentHTML:function(){},addEventListener:function(){},
querySelector:function(s){return{'.gd-adv':details,'.gd-toc':toc,'.gd-none':none,'.gd-q':q,'.gd-side':{},'.gd-it.on':null}[s]||null},
querySelectorAll:function(s){return{'.gd-page':[use.page,adv.page],'.gd-it':[use.li,adv.li],'.gd-sec,.gd-part':[use.sec,adv.sec]}[s]||[]}};
var document={readyState:'complete',addEventListener:function(){},getElementById:function(id){
if(id==='guide')return box;if(id==='guide-src')return{textContent:'',remove:function(){}};
var p=[use.page,adv.page].filter(function(x){return x.id===id})[0];if(!p)return null;
p.closest=function(){return p};p.classList={contains:function(){return false}};p.scrollIntoView=function(){};return p}};
function getComputedStyle(){return{position:''}}
eval(src);
function now(){return[details.open,use.sec.hidden,adv.sec.hidden]}
var out={};window.GarrickGuide.mount();out.start=now();
q.value='apple';typed();out.searched=now();q.value='';typed();out.cleared=now();
window.GarrickGuide.go('guide-adv');out.opened=details.open;
process.stdout.write(JSON.stringify(out));
"""


class TheGuidesOwnPage(unittest.TestCase):
    def setUp(self):
        self.gd = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name)
        shutil.copytree(REPO / "docs", self.ws.joinpath(*self.gd.DOCS))
        (self.ws / "System" / "garrick-changelog.md").write_text("# Changelog\n\n## [0.95.0] - 2026-12-20\n\n- A change.\n", encoding="utf-8")

    def test_it_holds_what_the_tab_holds_and_nothing_more(self):
        body, held = self.gd.guide(self.ws.joinpath(*self.gd.DOCS), self.gd._ref(self.ws))
        page = self.gd.page(self.ws)
        self.assertIn(body, page)
        self.assertIn(held, page)
        self.assertIn(self.gd.GUIDE_JS, page)
        self.assertIn('<body data-tab="guide">', page)          # GUIDE_JS puts the pages in at once
        rest = page.replace(held, "").replace(self.gd.GUIDE_JS, "").replace(self.gd.GUIDE_CSS, "").replace(self.gd.PAGE_CSS, "")
        self.assertNotIn("gd-page", rest)                         # no page but the tab's

    def test_a_link_in_the_guide_is_answered_by_the_pages_own_script(self):
        """The page has no script but GUIDE_JS, so GUIDE_JS answers a click on a link to a hidden page (0.95.0 to 0.102.0 answered none)."""
        self.assertIn("addEventListener('click'", self.gd.GUIDE_JS)
        self.assertIn("""a[href^="#guide-"]""", self.gd.GUIDE_JS)

    def test_every_link_inside_the_guide_has_a_place_to_go(self):
        page = self.gd.page(self.ws)
        ids = set(re.findall(r' id="([^"]+)"', page))
        self.assertEqual([], sorted({h for h in re.findall(r'href="#([^"]+)"', page) if h not in ids}))

    def test_the_contents_hold_every_page_once_and_no_pointer(self):
        """The App's pages, one for each screen, are under *The Garrick app*; a page that only points to another has no line."""
        docs = self.ws.joinpath(*self.gd.DOCS)
        pages = self.gd.doc_pages(docs)
        order = self.gd.contents(docs, pages)
        self.assertEqual(["app/%s.md" % n for n in SCREENS], dict(order)["The Garrick app"][:len(SCREENS)])
        self.assertEqual(["use/%s.md" % n for n in SCREENS], dict(order)["The app, screen by screen"])
        listed = [p for _, names in order for p in names]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(sorted(set(pages) - set(self.gd.POINTERS)), sorted(listed))

    def test_the_everyday_tasks_with_no_page_have_one_in_use_garrick(self):
        """#957: they are under *Everyday work*, after *Start here*, and hold no Terminal command and no code name."""
        docs = self.ws.joinpath(*self.gd.DOCS)
        order = self.gd.contents(docs, self.gd.doc_pages(docs))
        titles = [t for t, _ in order]
        self.assertIn("Everyday work", titles)
        self.assertEqual(titles.index("Start here") + 1, titles.index("Everyday work"))
        self.assertEqual(["everyday/%s.md" % n for n in EVERYDAY], dict(order)["Everyday work"])
        for name in EVERYDAY:
            text = (docs / "everyday" / (name + ".md")).read_text(encoding="utf-8")
            for code in ("```", "python3", ".py", "()"):
                self.assertNotIn(code, text, name)

    def toc(self):
        _, held = self.gd.guide(self.ws.joinpath(*self.gd.DOCS), self.gd._ref(self.ws))
        return re.search(r'<div class="gd-toc"[^>]*>(.*?)<p class="gd-none', held, re.S).group(1)

    def listed_in(self, chunk):
        return [p[len(self.gd.PREFIX):] for p in re.findall(r'<li class="gd-it" data-p="([^"]+)"', chunk)]

    def test_the_guide_is_two_parts_use_garrick_open_and_advanced_folded(self):
        """#957: *Use Garrick* comes first, open; *Advanced* is folded, a details with no `open`."""
        toc = self.toc()
        self.assertLess(toc.index(">Use Garrick<"), toc.index(">Advanced<"))
        self.assertIn('<details class="gd-part gd-adv"><summary>Advanced</summary>', toc)
        use, advanced = toc.split('<details class="gd-part gd-adv">', 1)
        self.assertIn('<div class="gd-part"><h2>Use Garrick</h2>', use)
        self.assertNotIn("<details", use)
        use_pages, adv_pages = self.listed_in(use), self.listed_in(advanced)
        self.assertEqual(["why-garrick", "using-the-app", "use-arranged", "first-session"], use_pages[:4])
        for page in ["everyday-%s" % n for n in EVERYDAY] + ["use-%s" % n for n in SCREENS] + ["use-words", "use-walls", "use-update", "use-when-wrong"]:
            self.assertIn(page, use_pages)
        for page in ["app-%s" % n for n in SCREENS]:
            self.assertIn(page, adv_pages)
        self.assertEqual("map", adv_pages[0])
        for page in ("concepts", "context", "principles", "updating", "when-something-fails", "try-it-safely", "example", "first-session-in-detail", "first-steps", "terminal-setup", "guided-session", "commands", "machines", "harnesses",
                     "app-setup", "architecture", "enforced", "read-guard", "app-actions", "extras-index", "extras-cmux"):
            self.assertIn(page, adv_pages)

    def test_the_map_leads_to_every_part_and_every_page_of_advanced(self):
        """The picture's parts, the groups of *Advanced* and the headings of the map page are the same, and the map links every page of them."""
        docs = self.ws.joinpath(*self.gd.DOCS)
        text = (docs / self.gd.MAP).read_text(encoding="utf-8")
        groups = [title for part, gs in self.gd.PARTS if part == self.gd.ADVANCED for title, _ in gs if title != self.gd.HOW]
        self.assertEqual(groups, re.findall(r"(?m)^## (.+)$", text))
        self.assertEqual(set(groups) - {self.gd.ADDONS}, set(self.gd.MAP_BOXES))
        order = dict(self.gd.contents(docs, self.gd.doc_pages(docs)))
        for title in groups:
            under = text.split("\n## %s\n" % title, 1)[1].split("\n## ", 1)[0].split("\nRead: ", 1)[1]
            linked = re.findall(r"\]\(([^)#]+)\)", under)
            missing = set(order[title]) - set(linked)
            self.assertEqual({"extras/every-extra.md"} if title == self.gd.ADDONS else set(), missing, title)

    def test_a_page_of_advanced_says_where_it_is_on_the_map(self):
        page = self.gd.page(self.ws)
        ids = set(re.findall(r' id="([^"]+)"', page))
        spots = re.findall(r'<a class="gd-spot" href="#([^"]+)"', page)
        self.assertEqual(sum(len(b) for b in self.gd.MAP_BOXES.values()), len(spots))
        self.assertLessEqual(set(spots), ids)
        article = page.split('id="guide-concepts"', 1)[1].split("</article>", 1)[0]
        self.assertIn('<a href="#guide-map--the-record">', article)
        self.assertEqual(len(self.gd.MAP_BOXES["The record"]), article.count(' class="on"'))
        self.assertNotIn("gd-where", page.split('id="guide-use-words"', 1)[1].split("</article>", 1)[0])

    def test_the_picture_is_the_size_the_boxes_are_measured_on(self):
        import hashlib
        import struct
        raw = (REPO / "docs" / "architecture" / "solution.png").read_bytes()
        self.assertEqual("565abb8d5d5de62b5900573be6f72994d7f759dd85f148a16c3fdca6db824bfa", hashlib.sha256(raw).hexdigest(),
                         "the picture was drawn again: measure MAP_BOXES on it, look at the map page, then put its new hash here")
        head = raw[:24]
        w, h = struct.unpack(">II", head[16:24])
        self.assertAlmostEqual(self.gd.MAP_SIZE[0] / self.gd.MAP_SIZE[1], w / h, places=2)

    def test_a_search_opens_the_folded_part(self):
        """The search reads both parts and, while it has words, opens *Advanced*; Use Garrick stays first in the page's order."""
        self.assertIn("fold(w.length>0)", self.gd.GUIDE_JS)
        self.assertIn(".gd-adv", self.gd.GUIDE_JS)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_advanced_opens_for_a_search_and_for_its_own_page_and_a_part_with_no_hit_is_hidden(self):
        """#957, the script itself, run over a stand-in for the window: what a search and opening a page do to the two parts."""
        done = subprocess.run(["node", "-e", FOLD_HARNESS, json.dumps(self.gd.GUIDE_JS)], capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual({"start": [False, False, False], "searched": [True, False, True], "cleared": [False, False, False], "opened": True},
                         json.loads(done.stdout))

    def test_a_link_to_a_pointer_page_has_a_page_to_open(self):
        """#957: a page that only says where its text went has no line in the contents, and a link to it opens it in the window."""
        page = self.gd.page(self.ws)
        docs = self.ws.joinpath(*self.gd.DOCS)
        for pointer in self.gd.POINTERS:
            self.assertIn(pointer, self.gd.doc_pages(docs))
            self.assertIn('<article class="gd-page" id="%s"' % self.gd.page_id(pointer), page)
            self.assertEqual("#" + self.gd.page_id(pointer), self.gd.Docs(docs).resolve("commands.md", pointer))

    def test_every_heading_of_the_split_page_leads_to_where_its_text_is(self):
        """#957: the old App page keeps every heading with a line under it, and a link to one of them opens the new place in the window."""
        docs = self.ws.joinpath(*self.gd.DOCS)
        d = self.gd.Docs(docs)
        page = self.gd.page(self.ws)
        ids = set(re.findall(r' id="([^"]+)"', page))
        headings = [h for h in re.findall(r"(?m)^#{2,4} (.+)$", (docs / SPLIT).read_text(encoding="utf-8"))]
        self.assertEqual(40 - 1, len(headings))
        for heading in headings:
            with self.subTest(heading):
                to = d.resolve("commands.md", SPLIT + "#" + self.gd.slug(heading))
                self.assertNotIn(self.gd.page_id(SPLIT), to)
                if not to.startswith("https://"):                     # a text that moved to docs/decisions/ opens on GitHub
                    self.assertIn(to[1:], ids)
                else:
                    self.assertIn("/docs/decisions/internals/app.md", to)
                self.assertIn(' id="%s"' % self.gd.page_id(SPLIT, self.gd.slug(heading)), page)
        self.assertEqual("#" + self.gd.page_id("app/settings.md", "settings"), d.resolve("commands.md", SPLIT + "#settings"))
        self.assertEqual("#" + self.gd.page_id(SPLIT), d.resolve("commands.md", SPLIT))

    def test_next_and_previous_walk_the_whole_guide(self):
        page = self.gd.page(self.ws)
        order = re.findall(r'<li class="gd-it" data-p="([^"]+)"', page)
        self.assertEqual(order[1:], re.findall(r'<a class="gd-next" href="#([^"]+)"', page))
        self.assertEqual(order[:-1], re.findall(r'<a class="gd-prev" href="#([^"]+)"', page))

    def test_it_has_no_way_to_ask_the_app_for_anything(self):
        page = self.gd.page(self.ws)
        for word in ("messageHandlers", "postMessage", "GarrickAct", "page_action"):
            self.assertNotIn(word, page.replace(self.gd.guide(self.ws.joinpath(*self.gd.DOCS), self.gd._ref(self.ws))[1], ""))

    def test_its_links_into_garrick_name_the_release_the_workspace_runs(self):
        self.assertEqual("v0.95.0", self.gd._ref(self.ws))
        self.assertIn("/blob/v0.95.0/", self.gd.page(self.ws))

    def test_the_command_writes_it_whole_where_the_app_reads_it(self):
        out = subprocess.run([sys.executable, str(GUIDE), "--workspace", str(self.ws)], capture_output=True, text=True, timeout=120)
        self.assertEqual(0, out.returncode, out.stderr)
        written = self.ws / "System" / "generated" / "guide.html"
        self.assertEqual(self.gd.page(self.ws), written.read_text(encoding="utf-8"))
        self.assertEqual(["guide.html"], sorted(p.name for p in written.parent.iterdir()))       # nothing left beside it

    def test_with_no_docs_it_says_how_to_get_them(self):
        shutil.rmtree(self.ws.joinpath(*self.gd.DOCS))
        self.assertIn("has no copy of Garrick&#x27;s docs yet", self.gd.page(self.ws))

    def test_a_headings_old_name_still_arrives(self):
        # try-it-safely's headings were renamed (#958): a link to an old name keeps its place in the window, as on GitHub.
        g = load()
        body = g.Docs(REPO / "docs").render("try-it-safely.md")[1]
        for old in ("nothing-in-your-home-config-is-written", "your-existing-setup-is-untouched", "remove-it-by-deleting-the-folder"):
            self.assertIn('<a id="%s"></a>' % g.page_id("try-it-safely.md", old), body)
        self.assertNotIn("&lt;a id", body)


class AKilledOrSlowWrite(unittest.TestCase):
    """L7: a run that is stopped leaves no `.guide-….html` in System/generated, and one a hard kill left behind is cleared by the next."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name)
        self.gen = self.ws / "System" / "generated"
        self.gen.mkdir(parents=True)

    def test_a_run_stopped_while_it_writes_leaves_no_file_beside_the_page(self):
        code = ("import importlib.util, sys, time\n"
                "spec = importlib.util.spec_from_file_location('g', sys.argv[1]); g = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(g)\n"
                "def slow(ws):\n    print('writing', flush=True); time.sleep(30); return ''\n"
                "g.page = slow\n"
                "sys.exit(g.main(['--workspace', sys.argv[2]]))\n")
        p = subprocess.Popen([sys.executable, "-c", code, str(GUIDE), str(self.ws)], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual("writing", p.stdout.readline().strip())
            self.assertEqual(1, len(list(self.gen.glob(".guide-*.html"))))         # the file beside the page is there while it writes
            p.send_signal(signal.SIGTERM)                                           # what the app's time limit sends
            p.wait(timeout=20)
        finally:
            if p.poll() is None:
                p.kill()
            p.stdout.close()
        self.assertEqual([], list(self.gen.glob(".guide-*.html")))
        self.assertFalse((self.gen / "guide.html").exists())

    def test_a_file_a_hard_kill_left_is_cleared_by_the_next_write(self):
        gd = load()
        shutil.copytree(REPO / "docs", self.ws.joinpath(*gd.DOCS))
        old = self.gen / ".guide-left.html"
        old.write_text("half")
        then = time.time() - 600
        os.utime(str(old), (then, then))
        fresh = self.gen / ".guide-now.html"                                        # another open's, still being written: left alone
        fresh.write_text("half")
        gd.write(self.ws)
        self.assertFalse(old.exists())
        self.assertTrue(fresh.exists())
        self.assertTrue((self.gen / "guide.html").is_file())

if __name__ == "__main__":
    unittest.main()
