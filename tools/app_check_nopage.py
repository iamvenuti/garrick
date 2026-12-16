"""App cases of the window with no page (0.97.0, shell-0970): the app runs no build (P7a), holds no web view (P7b), keeps its documents and
says when it cannot read the workspace (P7d), draws what only the page still showed (P7c), and Settings' second try (P7h).

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each reads what the app says it holds (the
drive's answers), what its window says to the accessibility tree (the drive's `axtree`, the app reading its own tree through the AX API, and pressing a
control there as a screen reader does), and what is on disk. No pointer and no key is posted.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

A = None          # tools/app_check.py, as the run loaded it
SCRATCH = "local.garrick.status.scratch"


class _Names:
    def __init__(self, names):
        self._names = names

    def __getattr__(self, name):
        try:
            return self._names[name]
        except KeyError:
            raise AttributeError(name)


def attach(names):
    global A
    A = _Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def tabs_on(d, seconds=90):
    d.wait(lambda: d.ask("todo").get("enabled"), seconds, "the app to draw its tab row")


class Builds:
    """Every start of the fixture's status.py while the case runs, seen by polling the process list (a build is a process of its own, whichever
    app started it, so the count holds for the last release's app as for this one), and the page's time on disk."""

    def __init__(self, fx):
        self.script = str(fx.ws / "System" / "status" / "status.py")
        self.page = fx.page
        self.mtime = self.page.stat().st_mtime_ns if self.page.exists() else None
        self.seen = set()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def _poll(self):
        while not self._stop.is_set():
            r = subprocess.run(["pgrep", "-f", self.script], capture_output=True, text=True)
            self.seen |= {p for p in r.stdout.split() if p.strip()}
            time.sleep(0.1)

    def stop(self):
        self._stop.set()
        self._thread.join(5)
        now = self.page.stat().st_mtime_ns if self.page.exists() else None
        return len(self.seen), now != self.mtime


def case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action(d, fx, base):
    """P7a: with a page present, a tick pressed in the app's Todo tab, the head's Refresh and a saved action start no status.py, and status.html's
    time does not move. Fails on v0.96.0, whose Refresh and whose action replies build the page."""
    tabs_on(d)
    restore = A.stand_in_for_the_action_script(fx, {"ok": True, "outcome": "saved", "say": "Saved."})
    builds = Builds(fx)
    try:
        rows = d.ask("todo", rows=True).get("ids") or []
        if rows:
            d.ask("todoact", do="tick", row=rows[0])
        d.ask("headact", do="refresh")
        d.ask("act", request=A.REQUEST)
        time.sleep(8)                     # 0.96.0 built at once after each; a build takes a second or two on the fixture
    finally:
        count, moved = builds.stop()
        restore()
    assert count == 0, "%d build(s) of the page started" % count
    assert not moved, "status.html was written again"


def case_a_server_applies_an_outbox_request_with_no_build(d, fx, base):
    """P7a: on a server, a request a roaming machine left in a zone's outbox folder is applied when it arrives (the helper's `outbox` document
    changed, the app asked for the outbox duty), with no page build. Fails on v0.96.0, where only a build, or the next hour, applied it."""
    import importlib.util
    machine = fx.home / ".config" / "garrick" / "machine.json"
    machine.parent.mkdir(parents=True, exist_ok=True)
    machine.write_text(json.dumps({"role": "server"}), encoding="utf-8")
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    todo = zone / "Todo.md"
    before = todo.read_text(encoding="utf-8")
    line = next(l for l in before.splitlines() if l.startswith("- [ ] "))
    spec = importlib.util.spec_from_file_location("case_todo_lines", str(fx.ws / "System" / "status" / "todo_lines.py"))
    tl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tl)
    request = {"verb": "todo-done", "zone": zone.name, "file": "Todo.md", "key": tl.key(line)}
    box = zone / "Inbox" / ".outbox"
    builds = None
    try:
        tabs_on(d)
        # the helper's first documents are all in, so its watch has begun: a request that comes in the start itself is the start duties' (in
        # driving mode the app asks for none, so the case waits)
        d.wait(lambda: all(A.live(d).get("applied", {}).get(n) for n in ("outbox", "todo", "context", "settings")), 60, "the helper's first documents")
        time.sleep(3)
        builds = Builds(fx)
        box.mkdir(parents=True, exist_ok=True)
        tmp = box / "ca5e-request.tmp"
        tmp.write_text(json.dumps({"id": "ca5e0000000000aa", "made": "2026-12-16T10:00:00", "machine": "laptop", "line": line, "request": request}),
                       encoding="utf-8")
        os.replace(tmp, box / "ca5e0000000000aa.json")
        applied = lambda: line not in todo.read_text(encoding="utf-8")
        end = time.time() + 60
        while time.time() < end and not applied():
            time.sleep(0.5)
        if not applied():
            st = A.live(d)
            probe = subprocess.run([sys.executable, "-B", "-c", "import sys,json,os\nsys.path.insert(0, %r)\nimport live\nh = live.Builder.__new__(live.Builder)\nh.ws = live.Path(%r)\nprint(json.dumps(live.Builder._outbox(h)))" % (
                str(fx.ws / "System" / "status"), str(fx.ws))], capture_output=True, text=True, timeout=30)
            raise AssertionError("helper log %r; helper reads %s %s; " % (st.get("logTail"), probe.stdout.strip()[:300], probe.stderr.strip()[-300:]) + "the server did not apply the request: applied %r, inputs %r, outboxAsked %r, dutiesAsked %r, dutiesRan %r, in the folder %r" % (st.get("applied"), st.get("inputs"),
                st.get("outboxAsked"), st.get("dutiesAsked"), st.get("dutiesRan"), sorted(p.name for p in box.iterdir())))
        count, moved = builds.stop()
        builds = None
        assert count == 0 and not moved, "a page build applied it (%d build(s))" % count
        assert A.live(d).get("outboxAsked", 0) >= 1, A.live(d)
    finally:
        if builds:
            builds.stop()
        machine.unlink(missing_ok=True)
        for f in box.glob("*") if box.is_dir() else []:
            f.unlink()
        if box.is_dir():
            box.rmdir()
        subprocess.run(["git", "-C", str(zone), "checkout", "-q", "--", "Todo.md"], capture_output=True)
        if todo.read_text(encoding="utf-8") != before:
            todo.write_text(before, encoding="utf-8")


def case_a_stale_explore_is_written_in_a_start_with_a_page(d, fx, base):
    """P7a (M5 of 0.96.0): with a page present, a note added makes the helper say Explore's page is stale, and the app has explore.py write it.
    Fails on v0.96.0, whose writer ran only in a driven start with no page (AppExplore.swift's `drivenNoPage`)."""
    explore = fx.page.parent / "explore.html"
    kept = explore.read_bytes()
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    note = project / "Birch and Co yard notes.md"
    try:
        tabs_on(d)
        assert fx.page.exists(), "the case needs a page"
        assert "Birch and Co yard notes" not in explore.read_text(encoding="utf-8")
        note.write_text("---\nupdated: 2026-12-10\n---\n\n# Birch and Co yard notes\n\nThe yard opens at eight.\n", encoding="utf-8")
        d.wait(lambda: "Birch and Co yard notes" in explore.read_text(encoding="utf-8"), 60, "explore.py to write Explore's page again")
        assert A.live(d).get("exploreWrites", 0) >= 1, A.live(d)
    finally:
        note.unlink(missing_ok=True)
        explore.write_bytes(kept)


CASES = [
    ("P7a: a press, a Refresh and a saved action start no build", case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action),
    ("P7a: a server applies an outbox request with no build", case_a_server_applies_an_outbox_request_with_no_build),
    ("P7a: a stale Explore is written in a start with a page", case_a_stale_explore_is_written_in_a_start_with_a_page),
]
