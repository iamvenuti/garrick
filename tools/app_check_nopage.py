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


def no_page(case):
    """The case starts with no status.html (tools/app_check.py takes it away and puts it back for the next case), and ends checking none was built."""
    import functools

    @functools.wraps(case)
    def checked(d, fx, base):
        result = case(d, fx, base)
        assert not fx.page.exists(), "a page was built during the case: what it shows proves nothing"
        return result
    checked.no_page = True
    return checked


def scope(fx) -> str:
    """The app's key for this workspace in its own settings (AppLive.swift's liveScope)."""
    import hashlib
    return hashlib.sha256(str(fx.ws).encode("utf-8")).hexdigest()[:12]


def forget_kept(fx):
    """Take away what the scratch app kept of this workspace's documents, so no case reads another's."""
    for key in ("liveDocuments.", "liveDigests.", "liveBuilt."):
        subprocess.run(["defaults", "delete", SCRATCH, key + scope(fx)], capture_output=True)


def ax_items(d):
    return d.ask("axtree").get("items", [])


def again(d, fx, name, extra=()):
    """The same scratch app started again on the same fixture, as a person's next launch (the drive starts it with `extra`)."""
    return A.Drive(d.app, fx, Path(d.log.name).with_name(Path(d.log.name).stem + "-" + name + ".log"), page=fx.page.exists(), extra=extra)


@no_page
def case_with_no_helper_the_window_says_it_cannot_read_the_workspace(d, fx, base):
    """P7d: with live.py taken away and nothing kept, the window draws one native pane: "Garrick cannot read this workspace.", the reason, and its two
    buttons, each pressed through the accessibility tree. Fails on v0.96.0, whose window was blank or the page's."""
    live = fx.ws / "System" / "status" / "live.py"
    gone = live.with_name("live.py.case-away")
    d.close()
    forget_kept(fx)
    os.replace(live, gone)
    d2 = None
    try:
        d2 = again(d, fx, "nohelper")
        d2.wait(lambda: d2.ask("todo").get("cannotRead"), 20, "the pane that says the workspace cannot be read")
        items = ax_items(d2)
        labels = [i.get("label") or i.get("value") or "" for i in items]          # a static text's words are its value
        idents = {i.get("ident") for i in items}
        assert "cannot-read-title" in idents and "Garrick cannot read this workspace." in labels, labels[:30]
        assert any("live.py" in l for l in labels), "the pane does not say why: %r" % labels[:30]
        assert d2.ask("axtree", press={"role": "AXButton", "label": "Show the log"}).get("pressed") == 0
        d2.wait(lambda: A.live(d2).get("logShown") == 1, 5, "Show the log to be asked")
        assert d2.ask("axtree", press={"role": "AXButton", "label": "Try again"}).get("pressed") == 0
        d2.wait(lambda: A.live(d2).get("tryAgain") == 1, 5, "Try again to be asked")
        assert d2.ask("todo").get("cannotRead"), "the pane went with no helper to read"
    finally:
        if d2:
            d2.close()
        os.replace(gone, live)
        forget_kept(fx)


@no_page
def case_a_helper_that_stops_leaves_the_kept_documents_marked_old_on_the_next_launch(d, fx, base):
    """P7d: one launch with the helper keeps every document it applied; on the next, with the helper unable to start, the window draws the kept
    Todo tab and the head says it may be old. Fails on v0.96.0, which kept only the menu."""
    live = fx.ws / "System" / "status" / "live.py"
    gone = live.with_name("live.py.case-away")
    d2 = None
    forget_kept(fx)
    try:
        d.close()
        d1 = again(d, fx, "first")
        try:
            tabs_on(d1)
            d1.wait(lambda: "todo" in A.live(d1).get("fresh", A.live(d1).get("documents", [])), 30, "the helper's todo document")
        finally:
            d1.close()
        os.replace(live, gone)
        d2 = again(d, fx, "second", extra=("--kept",))
        d2.wait(lambda: d2.ask("todo").get("enabled"), 20, "the kept documents drawn with no helper")
        st = d2.ask("todo")
        assert not st.get("cannotRead"), st
        assert st["head"].get("old") is True, st["head"]
        built = [i for i in ax_items(d2) if i.get("ident") == "head-built"]
        assert built and "may be old" in (built[0].get("label") or built[0].get("value") or ""), built
        d2.ask("todoact", do="tab", tab="todo")
        assert d2.ask("todo", rows=True).get("rows"), "no Todo line drawn from the kept document"
    finally:
        if d2:
            d2.close()
        if gone.exists():
            os.replace(gone, live)
        forget_kept(fx)


CASES = [
    ("P7a: a press, a Refresh and a saved action start no build", case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action),
    ("P7a: a server applies an outbox request with no build", case_a_server_applies_an_outbox_request_with_no_build),
    ("P7a: a stale Explore is written in a start with a page", case_a_stale_explore_is_written_in_a_start_with_a_page),
    ("P7d: with no helper the window says it cannot read the workspace", case_with_no_helper_the_window_says_it_cannot_read_the_workspace),
    ("P7d: a helper that stops leaves the kept documents marked old on the next launch", case_a_helper_that_stops_leaves_the_kept_documents_marked_old_on_the_next_launch),
]
