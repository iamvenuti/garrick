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
    app started it, so the count holds for the last release's app as for this one), and the page's time on disk. A build page_action.py asks for
    itself after an action it applied (`ask_for_page`, always with --settle; page_action.py is not changed in 0.97.0 and the builder retires in
    0.98.0) is counted apart, in `settled`: the app's own builds never carried --settle."""

    def __init__(self, fx):
        self.script = str(fx.ws / "System" / "status" / "status.py")
        self.page = fx.page
        self.mtime = self.page.stat().st_mtime_ns if self.page.exists() else None
        self.seen = set()
        self.settled = set()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def _poll(self):
        while not self._stop.is_set():
            r = subprocess.run(["pgrep", "-lf", self.script], capture_output=True, text=True)
            for row in r.stdout.splitlines():
                pid, _, command = row.partition(" ")
                if pid.strip():
                    (self.settled if " --settle" in command else self.seen).add(pid.strip())
            time.sleep(0.1)

    def stop(self):
        self._stop.set()
        self._thread.join(5)
        now = self.page.stat().st_mtime_ns if self.page.exists() else None
        return len(self.seen), now != self.mtime


def case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action(d, fx, base):
    """P7a: a tick pressed in the app's Todo tab, the head's Refresh and a saved action start no status.py, and no status.html is written.
    Fails on v0.96.0, whose Refresh and whose action replies build the page. The page is put in place before the start, as the stale-Explore
    case does: v0.96.0's driven app decides at launch whether it builds (`drivenNoPage`), so with no page then it builds nothing (gate finding 2)."""
    d.close()
    fx.build_page()                    # the duties and Explore's page; no build writes a page since 0.98.0, so an old one is put there
    fx.old_page()
    d = again(d, fx, "with-page")
    restore = lambda: None
    builds = None
    try:
        assert fx.page.exists(), "the case needs a page"
        tabs_on(d)
        restore = A.stand_in_for_the_action_script(fx, {"ok": True, "outcome": "saved", "say": "Saved."})
        builds = Builds(fx)
        rows = d.ask("todo", rows=True).get("ids") or []
        if rows:
            d.ask("todoact", do="tick", row=rows[0])
        d.ask("headact", do="refresh")
        d.ask("act", request=A.REQUEST)
        time.sleep(8)                     # 0.96.0 built at once after each; a build takes a second or two on the fixture
    finally:
        count, moved = builds.stop() if builds else (0, False)
        restore()
        d.close()
        fx.page.unlink(missing_ok=True)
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
    head = git_in(fx, zone, "rev-parse", "HEAD").stdout.strip()          # page_action.py commits what it applies: the zone goes back to this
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
        settled = len(builds.settled)
        builds = None
        assert count == 0, "the app built the page (%d build(s)); page_action.py's own settled builds: %d" % (count, settled)
        assert A.live(d).get("outboxAsked", 0) >= 1, A.live(d)
    finally:
        if builds:
            builds.stop()
        # page_action.py's own settled build of the applied request ends before the next case, which must not meet it
        end = time.time() + 60
        while time.time() < end and subprocess.run(["pgrep", "-f", str(fx.ws / "System" / "status" / "status.py")], capture_output=True).returncode == 0:
            time.sleep(0.5)
        machine.unlink(missing_ok=True)
        for f in box.glob("*") if box.is_dir() else []:
            f.unlink()
        if box.is_dir():
            box.rmdir()
        if head and git_in(fx, zone, "rev-parse", "HEAD").stdout.strip() != head:
            git_in(fx, zone, "reset", "-q", "--mixed", head)
        subprocess.run(["git", "-C", str(zone), "checkout", "-q", "--", "Todo.md"], capture_output=True)
        if todo.read_text(encoding="utf-8") != before:
            todo.write_text(before, encoding="utf-8")


def case_a_stale_explore_is_written_in_a_start_with_a_page(d, fx, base):
    """P7a (M5 of 0.96.0): with a page present, a note added makes the helper say Explore's page is stale, and the app has explore.py write it.
    Fails on v0.96.0, whose writer ran only in a driven start with no page (AppExplore.swift's `drivenNoPage`)."""
    explore = fx.page.parent / "explore.html"
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    note = project / "Birch and Co yard notes.md"
    d.close()
    fx.build_page()                    # Explore's page as status.py writes it; no build writes a page since 0.98.0, so the case puts an old one there
    fx.old_page()
    kept = explore.read_bytes()
    d = again(d, fx, "with-page")
    try:
        tabs_on(d)
        assert fx.page.exists(), "the case needs a page"
        assert "Birch and Co yard notes" not in explore.read_text(encoding="utf-8")
        note.write_text("---\nupdated: 2026-12-10\n---\n\n# Birch and Co yard notes\n\nThe yard opens at eight.\n", encoding="utf-8")
        d.wait(lambda: "Birch and Co yard notes" in explore.read_text(encoding="utf-8"), 60, "explore.py to write Explore's page again")
        assert A.live(d).get("exploreWrites", 0) >= 1, A.live(d)
    finally:
        d.close()
        note.unlink(missing_ok=True)
        explore.write_bytes(kept)
        fx.page.unlink(missing_ok=True)


def no_page(case):
    """The case ends checking no status.html was built (every case starts with none since 0.97.0, P7e)."""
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


