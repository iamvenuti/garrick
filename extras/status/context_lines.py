#!/usr/bin/env python3
"""context_lines.py: the Context card's debt line, as plain text, for `finding_queue.lower_document`, which puts it in the `context`
document's `lines` (0.98.0, P7i). Reads only; writes nothing.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import sys
from pathlib import Path
from typing import List, Tuple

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


def debt_said(history: List[Tuple[dt.date, dict]]) -> str:
    """The one line of the context debt on the Context card (#541, #542): the figure of the latest Nurture record against its
    threshold, and when that run was. Nothing before the first record, which would only be guessing a figure."""
    if not history:
        return ""
    day, debt = history[-1]
    total, threshold = debt["total"], debt.get("threshold", 40)
    return "Context debt %s, %s %s \u00b7 Last nurture %s" % (debt_points(total), "over" if total > threshold else "under" if total < threshold else "at",
                                                          debt_points(threshold), day.strftime("%a %d %b"))
