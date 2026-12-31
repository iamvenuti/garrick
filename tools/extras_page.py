#!/usr/bin/env python3
"""Write the generated parts of the extras' pages from their manifests (#872, #1066).

    python3 tools/extras_page.py            print the table of docs/extras/index.md
    python3 tools/extras_page.py --write    write the table, and on each extra's own page what it needs, costs and sends
    python3 tools/extras_page.py --check    exit 1 when a page on disk is not what the manifests give

Each part stands between two comments, and the rest of the page is written by hand: change a manifest, extras/<name>/extra.json,
then run --write. tests/test_extra_manifest.py fails while a page on disk differs. Where a manifest points at a notice, the page
names the notice and never copies it.
"""

import argparse
import importlib.util
import posixpath
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "docs" / "extras" / "index.md"
MARK = "<!-- %s, written by tools/extras_page.py from extras/*/extra.json: change the manifest, then run it with --write -->"
LOADER = REPO / "template" / "System" / "tools" / "extra_manifest.py"


def loader():
    spec = importlib.util.spec_from_file_location("extra_manifest_for_page", LOADER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def link(page: str, text: str) -> str:
    """A link from docs/extras/ to a manifest's page, relative from there: a page under docs/, or one under extras/."""
    path, _, anchor = page.partition("#")
    target = posixpath.relpath(path, "docs/extras")
    return "[%s](%s%s)" % (text, target, "#" + anchor if anchor else "")


def inline(text: str) -> str:
    """A title or a name inside a sentence: "The Garrick App" reads "the Garrick App" there."""
    first, _, rest = text.partition(" ")
    return first.lower() + " " + rest if first in ("The", "An", "A") and rest else text


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def routes(m: dict) -> list:
    """Each route out of the Mac, in words: where it goes, then what goes, or the notice that says it."""
    out = []
    for r in m["leaves_machine"].get("routes") or []:
        if "notice" in r:
            names = " and ".join("`%s`" % p.replace("#", "`, its `") for p in r["notice"])
            out.append("To %s: what its notice says, in %s" % (r["to"], names))
        else:
            what = r["what"].rstrip(".")
            out.append("To %s: %s" % (r["to"], what[0].lower() + what[1:]))
    return out or ["Nothing"]


def read() -> tuple:
    """(the manifests by name, their names in the order to set them up)."""
    em = loader()
    manifests = {}
    for name, (path, m, wrong) in em.repo_manifests(REPO).items():
        if wrong:
            raise SystemExit("%s: %s" % (path, "; ".join(wrong)))
        manifests[name] = m
    return manifests, em.ordered(manifests)


def table(manifests: dict, order: list) -> str:
    """What each extra does, as a list, then the table of the facts: six columns are too narrow to read on GitHub."""
    lines = ["- %s: %s" % (link(manifests[name]["page"], manifests[name]["title"]), manifests[name]["summary"]) for name in order]
    lines += ["", "| Extra | Needs | Setup | Cost | What leaves this Mac |", "|---|---|---|---|---|"]
    for name in order:
        m = manifests[name]
        needs = [inline(manifests[e]["title"]) for e in m["requires"]["extras"]] + [inline(t["name"]) for t in m["requires"]["tools"]]
        lines.append("| " + " | ".join([link(m["page"], cell(m["title"])), cell(", ".join(needs) or "Nothing"),
                                        cell(m["setup_time"]), cell(m["cost"]), cell("; ".join(routes(m)))]) + " |")
    return "\n".join(lines)


def facts(manifests: dict, name: str) -> str:
    """What one extra needs, costs, keeps and sends, as a list for its own page."""
    m, lines = manifests[name], []
    for e in m["requires"]["extras"]:
        lines.append("- **Needs** %s first." % inline(manifests[e]["title"]))
    for t in m["requires"]["tools"]:
        lines.append("- **Needs** %s: %s." % (inline(t["name"]), t["why"].rstrip(".")))
    lines.append("- **Setup:** %s." % m["setup_time"].rstrip("."))
    lines.append("- **Cost:** %s." % m["cost"].rstrip("."))
    for s in m["secrets"]:
        lines.append("- **Secret:** %s, kept in %s." % (s["name"], s["kept"].rstrip(".")))
    for r in routes(m):
        lines.append("- **Leaves this Mac:** %s." % (r[0].lower() + r[1:] if r != "Nothing" else "nothing"))
    checks = [c["what"] for c in m["health_checks"]]
    lines.append("- **The check looks for:** %s." % ("; ".join(checks) if checks else "nothing beyond its being installed"))
    return "\n".join(lines)


def put(text: str, what: str, part: str) -> str:
    """The page with `part` between the two comments that name `what`. A page without them is refused, never guessed at."""
    start, end = MARK % what, "<!-- /%s -->" % what
    if text.count(start) != 1 or text.count(end) != 1 or text.index(end) < text.index(start):
        raise SystemExit("a page has no place for %s: put `%s` and `%s` in it, each on its own line" % (what, start, end))
    return text[:text.index(start)] + start + "\n\n" + part + "\n\n" + text[text.index(end):]


def pages() -> dict:
    """{path: the text it should have}: the extras' index, and each extra's own page."""
    manifests, order = read()
    out = {PAGE: put(PAGE.read_text(encoding="utf-8"), "the table", table(manifests, order))}
    for name in order:
        path = REPO / manifests[name]["page"].partition("#")[0]
        out[path] = put(out[path] if path in out else path.read_text(encoding="utf-8"), "facts: " + name, facts(manifests, name))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if not a.write and not a.check:
        print(table(*read()))
        return 0
    stale = [p for p, text in pages().items() if p.read_text(encoding="utf-8") != text]
    if a.write:
        for p in stale:
            p.write_text(pages()[p], encoding="utf-8")
        return 0
    for p in stale:
        print("%s is out of date: run python3 tools/extras_page.py --write" % p.relative_to(REPO).as_posix())
    if not stale:
        print("the extras' pages are up to date")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