def kept_folder(fx) -> Path:
    """Where the scratch app keeps this workspace's documents, one file each (AppLive.swift's liveKeptFolder, L4): under the fake HOME."""
    return fx.home / "Library" / "Application Support" / SCRATCH / "kept" / scope(fx)


def forget_kept(fx):
    """Take away what the scratch app kept of this workspace's documents, so no case reads another's."""
    import shutil
    for key in ("liveDocuments.", "liveDigests.", "liveBuilt."):
        subprocess.run(["defaults", "delete", SCRATCH, key + scope(fx)], capture_output=True)
    shutil.rmtree(kept_folder(fx), ignore_errors=True)


def ax_items(d):
    return d.ask("axtree").get("items", [])


def again(d, fx, name, extra=()):
    """The same scratch app started again on the same fixture, as a person's next launch (the drive starts it with `extra`)."""
    return A.Drive(d.app, fx, Path(d.log.name).with_name(Path(d.log.name).stem + "-" + name + ".log"), extra=extra)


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
        # L4 of the 0.97.0 review: each document in a file of its own under the app's Application Support, the person's alone, none in the defaults
        folder = kept_folder(fx)
        files = {p.stem: p for p in folder.glob("*.json")} if folder.is_dir() else {}
        assert "todo" in files and "menu" in files, "the kept files: %r in %s" % (sorted(files), folder)
        assert oct(files["todo"].stat().st_mode & 0o777) == oct(0o600), oct(files["todo"].stat().st_mode)
        assert subprocess.run(["defaults", "read", SCRATCH, "liveDocuments." + scope(fx)], capture_output=True).returncode != 0, \
            "the documents are still in the app's defaults"
        os.replace(live, gone)
        d2 = again(d, fx, "second", extra=("--kept",))
        d2.wait(lambda: d2.ask("todo").get("enabled"), 20, "the kept documents drawn with no helper")
        st = d2.ask("todo")
        assert not st.get("cannotRead"), st
        assert st["head"].get("old") is True, st["head"]
        built = [i for i in ax_items(d2) if i.get("ident") == "head-built"]
        assert built and "may be old" in (built[0].get("label") or built[0].get("value") or ""), built
        assert (built[0].get("label") or built[0].get("value") or "").startswith("Updated "), built      # the app builds nothing: "Updated", not "Built"
        d2.ask("todoact", do="tab", tab="todo")
        assert d2.ask("todo", rows=True).get("rows"), "no Todo line drawn from the kept document"
    finally:
        if d2:
            d2.close()
        if gone.exists():
            os.replace(gone, live)
        forget_kept(fx)



def git_in(fx, folder, *a):
    return subprocess.run(["git", "-C", str(folder), *a], capture_output=True, text=True, env=fx.env)


def page_route_on(fx):
    """The fixture's page_action.py takes the scratch app's bridge as the page's (`page_route`), as the commit cases of 0.96.0 do: the scratch app
    sits in no Applications folder. Returns what puts the script back."""
    script = fx.ws / "System" / "status" / "page_action.py"
    original = script.read_text(encoding="utf-8")
    marker = "def page_route(ws: Path) -> bool:\n"
    assert marker in original, "page_action.py has no page_route to stand in for"
    script.write_text(original.replace(marker, marker + "    return True        # the case's stand-in: the scratch app counts as the page's\n", 1), encoding="utf-8")
    return lambda: script.write_text(original, encoding="utf-8")


def ax_find(d, role, label):
    return [i for i in ax_items(d) if i.get("role") == role and (i.get("label") or i.get("value")) == label]


