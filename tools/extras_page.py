#!/usr/bin/env python3
"""Write docs/extras/every-extra.md from the extras' manifests (#872).

    python3 tools/extras_page.py            print the page
    python3 tools/extras_page.py --write    write it to docs/extras/every-extra.md
    python3 tools/extras_page.py --check    exit 1 when the page on disk is not the one the manifests give

The page is generated: change a manifest, extras/<name>/extra.json, then run --write. tests/test_extra_manifest.py fails while
the page on disk differs. Where a manifest points at a notice, the page names the notice and never copies it.
"""

import argparse
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "docs" / "extras" / "every-extra.md"
LOADER = REPO / "template" / "System" / "tools" / "extra_manifest.py"


def loader():
    spec = importlib.util.spec_from_file_location("extra_manifest_for_page", LOADER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def link(page: str, text: str) -> str:
    """A link from docs/extras/ to a manifest's page: a page under docs/ by its path from there, one under extras/ from the top."""
    path, _, anchor = page.partition("#")
    target = path[len("docs/extras/"):] if path.startswith("docs/extras/") else "../../" + path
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


# A heading that was renamed keeps its old link: the anchor stands directly before it.
OLD_HEADINGS = {"remote": "remote-access-preview"}


def render() -> str:
    em = loader()
    manifests = {}
    for name, (path, m, wrong) in em.repo_manifests(REPO).items():
        if wrong:
            raise SystemExit("%s: %s" % (path, "; ".join(wrong)))
        manifests[name] = m
    order = em.ordered(manifests)
    lines = [
        "# Every extra",
        "",
        "<!-- Generated from extras/*/extra.json by tools/extras_page.py. Change a manifest, then run python3 tools/extras_page.py --write. -->",
        "",
        "Each extra says in its own manifest, `extras/<name>/extra.json`, what it needs, how long it takes to set up, what it costs and "
        "what leaves your Mac. They are listed here in the order to set them up: each comes after the extras it needs. The setup skill "
        "offers them in the same order, and `check.py` runs the health checks each one declares.",
        "",
        "| Extra | Needs | Setup | Cost | What leaves this Mac |",
        "|---|---|---|---|---|",
    ]
    for name in order:
        m = manifests[name]
        needs = [inline(manifests[e]["title"]) for e in m["requires"]["extras"]] + [inline(t["name"]) for t in m["requires"]["tools"]]
        lines.append("| %s | %s | %s | %s | %s |" % (link(m["page"], cell(m["title"])), cell(", ".join(needs) or "Nothing"),
                                                     cell(m["setup_time"]), cell(m["cost"]), cell("; ".join(routes(m)))))
    for name in order:
        m = manifests[name]
        lines += ["", '<a id="%s"></a>' % OLD_HEADINGS[name]] if name in OLD_HEADINGS else []
        lines += ["", "## %s" % m["title"], "", m["summary"] + " " + link(m["page"], "Its page") + " says how to set it up.", ""]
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
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = render()
    if a.write:
        PAGE.write_text(text, encoding="utf-8")
        return 0
    if a.check:
        same = PAGE.is_file() and PAGE.read_text(encoding="utf-8") == text
        print("docs/extras/every-extra.md is %s" % ("up to date" if same else "out of date: run python3 tools/extras_page.py --write"))
        return 0 if same else 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
