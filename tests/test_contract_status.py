"""The Status document, held as a contract against the page's own Status tab (`System/tools/view_status.py`, 0.93.1, T1).

    cd tests && python3 -m unittest test_contract_status

What is held here, value by value. The page is built for a seeded workspace; each card of its Status tab is read back from its markup, and the document the helper sends
(`view_status.document`) must say the same:

    jobs         each row's name, schedule, line, last run, took, word, status line, tip, one cell for each day, Run now, and what its panel holds (facts, steps, last runs, log)
    calls        the meters, what one call may spend, the cost chart (or the line that says since when it records), one line for each job with its calls, cost and failed runs
    the check    the figure in the card's heading, how old a kept result is, the words for no result and for a check that did not run, and each error the page explains with its Fix
    repositories each one's word, its line, its tip, and the files that changed by kind
    wikis        each one's newest entry in words
    the dot      the Status warning is the rule the menu uses

and that the reader writes nothing, reads a part it cannot read as an empty part (never a made-up value), and that `live.py`'s patch names the document only when the app draws it.

A test here reads nothing of this Mac: the home, the jobs folder and the launch agents folder are temporary ones.
"""
from __future__ import annotations

import html as htmllib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from test_view_rest import NOW, TOOLS, Workspace, snapshot, stamp, write  # noqa: E402
from test_status import status  # noqa: E402
from test_view_status import EXTRA  # noqa: E402
import fake_cmux  # noqa: E402

sys.path.insert(0, str(TOOLS))
import view  # noqa: E402


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def text(markup: str) -> str:
    """What a person reads of a piece of markup."""
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", "", markup))).strip()


def card_of(page: str, card_id: str) -> str:
    start = page.index('<details class="card" id="%s"' % card_id)
    rest = page[start + 10:]
    end = len(rest)
    for stop in ('<details class="card" id="', "</section>"):
        at = rest.find(stop)
        if at != -1:
            end = min(end, at)
    return page[start:start + 10 + end]


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder)] + list(args), check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@b.example", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@b.example"))


class Seeded(Workspace):
    """A workspace with a jobs extra, jobs of every kind, a ledger, a kept check, two repositories and a wiki log: the page and the document are read from it."""

    def setUp(self):
        super().setUp()
        write(self.ws / "System" / "tools" / "check.py", "# stub\n")
        sys.path.insert(0, str(EXTRA.parent / "jobs"))
        import agent
        self.agent = agent
        patch = mock.patch.object(status, "load_agent", return_value=agent)
        patch.start()
        self.addCleanup(patch.stop)
        self.page_at = self.ws / "System" / "generated" / "status.html"
        self.store = self.ws / "System" / "generated" / "status.check.json"
        self.rich()
        self.ledger()
        self.repositories()
        write(self.ws / "Wikis" / "Meetings" / "wiki" / "log.md", "# Log\n\n- 2026-11-18: [[wiki/sources/260310-acme-kickoff|Acme **kick-off**]] (a call)\n")
        write(self.ws / "Wikis" / "Knowledge" / "wiki" / "log.md", "# Log\n")

    def ledger(self, many=True):
        rows = []
        for i in range(1, 30 if many else 2):
            rows.append({"ts": NOW.timestamp() - i * 3600 * 7, "job": "brief" if i % 4 else "digest", "cost_usd": 0.1 * i, "exit": 0 if i % 3 else 1})
        rows.append({"ts": NOW.timestamp() - 900, "job": "ask", "cost_usd": 0.05, "exit": 0})
        rows.append({"ts": NOW.timestamp() - 800, "job": "digest", "refused": True})
        rows.append({"ts": NOW.timestamp() - 700, "job": "digest", "exit": 0})
        write(self.jobs / "ledger.jsonl", "\n".join(json.dumps(r) for r in rows) + "\n")

    def repositories(self):
        for zone, dirty in (("Work", True), ("Personal", False)):
            folder = self.ws / "Zones" / zone
            subprocess.run(["rm", "-rf", str(folder / ".git")], check=True)
            git(folder, "init", "-q")
            git(folder, "add", "-A")
            git(folder, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "start", "--no-verify")
        work = self.ws / "Zones" / "Work"
        write(work / "new-note.md", "a\n")
        write(work / "Todo.md", "# Work: open actions\n\n- [ ] a change\n")
        git(work, "add", "Todo.md")
        write(work / "Todo.md", "# Work: open actions\n\n- [ ] a change\n- [ ] more\n")

    def keep(self, result, at=None):
        write(self.store, json.dumps({"workspace": str(self.ws), "at": (at if at is not None else NOW.timestamp() - 600), "result": result}))

    def build(self):
        return status.build(self.ws, now=NOW, folder=self.jobs, page_at=self.page_at, reuse_check=float("inf"), launchers=("finder",))

    def explain(self, f):
        got = status.explained(f)
        if not got:
            return None
        fixed = status.nurture_fix(self.ws, f)
        return dict(got, fixed_by=fixed)

    def document(self, **kw):
        model = view.build(self.ws, only=("repos", "wikis"))
        args = dict(agent=self.agent, model=model, explain=self.explain, plain=status.plain_title)
        args.update(kw)
        return view.status_reader().document(self.ws, self.jobs, NOW, self.agents, None, **args)


