"""page_walls.py: the wall check's findings, for page_action.py: a look at one, an allowance written, and an allowance taken away.

page_action.py loads it from beside itself, as one of its PARTS, and nothing else does. `core` is that file, set before this one runs:
what stayed there is read from it as `core.<name>` when it is used, and this file never imports it. What a wall finding is, and what an
allowance is, the workspace's own System/tools/check.py decides; nothing here does.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

# core: page_action.py, set by its _load_part() before this file runs


def walls_allowed_tool(ws: Path):
    """The workspace's own System/tools/check.py, loaded afresh, or None: the one that takes an allowance away."""
    src = ws / "System" / "tools" / "check.py"
    if not src.is_file():
        return None
    try:
        with core.tools_path(ws):
            spec = importlib.util.spec_from_file_location("garrick_page_check", str(src))
            mod = importlib.util.module_from_spec(spec)
            sys.modules["garrick_page_check"] = mod
            spec.loader.exec_module(mod)
    except Exception:
        return None
    finally:
        sys.modules.pop("garrick_page_check", None)
    return mod if callable(getattr(mod, "allow_page", None)) else None


def walls_unallow(ws: Path, req: dict) -> dict:
    """Take one allowance away (allow once): check.py's own allow_page. Removing an allowance only makes the wall
    refuse more, so any caller may; writing one is `check.py allow`, typed in a terminal, and has no verb here."""
    path, fid = req.get("path"), req.get("id")
    if not isinstance(path, str) or not path or not isinstance(fid, str) or not re.fullmatch(r"[0-9a-f]{10}", fid):
        raise core.Refused("name the file and the refusal's id")
    tool = walls_allowed_tool(ws)
    if tool is None:
        raise core.Refused("this workspace has no check.py that can take an allowance away, so nothing was done")
    with core.held("page-action-walls-allow.lock", busy="another change to the allowed refusals is still running"):
        code, said = tool.allow_page(ws, path, fid, "page", remove=True)
    if code:
        raise core.Refused(said)
    return {"say": said, "written": True}


WALL_PLACE_RE = re.compile(r"(?:Zones|Wikis)/[^/\\\0]+")
WALL_FID_RE = re.compile(r"[0-9a-f]{10}")
WALL_BLOB_RE = re.compile(r"[0-9a-f]{40}")
WALL_TOKEN_RE = re.compile(r"[^\W_]+|&")
WALL_TOKENS_MAX = 200_000       # a file with more words than this is not read for its shared words
WALL_AROUND = 8                 # words of each file shown either side of the shared run
WALL_RUN_MAX = 800              # characters of the shared run shown


def walls_tool(ws: Path):
    """The workspace's own check.py for the wall question, or Refused: the one that says what the walls find now."""
    tool = walls_allowed_tool(ws)
    if tool is None or not all(callable(getattr(tool, n, None)) for n in ("allow_files", "finding_id", "finding_rule", "words", "transcript_text", "body_of", "read_text")):
        raise core.Refused("this workspace has no check.py that can look at a wall finding, so nothing was done")
    return tool


def walls_place(ws: Path, req: dict) -> str:
    place = req.get("place")
    if not isinstance(place, str) or not WALL_PLACE_RE.fullmatch(place) or not (ws / place).is_dir() or (ws / place).is_symlink():
        raise core.Refused("not a place in this workspace")
    return place


def walls_file(ws: Path, req: dict, place: Optional[str] = None) -> str:
    """The file a wall request names: from the workspace root, a regular file, not a link, and in `place` when one is given."""
    rel, full = core.finding_path(ws, req)
    if not full.is_file() or (ws / rel).is_symlink() or any(part.startswith(".") for part in rel.split("/")):
        raise core.Refused("not a file the wall check reads")
    if place is not None and not rel.startswith(place + "/"):
        raise core.Refused("that file is not in the place the queue is on")
    if place is None and not WALL_PLACE_RE.match(rel):
        raise core.Refused("not a file of a zone or a wiki")
    return rel


def walls_fid(req: dict) -> str:
    fid = req.get("id")
    if not isinstance(fid, str) or not WALL_FID_RE.fullmatch(fid):
        raise core.Refused("name the finding by its id")
    return fid


def walls_findings(tool, ws: Path, rel: str) -> tuple:
    """(the findings the wall check gives for the file now that a user may allow, the file's blob id as the check read it)."""
    try:
        got = tool.allow_files(ws, rel)
    except Exception:
        got = None
    if got is None:
        raise core.Refused("the wall check could not run on that file, so nothing is shown and nothing is taken out from here")
    return got[0], got[1]


