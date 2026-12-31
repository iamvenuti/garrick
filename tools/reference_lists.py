#!/usr/bin/env python3
"""Write the lists of the reference pages that the code holds, from the code (#1067).

    python3 tools/reference_lists.py --write    write each list on its page
    python3 tools/reference_lists.py --check    exit 1 when a list on a page is not what the code gives

Each list stands between two comments, and the rest of the page is written by hand. tests/test_reference.py fails while a list on
disk differs:

- the tools, on docs/commands.md: the first sentence of each file in System/tools/ that is a command;
- the checks, on docs/reference/check.md: check.py's CHECKS, in the words of finding_kinds.py;
- the actions, on docs/reference/remote-actions.md: extras/remote/manifest.json.

It imports check.py and finding_kinds.py, and runs no command.
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
MARK = "<!-- %s, written by tools/reference_lists.py from the code: run it with --write -->"
WHO = {"question": "You decide", "script": "Garrick", "assistant": "Garrick", "closed": "Listed"}


def first_sentence(path: Path) -> str:
    """The first sentence of a file's own description, without its name or an issue number."""
    text = " ".join((ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or "").split("\n\n")[0].split())
    text = re.sub(r"^%s: " % re.escape(path.name), "", text)
    text = re.sub(r" \((?:#\d+(?:, )?)+\)", "", text)
    text = re.split(r"(?<=[.])\s", text)[0].rstrip(".")
    text = re.sub(r', gathered for "[^"]+"$', "", text)               # what to say stands on the pages for people
    return text[0].upper() + text[1:]


def tools() -> str:
    lines = ["| Command | What it does |", "|---|---|"]
    for path in sorted(TOOLS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if path.name.startswith("view") or "__main__" not in text or "argparse" not in text:
            continue                                   # a part the app or another tool loads, not a command
        lines.append("| `%s` | %s |" % (path.name, first_sentence(path).replace("|", "\\|")))
    return "\n".join(lines)


def checks() -> str:
    sys.path.insert(0, str(TOOLS))
    try:
        import check
        import finding_kinds
    finally:
        sys.path.remove(str(TOOLS))
    lines = ["| Part | A finding says that a page or a file | Who settles it |", "|---|---|---|"]
    for key, title in check.CHECKS:
        row = finding_kinds.TABLE.get(key)
        if row:
            lines.append("| %s | %s | %s |" % (title, row.what.replace("|", "\\|"), WHO[row.cls]))
    return "\n".join(lines)


def actions() -> str:
    """The actions and tools a connected assistant may use, may not use yet, or may never use, one line for each kind."""
    rows = json.loads((REPO / "extras" / "remote" / "manifest.json").read_text(encoding="utf-8"))["rows"]
    kinds = (("served", "Works now"), ("owner-approval", "Refused: waits for an approval at the Mac, which does not exist yet"),
             ("at-the-mac", "Refused: done at the Mac only"), ("not-yet", "Refused: planned for a later release"),
             ("internal", "Garrick's own, never for an assistant"))
    unknown = sorted({r["disposition"] for r in rows} - {k for k, _ in kinds})
    if unknown:
        raise SystemExit("extras/remote/manifest.json has a disposition with no words here: %s" % ", ".join(unknown))
    lines = ["| From a connected assistant | Which |", "|---|---|"]
    for key, words in kinds:
        names = sorted(r["name"] for r in rows if r["disposition"] == key)
        lines.append("| %s (%d) | %s |" % (words, len(names), ", ".join("`%s`" % n for n in names)))
    return "\n".join(lines)


LISTS = {"docs/commands.md": ("the tools", tools), "docs/reference/check.md": ("the checks", checks),
         "docs/reference/remote-actions.md": ("the actions", actions)}


def put(text: str, what: str, part: str) -> str:
    start, end = MARK % what, "<!-- /%s -->" % what
    if text.count(start) != 1 or text.count(end) != 1 or text.index(end) < text.index(start):
        raise SystemExit("a page has no place for %s: put `%s` and `%s` in it, each on its own line" % (what, start, end))
    return text[:text.index(start)] + start + "\n\n" + part + "\n\n" + text[text.index(end):]


def stale() -> dict:
    """{path: the text it should have}, for each page whose list is old."""
    out = {}
    for page, (what, build) in LISTS.items():
        path = REPO / page
        text = path.read_text(encoding="utf-8")
        new = put(text, what, build())
        if new != text:
            out[path] = new
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    old = stale()
    for path, text in old.items():
        if a.write:
            path.write_text(text, encoding="utf-8")
        else:
            print("%s is out of date: run python3 tools/reference_lists.py --write" % path.relative_to(REPO).as_posix())
    return 1 if old and a.check else 0


if __name__ == "__main__":
    sys.exit(main())