class TestTheJobs(Seeded):
    def rows(self, page):
        """Each job row of the page's Scheduled jobs card, by name, read back from its markup."""
        card = card_of(page, "jobs")
        out = {}
        for group in card.split('<div class="jgroup"')[1:]:
            head = re.search(r"<h3>(.*?)</h3>", group).group(1)
            for chunk in group.split('<div class="row" data-ok="')[1:]:
                name = htmllib.unescape(re.search(r'class="jname"[^>]*>(.*?)</button>', chunk).group(1))
                about = re.search(r'<small class="about"[^>]*>(.*?)</small>', chunk)
                sched = re.search(r"<small>([^<]*)</small></div><div class=\"strip\">", chunk)
                last = re.search(r'<div class="ink2 num"(?: data-tip="took (\d+)s")?>(.*?)</div>', chunk)
                st = re.search(r'<span class="status( running)?"(?: data-tip="([^"]*)")?><span class="st ([^"]*)"><svg.*?</svg>(.*?)</span>(?:<span class="say">(.*?)</span>)?', chunk)
                run = re.search(r'data-act="([^"]*)" data-say="Starting', chunk)
                panel = chunk[chunk.index('<div class="jpanel"'):]
                facts = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", panel)
                steps = re.search(r"<h4>Steps, last run</h4><ul>(.*?)</ul>", panel)
                runs = re.search(r"<h4>Last runs</h4>(.*?)<h4>Log</h4>", panel, re.S)
                log = re.search(r"<pre>(.*?)</pre>", panel, re.S)
                out[name] = {
                    "garrick": head == "Garrick's", "ok": chunk[0] == "1", "about": htmllib.unescape(about.group(1)) if about else "", "schedule": htmllib.unescape(sched.group(1)),
                    "strip": [(a, htmllib.unescape(b)) for a, b in re.findall(r'<i class="(\w+)" tabindex="0" data-tip="([^"]*)"></i>', chunk)],
                    "took": int(last.group(1)) if last.group(1) else None, "last": htmllib.unescape(last.group(2)),
                    "running": bool(st.group(1)), "tip": htmllib.unescape(st.group(2) or ""), "cls": st.group(3), "word": htmllib.unescape(st.group(4)), "say": htmllib.unescape(st.group(5) or ""),
                    "run": json.loads(htmllib.unescape(run.group(1))) if run else None,
                    "facts": [[htmllib.unescape(a), htmllib.unescape(b)] for a, b in facts],
                    "steps": [text(li).split(" · ", 1) for li in re.findall(r"<li>(.*?)</li>", steps.group(1))] if steps else [],
                    "runs": [text(li).split(" · ", 1) for li in re.findall(r"<li>(.*?)</li>", runs.group(1))],
                    "log": htmllib.unescape(log.group(1)).split("\n") if log else [],
                    "about_panel": htmllib.unescape(re.search(r'<div class="jpanel"[^>]*>(?:<p>(.*?)</p>)?', panel).group(1) or "")}
        return out

    def test_every_row_the_page_draws_is_a_row_of_the_document_with_the_same_values(self):
        self.keep({"errors": 0, "warnings": 0})
        page = self.build()
        want = self.rows(page)
        doc = self.document()["jobs"]
        got = {j["name"]: j for j in doc["garrick"] + doc["yours"]}
        self.assertEqual(sorted(want), sorted(got))
        self.assertGreaterEqual(len(want), 8)
        for name, w in want.items():
            j = got[name]
            where = "job %s" % name
            self.assertEqual(w["garrick"], j["garrick"], where)
            self.assertEqual(w["ok"], j["ok"], where)
            self.assertEqual(w["about"], j["about"], where)
            self.assertEqual(w["schedule"], j["schedule"], where)
            self.assertEqual(w["strip"], [(c["state"], c["tip"]) for c in j["strip"]], where)
            self.assertEqual(w["took"], j["took"] if j["took"] is None else int(j["took"]), where)
            self.assertEqual(w["last"], j["last"], where)
            self.assertEqual(w["running"], j["running"], where)
            self.assertEqual(w["tip"], j["tip"], where)
            self.assertEqual(w["word"], j["word"], where)
            self.assertEqual(w["cls"], status.PILLS[j["pill"]][0], where + ": the colour of the pill")          # L10: a failed job drawn as fine fails here
            self.assertEqual(w["say"], j["say"], where)
            self.assertEqual(w["run"], j["run"], where)
            self.assertEqual(w["facts"], j["panel"]["facts"], where)
            self.assertEqual(w["steps"], j["panel"]["steps"], where)
            self.assertEqual(w["runs"] if w["runs"] != [["None in 14 days."]] else [], j["panel"]["runs"], where)
            self.assertEqual(w["log"] if w["log"] != ["No log yet."] else [], j["panel"]["log"], where)

    def test_the_figure_in_the_cards_heading_is_the_documents(self):
        page = self.build()
        meta = re.search(r'<span class="meta">(.*?)</span>', card_of(page, "jobs")).group(1)
        doc = self.document()["jobs"]
        words = " · ".join("%d %s" % (n, w) for n, w in ((doc["failed"], "failed"), (doc["late"], "late")) if n)
        self.assertEqual(meta, words)
        self.assertEqual((2, 1), (doc["failed"], doc["late"]))

    def test_a_job_running_now_and_a_failed_step_say_so(self):
        want = self.rows(self.build())["runner"]
        got = next(j for j in self.document()["jobs"]["yours"] + self.document()["jobs"]["garrick"] if j["name"] == "runner")
        self.assertTrue(want["running"] and got["running"])
        self.assertEqual("running now", got["say"])
        self.assertIsNone(got["run"], "a job that is running has no Run now")

    def test_a_job_not_run_yet_has_a_row_and_no_made_up_last_run(self):
        got = next(j for j in self.document()["jobs"]["yours"] + self.document()["jobs"]["garrick"] if j["name"] == "sleeper")
        want = self.rows(self.build())["sleeper"]
        self.assertEqual(("never", None, "none"), (got["last"], got["when"], got["state"]))
        self.assertEqual(want["last"], got["last"])
        self.assertEqual("Waiting", got["word"])


