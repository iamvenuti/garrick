#!/usr/bin/env python3
"""zone_reads.py: Ask's read server, kept to one zone or to none, for the read tools of remote access (#1014).

    python3 zone_reads.py --workspace DIR --state DIR (--zone Z | --public)

It runs the workspace's own `System/status/ask_tools.py` and gives less of it. The index that a zone's search opens holds the records of every
open zone too, which is right for the Ask window and not for a chat that works in one zone.

    --zone Z    the records of that zone, with the library and Garrick's docs. What another zone holds is not returned, and neither takes a place
                nor changes what is found
    --public    no zone: `search` and `read` give the library and the docs by the keyword find, no index is opened, the other tools give nothing

It opens nothing that Ask does not open and it changes no rule of the walls. Standard library only; runs on the Python that macOS ships (3.9).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PUBLIC_KINDS = ("library", "docs")
KEPT_BACK = ("raw", "inbox", "archive", "archives")       # folders `browse` never names, as in browse.py
WIKI_OWN = (("index.md",), ("log.md",))                 # a wiki's own list and log: neither is a page
OWED_KINDS = ("todos", "next_actions", "both")     # what `owed` gives when it is asked for a kind (#1035); reads.py's
ROW_KINDS = ("next", "waits")               # the rows of a thread's own note; every other kind of ask_scope.actions() is a Todo line
UNTICKABLE = " [tick this one at the Mac]"  # the words given do not pick this line out alone
WIDEST = 20             # how many times the rows asked for at first a search may ask for, while another zone's rows fill the answer


def ask_of(ws: Path):
    """The workspace's own ask_tools.py, as a module, found the way file_text.py finds it."""
    sys.path.insert(0, str(Path(ws) / "System" / "status"))
    import ask_tools
    return ask_tools


