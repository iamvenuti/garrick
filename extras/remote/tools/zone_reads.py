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
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PUBLIC_KINDS = ("library", "docs")
WIDEST = 20             # how many times the rows asked for at first a search may ask for, while another zone's rows fill the answer


def ask_of(ws: Path):
    """The workspace's own ask_tools.py, as a module."""
    path = Path(ws) / "System" / "status" / "ask_tools.py"
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location("ask_tools", str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ask_tools"] = mod
    spec.loader.exec_module(mod)
    return mod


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

        def search(self, a):
            if not self.zone and ((a.get("kind") or "all") not in PUBLIC_KINDS or a.get("place")):
                return ask.NAME_A_PLACE
            return super().search(a)

        def read(self, a):
            rid = a.get("id")
            rec = self.handed.get(rid) if isinstance(rid, str) else None
            return super().read(a) if rec is not None and self.lies_here(rec) else ask.NOT_GIVEN

        def call(self, name, args):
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
    ask.serve(reader_of(ask)(ws, Path(args.state), None if args.public else args.zone))
    return 0


if __name__ == "__main__":
    sys.exit(main())