@no_page
def case_kept_by_you_is_drawn_under_the_queue_and_its_remove_is_answered(d, fx, base):
    """P7c (1): with no page, the Context tab draws the card's lower part from the helper's `context` document: an allowance committed in the
    workspace's ledger shows under Kept by you, and its Remove, pressed through the accessibility tree, reaches page_action.py, whose reply is
    read (`ok`). Fails on v0.96.0, whose document left Kept by you to the page (`left`), so no window drew it."""
    target = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file()) / "Todo.md"
    rel = target.relative_to(fx.ws).as_posix()
    blob = git_in(fx, fx.ws, "hash-object", str(target)).stdout.strip()
    head = git_in(fx, fx.ws, "rev-parse", "HEAD").stdout.strip()
    ledger = fx.ws / "System" / "walls-allowed.json"
    had = ledger.read_bytes() if ledger.exists() else None
    ledger.write_text(json.dumps({"version": 1, "allowed": [{"path": rel, "id": "ca5e0000aa", "blob": blob, "rule": "wording", "date": "2026-12-01",
                                                          "by": "page"}]}), encoding="utf-8")
    git_in(fx, fx.ws, "add", "System/walls-allowed.json")
    git_in(fx, fx.ws, "commit", "-q", "-m", "case: one allowance kept by you")
    kept_check = fx.ws / "System" / "generated" / "status.check.json"
    had_check = kept_check.read_bytes() if kept_check.exists() else None
    try:
        tabs_on(d)
        # Round 2 of the design gate: the page's card header said the kept check's count; the app says it, from the `check` document
        # #970: two of the three errors stand in the closed line, so the count is of the other one
        small = {"check": "threads", "severity": "error", "path": "Zones/Work/Acme/Threads/P/P.md", "message": "no `### Resume here` block"}
        kept_check.parent.mkdir(parents=True, exist_ok=True)
        kept_check.write_text(json.dumps({"workspace": str(fx.ws), "at": time.time(), "result": {"errors": 3, "warnings": 0, "findings": [small, small],
                                                                                              "root": str(fx.ws), "titles": {}}}), encoding="utf-8")
        d.wait(lambda: d.ask("context").get("lower", {}).get("checkCount") == "1 error", 60, "the check's count from the helper's check document")
        d.wait(lambda: any(k["rows"] for k in d.ask("context").get("lower", {}).get("kept", [])), 60, "Kept by you in the helper's context document")
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: d.ask("context").get("paneShown"), 15, "the Context tab drawn by the app")
        # #969 (todo-01060): a count stands with a list under it only; with no question in the fixture it is not drawn
        listed = bool(d.ask("context")["scopes"])
        assert bool(ax_find(d, "AXStaticText", "1 error")) == listed, "the check's count and the list disagree: a list is %s" % ("drawn" if listed else "not drawn")
        kept = d.ask("context")["lower"]["kept"]
        d.ask("contextact", do="loweropen", text="kept:" + kept[0]["scope"])
        d.wait(lambda: ax_find(d, "AXButton", "Remove"), 10, "Remove in the accessibility tree")
        # The design gate of 0.97.0: the help text and the Details line the page drew under Kept by you, read through the accessibility tree
        lower = d.ask("context")["lower"]
        assert "Editing the file ends it." in lower.get("keptHelp", ""), "no help text under Kept by you: %r" % lower
        assert ax_find(d, "AXStaticText", lower["keptHelp"]), "the help text is not in the accessibility tree"
        d.ask("contextact", do="loweropen", text="keptdetails:" + kept[0]["scope"])
        d.wait(lambda: ax_find(d, "AXStaticText", lower.get("keptDetails", "")), 10, "the Details line in the accessibility tree")
        assert "python3 System/tools/check.py allow" in lower["keptDetails"], lower
        started = time.time()
        assert d.ask("axtree", press={"role": "AXButton", "label": "Remove"}).get("pressed") == 0
        got = d.event(lambda m: m.get("acted") == "walls-unallow", 60, after=started)
        assert got is not None, "Remove did not reach page_action.py"
        assert got.get("ok") is True, "page_action.py refused Remove: %r" % got
    finally:
        if had_check is None:
            kept_check.unlink(missing_ok=True)
        else:
            kept_check.write_bytes(had_check)
        git_in(fx, fx.ws, "reset", "-q", "--hard", head)
        if had is not None and not ledger.exists():
            ledger.write_bytes(had)


case_kept_by_you_is_drawn_under_the_queue_and_its_remove_is_answered.live = True        # Remove reaches page_action.py (--worklive)


