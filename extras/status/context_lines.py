#!/usr/bin/env python3
"""context_lines.py: the Context card's lines, as the HTML fragment `finding_queue.py` reads them back (0.98.0, P7i).

`finding_queue.lower_document` turns this fragment into the `context` document's `lines` (its `card_lines`), as it did when
`status.py` drew the card. The three functions moved here unchanged, so the lines stay the same; they are the one fragment of the old
page left, until finding_queue reads the lines as data. Reads only; writes nothing.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html
import importlib.util
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import fcntl
except ImportError:       # no file locks here: files are still renamed whole
    fcntl = None

sys.dont_write_bytecode = True


def _beside(name: str):
    """A module beside this file, loaded once for this folder. The module that loads this one may hand its own copy in first (status.py
    does, `_GIVEN`), so one load of the extra shares one copy of each reader and of what it keeps."""
    given = globals().get("_GIVEN") or {}
    if name in given:
        return given[name]
    here = Path(__file__).resolve().parent
    key = "garrick_beside_%s_%s" % (name, hashlib.sha1(str(here).encode("utf-8")).hexdigest()[:12])
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, str(here / (name + ".py")))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    return mod


def _take(mod) -> None:
    """Every name of `mod` as a name of this module, so the code moved here from status.py reads as it did there."""
    globals().update({k: v for k, v in vars(mod).items() if not k.startswith("__") and k not in ("_beside", "_take", "_GIVEN")})


if not globals().get("_INCLUDED"):        # status.py runs this file in its own namespace, where these names already are
    _take(_beside("status_reads"))


def request_button(label: str, phrase: str, folder: Path, cls: str = "act") -> str:
    """A button named for a request (#234), as the page drew it: the app opens the assistant at `folder` with the request typed in."""
    return ('<button class="%s" type="button" data-request="%s" data-folder="%s" title="%s">%s</button>'
            % (cls, E(phrase), E(str(folder)), E("Hand “%s” to your assistant" % phrase), E(label)))


def debt_line(history: List[Tuple[dt.date, dict]]) -> str:
    """The one line of the context debt on the Context card (#541, #542): the figure of the latest Nurture record against its
    threshold, red when over it, and when that run was. Nothing before the first record, which would only be guessing a figure."""
    if not history:
        return ""
    day, debt = history[-1]
    total, threshold = debt["total"], debt.get("threshold", 40)
    over = total > threshold
    return '<p class="hint ndebt"><span%s>%s</span> · Last nurture %s</p>' % (
        ' class="over"' if over else "", E("Context debt %s, %s %s" % (debt_points(total), "over" if over else "under" if total < threshold else "at",
                                                                       debt_points(threshold))), E(day.strftime("%a %d %b")))


def nurture_lines(ws: Path, history: List[Tuple[dt.date, dict]], said: Callable[[str], Tuple[str, str]]) -> str:
    """Without a findings queue: a line for each place the last Nurture record says needs the user, handing Nurture's
    request to the assistant. Names of places and counts only."""
    if not history:
        return ""
    out = ""
    for n in needing_you((nurture_outcome(ws, history[-1][0]) or {}).get("scopes") or {}):
        name, phrase = said(n["scope"])
        button = request_button("Nurture", phrase, ws, "act dask") if phrase else ""
        out += '<div class="need"><span class="nsay">%s: %s</span>%s</div>' % (E(name[:1].upper() + name[1:]), E(need_said(n)), button)
    return out


def need_lines(ws: Path, history: List[Tuple[dt.date, dict]], said: Callable[[str], Tuple[str, str]],
               queues: Optional[Dict[str, List[dict]]] = None, qdata: Optional[dict] = None, failed: bool = False,
               clean: bool = False) -> str:
    """The Context card's lines (#542): one for each zone or wiki that holds something, such as *Work: 6 questions · 4 answers
    about 10 minutes*, with *Go through them*, which opens that place's queue (#535). A place with nothing has no line, and an
    answer waiting to be worked in is no line: closing the queue and the nightly run work it in (#550). Under the title, how many places need the user and
    nothing more, since two places' counts and minutes are never added; with no line at all, *Nothing needs you.*, said only
    once a Nurture record exists, which would otherwise be guessing. Each count is of one place's queue: its questions,
    verdicts, decisions and findings together. Without a queue (a page built without one) a line hands Nurture's request to
    the assistant. Names of places, counts, minutes only: no path, project or finding text of any zone. Before the first Nurture
    record, `clean` (the quick check ran and lists nothing) lets the card say *Nothing needs you yet.* instead of showing a title alone (#711)."""
    if queues is None:
        if not history:
            return ""
        return nurture_lines(ws, history, said) or '<p class="hint nonee">Nothing needs you.</p>'
    places = sorted({sc for sc, qs in queues.items() if qs}, key=scope_order)
    out = ""
    for scope in places:
        qs = queues.get(scope) or []
        walls = sum(1 for q in qs if q["id"] == "wall")
        said_ = [counted(len(qs), "question"), "about %s" % counted(minutes_for(walls, len(qs) - walls), "minute")]
        buttons = '<button class="act primary" type="button" data-qopen="%s">Go through them</button>' % E(scope)
        out += ('<div class="need" data-scope="%s" data-n="%d"><span class="nsay"><b>%s</b>: %s</span><span class="nbtn">%s</span></div>'
                % (E(scope), len(qs), E(scope_title(scope, said)), E(" · ".join(said_)), buttons))
    if failed:              # the findings read failed: the wiki's own questions above, Nurture's lines for the rest, never "Nothing needs you."
        out += nurture_lines(ws, history, said)
    if not out:
        if history and not failed:
            return '<p class="hint nonee" id="nsum">Nothing needs you.</p>'
        return '<p class="hint nonee" id="nsum">Nothing needs you yet.</p>' if clean and not history and not failed else ""
    zones = ('<label class="nzone">Zone <select id="nzone" aria-label="Zone"><option value="*">All</option>%s</select></label>'
             % "".join('<option value="%s">%s</option>' % (E(sc), E(scope_title(sc, said))) for sc in places) if len(places) > 1 else "")
    return ('<div class="nhead"><p class="hint nsum" id="nsum" data-some="1">%s need%s you.</p>%s</div>%s'
            % (E(counted(len(places), "place")), "s" if len(places) == 1 else "", zones, out))