def walls_meeting_pair(ws: Path, name: str, tool) -> list:
    """The page of the Meetings wiki that the wall check calls `name`, and its raw record, as the check's own owner list
    names them (discover() and meeting_raws() of the workspace's check.py), and nothing else. A name that two pages
    share, a page the check does not list, a missing check or more than one raw record is []: the page shows nothing
    rather than words of a file the finding did not name."""
    if tool is None or not all(callable(getattr(tool, n, None)) for n in ("discover", "meeting_raws")):
        return []
    try:
        view = tool.discover(ws)
        pages = [(p, fm) for p, fm in view.meetings.items() if p.stem == name]
        if len(pages) != 1:
            return []
        page, fm = pages[0]
        raws = sorted(set(tool.meeting_raws(view, page, fm)))
    except Exception:
        return []
    return [page] + raws if len(raws) <= 1 else []


def walls_other_files(ws: Path, message: str, tool=None) -> list:
    """The file(s) a wording finding names as the other side, from the check's text: a path, or the name of a page of
    the Meetings wiki, which is that page and its raw record as the wall check names them, and nothing else with the same
    name. Only files of this workspace, never a link."""
    m = core.WALL_OTHER_PATH_RE.search(message) or core.WALL_OTHER_FROM_RE.search(message)
    if not m:
        return []
    name, root = m.group(1), ws.resolve()
    found = []
    if "/" in name:
        found = [ws / name]
    else:
        wiki = (ws / "Wikis" / "Meetings").resolve()
        found = [p for p in walls_meeting_pair(ws, name, tool or walls_allowed_tool(ws)) if wiki in p.resolve().parents]
    out = []
    for p in found:
        try:
            ok = p.is_file() and not p.is_symlink() and root in p.resolve().parents
        except OSError:
            ok = False
        if ok and p not in out:
            out.append(p)
    return out[:8]


def walls_words(tool, text: str) -> tuple:
    toks, spans = [], []
    for m in WALL_TOKEN_RE.finditer(text):
        for w in tool.words(m.group(0)):
            toks.append(w)
            spans.append((m.start(), m.end()))
    return toks, spans


def walls_shared(tool, a: str, b: str):
    """The longest run of words the two texts share, at least the check's own length and content: (the run as
    text in a, the words before and after it in a, the same three in b), or None."""
    n, need = int(tool.SHINGLE), int(tool.MIN_CONTENT_WORDS)
    ta, sa = walls_words(tool, a)
    tb, sb = walls_words(tool, b)
    if len(ta) < n or len(tb) < n or len(ta) > WALL_TOKENS_MAX or len(tb) > WALL_TOKENS_MAX:
        return None
    index: dict = {}
    for j in range(len(tb) - n + 1):
        index.setdefault(tuple(tb[j:j + n]), []).append(j)
    best, i = None, 0
    while i <= len(ta) - n:
        hits = index.get(tuple(ta[i:i + n]))
        longest = 0
        if hits and sum(1 for t in ta[i:i + n] if tool.is_content(t)) >= need:
            for j in hits:
                k = n
                while i + k < len(ta) and j + k < len(tb) and ta[i + k] == tb[j + k]:
                    k += 1
                longest = max(longest, k)
                if best is None or k > best[2]:
                    best = (i, j, k)
        i += max(1, longest - n + 1) if longest else 1
    if best is None:
        return None

    def around(text: str, spans: list, at: int, k: int) -> dict:
        lo, hi = spans[at][0], spans[at + k - 1][1]
        before = text[spans[max(0, at - WALL_AROUND)][0]:lo]
        after = text[hi:spans[min(len(spans) - 1, at + k - 1 + WALL_AROUND)][1]]
        run = " ".join(text[lo:hi].split())
        if len(run) > WALL_RUN_MAX:
            run = run[:WALL_RUN_MAX].rsplit(" ", 1)[0] + " …"
        return {"before": (" ".join(before.split()) + " ") if before.strip() else "", "run": run,
                "after": ((" " if after.strip()[0].isalnum() else "") + " ".join(after.split())) if after.strip() else ""}
    return around(a, sa, best[0], best[2]), around(b, sb, best[1], best[2]), best[2]