class TestTheCalls(Seeded):
    def read(self, page):
        card = card_of(page, "calls")
        meters = [(htmllib.unescape(a), htmllib.unescape(b), kind, float(pct), htmllib.unescape(tip or ""))
                  for tip, a, b, kind, pct in re.findall(r'<div class="m"(?: data-tip="([^"]*)")?><span class="ink2">(.*?)</span><span class="num">(.*?)</span><div class="meter ([a-z]*)"><i style="width:([\d.]+)%"></i></div></div>', card)]
        per_call = re.search(r'<span class="ink2">Per call</span><span class="num">(.*?)</span>', card).group(1)
        cols = [(htmllib.unescape(tip), float(h), htmllib.unescape(em or "")) for tip, h, em in re.findall(r'<div data-tip="([^"]*)"><b style="height:([\d.]+)%"></b>(?:<em>(.*?)</em>)?</div>', card)]
        ticks = re.findall(r"<span>(\d\d)</span>", card.split('<div class="ticks">')[1]) if '<div class="ticks">' in card else []
        since = re.search(r"Recording (.*?)\. The cost per day", card)
        rows = [(ok == "1", htmllib.unescape(job), a, b, c) for ok, job, a, b, c in re.findall(
            r'<tr data-ok="(\d)"><td>(.*?)</td><td class="r">(.*?)</td><td class="r">(.*?)</td><td class="r">(.*?)</td></tr>', card)]
        return {"meters": meters, "per_call": per_call, "cols": cols, "ticks": ticks, "since": since.group(1) if since else None, "rows": rows,
                "title": text(re.search(r'<div class="ink2" style="[^"]*">(Cost per day.*?)</div>', card).group(1)) if "Cost per day" in card else None,
                "empty": "No calls yet." in card, "heads": [text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", card)]}

    def test_the_meters_the_chart_and_the_lines_are_the_pages(self):
        want = self.read(self.build())
        doc = self.document()["calls"]
        self.assertEqual(want["meters"], [(m["label"], m["right"], m["kind"], m["pct"], m["tip"]) for m in doc["meters"]])
        self.assertEqual(6, len(doc["meters"]), "the jobs' three meters and Ask's own three")
        self.assertEqual(want["per_call"], doc["per_call"])
        self.assertEqual(want["title"], doc["chart"]["title"])
        self.assertTrue(doc["chart"]["enough"])
        self.assertEqual(want["cols"], [(d["tip"], d["height"], d["label"]) for d in doc["chart"]["days"]])
        self.assertEqual(want["ticks"], [d["tick"] for d in doc["chart"]["days"]])
        self.assertEqual(want["rows"], [(r["ok"], r["job"], r["calls"], r["cost"], r["failed"]) for r in doc["rows"]])
        self.assertEqual(["Job", "Calls", "Cost", "Failed"], want["heads"], "the page's own table has these four columns and no Refused tools, Turns or Capped")

    def test_a_zero_shows_as_a_dash_and_no_job_wraps_a_name(self):
        doc = self.document()["calls"]
        self.assertIn("–", [r["failed"] for r in doc["rows"]] + [r["calls"] for r in doc["rows"]])
        for r in doc["rows"]:
            self.assertNotIn("\n", r["job"])
            self.assertNotEqual("0", r["failed"])
            self.assertNotEqual("0", r["calls"])

    def test_until_three_days_have_calls_the_chart_says_since_when(self):
        self.ledger(many=False)
        want = self.read(self.build())
        doc = self.document()["calls"]
        self.assertFalse(doc["chart"]["enough"])
        self.assertEqual([], doc["chart"]["days"])
        self.assertEqual(want["since"], doc["chart"]["since"])
        self.assertEqual(want["rows"], [(r["ok"], r["job"], r["calls"], r["cost"], r["failed"]) for r in doc["rows"]])

    def test_a_job_with_no_cost_recorded_is_unknown_never_zero(self):
        write(self.jobs / "ledger.jsonl", json.dumps({"ts": NOW.timestamp() - 600, "job": "brief", "exit": 0}) + "\n")
        want = self.read(self.build())
        got = self.document()["calls"]["rows"]
        self.assertEqual("unknown", got[0]["cost"])
        self.assertEqual(want["rows"], [(r["ok"], r["job"], r["calls"], r["cost"], r["failed"]) for r in got])

    def test_without_a_ledger_or_a_jobs_extra_there_is_no_card_and_no_made_up_one(self):
        (self.jobs / "ledger.jsonl").unlink()
        self.assertNotIn('id="calls"', self.build())
        self.assertIsNone(self.document()["calls"])
        self.ledger()
        self.assertIsNone(self.document(agent=None)["calls"])


class TestTheCheck(Seeded):
    FINDING = {"check": "threads", "severity": "error", "path": "Zones/Work/Acme Review/Threads/Pricing/Pricing.md",
               "message": "status is done but there is no `### Outcome` block"}
    FIXABLE = {"check": "threads", "severity": "error", "path": "Zones/Work/Birch Entry/Threads/Market Sizing/Market Sizing.md",
               "message": "`### Resume here` sits outside `## State of play`"}

    def read(self, page):
        card = card_of(page, "checks")
        meta = text(re.search(r'<span class="meta">(.*?)</span>', card).group(1))
        kept = re.search(r'<p class="hint ckept">(.*?)</p>', card)
        return meta, text(kept.group(1)) if kept else ""

    def test_the_figure_the_age_and_the_words_are_the_pages(self):
        for result, at in (({"errors": 2, "warnings": 1}, None), ({"errors": 0, "warnings": 0}, None), ({"errors": 1}, NOW.timestamp() - 20 * 86400),
                           ({"failed": True}, None), (None, None)):
            if result is None:
                if self.store.exists():
                    self.store.unlink()
            else:
                self.keep(result, at)
            meta, kept = self.read(self.build())
            doc = self.document()["check"]
            where = "%s" % (result,)
            self.assertEqual(meta, doc["meta"], where)
            self.assertEqual(kept, doc["kept"], where)
            if doc["state"] in ("pending", "failed"):
                self.assertIn(text(doc["words"]), text(card_of(self.build(), "checks")), where)

    def test_the_card_carries_the_time_of_the_kept_result_so_a_later_run_is_told_from_an_earlier_one(self):
        """M1: the app clears "The check did not run" when the document's check is newer than the one the line was raised on."""
        at = NOW.timestamp() - 3600
        self.keep({"errors": 1}, at)
        self.assertEqual(at, self.document()["check"]["at"])
        self.keep({"failed": True}, None)
        self.assertIsNone(self.document()["check"]["at"], "no kept result, no time")

    def test_the_errors_the_page_explains_are_listed_with_the_same_words_and_the_same_fix_request(self):
        self.keep({"errors": 2, "warnings": 0, "findings": [self.FINDING, self.FIXABLE, dict(self.FINDING, severity="warning"),
                                                              {"check": "x", "severity": "error", "path": "Zones/Work/a.md", "message": "nothing the page explains"}]})
        page = self.build()
        with mock.patch.object(status, "nurture_fix", side_effect=lambda ws, f: "Move it under `## State of play`." if f["path"] == self.FIXABLE["path"] else None):
            doc = self.document()["check"]
            self.assertEqual(2, len(doc["findings"]), "only the errors the page explains, no warning and no unexplained finding")
            for found in doc["findings"]:
                f = next(x for x in (self.FINDING, self.FIXABLE) if x["path"] == found["path"])
                said = status.explained(f)
                zone = re.match(r"Zones/([^/]+)/(.+)$", f["path"])
                fixed = status.nurture_fix(self.ws, f)
                pop = status.check_pop({"zone": zone.group(1), "rel": zone.group(2), "checks": [dict(said, path=f["path"], finding=f, fixed_by=fixed)]}, "Pricing")
                shown = text(re.search(r"<p><b>(.*?)</b> (.*?)</p><p class=\"cfix\">(.*?)</p>", pop).group(0))
                what, fix = (text(x) for x in re.search(r"</b> (.*?)</p><p class=\"cfix\">(.*?)</p>", pop).groups())
                self.assertEqual(what, found["what"])
                self.assertEqual(fix, found["fix"])
                button = re.search(r'data-act="([^"]*)"[^>]*>Fix</button>', pop)
                if fixed:
                    self.assertEqual(json.loads(htmllib.unescape(button.group(1))), found["request"])
                    self.assertEqual({"verb": "fix", "zone": "Work", "file": zone.group(2)}, found["request"])
                else:
                    self.assertIsNone(button)
                    self.assertIsNone(found["request"])
        self.assertEqual([], self.document(explain=None)["check"]["findings"], "no explanation, no finding is made up")

    def test_a_workspace_without_check_py_has_no_check_card(self):
        (self.ws / "System" / "tools" / "check.py").unlink()
        self.assertIsNone(self.document()["check"])


class TestTheRepositoriesAndTheWikis(Seeded):
    def test_each_repository_is_read_back_as_the_page_draws_it(self):
        page = self.build()
        card = card_of(page, "repos")
        tiles = {htmllib.unescape(name): (ok == "1", htmllib.unescape(tip), htmllib.unescape(said), htmllib.unescape(word), cls)
                 for ok, tip, name, said, cls, word in re.findall(
                     r'<div class="item" data-ok="(\d)" data-tip="([^"]*)"><div class="name">(.*?)<small>(.*?)</small></div><span class="st ([^"]*)"><svg.*?</svg>(.*?)</span></div>', card)}
        changes = {}
        for chunk in card.split('<details class="notes changes"><summary>')[1:]:
            name = htmllib.unescape(chunk.split(":", 1)[0])
            groups = [(htmllib.unescape(a), int(b), [htmllib.unescape(p) for p in re.findall(r"<li><code>(.*?)</code></li>", ul)],
                       int(re.search(r"and (\d+) more", ul).group(1)) if "and " in ul and "more" in ul else 0)
                      for a, b, ul in re.findall(r'<p class="hint">(.*?), (\d+)</p><ul class="paths">(.*?)</ul>', chunk)]
            changes[name] = groups
        doc = self.document()["repos"]
        self.assertEqual(sorted(tiles), sorted(r["name"] for r in doc))
        for r in doc:
            self.assertEqual(tiles[r["name"]], (r["ok"], r["tip"], r["said"], r["word"], status.PILLS[r["pill"]][0]), r["name"])
            self.assertEqual(changes.get(r["name"], []), [(g["label"], g["n"], g["paths"], g["more"]) for g in r["groups"]], r["name"])
        work = next(r for r in doc if r["name"] == "Work")
        self.assertTrue(work["dirty"] >= 2 and work["groups"], "the seeded repository has changes of two kinds")

    def test_a_repository_git_could_not_read_is_never_clean(self):
        model = {"repos": [{"name": "Work", "folder": "Zones/Work", "dirty": 0, "changes": [], "unread": True, "since": None, "last": None}]}
        rows = view.status_reader().repo_rows(model, NOW)
        self.assertEqual([("Work", False, "could not be read", "Look soon")], [(r["name"], r["ok"], r["said"], r["word"]) for r in rows])

    def test_each_wiki_is_read_back_as_the_page_draws_it(self):
        page = self.build()
        card = card_of(page, "wikis")
        want = {htmllib.unescape(name): text(newest) for name, newest in re.findall(
            r'<div class="name"><a href="[^"]*">(.*?)</a><small style="white-space:normal">(.*?)</small></div>', card)}
        doc = self.document()["wikis"]
        self.assertEqual(want, {w["name"]: w["newest"] for w in doc})
        self.assertEqual("18 Nov 2026 · Acme **kick-off**", want["Meetings"])
        self.assertEqual("nothing logged yet", want["Knowledge"])


class TestTheDriftedFiles(Seeded):
    """M5: a published file that differs from its shared copy is in the document with the request Show both sends, as the page lists it above its Repositories card."""

    FILES = ({"zone": "Work", "project": "Acme Review", "file": "261007 - Business case.xlsx", "state": "drifted",
              "here": "Zones/Work/Acme Review/Deliverables/261007 - Business case.xlsx", "shared": "Zones/Work/.shared/team/Acme/Business case.xlsx",
              "here_changed": "2026-10-07", "shared_changed": "2026-10-30", "newer": "shared"},
             {"zone": "Work", "project": "Acme Review", "thread": "Pricing", "file": "Rates.csv", "state": "missing"},
             {"zone": "Work", "project": "Birch Entry", "file": "Old.docx", "state": "unread"})

    def test_each_drifted_row_says_what_the_page_says_with_the_pages_show_both_request(self):
        write(self.ws / "System" / "generated" / "drift.json", json.dumps({"files": list(self.FILES)}))
        page = self.build()
        notices = page[page.index('<div class="attn" id="notices">'):]
        notices = notices[:notices.index("</details>")]
        rows = re.findall(r'<a href="[^"]*" data-go="[^"]*">.*?<span>(.*?)</span></a>(?:<button[^>]*data-reveal="([^"]*)")?', notices)
        page_rows = [{"text": htmllib.unescape(t), "reveal": json.loads(htmllib.unescape(r)) if r else None} for t, r in rows]
        self.assertEqual(3, len(page_rows), notices)
        doc = self.document(drifted=status.drifted(self.ws))
        self.assertEqual(page_rows, doc["drift"])
        self.assertEqual({"zone": "Work", "project": "Acme Review", "thread": "", "file": "261007 - Business case.xlsx"}, doc["drift"][0]["reveal"])
        self.assertEqual([None, None], [r["reveal"] for r in doc["drift"][1:]], "only a file with both copies named offers Show both")
        self.assertEqual(["release notice"], doc["left"])

    def test_without_drift_the_document_lists_none_and_a_reader_is_never_given_a_path(self):
        self.assertEqual([], self.document()["drift"])
        doc = self.document(drifted=status.drifted(self.ws))
        self.assertEqual([], doc["drift"])
        rows = view.status_reader().drift_rows([{"text": "x", "both": True, "zone": "Work", "project": "P", "ledger": "T", "file": "f.docx", "here": "/etc/passwd", "shared": "/x"}])
        self.assertEqual([{"text": "x", "reveal": {"zone": "Work", "project": "P", "thread": "T", "file": "f.docx"}}], rows)


class TestTheDocument(Seeded):
    def test_the_dot_is_the_one_rule_the_menu_uses(self):
        self.keep({"errors": 1})
        doc = self.document()
        self.assertEqual(view.status_reader().verdict(self.ws, self.jobs, NOW, self.agents, None, True), doc["warning"])
        self.assertTrue(doc["warning"]["on"])

    def test_it_writes_nothing_and_is_json(self):
        self.keep({"errors": 1, "findings": []})
        before = snapshot(self.base)
        doc = self.document()
        self.assertEqual(before, snapshot(self.base))
        self.assertEqual(doc, json.loads(json.dumps(doc)))
        self.assertEqual((1, True), (doc["api"], doc["readable"]))
        self.assertEqual(["release notice"], doc["left"], "what the page shows that the document does not carry is named")

    def test_a_fault_while_building_is_the_document_that_says_it_cannot_be_read(self):          # L6
        import io
        reader = view.status_reader()
        err = io.StringIO()
        with mock.patch.object(reader, "job_rows", side_effect=RuntimeError("a disk that went away")), mock.patch("sys.stderr", err):
            doc = self.document()
        self.assertEqual({"api": 1, "readable": False, "left": ["jobs", "calls", "check", "repositories", "wikis"]}, doc,
                         "the page's own tab comes back: the last good document is not left on screen as the current one")
        self.assertIn("a disk that went away", err.getvalue(), "the fault is written down, with its traceback")
        self.assertTrue(self.document()["readable"], "the next build reads again")

    def test_fresh_runs_once_before_anything_is_read_and_a_fault_in_it_blanks_nothing(self):          # L7
        reader = view.status_reader()
        seen = []
        real = reader.job_rows
        with mock.patch.object(reader, "job_rows", side_effect=lambda *a, **k: (seen.append("read"), real(*a, **k))[1]):
            doc = self.document(fresh=lambda: seen.append("fresh"))
        self.assertEqual(["fresh", "read"], seen[:2])
        self.assertEqual(1, seen.count("fresh"))
        self.assertTrue(doc["readable"])

        def broken():
            raise RuntimeError("the context could not be dropped")
        self.assertTrue(self.document(fresh=broken)["readable"], "a kept context that cannot be dropped is no reason to draw nothing")

    def test_a_jobs_panel_names_its_log_and_a_wiki_its_log_and_its_newest_page(self):          # L8
        write(self.ws / "Wikis" / "Meetings" / "wiki" / "sources" / "260310-acme-kickoff.md", "# Acme kick-off\n")
        doc = self.document()
        for row in doc["jobs"]["garrick"] + doc["jobs"]["yours"]:
            log = Path(row["panel"]["log_file"])
            self.assertEqual(self.jobs.resolve(), log.parent.resolve(), row["name"])
            self.assertTrue(log.name.endswith(".log"), log.name)
        wikis = {w["name"]: w for w in doc["wikis"]}
        self.assertEqual("Wikis/Meetings/wiki/log.md", wikis["Meetings"]["log"])
        self.assertEqual("Wikis/Meetings/wiki/sources/260310-acme-kickoff.md", wikis["Meetings"]["page"])
        self.assertTrue((self.ws / wikis["Meetings"]["page"]).is_file())
        self.assertEqual(("Wikis/Knowledge/wiki/log.md", ""), (wikis["Knowledge"]["log"], wikis["Knowledge"]["page"]), "a wiki with nothing logged has no page to open")

    def test_a_part_that_cannot_be_read_is_empty_never_made_up(self):
        empty = view.status_reader().document(self.base / "nowhere", self.base / "no-jobs", NOW, self.base / "no-agents")
        self.assertEqual({"present": False, "failed": 0, "late": 0, "garrick": [], "yours": []}, empty["jobs"])
        self.assertEqual([], empty["repos"] + empty["wikis"])
        self.assertIsNone(empty["calls"])
        self.assertIsNone(empty["check"])
        self.assertEqual({"on": False, "why": []}, empty["warning"])


class TestTheHelpersOwnGlue(Seeded):
    """M10: what the helper hands the reader (the jobs extra's agent module, the model of the repositories and wikis, the page's explanation of a finding, its plain
    words for a title) is held on a seeded workspace: a helper that hands the reader nothing gives a document with no calls, no repositories, no wikis and no findings."""

    def test_the_helpers_document_is_the_one_the_reader_makes_from_the_same_parts(self):
        sys.path.insert(0, str(EXTRA))
        import live
        self.keep({"errors": 1, "warnings": 0, "findings": [TestTheCheck.FINDING]})
        write(self.ws / "System" / "generated" / "drift.json", json.dumps({"files": list(TestTheDriftedFiles.FILES[:1])}))
        builder = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(NOW.isoformat()))
        with mock.patch.object(builder.clock, "now", return_value=NOW):
            body = builder._status()
            want = view.status_reader().document(self.ws, self.jobs, NOW, self.agents, builder.holder(), self.agent,
                                                 view.build(self.ws, only=("repos", "wikis")), self.explain, status.plain_title,
                                                 drifted=status.drifted(self.ws))
        self.assertEqual(want, body)
        self.assertTrue(body["readable"])
        self.assertEqual(1, len(body["drift"]), "no drifted file: the helper did not hand the reader `drifted`")
        self.assertTrue(body["jobs"]["garrick"] and body["jobs"]["yours"], "no jobs")
        self.assertTrue(body["calls"] and body["calls"]["rows"], "no calls card: the helper did not hand the reader the jobs extra's agent module")
        self.assertEqual(["Personal", "Work"], sorted(r["name"] for r in body["repos"]), "no repositories: the helper did not hand the reader the model")
        self.assertEqual(["Knowledge", "Meetings"], sorted(w["name"] for w in body["wikis"]))
        found = body["check"]["findings"]
        self.assertEqual([TestTheCheck.FINDING["path"]], [f["path"] for f in found], "no finding explained: the helper did not hand the reader `explain`")
        self.assertTrue(found[0]["what"])
        self.assertTrue(all(j["title"] for j in body["jobs"]["garrick"] + body["jobs"]["yours"]), "a job with no title: no `plain`")

    def test_the_helper_drops_what_the_pages_explanation_kept_and_loads_the_agent_module_once(self):          # M4 (L7, L8): the three patches of the release cut
        sys.path.insert(0, str(EXTRA))
        import live
        builder = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(NOW.isoformat()))
        with mock.patch.object(builder.clock, "now", return_value=NOW):
            builder._status()
            helper_status = sys.modules["garrick_live_status"]
            helper_status._NURTURE[self.ws] = "what Nurture knew days ago"
            with mock.patch.object(helper_status, "load_agent", wraps=helper_status.load_agent) as loaded:
                builder._status()
                builder._status()
        self.assertNotEqual("what Nurture knew days ago", helper_status._NURTURE.get(self.ws), "the helper did not hand the reader `fresh`: Fix follows what Nurture knew at the helper's start")
        self.assertEqual(0, loaded.call_count, "the agent module is loaded at each build: each load puts the jobs folder on sys.path again")


    def test_a_reader_of_an_older_release_is_caught_by_the_helper_which_clears_the_kept_context_itself(self):          # 0.95.0, L6
        sys.path.insert(0, str(EXTRA))
        import live
        builder = live.Builder(self.ws, self.jobs, live.Readers(self.ws), live.Inputs(), live.Clock(NOW.isoformat()))
        older = {}

        def document(ws, jobs, now, agents, holder, agent, model, explain, plain):          # 0.93.1's reader: no `fresh`, no `drifted`
            older["kept"] = sys.modules["garrick_live_status"]._NURTURE.get(ws)
            return {"api": 1, "readable": True, "from": "older"}

        class Older:
            pass
        reader = Older()
        reader.document = document
        reader.verdict = builder.readers.status.verdict
        builder.readers.status = reader
        with mock.patch.object(builder.clock, "now", return_value=NOW):
            builder._status()
            helper_status = sys.modules["garrick_live_status"]
            helper_status._NURTURE[self.ws] = "what Nurture knew days ago"
            body = builder._status()
        self.assertEqual("older", body.get("from"), "the older reader was handed an argument it does not take")
        self.assertIsNone(older["kept"], "the helper left what the page's explanation kept: Fix follows what Nurture knew at the helper's start")

        def broken(*a, **k):
            raise TypeError("document() got an unexpected keyword argument")
        reader.document = broken
        with mock.patch.object(builder.clock, "now", return_value=NOW):
            body = builder._status()
        self.assertEqual(False, body["readable"], "a fault in the reader is the document that says it cannot be read, not a build that failed")