def reader_of(ask):
    """Ask's Conversation, kept to one zone, or to none where `zone` is None."""

    class Kept(ask.Conversation):
        def world(self):
            if self._world is None:
                sc, lib, ctx, names = super().world()
                self._world = (sc, lib, ctx, {z: rows for z, rows in names.items() if self.own(z)})
            return self._world

        def own(self, zone) -> bool:
            return bool(self.zone) and isinstance(zone, str) and zone.casefold() == self.zone.casefold()

        def lies_here(self, d) -> bool:
            """Whether this record may be given: it is public, or it is of this zone as the file says now. A raw record lies in its owner page's zone."""
            if d.get("kind") in PUBLIC_KINDS:
                return True
            return self.own(self.world()[1].zone_of(self.ws, self.ws / (d.get("owner") or d["path"])))

        def indexed(self, words, limit, place, wiki, after, kind="all", raw=False):
            if not self.zone:
                return None, None, ""                                    # no index: the caller goes on with the keyword find
            whole = super().indexed

            def asked(many, chunks):
                rows, scope, why = whole(words, many, place, wiki, after, kind, chunks)
                if rows is None or scope is None:
                    return rows, None, scope, why
                shaped = [(r, self.shape(r, scope, self.zone, place)) for r in rows]
                return rows, [r for r, d in shaped if d is not None and self.lies_here(d)], scope, why
            many = limit
            while True:
                rows, mine, scope, why = asked(many, raw)
                if mine is None:
                    return rows, scope, why
                if len(mine) >= limit or len(rows) < many or many >= WIDEST * limit:
                    break
                many *= 4
            if rows and not mine and not raw:                            # the index gives raw records when no page fits: here, when none of this zone does
                mode = ask.recall_for(self.ws).raw_mode_of
                mine = [r for r in asked(many, True)[1] or [] if getattr(r, "raw", False) is True and mode(self.ws, str(r.path).split("/")[1]) != "never"]
            return mine[:limit], scope, why

        def found_by_keyword(self, *args):
            text = super().found_by_keyword(*args)
            head, line, rest = text.partition("\n")
            return text if self.zone else head.replace(" " + ask.INDEX_DOWN, "") + line + rest      # with no zone it is the way, not a fault

        def owed(self, a):
            """Ask's `owed`, for one kind of line when `kind` is given: Ask's own method answers, from a list that is filtered before it
            is cut, and each Todo line carries the words that tick it. With no `kind` it is Ask's answer, untouched."""
            kind = a.get("kind") or None
            if kind not in OWED_KINDS or not self.zone:
                return super().owed(a)
            sc, lib, ctx, names = self.world()
            real, left = sc.actions, [0]

            def of_kind(*args, **kw):
                found = real(*args, **kw)
                if kind != "both":
                    found = [i for i in found if (i["kind"] in ROW_KINDS) == (kind == "next_actions")]
                left[0] = max(0, len(found) - ask.MOST_OWED)         # of this zone alone, so it says nothing of another
                self.tickable(found[:ask.MOST_OWED])
                return found
            sc.actions = of_kind
            try:
                out = super().owed(a)
            finally:
                sc.actions = real
            return out + ("\n%d more not listed." % left[0] if left[0] else "")

        def tickable(self, rows):
            """Give each Todo line of `rows` the words to tick it by, and say so where they do not pick it out alone. The check is the
            change's own `session_line` (page_action.py), so what is given here is what a tick finds."""
            todo = [it for it in rows if it.get("line")]
            if not todo:
                return
            try:
                core = ask._load("garrick_owed_page", Path(self.ws) / "System" / "status" / "page_action.py")
                tl = core.todo_lines()
                kept, read = {}, tl.tasks
                tl.tasks = lambda zone_dir: kept.setdefault(zone_dir, read(zone_dir))
                core.todo_lines = lambda: tl
            except Exception:                   # with no page action there is no tick to check: the words as they are
                return
            for it in todo:
                words = ask.tidy(core.said_text(tl.parse(it["line"])["text"], 10 ** 6), 200)
                try:
                    key = core.session_line(self.ws, {"verb": "todo-done", "zone": it["zone"], "file": "Todo.md", "line": words})["key"]
                except Exception:
                    key = None
                it["text"] = words if key == tl.key(it["line"]) else words[:200 - len(UNTICKABLE)] + UNTICKABLE

        def search(self, a):
            if not self.zone and ((a.get("kind") or "all") not in PUBLIC_KINDS or a.get("place")):
                return ask.NAME_A_PLACE
            return super().search(a)

        def read(self, a):
            rid = a.get("id")
            rec = self.handed.get(rid) if isinstance(rid, str) else None
            return super().read(a) if rec is not None and self.lies_here(rec) else ask.NOT_GIVEN

        def browse(self, a):
            """One part of the names in a wiki (#1019), as JSON: the folders just below `under` and the pages in it, each with the id that `read`
            takes. A page that `read` would not give here is not in it, and is in none of its numbers. Meetings is one list, newest first."""
            sc, lib, _, _ = self.world()
            kind = a.get("kind")
            if kind not in ("meetings", "library") or (kind == "meetings" and not self.zone):
                return ask.NAME_A_PLACE
            root = self.ws / "Wikis" / ("Meetings" if kind == "meetings" else "Knowledge") / "wiki"
            under, folders, pages = tuple(a.get("under") or ()), {}, []
            for path in sc._files(lib, root):
                parts = path.relative_to(root).parts
                if path.suffix.lower() != ".md" or lib.is_instruction_name(parts[-1]) or parts in WIKI_OWN \
                        or any(p.startswith(".") or p.strip().casefold() in KEPT_BACK for p in parts):
                    continue
                if kind == "library" and (parts[:len(under)] != under or len(parts) <= len(under)):
                    continue
                d = self.describe(path.relative_to(self.ws).as_posix())
                if d is None or not self.lies_here(d):
                    continue
                if kind == "library" and len(parts) > len(under) + 1:
                    folders[parts[len(under)]] = folders.get(parts[len(under)], 0) + 1
                else:
                    pages.append(d)
            pages.sort(key=lambda d: (d["title"].casefold(), d["path"]))
            if kind == "meetings":
                pages.sort(key=lambda d: d["date"], reverse=True)               # the sort keeps the order of two pages of one day; one with no date is last
            rows = [("folder", n) for n in sorted(folders, key=str.casefold)] + [("page", d) for d in pages]
            start, most = int(a.get("offset") or 0), int(a.get("most") or 20)
            here = rows[start:start + most]
            out = {"total": len(rows), "folders": [{"name": n, "pages": folders[n]} for k, n in here if k == "folder"],
                   "pages": [{"id": self.hand(d), "date": d["date"], "title": ask.tidy(d["title"], 120)} for k, d in here if k == "page"]}
            self.save()
            return json.dumps(out)

        def call(self, name, args):
            if name == "browse":
                self.refresh()
                self._world = None
                if self.wall:
                    return ask.STOPPED, True
                self.text_seen = True
                try:
                    return self.browse(args if isinstance(args, dict) else {}), False
                except Exception as e:                                       # nothing of the fault's text, as in Ask's own
                    return "That did not work (%s)." % type(e).__name__, True
            if name == "propose":                                            # Ask's button for a change: no remote tool asks for it, and it is not given here
                return ask.NAME_A_PLACE, False
            if not self.zone and name not in ("search", "read"):
                return ask.NAME_A_PLACE, False
            return super().call(name, args)

    return Kept


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ask's read server, kept to one zone or to none.")
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--state", required=True)
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--zone")
    which.add_argument("--public", action="store_true")
    args = ap.parse_args(argv)
    if not args.public and not args.zone.strip():
        ap.error("--zone needs a name")
    ws = Path(args.workspace).expanduser().resolve()
    ask = ask_of(ws)
    ask.TOOLS = tuple(ask.TOOLS) + ("browse",)                       # in this process alone: Ask itself has no such tool
    ask.serve(reader_of(ask)(ws, Path(args.state), None if args.public else args.zone))
    return 0


if __name__ == "__main__":
    sys.exit(main())