def walls_look(ws: Path, req: dict) -> dict:
    """Show a wall finding to the user, read only (#548): which file it is about, and, with its id, the words both files share.
    Nothing is written. The request names the place the queue is on, the file and the finding; the other file, the
    shared run and the words around it come from running the wall check now. The texts are in the reply and nowhere else:
    the sentence this returns, which the log keeps, holds none."""
    place = walls_place(ws, req)
    fq = core.finding_queue()
    tool = walls_tool(ws)
    if not req.get("path"):
        if req.get("id"):
            raise core.Refused("name the file as well")
        try:
            every = tool.run_checks(ws, walls_only=True)
        except Exception:
            raise core.Refused("the wall check could not run, so nothing is shown and nothing is taken out from here")
        found = []
        for f in every:
            if tool.allowable(f) and f.path.startswith(place + "/") and len(found) < 200:
                sentence, why = fq.said("wall", {"path": f.path, "message": f.message})
                found.append({"path": f.path, "id": tool.finding_id(f), "rule": tool.finding_rule(f), "key": fq.later_key("wall", f.path),
                              "sentence": sentence, "why": why, "details": f.message})
        again = fq.walls_again(ws, place, tool)
        return {"say": "The wall check found %d in this place." % len(found) if found else "The wall check finds nothing to take out here now.",
                # #900: the findings of the last Nurture run that a whole check no longer finds, the only ones the app lets leave the queue unasked,
                # and the ones it still finds, so that one this look cannot name is said to stand and not to be unchecked
                "findings": found, "gone": again["gone"], "standing": again["standing"], "logged": "looked for wall findings in a place"}
    rel = walls_file(ws, req, place)
    found, blob = walls_findings(tool, ws, rel)
    if not req.get("id"):
        out = []
        for f in found:
            sentence, why = fq.said("wall", {"path": f.path, "message": f.message})
            out.append({"path": f.path, "id": tool.finding_id(f), "rule": tool.finding_rule(f), "key": fq.later_key("wall", f.path),
                        "sentence": sentence, "why": why, "details": f.message})
        return {"say": "The wall check found %d in this file." % len(out) if out else "The wall check finds nothing to take out in this file now.",
                "findings": out, "logged": "looked for wall findings in a file"}
    fid = walls_fid(req)
    hit = next((f for f in found if tool.finding_id(f) == fid), None)
    if hit is None:
        raise core.Refused("the wall check does not give that finding for this file now")
    if tool.finding_rule(hit) != "wording":
        raise core.Refused("this kind of match has no shared words to show")
    if blob is None:
        raise core.Refused("the file is not known to git yet, so it cannot be shown for a decision")
    mine = tool.read_text(ws / rel)
    others = walls_other_files(ws, hit.message, tool)
    if mine is None or not others:
        raise core.Refused("Garrick could not tell which other file this matches, so it shows nothing")
    mine = tool.body_of(tool.transcript_text(ws / rel, mine))
    best = None
    for other in others:
        text = tool.read_text(other)
        if text is None:
            continue
        got = walls_shared(tool, mine, tool.body_of(tool.transcript_text(other, text)))
        if got and (best is None or got[2] > best[0][2]):
            best = (got, other)
    if best is None:
        raise core.Refused("no run of shared words was found in the two files, so there is nothing to show")
    (here, there, _), other = best
    name = lambda p: re.sub(r"\.[A-Za-z0-9]+$", "", p.name)
    return {"say": "Showed the words the two files share.", "logged": "read both texts of a wall finding", "id": fid, "blob": blob,
            "a": dict(here, where="In “%s”" % name(ws / rel)), "b": dict(there, where="In “%s”" % name(other))}


def ledger_back_to_head(ws: Path) -> None:
    """Put System/walls-allowed.json back as the root repository's HEAD has it, in the index and on disk: what a
    ledger commit that failed leaves behind is neither staged for a later commit nor kept on disk."""
    rel = "System/walls-allowed.json"
    run = lambda *a: subprocess.run(["git", "-C", str(ws)] + list(a), capture_output=True, timeout=30)
    try:
        run("reset", "-q", "--", rel)
        if run("cat-file", "-e", "HEAD:" + rel).returncode == 0:
            run("checkout", "-q", "HEAD", "--", rel)
        else:
            (ws / rel).unlink(missing_ok=True)
    except (OSError, subprocess.SubprocessError):
        pass


def walls_allow(ws: Path, req: dict) -> dict:
    """The page's own `check.py allow` (#550): one finding in one file, against the file's blob, by `page`, committed alone.
    The page sends it after walls-look showed both texts; `blob` is the file as that look read it, and the allowance is
    refused when the file is not that now, so the user allows what they saw. Only a wording finding, the only kind whose
    texts walls-look shows. The ledger entry is check.py's allow_page; allow_may_write keeps refusing `page` for every other caller."""
    rel = walls_file(ws, req)
    fid, blob = walls_fid(req), req.get("blob")
    if not isinstance(blob, str) or not WALL_BLOB_RE.fullmatch(blob):
        raise core.Refused("name the file as it was shown")
    tool = walls_tool(ws)
    with core.held("page-action-walls-allow.lock", busy="another change to the allowed refusals is still running"):
        found, now = walls_findings(tool, ws, rel)
        hit = next((f for f in found if tool.finding_id(f) == fid), None)
        if hit is None:
            raise core.Refused("the wall check does not give that finding for this file now")
        if tool.finding_rule(hit) != "wording":
            raise core.Refused("only a match of wording is allowed from the page")
        if now != blob:
            raise core.Refused("the file has changed since you looked at it; look again before keeping it")
        code, said = tool.allow_page(ws, rel, fid, "page")
        if not code and "was not committed" in said:
            ledger_back_to_head(ws)      # a refusal leaves the ledger, on disk and in the index, as HEAD has it
            raise core.Refused(said)
    if code:
        raise core.Refused(said)
    return {"say": said, "written": True, "logged": "allowed one wording match once, from the page"}