TIDY_SEED = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import finding_queue as fq
ws, rel, commit, repo = sys.argv[2:6]
assert fq.tidy_mode(ws) == "auto", fq.tidy_mode(ws)
fq.tidy_write(ws, {"done": [{"kind": "note-long", "path": rel, "after": fq.file_hash(ws, rel), "commit": commit, "repo": repo}], "tried": {}})
"""


def case_tidied_for_you_is_drawn_and_its_undo_is_answered(d, fx, base):
    """P7c (design gate): a note Garrick shortened on its own (a bounded commit with its trailer, kept in status-tidy.json, tidy mode auto) shows
    under Tidied for you in the Context tab the app draws, and its Undo, pressed through the accessibility tree, reaches page_action.py, whose
    reply is read (`ok`). Fails on c1f21f92, whose reader checked a tidied row as a Kept by you row, which needs a place and a name, and dropped it."""
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    note = zone / "Case tidied note.md"
    rel = note.relative_to(fx.ws).as_posix()
    repo = "Zones/" + zone.name
    head = git_in(fx, zone, "rev-parse", "HEAD").stdout.strip()
    tidy = fx.ws / "System" / "generated" / "status-tidy.json"
    had = tidy.read_bytes() if tidy.exists() else None
    d.close()
    note.write_text("# Case tidied note\n\n" + "".join("Line %d of a long note.\n" % i for i in range(40)), encoding="utf-8")
    git_in(fx, zone, "add", note.name)
    git_in(fx, zone, "commit", "-q", "-m", "case: a long note")
    note.write_text("# Case tidied note\n\nLine 0 of a long note.\n", encoding="utf-8")
    git_in(fx, zone, "add", note.name)
    made = git_in(fx, zone, "commit", "-q", "-m", "Garrick shortened Case tidied note\n\nGarrick-Bounded: ca5e7d1d")
    assert made.returncode == 0, made.stderr
    commit = git_in(fx, zone, "rev-parse", "HEAD").stdout.strip()
    seeded = subprocess.run([sys.executable, "-c", TIDY_SEED, str(fx.ws / "System" / "status"), str(fx.ws), rel, commit, repo],
                            capture_output=True, text=True, env=fx.env)
    assert seeded.returncode == 0, seeded.stderr
    d = A.Drive(d.app, fx, Path(d.log.name).with_name(Path(d.log.name).stem + "-tidied.log"), live=True)    # again(), with --worklive
    try:
        tabs_on(d)
        d.wait(lambda: "kept" in d.ask("context").get("lower", {}), 60, "the lower part in the helper's context document")
        end = time.time() + 20
        while time.time() < end and not d.ask("context")["lower"].get("tidied"):
            time.sleep(1)
        tidied = d.ask("context")["lower"].get("tidied") or []
        assert len(tidied) == 1, "Tidied for you has %d rows, not the one tidied note: %r" % (len(tidied), d.ask("context")["lower"])
        d.ask("todoact", do="tab", tab="questions")
        d.wait(lambda: d.ask("context").get("paneShown"), 15, "the Context tab drawn by the app")
        d.ask("contextact", do="loweropen", text="tidied")
        d.wait(lambda: ax_find(d, "AXButton", "Undo"), 10, "Undo in the accessibility tree")
        started = time.time()
        assert d.ask("axtree", press={"role": "AXButton", "label": "Undo"}).get("pressed") == 0
        got = d.event(lambda m: m.get("acted") == "finding", 60, after=started)
        assert got is not None, "Undo did not reach page_action.py"
        assert got.get("ok") is True, "page_action.py refused Undo: %r" % got
        assert "Line 39 of a long note." in note.read_text(encoding="utf-8"), "the note is not as it was"
    finally:
        d.close()
        git_in(fx, zone, "reset", "-q", "--hard", head)
        note.unlink(missing_ok=True)
        if had is None:
            tidy.unlink(missing_ok=True)
        else:
            tidy.write_bytes(had)


case_tidied_for_you_is_drawn_and_its_undo_is_answered.live = True        # Undo reaches page_action.py (--worklive)


def feed_waiting(d, rows):
    """A `waiting` document as the helper sends it (P6a's whole rows), fed in the helper's own start and a generation past its own."""
    st = A.live(d)
    d.ask("livefeed", message={"type": "doc", "name": "waiting", "identity": st.get("identity"), "generation": 10 ** 6,
                               "body": {"api": 1, "rows": [], "needs": [], "left": [], "lead": "", "count": len(rows),
                                        "all": rows, "zones": [], "view": ""}})


@no_page
def case_try_again_starts_the_update_in_settings_with_no_page(d, fx, base):
    """P7c (2): with no page, a failed update's Try again opens Settings at About and sends `release-update` through act(), and the reply shows in
    Settings. The update is not run for real (it would reach the network): the request is read as act() handed it on, and the reply is delivered as
    page_action.py would. Fails on v0.96.0, where the helper's Try again only opened Settings."""
    tabs_on(d)
    d.wait(lambda: A.live(d).get("identity"), 30, "the helper's start")
    feed_waiting(d, [{"group": "broken", "text": "Garrick's update failed: it did not finish", "zone": "", "late": "", "level": "crit", "kind": "job",
                      "nz": "", "parts": [], "buttons": [{"label": "Try again", "settings": "about"}]}])
    d.wait(lambda: any("Try again" in l for l in d.ask("worklist", rows=True)["rows"]), 15, "the row with Try again")
    said = d.ask("needsact", row="update failed", label="Try again")
    assert said.get("ok"), said
    sent = lambda: [b.get("act") for b in d.ask("bridge").get("messages", []) if isinstance(b, dict) and isinstance(b.get("act"), dict)]
    d.wait(lambda: any(q.get("verb") == "release-update" for q in sent()), 15, "release-update handed to act()")
    q = next(q for q in sent() if q.get("verb") == "release-update")
    d.ask("reply", request=q, said={"ok": False, "say": "This Garrick is already the newest release, so nothing was updated."})
    st = d.ask("settings")
    assert st.get("section") == "about", "Settings is not at About: %r" % st.get("section")
    assert "already the newest release" in str(st.get("said", {}).get("release", "")), "the reply does not show in Settings: %r" % st.get("said")


@no_page
def case_commit_them_draws_its_note_and_undo_with_no_page(d, fx, base):
    """P7c (2): with no page, Commit them on the helper's row commits its zone's files and the row says the reply with an Undo; Undo sends the
    commit's undo and its reply is read (`ok`). Fails on v0.96.0, whose row with no page drew no note and no Undo."""
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    note = zone / "Case commit note.md"
    head = git_in(fx, zone, "rev-parse", "HEAD").stdout.strip()
    restore = page_route_on(fx)
    try:
        note.write_text("# Case commit note\n\nThe Birch & Co quote, kept for the case.\n", encoding="utf-8")
        two_days = time.time() - 2 * 86400
        os.utime(note, (two_days, two_days))
        d.ask("shellplace", zone=zone.name)
        tabs_on(d)
        rows = lambda: d.ask("worklist", rows=True)["rows"]
        commit = lambda: [l for l in rows() if l.startswith("    need: ") and "Commit them" in l.split(" | ")[-1]]
        d.wait(lambda: commit(), 90, "the row with Commit them, from the helper")
        words = commit()[0][len("    need: "):].split(" | ")[0]
        started = time.time()
        assert d.ask("needsact", row=words, label="Commit them").get("ok")
        got = d.event(lambda m: m.get("acted") == "commit-files", 60, after=started)
        assert got is not None and got.get("ok") is True, "the commit: %r, said %r" % (got, d.ask("shared").get("feedback"))
        assert git_in(fx, zone, "rev-parse", "HEAD").stdout.strip() != head, "no commit was made"
        d.wait(lambda: any(l.startswith("      note: ") and l.endswith("| Undo") for l in rows()), 30, "the reply's note with Undo on the row")
        started = time.time()
        assert d.ask("needsact", row=words, label="Undo").get("ok")
        got = d.event(lambda m: m.get("acted") == "commit-files", 60, after=started)
        assert got is not None and got.get("ok") is True, "the undo: %r" % got
        d.wait(lambda: not any(l.endswith("| Undo") for l in rows()), 30, "the note without Undo once undone")
    finally:
        restore()
        if git_in(fx, zone, "rev-parse", "HEAD").stdout.strip() != head:
            git_in(fx, zone, "reset", "-q", "--mixed", head)
        note.unlink(missing_ok=True)
        d.ask("shellplace", zone="")


case_commit_them_draws_its_note_and_undo_with_no_page.live = True        # the commit reaches page_action.py (--worklive)


@no_page
def case_a_drifted_files_link_unfolds_its_project_on_the_overview(d, fx, base):
    """P7c (2): with no page, a drifted file's link in Waiting on you now (`#row-<zone>-<project>`) opens the Overview with that project's zone open and
    the project unfolded; a link to the Wikis card opens Status at that card. Fails on v0.96.0, where the link fell to the Overview as it was."""
    tabs_on(d)
    d.wait(lambda: A.live(d).get("identity"), 30, "the helper's start")
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    project = next(p for p in sorted(zone.iterdir()) if p.is_dir() and (p / (p.name + ".md")).is_file())
    import re as _re
    anchor = "row-" + _re.sub(r"[^a-z0-9]+", "-", "/".join((zone.name, project.name)).lower()).strip("-")
    feed_waiting(d, [{"group": "todo", "text": "A published copy drifted from its shared copy", "zone": zone.name, "late": "", "level": "warn",
                      "kind": "drift", "nz": "", "parts": [], "buttons": [{"label": "Open it", "nav": True, "href": "#" + anchor}]},
                     {"group": "todo", "text": "A wiki needs a look", "zone": "", "late": "", "level": "warn", "kind": "wiki", "nz": "", "parts": [],
                      "buttons": [{"label": "See the wikis", "nav": True, "href": "#wikis"}]}])
    d.wait(lambda: any("drifted" in l for l in d.ask("worklist", rows=True)["rows"]), 15, "the drifted file's row")
    d.ask("todoact", do="tab", tab="todo")
    assert d.ask("needsact", row="drifted", label="Open it").get("ok")
    d.wait(lambda: d.ask("todo").get("selected") == "overview", 10, "the Overview chosen")
    went = d.ask("worklist").get("unfolded")
    assert went == [zone.name, project.name], "the project unfolded: %r" % went
    assert d.ask("needsact", row="wiki needs", label="See the wikis").get("ok")
    d.wait(lambda: d.ask("todo").get("selected") == "status", 10, "Status chosen for #wikis")


@no_page
def case_a_dialog_with_no_helper_data_says_not_read_yet_and_writes_nothing(d, fx, base):
    """P7c (3): with no helper data for the dialogs (live.py away, nothing kept), opening one says "Not read yet. Try again in a moment.", draws no
    dialog and sends nothing; no page is asked. Fails on v0.96.0, which asked the page's GarrickManageRead and said the page cannot make changes."""
    live = fx.ws / "System" / "status" / "live.py"
    gone = live.with_name("live.py.case-away")
    d.close()
    forget_kept(fx)
    os.replace(live, gone)
    d2 = None
    try:
        d2 = again(d, fx, "nodata")
        time.sleep(2)
        d2.ask("dialog", do="open", kind="rename", zone="Work", project="Acme", thread="")
        after = d2.ask("dialog", do="state")
        assert d2.ask("context").get("toast") == "Not read yet. Try again in a moment.", "the window said: %r" % d2.ask("context").get("toast")
        assert not after.get("open") and after.get("sent", 0) == 0, after
    finally:
        if d2:
            d2.close()
        os.replace(gone, live)
        forget_kept(fx)



def case_with_no_todo_list_the_other_tabs_are_drawn(d, fx, base):
    """M1 of the 0.97.0 review: a workspace with no Todo.md in any zone has a `tabs` document with no Todo tab. A launch draws the tab row, the
    head and the tabs there are, with a tab of the row chosen. Fails on c2b45f37, which held the row and every tab back until a Todo tab
    could be drawn, so the window stayed empty."""
    d.close()
    moved = []
    d2 = None
    try:
        for todo in sorted((fx.ws / "Zones").glob("*/Todo.md")):
            away = todo.with_name(".Todo.md.case-away")
            os.replace(todo, away)
            moved.append((todo, away))
        assert moved, "the fixture has no Todo.md to take away"
        d2 = A.Drive(d.app, fx, Path(d.log.name).with_name(Path(d.log.name).stem + "-notodo.log"))
        tabs_on(d2)
        todo = d2.ask("todo")
        assert "todo" not in todo["tabs"], "a Todo tab with no Todo.md: %r" % todo["tabs"]
        assert "overview" in todo["tabs"] and "status" in todo["tabs"], "the tab row: %r" % todo["tabs"]
        assert todo["selected"] in todo["tabs"], "the tab chosen is not in the row: %r in %r" % (todo["selected"], todo["tabs"])
        assert todo["head"].get("shown"), "no head: %r" % todo["head"]
    finally:
        if d2:
            d2.close()
        for todo, away in moved:
            os.replace(away, todo)


def case_a_broken_page_in_place_is_never_read_and_every_tab_is_drawn(d, fx, base):
    """P7b: with status.html in place but garbage, a launch draws the tab row with every tab, the head, the menu's rows and the Todo badge, the
    window holds no web view, and the page is never loaded (the drive's `state` counts no load). Fails on v0.96.0, which loads the page into the
    window's web view at its launch."""
    page = fx.page
    had = page.read_bytes() if page.exists() else None
    d.close()
    page.write_bytes(bytes(range(256)) * 64 + b"\xff\xfe<html")
    d2 = None
    try:
        d2 = A.Drive(d.app, fx, Path(d.log.name).with_name(Path(d.log.name).stem + "-garbage.log"))      # the app reads no page, so none is waited for
        tabs_on(d2)
        todo = d2.ask("todo")
        for t in ("overview", "todo", "status"):
            assert t in todo["tabs"], "the tab row lacks %s: %r" % (t, todo["tabs"])
        assert todo["head"].get("shown"), "no head: %r" % todo["head"]
        assert "b" in (todo.get("marks") or {}).get("todo", {}), "no Todo badge said: %r" % todo.get("marks")
        d2.wait(lambda: any(r for r in d2.ask("rows").get("rows", []) if r.strip()), 30, "the menu's rows")
        tree = d2.ask("viewtree")
        webs = [n for n in tree.get("nodes", []) if "WKWebView" in n.get("class", "") or n.get("role") == "web"]
        assert not webs, "the window holds a web view: %r" % webs[:3]
        # The window has no page to load, so its state says no count of loads (L1: the count went with StatusApp.loads; a 0 read from a key
        # that is never sent proved nothing). The web view's absence is held by the view tree above.
        assert "loads" not in d2.ask("state"), "the window's state says page loads: %r" % d2.ask("state")
    finally:
        if d2:
            d2.close()
        if had is None:
            page.unlink(missing_ok=True)
        else:
            page.write_bytes(had)


@no_page
def case_at_its_least_width_the_tab_row_and_the_head_cut_nothing(d, fx, base):
    """P7b: the window's least width stays 840 points and is held on the app's own rows: pulled to the narrowest, the window is 840 wide, and
    every element of the tab row and the head (the elements above the tabs' room) lies inside it. A hold, not a fail-first case: v0.96.0 kept
    the same width, measured on the page."""
    tabs_on(d)
    head = d.ask("todo")["head"]
    pulled = d.ask("drag", width=600)
    assert pulled.get("least") == 840 and abs(pulled.get("width", 0) - 840) < 1, pulled
    time.sleep(1)
    tree = d.ask("viewtree")
    width = tree["width"]
    room = 36 + (head.get("height") or 0)
    views = [n for n in tree.get("nodes", []) if not n.get("hidden") and n.get("depth", 0) > 0 and n.get("width", 0) > 0
             and n.get("top", 1e9) < room - 1 and n.get("top", 0) + n.get("height", 0) <= room + 1]
    assert any(n.get("role") == "tabrow" for n in views), "the tab row is not above the tabs' room: %r" % [(n["class"], n["role"], n["top"]) for n in tree.get("nodes", [])[:12]]
    top = views + [e for e in tree.get("ax", []) if e.get("top", 1e9) < room - 1 and e.get("width", 0) > 0]
    out = [e for e in top if e["left"] < -1 or e["left"] + e["width"] > width + 1]
    assert not out, "cut at %d points: %r" % (width, [(e.get("ident") or e.get("label") or e.get("class"), e["left"], e["width"]) for e in out][:8])
    d.ask("size", width=1200, height=800)


@no_page
def case_a_second_try_at_settings_with_no_document_names_the_log(d, fx, base):
    """P7h (L2): with no `settings` document, the first press of Settings says it is still being read; the second says Settings could not be
    read and opens the helper's log. Fails on v0.96.0, which said "still being read" at every try and showed no log."""
    tabs_on(d)
    try:
        d.ask("settingsfeed", frozen=True, off=True)
        before = A.live(d).get("logShown", 0)
        d.ask("headact", do="settings")
        first = d.ask("context").get("toast")
        assert first == "Settings is still being read. Try again in a moment.", first
        d.ask("headact", do="settings")
        second = d.ask("context").get("toast")
        assert second == "Settings could not be read. The helper's log is open: it says why.", second
        d.wait(lambda: A.live(d).get("logShown", 0) == before + 1, 5, "the helper's log to be shown")
    finally:
        d.ask("settingsfeed", frozen=False)          # the helper's next `settings` document is applied again

def case_the_lists_open_work_as_settings_says_and_find_has_its_names(d, fx, base):
    """P7b: two things only the page told the app, now told by the helper's documents. Settings' default way and the launchers that are on
    reach the menu's and the lists' launch choices (the page's menu message said them), and Find has what it looks through (the page's
    shared message said it), so the Threads list's search finds. Fails on an app that waits for the page for either."""
    tabs_on(d)
    d.wait(lambda: d.ask("worklist").get("enabled"), 90, "the app to draw its lists")
    try:
        A.set_launch(d, way="finder", on={"note": True, "preview": False, "finder": True, "cmux": False, "codex": False, "claude": False})
        d.wait(lambda: A.shared(d)["launch"]["def"] == "finder", 10, "Settings' default way in the shared launch choices (%s)" % A.shared(d)["launch"])
        assert d.ask("worklist")["default"] == "finder", d.ask("worklist")["default"]
        A.set_launch(d, way="note", on={"note": True, "preview": False, "finder": True, "cmux": False, "codex": False, "claude": False})
        d.wait(lambda: d.ask("worklist")["default"] == "note", 10, "the lists to follow a new settings document")
    finally:
        A.put_back_launch(d)
    d.ask("todoact", do="tab", tab="overview")
    d.wait(lambda: d.ask("worklist")["search"]["ready"], 30, "Find to know what it looks through, from the helper's tabs document")
    word = d.ask("todo", docname="tabs")["doc"]["manage"]["names"][0]["n"].split()[0][:4]
    d.ask("worklistact", do="search", text=word)
    try:
        st = d.ask("worklist")["search"]
        assert st["finding"] and st["keys"], "a word from a name found nothing: %r" % st
    finally:
        d.ask("worklistact", do="search", text="")


# ---- P7f: mixed versions, each through the existing --app-from harness ---------------------------------------------------------------------
# The last release's app with this tree's helper and page_action.py: an update writes the new System/status and leaves the app to be
# rebuilt by hand. This app with the last release's helper: a workspace not yet updated under a newer app. An update from that release
# whose app rebuild is left for later: the last release's app on a workspace this tree's update.py brought up, with its builder still run.

LAST_TAG = "v0.107.0"        # the last release, the one this tree updates from: each release moves it on, or the mixed cases say nothing about the update people get
HELPER_FILES = ("System/status/live.py", "System/status/status.py", "System/status/duties.py", "System/status/finding_queue.py", "System/tools/view_context.py")


def last_release_file(rel):
    """`rel` as the last release shipped it: extras/status/ for System/status/, template/ for the rest."""
    src = ("extras/status/" + rel[len("System/status/"):]) if rel.startswith("System/status/") else ("template/" + rel)
    got = subprocess.run(["git", "-C", str(A.ROOT), "show", "%s:%s" % (LAST_TAG, src)], capture_output=True, text=True)
    if got.returncode:
        raise A.Cannot("%s is not in this clone: fetch the tags to run the mixed cases." % LAST_TAG)
    return got.stdout


def wait_for_actions(fx, seconds=60):
    script = str(fx.ws / "System" / "status" / "page_action.py")
    end = time.time() + seconds
    while time.time() < end and subprocess.run(["pgrep", "-f", script], capture_output=True).returncode == 0:
        time.sleep(1)


def older_app_works(d, fx):
    """What the last release's app needs of this tree's helper and page_action.py: the helper runs with no protocol error, the menu has its
    rows, the Todo tab its lines, and a tick is written to the file. Only drive commands the last release answers are sent."""
    d.wait(lambda: A.live(d).get("running") and (A.live(d).get("applied") or {}).get("menu"), 90,
           "this tree's helper to run under the older app and send its menu (%s)" % A.live(d))
    assert not A.live(d).get("fatal"), "the older app gave this tree's helper up: %s" % A.live(d)
    rows = d.ask("rows").get("rows") or []
    assert any(r.strip().startswith("item:") for r in rows), "the older app drew no menu rows from this tree's helper: %s" % rows[:8]
    tabs_on(d)
    d.wait(lambda: d.ask("todo").get("ids"), 60, "the Todo tab's lines from this tree's helper")
    row = d.ask("todo")["ids"][0]
    z, f, k = row.split("\x01")
    todo = fx.ws / "Zones" / z / f
    kept = todo.read_text(encoding="utf-8")
    try:
        d.ask("todoact", do="tick", row=row, key=k)
        d.wait(lambda: todo.read_text(encoding="utf-8").count("- [x]") > kept.count("- [x]"), 90,
               "the tick to be written by this tree's page_action.py (%s)" % d.ask("todo").get("said"))
    finally:
        wait_for_actions(fx)
        todo.write_text(kept, encoding="utf-8")


def case_the_last_releases_app_with_this_trees_helper_and_page_action(d, fx, base):
    """P7f, state 1: with --app-from the last release (LAST_TAG), the last release's app on a workspace this tree installed, so its helper and page_action.py are
    this tree's: an update writes them and the app waits for a rebuild by hand. The menu, the Todo tab and a tick still work."""
    older_app_works(d, fx)


case_the_last_releases_app_with_this_trees_helper_and_page_action.seed = "overview"
case_the_last_releases_app_with_this_trees_helper_and_page_action.app_from = True
case_the_last_releases_app_with_this_trees_helper_and_page_action.live = True          # the tick goes to page_action.py for real (--worklive)


def case_an_update_from_the_last_release_with_the_app_rebuild_left_for_later(d, fx, base):
    """P7f, state 3: with --app-from the last release (LAST_TAG), a workspace the last release installed and this tree's update.py brought up (in the fixture's own
    home, with no app built for it, so the update rebuilds none: the rebuild is left for later). The last release's app still works on it,
    and no page is written: the last release's app builds none, and this tree's status.py writes none (0.98.0, P7j)."""
    assert (fx.ws / "System" / "status" / "live.py").read_text(encoding="utf-8") == (A.ROOT / "extras" / "status" / "live.py").read_text(encoding="utf-8"), \
        "the update did not write this tree's helper"
    older_app_works(d, fx)
    time.sleep(5)
    assert not fx.page.exists(), "a page was written on a workspace this tree's update brought up"


case_an_update_from_the_last_release_with_the_app_rebuild_left_for_later.seed = "updated-" + LAST_TAG
case_an_update_from_the_last_release_with_the_app_rebuild_left_for_later.app_from = True
case_an_update_from_the_last_release_with_the_app_rebuild_left_for_later.live = True          # the tick goes to page_action.py for real (--worklive)


def case_this_app_with_the_last_releases_helper_draws_without_the_new_parts(d, fx, base):
    """P7f, state 2: this app with the last release's helper (live.py and the modules it loads). The documents lack what this release added:
    each tab is drawn without it, the helper is not given up, and no error is said. The window still holds no page."""
    kept = {rel: (fx.ws / rel).read_text(encoding="utf-8") for rel in HELPER_FILES if (fx.ws / rel).exists()}
    old = {rel: last_release_file(rel) for rel in HELPER_FILES}
    for rel, text in old.items():
        (fx.ws / rel).write_text(text, encoding="utf-8")
    d2 = None
    try:
        d2 = A.Drive(d.app, fx, d.log.name + ".oldhelper")
        d2.wait(lambda: A.live(d2).get("running") and (A.live(d2).get("applied") or {}).get("menu"), 90,
                "the last release's helper to run and send its menu (%s)" % A.live(d2))
        tabs_on(d2)
        d2.wait(lambda: d2.ask("worklist").get("enabled"), 60, "the lists from the last release's helper")
        d2.wait(lambda: d2.ask("todo").get("ids"), 60, "the Todo tab's lines from the last release's helper")
        assert any(r.strip().startswith("item:") for r in d2.ask("rows").get("rows") or []), "no menu rows from the last release's helper"
        for tab in ("status", "context", "overview"):
            d2.ask("todoact", do="tab", tab=tab)
            time.sleep(1)
        state = A.live(d2)
        assert state.get("running") and not state.get("fatal"), "the app gave the last release's helper up: %s" % state
        if '"outbox"' in old["System/status/live.py"]:          # a last release that knows every draw (0.97.0 on): nothing is refused
            assert state.get("olderDraws") is False, "the app took the last release's helper for an older one: %s" % state.get("inputs")
        else:                                                   # 0.96.0: the draws are refused once, and sent again without outbox
            assert state.get("olderDraws") is True, "the last release's helper took a draws list with a name it does not know: %s" % state.get("inputs")
            assert '"outbox"' not in (state.get("inputs") or ""), "the draws sent again still name outbox: %s" % state.get("inputs")
        assert not d2.ask("todo").get("said"), "the app said an error: %s" % d2.ask("todo").get("said")
        assert d2.proc.poll() is None, "the app ended"
        assert not fx.page.exists(), "a page was built"
    finally:
        if d2:
            d2.close()
        for rel, text in kept.items():
            (fx.ws / rel).write_text(text, encoding="utf-8")


CASES = [
    ("P7a: a press, a Refresh and a saved action start no build", case_the_app_runs_no_build_after_a_press_a_refresh_and_a_saved_action),
    ("P7a: a server applies an outbox request with no build", case_a_server_applies_an_outbox_request_with_no_build),
    ("P7a: a stale Explore is written in a start with a page", case_a_stale_explore_is_written_in_a_start_with_a_page),
    ("P7d: with no helper the window says it cannot read the workspace", case_with_no_helper_the_window_says_it_cannot_read_the_workspace),
    ("P7d: a helper that stops leaves the kept documents marked old on the next launch", case_a_helper_that_stops_leaves_the_kept_documents_marked_old_on_the_next_launch),
    ("P7b: a broken page in place is never read and every tab is drawn", case_a_broken_page_in_place_is_never_read_and_every_tab_is_drawn),
    ("M1: with no Todo list the other tabs are drawn", case_with_no_todo_list_the_other_tabs_are_drawn),
    ("P7b: at its least width the tab row and the head cut nothing", case_at_its_least_width_the_tab_row_and_the_head_cut_nothing),
    ("P7c: Kept by you is drawn under the queue and its Remove is answered", case_kept_by_you_is_drawn_under_the_queue_and_its_remove_is_answered),
    ("P7c: Tidied for you is drawn and its Undo is answered", case_tidied_for_you_is_drawn_and_its_undo_is_answered),
    ("P7c: Try again starts the update in Settings with no page", case_try_again_starts_the_update_in_settings_with_no_page),
    ("P7c: Commit them draws its note and Undo with no page", case_commit_them_draws_its_note_and_undo_with_no_page),
    ("P7c: a drifted file's link unfolds its project on the Overview", case_a_drifted_files_link_unfolds_its_project_on_the_overview),
    ("P7c: a dialog with no helper data says Not read yet and writes nothing", case_a_dialog_with_no_helper_data_says_not_read_yet_and_writes_nothing),
    ("P7h: a second try at Settings with no document names the log", case_a_second_try_at_settings_with_no_document_names_the_log),
    ("P7b: the lists open work as Settings says, and Find has its names", case_the_lists_open_work_as_settings_says_and_find_has_its_names),
    ("P7f: the last release's app with this tree's helper and page_action", case_the_last_releases_app_with_this_trees_helper_and_page_action),
    ("P7f: this app with the last release's helper draws without the new parts", case_this_app_with_the_last_releases_helper_draws_without_the_new_parts),
    ("P7f: an update from the last release with the app rebuild left for later", case_an_update_from_the_last_release_with_the_app_rebuild_left_for_later),
]
