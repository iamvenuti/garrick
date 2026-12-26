"""saves.py: `save`, a small change in one call (#963).

It takes one change or a list of at most ten, all in one zone, and runs each through the code of `prepare` and `execute` (writes.py): the
checks, the worker, the commit and the receipt are those. What is here is the list.

    before    every change is checked as prepare checks it and as execute checks it. One that is refused stops the whole save, and nothing is
              kept or saved. The answer says which one and why.
    then      they run in the order given, each when the one before it has ended. One that is not saved stops the ones after it.
    answer    one receipt for each change, the one `status` gives for it.

**The operation id.** The assistant makes one up, so that it can send the same save again when an answer did not arrive. The save is kept
under a hash of the grant and that id, so no other connection's id is ever this one's. The id of the change in place n is a hash of that and
n: it is the same however often the save is sent, and the zone's history carries it. The record of the save is written before its first change
runs, and a call that finds it runs nothing: the same content gets the first result, with a word that it is the earlier save's, and other content is refused. Two calls at once wait for
one lock, so one of them makes the record and the other finds it. A list that stopped, by a change that was not saved or by a restart of the
service, is not taken up again by a repeat: the answer says what was saved, and the rest is a new save with a new id.

**Changes that depend on each other.** They run in order, each on what the one before it left, so a line may be named by the words an earlier
change gave it, and a thread may get a note and then be parked. Two things are refused at the check, because they can only stop half way:
the same change twice, and a checkpoint with a park of its thread, in either order: a checkpoint leaves its note waiting for the next wrap, and a
parked thread takes none. A wake and then a checkpoint run.

The list is driven by a thread of the service that holds a lock on the save. The lock goes with the process, so after a restart the save is
seen to have stopped. Before each change the thread asks for the Session again: a grant that was revoked, a reach that changed or a pause
stops the list there. A Todo line is looked for before the first change runs, on the list as the changes before it leave it. The words of a save are kept only while there is work to do. Standard library only.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import sys
import threading
import time

from . import common, lifecycle, revise, writes

sys.dont_write_bytecode = True

VERBS = ("note-add", "todo-add", "todo-done", "todo-undo", "todo-date", "todo-edit", "todo-retire", "park", "wake", "checkpoint", "note-copy", "note-edit")
MOST = 10                                               # changes in one save
LOOK = 0.1                                              # seconds between two looks at a change that runs
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{7,63}\Z")
BAD_ID = "operation_id is 8 to 64 letters, digits, dots and dashes. Nothing was saved."
BAD_LIST = "changes is one change, or a list of at most %d, each with a verb and its own fields. Nothing was saved." % MOST
USE_PREPARE = "save does not take %s. Use prepare for it, then execute."
OTHER_CONTENT = "That operation id belongs to a save with other content. Nothing was saved. Use a new one."
ONE_ZONE = "it names another zone. All the changes of a save are in one zone."
TWICE = "it is the same as change %d."
AFTER_CHECKPOINT = "it comes after a checkpoint on the same note, which waits there for the next wrap. Leave one of the two out."
PARKED = "it is a checkpoint on a thread that this save parks first, and a parked thread takes none. Leave one of the two out."
EARLIER = "This is the receipt of the earlier save with this id, made on %s. Nothing was saved again. A new request needs a new id."
NOT_RUN = "Not run. Nothing was changed."
ENDED = "The service stopped, or this connection's access changed, before the rest."


def key_of(grant, operation_id) -> str:
    return hashlib.sha256(("save:%s:%s" % (grant, operation_id)).encode("utf-8")).hexdigest()[:16]


def change_id(key, n) -> str:
    return hashlib.sha256(("change:%s:%d" % (key, n)).encode("utf-8")).hexdigest()[:16]


class SaveStore(writes.Store):
    """The records of the saves, beside the operations they run: `operations/saves/<key>.json`, with the same two locks."""

    def __init__(self, store):
        self.root = store.root / "saves"                    # made at the first save: a look makes no file

    def hold(self, key):
        """The lock of the one that drives a save, or None when another has it."""
        fd = os.open(str(self.root / (key + ".run")), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return None
        return fd


class Saves:
    """The saves of one connection, over its Writes."""

    def __init__(self, w):
        self.w, self.store = w, SaveStore(w.store)

    # ------------------------------------------------------------ the check

    def save(self, zone, changes, operation_id, renew=None):
        """`renew` gives the Session as it stands when a later change runs, or None to stop (registry.Runner.renew)."""
        self.tidy()
        changes = [changes] if isinstance(changes, dict) else changes
        if not (isinstance(changes, list) and 0 < len(changes) <= MOST and all(isinstance(c, dict) for c in changes)):
            return writes.say("not_saved", BAD_LIST)
        if not (isinstance(operation_id, str) and ID.match(operation_id)):
            return writes.say("not_saved", BAD_ID)
        ready = []
        for n, change in enumerate(changes, 1):
            canonical, fields, refused = self.asked(zone, change)
            if refused is not None:
                return self.at_the_check(n, changes, refused)
            ready.append((change["verb"], canonical, fields, writes.payload_hash(change["verb"], canonical, fields)))
        common.private_dir(self.store.root)
        name = operation_id
        key, digest = key_of(self.w.grant, name), hashlib.sha256("\n".join(r[3] for r in ready).encode("ascii")).hexdigest()
        with self.store.locked(key):
            rec = self.store.read(key)
            if rec is not None:
                if self.w.of_another_zone(rec):
                    return writes.say(common.OTHER_ZONE, common.OTHER_ZONE_SAY)
                return self.found(self.settle(rec)) if rec.get("hash") == digest else writes.say("changed", OTHER_CONTENT)
            if self.store.exists(key):                      # a record that cannot be read may be of a save that ran
                return writes.say("not_saved", "That operation id cannot be used. Nothing was saved. Use a new one.")
            for n, why in enumerate(self.refusals(ready), 1):
                if why:
                    return self.at_the_check(n, changes, why)
            rec = {"id": key, "name": name, "grant": self.w.grant, "zone": ready[0][1], "hash": digest, "created": time.time(), "finished": None,
                   "reach": self.w.reach_now(), "at": self.w.session.zone.casefold(), "verbs": [r[0] for r in ready],
                   "changes": [{"verb": v, "fields": f, "hash": h} for v, _, f, h in ready], "receipts": None}
            fd = self.store.hold(key)
            if fd is None:
                return writes.say("not_saved", "That operation id cannot be used. Nothing was saved. Use a new one.")
            try:
                self.store.write(key, rec)
                threading.Thread(target=self.drive, args=(rec, fd, renew), daemon=True).start()
            except BaseException:
                os.close(fd)
                raise
            return self.view(rec)

    def asked(self, zone, change):
        """One change as prepare checks it, once the save itself takes its verb and its zone."""
        verb = change.get("verb")
        if not isinstance(verb, str) or not verb:
            return None, None, writes.say("not_saved", "it has no verb.")
        if verb in self.w.verbs and verb not in VERBS:
            return None, None, writes.say("use_prepare", USE_PREPARE % verb)
        if change.get("zone") not in (None, "") and common.clean_zone_name(change["zone"]).casefold() != common.clean_zone_name(zone).casefold():
            return None, None, writes.say("not_saved", ONE_ZONE)
        return self.w.asked(verb, zone, {k: v for k, v in change.items() if k not in ("verb", "zone")})

    def refusals(self, ready):
        """For each change, why it may not run now, or "": what execute asks before it runs one, and what a list alone can get wrong."""
        seen, waiting, parked, notes = {}, set(), set(), {}
        lines = self.w.lines_refused(ready[0][1], [(verb, fields) for verb, _, fields, _ in ready])
        for n, (verb, zone, fields, digest) in enumerate(ready, 1):
            aims = {t.casefold() for t in self.w.targets(verb, zone, fields)}
            if digest in seen:
                yield TWICE % seen[digest]
            elif verb != "checkpoint" and aims & waiting:
                yield AFTER_CHECKPOINT
            elif verb == "checkpoint" and aims & parked:
                yield PARKED
            else:
                rec = self.w.record("", verb, zone, fields, digest)
                why = self.w.refusal_before(rec)
                file = (rec.get("note") or {}).get("file")              # the note itself: two ids may stand for one
                if not why and file in notes:
                    why = revise.SAME_NOTE % notes[file]
                if file:
                    notes.setdefault(file, n)
                if why and rec.get("draft"):
                    why = dict(writes.say("not_saved", why), note=rec["draft"])
                yield common.write_reach_refusal() if why == "reach" else why or lines[n - 1]
            seen[digest] = n
            waiting |= aims if verb == "checkpoint" else set()
            parked = parked | aims if verb == "park" else parked - aims if verb == "wake" else parked

    @staticmethod
    def at_the_check(n, changes, why):
        """The refusal of the whole save. A refusal of the reach is about the zone they share, so it stays as it is, in its own words."""
        code = why.get("error", "") if isinstance(why, dict) else "not_saved"
        if isinstance(why, dict) and code not in ("not_saved", "not_prepared", "not_available", "use_prepare"):
            return why
        text = why["say"] if isinstance(why, dict) else why
        verb = str(changes[n - 1].get("verb") or "no verb")[:40]
        if len(changes) > 1:
            text = "Change %d of %d (%s): %s" % (n, len(changes), verb, text)
        out = common.refusal("not_saved" if code == "not_prepared" else code, text if text.endswith("Nothing was saved.") else text + " Nothing was saved.")
        out["change"] = n
        if isinstance(why, dict) and why.get("note"):           # the open draft of the note, for the next call
            out["note"] = why["note"]
        return out

    # ------------------------------------------------------------ the run

    def drive(self, rec, fd, renew):
        """Run the changes of a save in order, in a thread of the service. Whatever happens here, the save ends with what was saved."""
        try:
            for n, change in enumerate(rec["changes"], 1):
                w = self.w
                if renew is not None:
                    session = renew()
                    if session is None:
                        break
                    w = writes.Writes(session, self.w.store)
                if w.reach_now() != rec["reach"] or self.one(w, rec, n, change) != "saved":
                    break
        except Exception:
            pass                                            # settled below from the records, which say what ran
        finally:
            try:
                with self.store.locked(rec["id"]):
                    self.settle(rec, driven=False)
            except Exception:
                pass                                        # the next look settles it
            os.close(fd)

    @staticmethod
    def one(w, rec, n, change):
        """One change, by writes.py's own prepare and execute, to its end. Returns its state."""
        op = change_id(rec["id"], n)
        made = w.record(op, change["verb"], rec["zone"], change["fields"], change["hash"])
        made["save"] = rec["id"]
        with w.store.locked(op):
            if w.store.exists(op):
                return "unknown"                            # never run twice
            w.store.write(op, made)
        got = w.execute(op, save=rec["id"])
        while got.get("state") == "running":
            time.sleep(LOOK)
            got = w.look(op)
        if "error" in got:                                  # refused with nothing kept: kept here, so that the receipt says why
            with w.store.locked(op):
                fresh = w.store.read(op)
                if fresh and fresh.get("state") == "prepared":
                    lifecycle.end(w, fresh, got["say"])
        return got.get("state")

    # ------------------------------------------------------------ the answer

    def settle(self, rec, driven=None):
        """The record of a save, ended when nothing drives it any more and none of its changes still runs. The caller holds its lock."""
        if rec.get("finished"):
            return rec
        if self.store.worker_alive(rec["id"]) if driven is None else driven:
            return rec
        receipts = self.receipts(rec, NOT_RUN)
        if any(r["state"] == "running" for r in receipts):
            return rec
        rec = dict(rec, receipts=receipts, finished=time.time())
        rec.pop("changes", None)
        self.store.write(rec["id"], rec)
        return rec

    def receipts(self, rec, rest):
        """One receipt for each change: the one status gives, or that it has not run."""
        out = []
        for n, verb in enumerate(rec["verbs"], 1):
            op = change_id(rec["id"], n)
            member = self.w.store.read(op)
            if member and member.get("state") == "prepared" and rest == NOT_RUN:       # written, and never started
                with self.w.store.locked(op):
                    lifecycle.end(self.w, member, NOT_RUN)
                member = None
            if member is None or member.get("state") == "prepared" or (member.get("receipt") or {}).get("say") == NOT_RUN:
                got = {"verb": verb, "zone": rec["zone"], "state": "not_run" if rest == NOT_RUN else "waiting", "saved": False, "say": rest}
            else:
                with self.w.store.locked(op):
                    got = self.w.view(self.w.settle(self.w.store.read(op) or member))
            out.append(dict(got, change=n))
        return out

    def view(self, rec):
        receipts = rec.get("receipts") or self.receipts(rec, "Not run yet.")
        done = [r for r in receipts if r["state"] == "saved"]
        stop = next((r for r in receipts if r["state"] not in ("saved", "not_run")), None)
        whole = len(done) == len(receipts)
        if not rec.get("finished"):
            state, words = "running", "It is running. Ask for its status in a moment, with this operation id."
        elif len(receipts) == 1:
            state, words = receipts[0]["state"], receipts[0]["say"] if stop or whole else NOT_RUN + " " + ENDED
        else:
            state = "saved" if whole else "stopped" if done else stop["state"] if stop else "not_run"
            words = "All %d changes were saved." % len(receipts) if whole else self.halfway(receipts, done, stop)
        return {"operation_id": rec["name"], "zone": rec["zone"], "state": state, "saved": state == "saved", "say": words, "receipts": receipts}

    def found(self, rec):
        """The answer to a save whose id has a record. One that has ended says so, in words and in `repeated`: an assistant that used an old id
        for a new request would else read "saved" of something that was not saved now."""
        out = self.view(rec)
        if not rec.get("finished"):
            return out
        made = time.strftime("%Y-%m-%d at %H:%M", time.localtime(float(rec.get("created") or 0)))
        return dict(out, repeated=True, say="%s %s" % (out["say"], EARLIER % made))

    @staticmethod
    def halfway(receipts, done, stop):
        left = [str(r["change"]) for r in receipts if r["state"] == "not_run"]
        out = ["%d of %d changes were saved." % (len(done), len(receipts))]
        if stop:
            how = "may or may not be saved" if stop["state"] == "unknown" else "was not saved"
            out.append("Change %d (%s) %s: %s" % (stop["change"], stop["verb"], how, stop["say"]))
        elif left:
            out.append(ENDED)
        if left:
            out.append("Not run: change%s %s. To save the rest, send only those, with a new operation id." % ("" if len(left) == 1 else "s", ", ".join(left)))
        return " ".join(out)

    def status(self, operation_id):
        """The answer of a save this connection made, or None when the id is not one."""
        self.tidy()
        if not (isinstance(operation_id, str) and ID.match(operation_id)):
            return None
        key = key_of(self.w.grant, operation_id)
        if not self.store.exists(key):
            return None
        with self.store.locked(key):
            rec = self.store.read(key)
            if rec is None:
                return None
            if self.w.of_another_zone(rec):
                return writes.say(common.OTHER_ZONE, common.OTHER_ZONE_SAY)
            return self.view(self.settle(rec))

    def tidy(self):
        """Receipts go after as long as any other, and a save that a restart cut off is ended, so that its words are not kept."""
        now = time.time()
        for rec in list(self.store.all()):
            if rec.get("finished"):
                if now - float(rec["finished"]) > writes.DONE_KEEP:
                    for suffix in (".json", ".lock", ".run"):
                        try:
                            (self.store.root / (rec["id"] + suffix)).unlink()
                        except OSError:
                            pass
                continue
            age = now - float(rec.get("created") or 0)
            if age <= writes.UNKNOWN_AFTER or self.store.worker_alive(rec["id"]):
                continue
            with self.store.locked(rec["id"]):
                fresh = self.store.read(rec["id"])
                if fresh and fresh.get("grant") == self.w.grant:
                    self.settle(fresh)
                elif fresh and "changes" in fresh:          # another connection's: its next look ends it, and its words go now
                    fresh.pop("changes")
                    self.store.write(rec["id"], fresh)