class TestTheHelperServesItOnlyWhenTheAppDrawsIt(unittest.TestCase):
    """live.py names the document in NAMED_ONLY: an app that does not name it in `draws` never gets it. The line, and the method that builds it, are this branch's
    patch (the release cut applies it, as it settled `settings` in 0.93.0): until it is applied in a tree these skip and say so."""

    def setUp(self):
        self.live = (EXTRA / "live.py").read_text(encoding="utf-8")
        if 'NAMED_ONLY = ("context", "settings", "status")' not in self.live:
            self.skipTest("live.py names `status` at the release cut: its patch is not applied in this tree")
        import live_case as lc
        self.lc = lc
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws, self.home, self.jobs = lc.workspace(Path(self._tmp.name))
        self.helpers = []
        self.addCleanup(lambda: [h.stop() for h in self.helpers])

    def start(self):
        h = self.lc.Helper(self.ws, self.home, self.jobs)
        self.helpers.append(h)
        return h

    def docs_in(self, h, seconds=2.5):
        got, end = [], time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                m = h.get(0.4, lambda m: m.get("type") == "doc")
            except AssertionError:
                continue
            got.append((m["name"], m["generation"]))
        return got

    def test_it_is_built_only_for_an_app_that_names_it(self):
        h = self.start()
        self.assertNotIn("status", h.first_docs())
        h.send({"type": "reread"})
        h.send({"type": "wake"})
        self.assertNotIn("status", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo", "settings"]})
        self.assertNotIn("status", [n for n, g in self.docs_in(h)])
        h.send({"type": "inputs", "draws": ["menu", "todo", "status"]})
        got = h.doc("status")
        self.assertEqual((1, 1, True), (got["generation"], got["body"]["api"], got["body"]["readable"]))
        self.assertEqual({"api", "readable", "now", "warning", "jobs", "calls", "check", "repos", "wikis", "drift", "left"}, set(got["body"]))
        h.send({"type": "inputs", "draws": ["menu", "todo", "status"]})
        self.assertEqual([], self.docs_in(h), "the same list again built a document")
        h.send({"type": "reread", "documents": ["status"]})
        self.assertEqual([("status", 2)], self.docs_in(h))

    def test_what_it_sends_is_the_cores_document_for_the_same_workspace(self):
        h = self.start()
        h.first_docs()
        h.send({"type": "inputs", "draws": ["status"]})
        body = h.doc("status")["body"]
        self.assertEqual({"on": False, "why": []}, body["warning"])
        self.assertEqual([], body["jobs"]["garrick"] + body["jobs"]["yours"])
        self.assertEqual(["release notice"], body["left"])
        self.assertEqual([], body["drift"])

    def test_the_watch_never_builds_it_for_a_note(self):
        sys.path.insert(0, str(EXTRA))
        import live
        with tempfile.TemporaryDirectory() as d:
            ws, jobs = Path(d).resolve() / "w", Path(d).resolve() / "jobs"
            c = live.Classifier(ws, jobs)
            for path in (ws / "Zones" / "Work" / "Todo.md", ws / "System" / "garrick-settings.json", ws / "System" / "generated" / "status.check.json"):
                self.assertNotIn("status", c.kinds(str(path)))
            self.assertIn("status", live.ALL)


if __name__ == "__main__":
    unittest.main()


class TestThePlaceholdersPlainWords(unittest.TestCase):
    """L2 of 0.97.0's review: K1's warning has a plain row of its own, and both rows keep each name in its code span, unquoted, so a
    note that keeps the plain words is not read as unfinished (#875)."""

    def test_the_error_and_the_warning(self):
        err = status.explained({"check": "placeholders", "severity": "error",
                                "message": "unfilled `{{PROJECT}}`, `{{ZONE}}`; the install did not finish"})
        self.assertIn("`{{PROJECT}}`, `{{ZONE}}`", err["what"])
        self.assertNotIn("\u201c", err["what"])
        for message, names in (("holds an installer placeholder (`{{THREAD}}`) in a note of yours; if it is quoted, put it in backticks",
                                "`{{THREAD}}`"),
                               ("holds installer placeholders (`{{PROJECT}}`, `{{THREAD}}`) in a note of yours; if they are quoted, "
                                "put them in backticks", "`{{PROJECT}}`, `{{THREAD}}`")):
            said = status.explained({"check": "placeholders", "severity": "warning", "message": message})
            self.assertIsNotNone(said, message)
            self.assertIn(names, said["what"])
            self.assertIn("backticks", said["fix"])
            self.assertNotIn("installer should have filled", said["what"])
