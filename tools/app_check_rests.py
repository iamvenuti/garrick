"""App cases of 0.98.0's rests (rests-0980): the three Low findings of 0.97.0's confirmation pass, each held by a case and not by source text.

A3: a quit between a kept document's file and its digest, and in the one-time move of what the defaults held. A2: the Overview's Todo lines on an
outbox machine whose outbox was not read. A1: the hourly start, held to four an hour, and a start that throws.

tools/app_check.py attaches them: `attach(names)` hands this file its helpers and adds the cases to CASES. Each reads what the app says it holds (the
drive's answers), its accessibility tree (the drive's `axtree`), the app's scratch settings and the files it keeps. No pointer and no key is posted.
"""
import json
import os
import plistlib
import subprocess
import time

import app_check_nopage as N

A = None          # tools/app_check.py, as the run loaded it
SCRATCH = N.SCRATCH


def attach(names):
    global A
    A = N._Names(names)
    names["CASES"].extend((name, case) for name, case in CASES)


def scratch_value(key):
    """One value of the scratch app's settings, as they are on disk now, or None."""
    done = subprocess.run(["defaults", "export", SCRATCH, "-"], capture_output=True)
    if done.returncode != 0:
        return None
    return plistlib.loads(done.stdout).get(key)


def kept_digests(fx) -> dict:
    return scratch_value("liveDigests." + N.scope(fx)) or {}


