"""reads.py: the five read tools, over Ask's own readers.

`places`, `thread_state`, `search`, `read` and `owed` add no reader of their own. Each call runs Ask's read server
(`System/status/ask_tools.py` of the workspace) as a child process of its own, as the Ask window starts it, with the
grant's reach as the scope. It is a child, not an import, because ask.py loads page_action.py when it is imported,
and the service never holds that module (the writes run as processes of their own, too):

* A chat reads in the one zone it works in, walled or open (#1014). A connection that only reads has several: each is asked by
  itself, for its own records alone, and the answers are joined. The read server runs under `zone_reads.py`, which keeps it to one zone.
* A chat that has named no zone yet reads the library and Garrick's docs, from a read server that opens nothing else
  (`--public`). `places` asks it which zone. Everything else it asks for gets that same question.
* A zone, project, thread or record id in a request is checked against the Session first, and the check fails
  closed. A zone that the connection does not hold gets `new_context_required`, as a name that is no zone does. A project, thread or id
  outside the reach gets the words Ask uses for a place that is not there, and nothing about it changes any count.
* `note-read` and Ask's `propose` are not here.
* Each answer carries a handle that the Session mints, and each request that carries one is checked.

Ask's limits stay Ask's: the length of a record part, of a snippet and of the Todo list. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from . import common, true_name

sys.dont_write_bytecode = True

KNOWLEDGE, DOCS = "Knowledge", "docs"
NOT_ZONES = (KNOWLEDGE, DOCS)
MOST_SEARCH, MOST_OWED = 50, 40
OWED_KINDS = ("todos", "next_actions", "both")      # ask_tools.py's
BAD_KIND = "`kind` is one of: todos, next_actions, both. Nothing was looked up."
NONE_OF = {"todos": "No to-do lines.", "next_actions": "No next actions.", "both": "No to-do lines and no next actions."}
NONE_WAITED = {"todos": "No to-do line is waited on.", "next_actions": "No thread waits on anyone.", "both": "Nothing is waited on."}
_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()
# The words of Ask's read server, which a test holds to extras/status/ask_tools.py.
STOPPED = "This conversation has been stopped. Do not answer. Reply with the single word: stopped."
NO_PROJECTS = "No projects."
INDEX_DOWN = "The search index was not available, so this is a plain keyword find."
WRITE_ONLY = "This connection may write in %s but not read it, so nothing in it is listed."
IN_ZONE = "This chat works in %s."
MAY_CHANGE = " It may change to %s, one zone at a time, only when the owner asks: call places with the zone's name."
PUBLIC = "/public/"                      # in place of a zone: the library and Garrick's docs alone. A slash is in no folder's name, so no zone is called this
ZONE_READS = Path(__file__).resolve().parent / "zone_reads.py"
LIMIT = 10
CALL_TIMEOUT = 120
ENV_KEPT = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "GARRICK_JOBS_DIR")


def read_server(workspace) -> Path:
    path = Path(workspace) / "System" / "status" / "ask_tools.py"
    if not path.is_file():
        raise FileNotFoundError("the workspace has no Ask read server")
    return path


def python_for_tools() -> str:
    """The Python the Ask window runs the read server with: the one macOS ships, else this one."""
    return "/usr/bin/python3" if os.access("/usr/bin/python3", os.X_OK) else sys.executable


_TAG = re.compile(r"<(?=/?\w)")


def inert(text: str) -> str:
    """A name out of the workspace, unable to open or close a tag of the message."""
    return _TAG.sub("&lt;", text)


def _lock_for(folder: Path) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(str(folder), threading.Lock())


def zone_tag(zone: str) -> str:
    """The name of a zone in an id and in a folder: 12 hex characters, so that two zones never share one."""
    return common.short(zone)


class Reads:
    """The read tools for one call: a Session and the folder the service keeps Ask's per-zone state in."""

    def __init__(self, session, state=None):
        self.session = session
        self.ws = Path(session.workspace)
        self.state = Path(state) if state else common.state_root()
        self.script = read_server(self.ws)
        self._names = None
        self.clear_old_reaches()

    # ------------------------------------------------------------ the reach

    def reach_zones(self) -> list:
        """The zones of the grant's reach that exist in the workspace, sorted. Zones the grant lists and the workspace lacks are dropped."""
        known = self.all_zones()
        zones = sorted(z for z in known if z not in NOT_ZONES and self.session.zone_allowed(z, False))
        if len({zone_tag(z) for z in zones}) != len(zones):
            raise RuntimeError("two zones of the reach have one tag")      # fails closed: nothing is answered
        return zones

    def scopes(self) -> list:
        """What a search or an id is asked of: the zones this chat reads, or, where it reads none, the library and the docs alone."""
        return self.reach_zones() or ([PUBLIC] if self.session.readable & set(NOT_ZONES) else [])

    def reach_name(self) -> str:
        """A name that changes when the owner changes the grant's reach, and is the same in every chat of the connection, whichever zone the
        chat works in (#908): a call of one chat must never clear the ids of another."""
        whole = self.session.ids_id()
        if whole:
            return whole
        body = [sorted(self.session.classes), sorted(z.casefold() for z in self.session.readable),
                sorted(z.casefold() for z in self.session.writable)]
        return common.short(json.dumps(body))

    def grant_folder(self) -> Path:
        return common.private_dir(common.private_dir(self.state / "reads") / common.short(self.session.grant_id))

    def clear_old_reaches(self) -> None:
        """The ids Ask handed out under an earlier reach go with it: only the folder of the present reach is kept, with a folder in it for each
        zone. A chat reads only the folders of the zones it reaches."""
        here = self.reach_name()
        for child in self.grant_folder().iterdir():
            if child.name != here:
                shutil.rmtree(str(child), ignore_errors=True)

    def folder(self, zone: str) -> Path:
        """The state of one grant, one reach and one zone: out.json holds the ids Ask handed out to this grant for this zone."""
        return common.private_dir(common.private_dir(self.grant_folder() / self.reach_name()) / zone_tag(zone))

    def all_zones(self) -> list:
        """Every zone the workspace has, by name. Zone names are not secret."""
        if self._names is None:
            zones = [p.name for p in sorted((self.ws / "Zones").iterdir()) if p.is_dir() and not p.name.startswith(".")] \
                if (self.ws / "Zones").is_dir() else []
            self._names = zones
        return self._names

    def zone_named(self, text):
        """The canonical zone a word names, or None. Compared as Ask compares, ignoring case and spacing."""
        want = common.clean_zone_name(text).casefold()
        return next((z for z in self.all_zones() if z.casefold() == want), None)

    def conv_call(self, zone: str, name: str, args: dict):
        """One Ask tool in one zone's read server: (the text, whether Ask called it a failure). The server is a child
        of its own for this call, started on the grant's state for that zone, so that an id it handed out earlier can
        be read now. A server that Ask latched is cleared, and the call answers as nothing found: one odd record never
        shuts a zone for the grant."""
        folder = self.folder(zone)
        lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": args}}]
        env = {k: os.environ[k] for k in ENV_KEPT if k in os.environ}
        with _lock_for(folder):
            try:
                done = subprocess.run([python_for_tools(), "-B", str(ZONE_READS), "--workspace", str(self.ws),
                                       "--state", str(folder)] + (["--public"] if zone == PUBLIC else ["--zone", zone]),
                                      input="\n".join(json.dumps(m) for m in lines) + "\n", capture_output=True, text=True,
                                      timeout=CALL_TIMEOUT, cwd=str(folder), env=env)
                got = {}
                for line in done.stdout.splitlines():
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(msg, dict) and msg.get("id") == 2:
                        got = msg
                result = got.get("result") or {}
                text = str((result.get("content") or [{}])[0].get("text") or "")
                text = common.NOT_GIVEN if text == common.ASK_NOT_GIVEN else text         # the chats of one connection in one zone share its ids
                bad = bool(result.get("isError")) or "error" in got
            except (OSError, subprocess.SubprocessError, ValueError, IndexError, AttributeError):
                return "That did not work.", True
            if not text:
                return "That did not work.", True
            if text == STOPPED:
                shutil.rmtree(str(folder), ignore_errors=True)
                return "Nothing was found.", False
            return text, bad

    def handed(self, id):
        """(the zone, the path from the workspace) of a record whose id this connection was given, in a zone it reaches now, else (None, "")."""
        tag, _, rid = str(id or "").partition("~")
        zone = next((z for z in self.reach_zones() if zone_tag(z) == tag), None)
        if zone is None or not rid:
            return None, ""
        try:
            row = json.loads((self.folder(zone) / "out.json").read_text(encoding="utf-8"))["handed"][rid]
            path = "" if row.get("raw") else row["path"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None, ""
        return (zone, path) if isinstance(path, str) and path else (None, "")

    def is_raw(self, id) -> bool:
        """Whether an id is that of a raw record which this connection may read now. It is read to find out, so an id that would not be
        answered says nothing here either."""
        tag, _, rid = str(id or "").partition("~")
        zone = next((z for z in self.reach_zones() if zone_tag(z) == tag), None)
        try:
            row = json.loads((self.folder(zone) / "out.json").read_text(encoding="utf-8"))["handed"][rid] if zone and rid else {}
        except (OSError, ValueError, KeyError, TypeError):
            return False
        if not isinstance(row, dict) or not row.get("raw"):
            return False
        text, bad = self.conv_call(zone, "read", {"id": rid})
        return not bad and text.startswith("[" + rid + "]")

    def hand(self, zone, path) -> str:
        """An id for a note this connection has just copied, in a zone it reads, or "". It is put among the ids that Ask's read server handed out
        for this grant and zone, in that server's own form, so `read` checks the path again as it does for every id."""
        if zone not in self.reach_zones() or not path.startswith("Zones/%s/" % zone) or revise.facts(self.ws, zone, path.split("/", 2)[2])["why"]:
            return ""
        file = self.folder(zone) / "out.json"
        with _lock_for(self.folder(zone)):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                data["count"] = int(data["count"]) + 1
                rid = "r%d-%s" % (data["count"], data["nonce"])
                data["handed"][rid] = {"path": path, "title": Path(path).stem, "date": "", "imported": "", "rid": "", "scope": "", "kind": "threads",
                                       "zone": zone, "raw": "", "owner": "", "zones": [zone]}
                tmp = file.with_name("out.json.tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                os.replace(str(tmp), str(file))
            except (OSError, ValueError, KeyError, TypeError):
                return ""                                    # no id was ever given in this zone, or the file is not in the form it had
        return "%s~%s" % (zone_tag(zone), rid) if re.fullmatch(r"r\d+-[0-9a-f]+", rid) else ""

    # ------------------------------------------------------------ places named in a request

    def projects(self, zone: str) -> list:
        """[(project, [threads])] of one zone, read from Ask's own `places` answer for that zone."""
        text, bad = self.conv_call(zone, "places", {"zone": zone})
        out = []
        for line in text.splitlines():
            m = re.match(r"^- (.+) \[([^\]]*)\](?: threads: (.*))?$", line)
            if not m:
                continue
            threads = []
            for t in (m.group(3) or "").split("; "):
                t = re.sub(r" \((?:parked|done|[a-z-]+)\)$", "", t.strip())
                if t:
                    threads.append(t)
            out.append((m.group(1), threads))
        return out

    def find_place(self, place):
        """(zone, the full name of the place, "") for the one place in the reach that a name stands for, else
        (None, None, a refusal dict, or the words for a place that is not there). A zone this connection does not hold gets the
        words of a name that is no zone. A project or a thread outside the reach is a place that is not
        there, whatever the zone: only the zones of the reach are ever asked."""
        bits = [b.strip() for b in str(place or "").split("/") if b.strip()]
        if not bits:
            return None, None, common.said("Name a zone, a project or a thread, such as Work, Acme Review or Acme Review/Pricing.")
        if len(bits) > 3:
            return None, None, common.said(common.NOT_THERE)
        low = lambda t: true_name.fold(" ".join(str(t).split()))         # an accent has two forms, and a chat may send the other one (#1029)
        first = self.zone_named(bits[0])
        if common.nowhere(self.session):
            return None, None, common.choose_zone_refusal(self.session)
        if first is not None and common.elsewhere(self.session, first):
            return None, None, common.change_zone_refusal()
        if first not in self.session.names():                        # a zone it does not hold is a name like any other: nothing tells that it is there
            first = None
        if first is None and len(bits) == 3:
            if any(low(p) == low(bits[0]) for z in self.reach_zones() for p, _ in self.projects(z)):
                return None, None, common.said(common.NOT_THERE)                 # a project of this chat and one part too many, not a zone
            return None, None, common.reach_refusal(self.session, bits[0])
        if first is not None and not self.session.zone_allowed(first, False):
            return None, None, common.refusal(common.NEW_REACH, WRITE_ONLY % first)
        found = set()
        for z in self.reach_zones():
            rows = self.projects(z)
            if len(bits) == 3:
                if low(bits[0]) == low(z):
                    found |= {(z, p, t) for p, ts in rows if low(p) == low(bits[1]) for t in ts if low(t) == low(bits[2])}
            elif len(bits) == 2:
                if low(bits[0]) == low(z):
                    found |= {(z, p, None) for p, _ in rows if low(p) == low(bits[1])}
                found |= {(z, p, t) for p, ts in rows if low(p) == low(bits[0]) for t in ts if low(t) == low(bits[1])}
            else:
                if low(bits[0]) == low(z):
                    found.add((z, None, None))
                for p, ts in rows:
                    if low(p) == low(bits[0]):
                        found.add((z, p, None))
                    found |= {(z, p, t) for t in ts if low(t) == low(bits[0])}
        if not found:
            return None, None, common.said(common.NOT_THERE)
        found = sorted(found, key=lambda f: tuple(str(x) for x in f))
        if len(found) > 1:
            return None, None, common.said("More than one place has that name: %s. Say it as Zone/Project/Thread." % "; ".join(
                "/".join(x for x in f if x) for f in found[:6]))
        zone, project, thread = found[0]
        return zone, "/".join(x for x in (zone, project, thread) if x), ""

    # ------------------------------------------------------------ the five

    def places(self, zone=None):
        """The zone this chat works in, first, then its projects and threads. A chat with no zone gets the question which one, as an answer: its
        handle is good for asking again with the zone's name. A connection that only reads lists all of its zones, or the one it names."""
        if zone:
            z = self.zone_named(zone)
            if z not in self.session.names():
                return common.reach_refusal(self.session, zone)
            if z not in NOT_ZONES and z == self.session.zone and self.session.zone_allowed(z, True) and not self.session.zone_allowed(z, False):
                return {"text": self.zone_note() + "\n\n" + WRITE_ONLY % z}
            if z in NOT_ZONES or not self.session.zone_allowed(z, False):
                return common.reach_refusal(self.session, zone)
            zones = [z]
        elif common.nowhere(self.session):
            return {"text": common.ask_zone(self.session)}
        else:
            zones = self.reach_zones()
            if not zones:
                return {"text": self.zone_note() + "\n\n" + WRITE_ONLY % self.session.zone if self.session.zone else common.NO_ZONES_SAY}
        parts = []
        for z in zones:
            text, _ = self.conv_call(z, "places", {"zone": z})
            if text and text != NO_PROJECTS:
                parts.append(text)
        note = self.zone_note()
        return {"text": (note + "\n\n" if note else "") + ("\n".join(parts) or NO_PROJECTS)}

    def zone_note(self) -> str:
        """Which zone this chat works in and which others it may change to (#908, #1014). It names zones the connection holds and says nothing of
        what is in them. "" for a connection that only reads, whose chats work in no one zone."""
        if self.session.kind == "reader":
            return ""
        others = [n for n in self.session.names() if n != self.session.zone]
        return IN_ZONE % self.session.zone + (MAY_CHANGE % common.spoken(others) if others else "")

    def thread_state(self, place, offset=None):
        zone, full, why = self.find_place(place)
        if zone is None:
            return why
        args = {"place": full}
        if offset is not None:
            args["offset"] = offset
        text, bad = self.conv_call(zone, "thread_state", args)
        got = self.answer(zone, text, bad)
        return got if isinstance(got, common.Refused) else common.seen(got, zone)

    def kinds(self, kind):
        """The kinds a search may take, by what the grant may read: Knowledge and Garrick's docs only when the reach holds them."""
        every = ["meetings", "threads"] + (["library"] if KNOWLEDGE in self.session.readable else []) \
            + (["docs"] if DOCS in self.session.readable else [])
        if kind in (None, "", "all"):
            return None if len(every) == 4 else every
        if kind == "library" and KNOWLEDGE not in self.session.readable:
            return []
        if kind == "docs" and DOCS not in self.session.readable:
            return []
        return [kind]

    def search(self, words, place=None, kind="all", order=None, limit=None, after=None, raw=None):
        args = {"words": words}
        for k, v in (("kind", kind), ("order", order), ("limit", limit), ("after", after), ("raw", raw)):
            if v not in (None, ""):
                args[k] = v
        if common.nowhere(self.session) and (place or kind in ("meetings", "threads")):
            return common.choose_zone_refusal(self.session)
        zones = self.scopes()
        if place:
            zone, full, why = self.find_place(place)
            if zone is None:
                return why
            zones, args["place"] = [zone], full
        want = self.kinds(args.get("kind"))
        only = self.only_public() if zones == [PUBLIC] else ""
        if want == []:
            return {"text": only + "0 records returned."}
        try:
            most = max(1, min(MOST_SEARCH, int(limit or LIMIT)))
        except (TypeError, ValueError):
            most = LIMIT
        blocks, notes, seen = [], [], set()
        for z in zones:
            for k in ([None] if want is None else want) if z != PUBLIC else self.public_kinds(want):
                a = dict(args)
                if k is not None:
                    a["kind"] = k
                text, bad = self.conv_call(z, "search", a)
                if not re.match(r"\d+ records? returned", text):
                    notes.append(text)                  # a refusal of Ask's own words: say it once
                    continue
                if INDEX_DOWN in text:
                    notes.append(INDEX_DOWN)
                for block in self.blocks(text):
                    key = re.sub(r"^\[[^\]]*\]\s*", "", block[0])
                    if key not in seen:
                        seen.add(key)
                        blocks.append((z, block))
        picked = self.interleave(blocks)[:most]
        head = "%d record%s returned." % (len(picked), "" if len(picked) == 1 else "s")
        if len(picked) == most:
            head += " There may be more: ask for a larger limit, or narrow the words."
        if not picked and notes:
            return common.said(notes[0])
        lines = []
        heads = [self.tag_ids(z, block[0]) for z, block in picked]
        paths = [self.handed(m.group(1))[1] if m else "" for m in (re.match(r"\[([^\]]*)\]", h) for h in heads)]
        for (z, block), head_line, said in zip(picked, heads, revise.linked(self.ws, paths)):
            lines += [head_line] + block[1:] + (["    " + said] if said else [])
        extra = " " + INDEX_DOWN if INDEX_DOWN in notes else ""
        return common.seen_in({"text": only + head + extra + ("\n" + "\n".join(lines) if lines else "")}, [(z if z != PUBLIC else KNOWLEDGE, "") for z in zones])

    def only_public(self) -> str:
        """The line that opens a search which looked in no zone: what it left out, and what to do about it (#1014)."""
        if self.session.zone:
            return WRITE_ONLY % self.session.zone + " This looked in the library and Garrick's docs only.\n"
        return "This chat has no zone yet, so this looked in the library and Garrick's docs only. %s\n" % common.ask_zone(self.session)

    @staticmethod
    def public_kinds(want) -> list:
        """The kinds of a search that has no zone to look in: the library and the docs, or the one of them that was asked for."""
        return [k for k in ("library", "docs") if want is None or k in want]

    def read(self, id, offset=None):
        tag, _, rid = str(id or "").partition("~")
        public = [PUBLIC] if self.session.readable & set(NOT_ZONES) else []          # what a chat read before it chose a zone, it may read on
        zone = next((z for z in self.reach_zones() + public if zone_tag(z) == tag), None)
        if zone is None or not rid:
            return common.said(common.NOT_GIVEN)
        args = {"id": rid}
        if offset is not None:
            args["offset"] = offset
        path = self.handed(id)[1]
        before = revise.text_id(self.session, zone, path) if path else ""
        text, bad = self.conv_call(zone, "read", args)
        got = self.answer(zone, text, bad)
        if isinstance(got, common.Refused):
            return got
        if before and before == revise.text_id(self.session, zone, path):         # the text did not change while it was read
            got["text_id"] = before
        said = revise.linked(self.ws, [path])[0] if path else ""
        if said:
            first, _, rest = got["text"].partition("\n")
            got["text"] = "%s\n    %s\n%s" % (first, said, rest)
        return common.seen(got, zone if zone != PUBLIC else KNOWLEDGE, id)

    def owed(self, period=None, party=None, waiting=None, kind=None):
        if common.nowhere(self.session):
            return common.choose_zone_refusal(self.session)
        kind = kind or None
        if kind is not None and kind not in OWED_KINDS:
            return common.refusal("bad_kind", BAD_KIND)
        args = {}
        if kind:
            args["kind"] = kind
        if period:
            args["period"] = period
        if party:
            args["party"] = party
        if waiting:
            args["waiting"] = True
        kind = kind or ("both" if waiting else "todos")          # no kind is the to-dos (#1082)
        lines, total, words, more = [], 0, None, 0
        for z in self.reach_zones():
            text, bad = self.conv_call(z, "owed", args)
            m = re.match(r"(\d+) items?\.", text)
            if not m:
                words = words or text
                continue
            total += int(m.group(1))
            got = text.splitlines()[1:]
            cut = re.fullmatch(r"(\d+) more not listed\.", got[-1]) if kind and got else None
            if cut:
                more += int(cut.group(1))
                got = got[:-1]
            lines += [self.tag_ids(z, ln) for ln in got]
        if total == 0 and words:
            return common.said(words)
        if kind:
            more += sum(1 for ln in lines[MOST_OWED:] if ln.startswith("["))
        lines = lines[:MOST_OWED]
        head = "%d item%s." % (len(lines), "" if len(lines) == 1 else "s")
        if kind and not lines:
            head = (NONE_WAITED if waiting else NONE_OF)[kind]
        tail = "\n%d more not listed." % more if more else ""
        return common.seen_in({"text": head + ("\n" + "\n".join(lines) if lines else "") + tail},
                              [(z, "") for z in self.reach_zones()])

    # ------------------------------------------------------------ small helpers

    def answer(self, zone, text, bad):
        """An answer of Ask's server: the text with its ids tagged, and a refusal where Ask called it a failure or said an id was
        never given (#738)."""
        shown = {"text": self.tag_ids(zone, text)}
        return common.Refused(shown) if bad or text == common.NOT_GIVEN else shown

    @staticmethod
    def blocks(text: str) -> list:
        """The records of an Ask answer: each a head line and its indented lines."""
        out = []
        for line in text.splitlines()[1:]:
            if line.startswith("["):
                out.append([line])
            elif out and line.startswith("    "):
                out[-1].append(line)
        return out

    @staticmethod
    def interleave(blocks: list) -> list:
        """One record from each zone in turn, so that no zone's ranking crowds out another's."""
        groups: dict = {}
        for z, b in blocks:
            groups.setdefault(z, []).append((z, b))
        out = []
        while any(groups.values()):
            for z in sorted(groups):
                if groups[z]:
                    out.append(groups[z].pop(0))
        return out

    @staticmethod
    def tag_ids(zone: str, text: str) -> str:
        """An Ask id `[r3-ab12]` as `[<zone tag>~r3-ab12]`, so that read() knows which zone's conversation handed it out."""
        return re.sub(r"(?m)^\[(r\d+-[0-9a-f]+)\]", lambda m: "[%s~%s]" % (zone_tag(zone), m.group(1)), text)


from . import revise  # noqa: E402  (it reads what these tools handed out, so it loads after them)