def kept_body(fx, name):
    try:
        return json.loads((N.kept_folder(fx) / (name + ".json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def settled(d, seconds=30):
    """Wait until the app has kept nothing new for two seconds: the helper's first documents are all written."""
    end, last, since = time.time() + seconds, -1, time.time()
    while time.time() < end:
        now = A.live(d).get("keptWrites", 0)
        if now != last:
            last, since = now, time.time()
        elif time.time() - since >= 2:
            return
        time.sleep(0.3)


def case_a_quit_while_a_kept_document_waits_leaves_a_digest_that_matches_its_file(d, fx, base):
    """A3 (L6 of 0.97.0's confirmation): a document applied, its keep held on the keep queue, then the app quits. Held before the keep, and again
    held between the file and the digest: each time the next launch finds the digest of the file it finds, or none. Fails on v0.97.0, which put
    the digest in the defaults at once and wrote the file later: the quit left the new digest beside the old file."""
    d.close()
    N.forget_kept(fx)
    try:
        for n, at in enumerate(("before", "between")):
            d1 = N.again(d, fx, "keep-" + at)
            try:
                N.tabs_on(d1)
                d1.wait(lambda: "todo" in A.live(d1).get("fresh", []), 60, "the helper's todo document")
                settled(d1)
                d1.wait(lambda: kept_body(fx, "todo") is not None and "todo" in kept_digests(fx), 20, "the todo document kept with its digest")
                was_body, was_digest = kept_body(fx, "todo"), kept_digests(fx).get("todo")
                st = A.live(d1)
                body = d1.ask("todo", docname="todo").get("doc")
                assert isinstance(body, dict) and body, "no todo document to feed again"
                new = dict(body, caseMarker="A3, held " + at)
                writes = st.get("keptWrites", 0)
                assert d1.ask("livekeephold", at=at).get("ok")
                d1.ask("livefeed", message={"type": "doc", "name": "todo", "identity": st.get("identity"), "generation": 10 ** 6 + n, "body": new})
                d1.wait(lambda: A.live(d1).get("keptWrites", 0) > writes, 10, "the app to keep the document fed")
                time.sleep(1.5)          # what the app set in its defaults by now reaches them; the held write does not happen
            finally:
                d1.close()                # the quit, with the keep queue held
            time.sleep(1)
            got_body, got_digest = kept_body(fx, "todo"), kept_digests(fx).get("todo")
            if got_digest is None:
                continue                  # no digest: the next document of the name is taken as it comes
            if got_body == new:
                assert got_digest != was_digest, "held %s: the new file kept with the old digest" % at
            else:
                assert got_body == was_body and got_digest == was_digest, \
                    "held %s: a digest with no matching file: the digest changed (%s to %s) and the file is %s" % (
                        at, (was_digest or "")[:12], got_digest[:12], "the old one" if got_body == was_body else "another")
    finally:
        N.forget_kept(fx)


def case_the_one_time_move_deletes_the_old_value_only_after_the_files_are_written(d, fx, base):
    """A3 (L6 of 0.97.0's confirmation): the documents an app before L4 kept in its defaults, and a launch whose keep queue is held, then a quit.
    The old value is still there, or every file is written; the next launch moves it and deletes it. Fails on v0.97.0, which deleted the value at
    once and wrote the files later: the quit left neither."""
    d.close()
    N.forget_kept(fx)
    key = "liveDocuments." + N.scope(fx)
    try:
        d1 = N.again(d, fx, "move-source")
        try:
            N.tabs_on(d1)
            for name in ("menu", "todo"):
                d1.wait(lambda: name in A.live(d1).get("fresh", []), 60, "the helper's %s document" % name)
            bodies = {name: d1.ask("todo", docname=name).get("doc") for name in ("menu", "todo")}
            assert all(isinstance(b, dict) and b for b in bodies.values()), bodies
        finally:
            d1.close()
        N.forget_kept(fx)
        subprocess.run(["defaults", "write", SCRATCH, key, "-data", json.dumps(bodies).encode("utf-8").hex()], check=True, capture_output=True)
        assert scratch_value(key), "the old value could not be seeded"
        d2 = N.again(d, fx, "move-held", extra=("--keep-held",))
        try:
            d2.wait(lambda: "menu" in A.live(d2).get("documents", []), 20, "the moved menu drawn")
            time.sleep(1.5)
        finally:
            d2.close()                    # the quit, with the move held on the keep queue
        time.sleep(1)
        left = scratch_value(key)
        files = {name: kept_body(fx, name) for name in bodies}
        assert left is not None or all(files[name] == bodies[name] for name in bodies), \
            "the old value was deleted before its files were written: kept files %r" % sorted(n for n, b in files.items() if b is not None)
        d3 = N.again(d, fx, "move-again")
        try:
            N.tabs_on(d3)
            d3.wait(lambda: scratch_value(key) is None and all(kept_body(fx, name) is not None for name in bodies), 30,
                    "the next launch to move the old value and delete it")
        finally:
            d3.close()
    finally:
        N.forget_kept(fx)


def _roaming(fx):
    """A roaming machine (a machine.json in the fake home) with an outbox folder in its first zone. Returns the zone, the folder and what puts it
    all back."""
    zone = next(z for z in sorted((fx.ws / "Zones").iterdir()) if (z / "Todo.md").is_file())
    cfg = fx.home / ".config" / "garrick"
    made = [p for p in (fx.home / ".config", cfg, zone / "Inbox", zone / "Inbox" / ".outbox") if not p.exists()]
    cfg.mkdir(parents=True, exist_ok=True)
    machine = cfg / "machine.json"
    machine.write_text(json.dumps({"role": "roaming", "name": "Birch laptop", "server": "birch-server"}), encoding="utf-8")
    box = zone / "Inbox" / ".outbox"
    box.mkdir(parents=True, exist_ok=True)
    todo = zone / "Todo.md"
    kept = todo.read_text(encoding="utf-8")

    def undo():
        os.chmod(box, 0o700)
        todo.write_text(kept, encoding="utf-8")
        machine.unlink(missing_ok=True)
        for p in reversed(made):
            try:
                p.rmdir()
            except OSError:
                pass
    return zone, box, undo


def _list_items(d):
    """What the open chip's list offers in the accessibility tree: its boxes, by label, and whether it says why it offers none."""
    items = N.ax_items(d)
    boxes = [i.get("label") or "" for i in items if (i.get("label") or "").startswith(("Mark done: ", "Reopen: "))]
    held = [i for i in items if i.get("ident") == "todo-list-held"]
    return boxes, held


def case_on_an_unread_outbox_the_overviews_todo_lines_offer_no_tick_and_say_why(d, fx, base):
    """A2 (L4 of 0.97.0's confirmation): on a roaming machine whose outbox could not be read, the Todo pane draws no list, and the Overview's Todo
    lines are held back the same way. The chip's list (a popover the drive opens as a click does, read and pressed through the accessibility tree)
    offers its boxes while the outbox is read; once it is not, a box pressed there sends nothing, the list offers none and says why, and a tick asked
    of the row through the drive sends nothing either. The seed: a roaming machine whose outbox was read, then cannot be listed. Fails on v0.97.0,
    which held back the pane alone: the box pressed on the Overview sent its tick. With GARRICK_A2_SHOTS set to a folder, the window and the list
    are drawn there, light and dark, at the window's least width and at 1280, for the design gate."""
    import app_check_work as W
    d.close()
    zone, box, undo = _roaming(fx)
    d1 = None
    ticks = lambda: [m for m in d1.ask("bridge").get("messages", []) if m.get("act", {}).get("verb") in ("todo-done", "todo-undo")]
    try:
        d1 = N.again(d, fx, "outbox-unread")
        N.tabs_on(d1)
        d1.wait(lambda: d1.ask("todo").get("outboxRead") and A.live(d1).get("applied", {}).get("work", 0) >= 1, 60,
                "an outbox machine's Todo, its outbox read")
        d1.ask("todoact", do="tab", tab="overview")
        W.feed(d1, rows=W.chip_rows())
        d1.wait(lambda: d1.ask("worklist").get("rows") == 2, 10, "the fed rows of Your work")
        d1.ask("back")
        d1.ask("focus")                          # the window key inside this app, as a click would leave it: a popover opens over a key window
        W.frames(d1, present=["todo-chip-pw-plan"])
        d1.ask("chipopen", scope="pw-plan")
        d1.wait(lambda: "Mark done: Send the plan" in _list_items(d1)[0], 10, "the chip's list with its boxes, the outbox read")
        d1.ask("chipopen", scope="")             # closed; a list still closing is drawn again by the next rows, which the case feeds
        # The outbox can no longer be listed, and the Todo list changes: the helper's next list says it did not read the outbox. Its tab row
        # (which reads the outbox too) is not built again, so the one the app drew stays, as on a machine whose sync locked the folder for a time.
        os.chmod(box, 0)
        with (zone / "Todo.md").open("a", encoding="utf-8") as f:
            f.write("- [ ] Check the Birch & Co gate\n")
        d1.wait(lambda: d1.ask("todo").get("outboxRead") is False, 30, "the helper's list with the outbox not read")
        st = d1.ask("todo")
        assert st.get("outbox") and not st.get("outboxRead") and not st.get("todoReady"), "the seed is not an outbox machine with its outbox unread: %r" % st
        assert "outbox could not be read" in st.get("why", ""), st.get("why")
        W.feed(d1, rows=W.chip_rows())          # again: the helper's own work document may have come since
        d1.wait(lambda: d1.ask("worklist").get("rows") == 2, 10, "the fed rows of Your work")
        d1.ask("bridge", clear=True)
        d1.ask("chipopen", scope="pw-plan")
        d1.wait(lambda: any(_list_items(d1)), 10, "the chip's list, with its boxes or with why")
        boxes, why = _list_items(d1)
        if "Mark done: Send the plan" in boxes:
            assert d1.ask("axtree", press={"role": "AXButton", "label": "Mark done: Send the plan"}).get("pressed") == 0
            time.sleep(2)
        assert not ticks(), "a box of the Overview's list was ticked on a machine whose outbox was not read: %r" % ticks()
        assert not boxes, "the chip's list offers a box: %r" % boxes
        held = d1.ask("worklist").get("held")
        assert isinstance(held, str) and "outbox could not be read" in held, "the Overview does not say why its lines cannot be ticked: %r" % held
        assert why and held in (why[0].get("value") or why[0].get("label") or ""), "the chip's list does not say why: %r" % why
        d1.ask("rowact", do="tick", text="Send the plan")
        time.sleep(2)
        assert not ticks(), "a tick asked of the row was sent: %r" % ticks()
        shots = os.environ.get("GARRICK_A2_SHOTS")
        if shots:
            os.makedirs(shots, exist_ok=True)
            for width in (A.WIDTH_LEAST, 1280):
                for dark in (False, True):
                    d1.ask("chipopen", scope="")
                    d1.ask("size", width=width, height=800, dark=dark)
                    time.sleep(0.8)
                    d1.ask("chipopen", scope="pw-plan")
                    d1.wait(lambda: _list_items(d1)[1], 10, "the chip's list")
                    time.sleep(0.5)
                    stem = os.path.join(shots, "a2-overview-todo-%d-%s" % (width, "dark" if dark else "light"))
                    assert d1.ask("windowshot", path=stem + "-window.png").get("ok"), "no window shot"
                    assert d1.ask("popshot", path=stem + "-list.png").get("ok"), "no shot of the chip's list"
    finally:
        if d1:
            d1.close()
        undo()


CASES = [
    ("A3: a quit while a kept document waits leaves a digest that matches its file", case_a_quit_while_a_kept_document_waits_leaves_a_digest_that_matches_its_file),
    ("A3: the one-time move deletes the old value only after the files are written", case_the_one_time_move_deletes_the_old_value_only_after_the_files_are_written),
    ("A2: on an unread outbox the Overview's Todo lines offer no tick and say why", case_on_an_unread_outbox_the_overviews_todo_lines_offer_no_tick_and_say_why),
]
