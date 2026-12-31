#!/usr/bin/env python3
"""guide.py: Garrick's own docs, read inside the Garrick App, and the
Markdown renderer the app draws them and the release notes with.

install.py copies the release's `docs/` into the workspace as
`System/garrick-docs/`, and update.py replaces that copy with each release,
as it does the release notes in `System/garrick-changelog.md`. `status.py`
asks `guide()` for its Guide tab. Every link is settled when the page is
built, because the Mac app may read nothing outside `System/generated/` and
the Mac app sends any link that is not an anchor on the
page itself to another app:

- a link from one doc page to another, with or without a heading, becomes an
  anchor on the page, so it stays in the tab and lands on that heading;
- a link into Garrick outside `docs/` (`../template/...`, `../extras/...`)
  becomes that file on GitHub, at the release the workspace runs, and opens
  in the browser like any web link;
- an image is carried in the page as a `data:` URI.

The pages go into the page as the text of a <script type="text/html"> at the
very end of it, after every script the other tabs run, which the browser
reads past without parsing, laying out or decoding any of it. So the Guide
costs the other tabs nothing until it is opened.

Since 0.95.0 the Mac app shows the Guide in a window of its own, as it shows
Explore: `write()` (or `guide.py --workspace WS`) puts the same pages, with the
same script, in `System/generated/guide.html`, a page of their own. Nothing in
it writes, and it says nothing the tab does not.

`inline()` and `blocks()` are the one renderer. Without a way to resolve
links they keep a link's text only, which is how the release notes are drawn.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import posixpath
import re
import signal
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

E = html.escape
PROJECT = "https://github.com/iamvenuti/garrick"
DOCS = ("System", "garrick-docs")
PREFIX = "guide-"
# The contents, in two parts (#957): *Use Garrick*, open, and *Reference*, folded (*Advanced* until 0.116.0, #1067). Each part holds its groups in reading order. A page this
# does not list goes at the end of Add-ons when it is in docs/extras/, and beside the map otherwise; the extras pages follow
# docs/extras/index.md, in the order it links them.
USE, REFERENCE = "Use Garrick", "Reference"
ASK_FIRST = "Your assistant answers from these pages. Ask it, or look it up yourself."      # the first line of *Reference*, here and in docs/README.md
MAP, ADDONS, HOW = "map.md", "Set up and add-ons", "The map"
PARTS = ((USE, (("Start here", ("why-garrick", "using-the-app", "use/arranged", "first-session", "use/say")),
                ("Everyday work", ("everyday/open-and-wrap", "everyday/actions", "everyday/calls-and-mail", "everyday/find", "everyday/correct")),
                ("The app, screen by screen", ("use/overview", "use/todo", "use/context", "use/status", "use/ask", "use/explore", "use/settings", "use/menu-bar")),
                ("Your workspace", ("use/words", "use/walls", "use/jobs", "use/phone", "use/update", "use/when-wrong")))),
         # The groups of *Reference* are the parts of the picture on the map page (*Where you work* is its app, terminal and harness boxes): each is a heading there.
         (REFERENCE, ((HOW, ("reference", "map", "architecture")),
                     ("The Garrick app", ("app/overview", "app/todo", "app/context", "app/status", "app/ask", "app/explore", "app/settings", "app/menu-bar",
                                          "reference/app-cards", "reference/app-buttons", "reference/app-launchers", "reference/app-window", "when-something-fails", "app/setup")),
                     ("Where you work", ("harnesses", "extras/cmux", "extras/toolkit")),
                     ("Agent framework", ("commands", "reference/projects", "reference/wrap", "reference/published", "reference/check", "reference/check-settings",
                                          "approvals", "enforced", "reference/wall-check", "reference/allow-once", "read-guard", "reference/read-guard-rules")),
                     ("Garrick runtime", ("app/actions",)),
                     ("The record", ("concepts", "principles", "context", "reference/recall", "reference/nurture", "reference/corrections", "reference/fading")),
                     ("Inbox", ("extras/ways-in", "extras/meeting-recorder")),
                     ("Scheduled jobs", ("extras/scheduled-jobs", "reference/jobs-nightly", "reference/jobs-assistant", "reference/jobs-own")),
                     ("Remote access", ("extras/remote-access", "reference/remote-setup", "reference/remote-reach", "reference/remote-privacy", "reference/remote-actions",
                                        "reference/remote-notes", "reference/remote-files", "reference/remote-sessions", "reference/remote-work", "reference/remote-codex",
                                        "extras/telegram", "extras/channels", "extras/phone-access", "machines")),
                     (ADDONS, ("other-ways", "first-steps", "terminal-setup", "reference/install", "try-it-safely", "updating", "extras/index")))))
# Where each part stands in docs/architecture/solution.png, as (left, top, width, height) on a picture of MAP_SIZE. The links over the picture
# and the small map at the top of each page of *Reference* are both drawn from this.
MAP_SIZE = (2296, 1606)
MAP_BOXES = {"The Garrick app": ((676, 160, 438, 144),),
             "Where you work": ((109, 160, 445, 144), (1237, 160, 410, 144), (109, 1267, 1763, 130)),
             "Agent framework": ((143, 413, 342, 732),),
             "Garrick runtime": ((533, 413, 642, 253),),
             "The record": ((533, 772, 642, 372),),
             "Inbox": ((1302, 830, 311, 110), (1961, 813, 308, 144)),
             "Scheduled jobs": ((1302, 1028, 311, 110),),
             "Remote access": ((1302, 471, 311, 137), (1691, 434, 181, 212), (1961, 468, 308, 144))}
SECTIONS = tuple(group for _, groups in PARTS for group in groups)
# Pages with no line in the contents, which a link still opens: those kept for old links, which only say where their text went, and
# README.md, the front page of docs/ on GitHub, which holds these same contents (#1066).
POINTERS = ("getting-started.md", "extras/status-page.md", "extras/every-extra.md", "guided-session.md", "first-session-in-detail.md", "example.md", "README.md")
GONE = ("extras/obsidian.md",)      # pages Garrick no longer ships, which an update leaves in a workspace's copy (#1063): the Guide does not draw them
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
               ".webp": "image/webp", ".svg": "image/svg+xml"}
OUTSIDE = ("http://", "https://", "mailto:")

# --------------------------------------------------------------------------- inline

CODE = re.compile(r"(`+)(.+?)(?<!`)\1(?!`)", re.S)
TARGET = r'\(\s*<?((?:[^()\s<>]|\([^()\s<>]*\))+)>?(?:\s+"[^"]*")?\s*\)'    # a link's target, one level of brackets in it
IMAGE = re.compile(r'!\[([^\]]*)\]' + TARGET)
LINK = re.compile(r'\[((?:[^\[\]]|\[[^\[\]]*\])+)\]' + TARGET)
AUTOLINK = re.compile(r"<(https?://[^\s<>]+)>")
WIKILINK = re.compile(r"\[\[([^\]|]*\|)?([^\]]*)\]\]")
BOLD = re.compile(r"\*\*(.+?)\*\*")
ITALIC = re.compile(r"(?<![\w*])\*([^*]+)\*(?![\w*])")
HELD = re.compile(r"\x00(\d+)\x00")

Resolve = Optional[Callable[[str], Optional[str]]]


def _code(text: str) -> str:
    if len(text) > 2 and text[0] == text[-1] == " " and text.strip():
        text = text[1:-1]
    return text


def inline(s: str, link: Resolve = None, image: Resolve = None) -> str:
    """One line or paragraph of Markdown as HTML: code, images, links,
    bold, italics and wikilinks, everything else escaped. `link` turns a
    link's target into an href, or None to keep its text only; without it
    every link keeps its text. `image` turns an image's source into a
    `data:` URI, or None to show its description instead."""
    held: List[str] = []

    def hold(h: str) -> str:
        held.append(h)
        return "\x00%d\x00" % (len(held) - 1)

    s = s.replace("\x00", "")
    s = CODE.sub(lambda m: hold("<code>%s</code>" % E(_code(m.group(2)))), s)

    def img(m):
        uri = image(m.group(2)) if image else None
        if not uri:
            return hold(E(m.group(1)))
        return hold('<img src="%s" alt="%s" loading="lazy">' % (E(uri), E(plain(m.group(1)))))
    s = IMAGE.sub(img, s)

    def anchor(text: str, href: str) -> str:
        to = link(href) if link else None
        if not to:
            return text
        out = ' target="_blank" rel="noopener"' if to.startswith(OUTSIDE) else ""
        return hold('<a href="%s"%s>' % (E(to), out)) + text + hold("</a>")
    s = LINK.sub(lambda m: anchor(m.group(1), m.group(2)), s)
    s = AUTOLINK.sub(lambda m: anchor(m.group(1), m.group(1)), s)
    s = E(s)
    s = BOLD.sub(r"<b>\1</b>", s)
    s = ITALIC.sub(r"<i>\1</i>", s)
    s = WIKILINK.sub(lambda m: m.group(2).rsplit("/", 1)[-1], s)   # [[a/b|c]] reads c, [[a/b]] reads b
    return HELD.sub(lambda m: held[int(m.group(1))], s)


def plain(s: str) -> str:
    """What a reader sees of a line of Markdown, as text: for headings' anchors and the contents."""
    s = CODE.sub(lambda m: _code(m.group(2)), s)
    s = IMAGE.sub(lambda m: m.group(1), s)
    s = LINK.sub(lambda m: m.group(1), s)
    s = WIKILINK.sub(lambda m: m.group(2).rsplit("/", 1)[-1], s)
    s = BOLD.sub(r"\1", s)
    return ITALIC.sub(r"\1", s)


def slug(text: str) -> str:
    """A heading's anchor as GitHub makes it, so the docs' own #links work."""
    s = re.sub(r"[^\w\- ]", "", plain(text).strip().lower())
    return s.replace(" ", "-")


# --------------------------------------------------------------------------- blocks

# A command that flips a zone's wall, in a code block of a docs page: shown only behind a closed Details, as the page no longer
# prints a command for each zone (#561). The assistant makes the change when asked in Settings.
ZONE_COMMAND = re.compile(r"scaffold\.py\s+zone\b|--walled\b")
FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})[ \t]*([^`\s]*)")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
ITEM = re.compile(r"^( {0,3})([-*+]|\d{1,9}[.)])( +|$)")
QUOTE = re.compile(r"^ {0,3}> ?")
SEPARATOR = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _cells(line: str) -> List[str]:
    """A table row's cells, split on every | not escaped, as GitHub splits them."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    out, cur, i = [], "", 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 2] == "|":
            cur += "|"
            i += 2
            continue
        if s[i] == "|":
            out.append(cur.strip())
            cur = ""
        else:
            cur += s[i]
        i += 1
    out.append(cur.strip())
    return out


class Renderer:
    """Blocks of Markdown as HTML: headings, paragraphs, lists, quotes,
    fenced and indented code, tables and rules. `shift` moves every heading
    down that many levels (the release notes draw ### as <h5>); `anchor`
    gives a heading's id from its level and text, or None for none."""

    def __init__(self, link: Resolve = None, image: Resolve = None, shift: int = 0,
                 anchor: Optional[Callable[[int, str], Optional[str]]] = None):
        self.link, self.image, self.shift, self.anchor = link, image, shift, anchor
        self.headings: List[Tuple[int, str, str]] = []    # (level, id, text), in order

    def inline(self, s: str) -> str:
        return inline(s, self.link, self.image)

    def starts(self, lines: List[str], i: int) -> bool:
        """Whether line i begins a block that ends a paragraph."""
        line = lines[i]
        if FENCE.match(line) or HEADING.match(line) or RULE.match(line) or QUOTE.match(line):
            return True
        m = ITEM.match(line)
        if m and line[m.end():].strip() and (not m.group(2)[0].isdigit() or m.group(2)[:-1] == "1"):
            return True
        return self.table_at(lines, i)

    def table_at(self, lines: List[str], i: int) -> bool:
        return ("|" in lines[i] and i + 1 < len(lines) and "-" in lines[i + 1]
                and bool(SEPARATOR.match(lines[i + 1])) and len(_cells(lines[i])) == len(_cells(lines[i + 1])))

    def render(self, text: str) -> str:
        return self.blocks(text.expandtabs(4).splitlines())

    def blocks(self, lines: List[str], tight: bool = False) -> str:
        out: List[str] = []
        i, n = 0, len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            if line.lstrip().startswith("<!--"):                      # a comment: left out
                while i < n and "-->" not in lines[i]:
                    i += 1
                i += 1
                continue
            m = FENCE.match(line)
            if m:
                pad, fence, lang = len(m.group(1)), m.group(2), m.group(3)
                body: List[str] = []
                i += 1
                while i < n and not (lines[i].strip().startswith(fence[0] * len(fence))
                                     and not lines[i].strip().strip(fence[0])):
                    body.append(lines[i][min(pad, _indent(lines[i])):])
                    i += 1
                i += 1
                cls = ' class="lang-%s"' % E(lang) if lang else ""
                block = "<pre><code%s>%s</code></pre>" % (cls, E("\n".join(body)))
                if ZONE_COMMAND.search("\n".join(body)):       # the zone and wall commands are the assistant's to run (#561): behind Details
                    block = '<details class="gd-cmd"><summary>Details</summary>%s</details>' % block
                out.append(block)
                continue
            m = HEADING.match(line)
            if m:
                level, text = len(m.group(1)), (m.group(2) or "").strip()
                shown = min(6, level + self.shift)
                hid = self.anchor(level, text) if self.anchor else None
                if hid:
                    self.headings.append((level, hid, plain(text)))
                out.append("<h%d%s>%s</h%d>" % (shown, ' id="%s"' % E(hid) if hid else "", self.inline(text), shown))
                i += 1
                continue
            if RULE.match(line):
                out.append("<hr>")
                i += 1
                continue
            if QUOTE.match(line):
                body = []
                while i < n and lines[i].strip() and (QUOTE.match(lines[i]) or body):
                    q = QUOTE.match(lines[i])
                    body.append(lines[i][q.end():] if q else lines[i])
                    i += 1
                out.append("<blockquote>%s</blockquote>" % self.blocks(body))
                continue
            if ITEM.match(line):
                i = self.list(lines, i, out)
                continue
            if self.table_at(lines, i):
                i = self.table(lines, i, out)
                continue
            if _indent(line) >= 4:
                body = []
                while i < n and (not lines[i].strip() or _indent(lines[i]) >= 4):
                    body.append(lines[i][4:])
                    i += 1
                while body and not body[-1].strip():
                    body.pop()
                out.append("<pre><code>%s</code></pre>" % E("\n".join(body)))
                continue
            para = [line.strip()]
            i += 1
            while i < n and lines[i].strip() and not self.starts(lines, i):
                para.append(lines[i].strip())
                i += 1
            text = self.inline(" ".join(para))
            out.append(text if tight else "<p>%s</p>" % text)
        return "".join(out)

    def list(self, lines: List[str], i: int, out: List[str]) -> int:
        first = ITEM.match(lines[i])
        ordered = first.group(2)[0].isdigit()
        items: List[List[str]] = []
        loose = False
        n = len(lines)
        while i < n:
            m = ITEM.match(lines[i])
            if not m or m.group(2)[0].isdigit() != ordered:
                break
            gap = len(m.group(3))
            width = len(m.group(1)) + len(m.group(2)) + (gap if 1 <= gap <= 4 else 1)
            body = [lines[i][width:] if gap <= 4 else lines[i][len(m.group(1)) + len(m.group(2)) + 1:]]
            i += 1
            while i < n:
                line = lines[i]
                if not line.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and _indent(lines[j]) >= width:
                        body.extend([""] * (j - i))
                        i = j
                        continue
                    break
                if _indent(line) >= width:
                    body.append(line[width:])
                    i += 1
                    continue
                if body[-1].strip() and not ITEM.match(line) and not self.starts(lines, i):
                    body.append(line.strip())                         # a paragraph's lazy continuation
                    i += 1
                    continue
                break
            items.append(body)
            j = i
            while j < n and not lines[j].strip():
                j += 1
            nxt = ITEM.match(lines[j]) if j < n else None
            if j > i and nxt and nxt.group(2)[0].isdigit() == ordered:
                loose = True
                i = j
            elif j > i:
                break
        tag = "ol" if ordered else "ul"
        start = int(first.group(2)[:-1]) if ordered else 1
        out.append("<%s%s>" % (tag, ' start="%d"' % start if start != 1 else ""))
        for body in items:
            while body and not body[-1].strip():
                body.pop()
            tight = not loose and all(l.strip() for l in body)
            out.append("<li>%s</li>" % self.blocks(body, tight=tight))
        out.append("</%s>" % tag)
        return i

    def table(self, lines: List[str], i: int, out: List[str]) -> int:
        head = _cells(lines[i])
        aligns = []
        for c in _cells(lines[i + 1]):
            c = c.strip()
            aligns.append("center" if c.startswith(":") and c.endswith(":") else "right" if c.endswith(":")
                          else "left" if c.startswith(":") else "")
        i += 2
        rows = []
        while i < len(lines) and lines[i].strip() and "|" in lines[i] and not (
                FENCE.match(lines[i]) or HEADING.match(lines[i]) or QUOTE.match(lines[i])):
            rows.append(_cells(lines[i]))
            i += 1

        def cell(tag: str, k: int, text: str) -> str:
            style = ' style="text-align:%s"' % aligns[k] if k < len(aligns) and aligns[k] else ""
            return "<%s%s>%s</%s>" % (tag, style, self.inline(text), tag)
        width = len(head)
        body = "".join("<tr>%s</tr>" % "".join(cell("td", k, (r + [""] * width)[k]) for k in range(width)) for r in rows)
        out.append('<div class="gd-table"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                   % ("".join(cell("th", k, t) for k, t in enumerate(head)), body))
        return i


OLD_NAME = re.compile(r"<p>&lt;a id=&quot;([a-z0-9-]+)&quot;&gt;&lt;/a&gt;</p>")

def blocks(text: str, link: Resolve = None, image: Resolve = None, shift: int = 0) -> str:
    """Markdown as HTML, with no anchors on its headings."""
    return Renderer(link, image, shift).render(text)


# --------------------------------------------------------------------------- the docs

def release_ref(changelog: Optional[str], edge: bool = False) -> str:
    """The tag on GitHub that matches the workspace's docs: the newest release
    its release notes name, such as v0.29.0. A workspace that follows main, or
    one whose release is not known, reads main."""
    if edge or not changelog:
        return "main"
    for line in changelog.splitlines():
        m = re.match(r"^## \[v?(\d+(?:\.\d+)+(?:-[0-9A-Za-z.-]+)?)\]", line)
        if m:
            return "v" + m.group(1)
    return "main"


def page_key(rel: str) -> str:
    """A page's name in the Guide's anchors: extras/cmux.md is extras-cmux."""
    return rel[:-3].replace("/", "-") if rel.endswith(".md") else rel.replace("/", "-")


def page_id(rel: str, heading: str = "") -> str:
    return PREFIX + page_key(rel) + ("--" + heading if heading else "")


def doc_pages(docs: Path) -> List[str]:
    """Every page in the docs folder outside assets/ and decisions/ (notes for those who change Garrick), as the installer ships them, by its path from there."""
    return sorted(rel for rel in (p.relative_to(docs).as_posix() for p in docs.rglob("*.md") if p.is_file())
                  if not rel.startswith(("assets/", "decisions/")) and not any(part.startswith(".") for part in rel.split("/")))


def contents(docs: Path, pages: List[str]) -> List[Tuple[str, List[str]]]:
    """The pages under each heading of the contents, in reading order."""
    listed: Dict[str, List[str]] = {}
    for title, names in SECTIONS:
        listed[title] = [n + ".md" for n in names if n + ".md" in pages]
    index = docs / "extras" / "index.md"
    try:
        text = index.read_text(encoding="utf-8")
    except OSError:
        text = ""
    elsewhere = {p for title, names in listed.items() if title != ADDONS for p in names}
    for m in LINK.finditer(text):
        target = posixpath.normpath(posixpath.join("extras", m.group(2).split("#", 1)[0]))
        if target in pages and target.startswith("extras/") and target not in listed[ADDONS] and target not in elsewhere and target not in POINTERS:
            listed[ADDONS].append(target)
    placed = {p for names in listed.values() for p in names}
    for p in pages:
        if p not in placed and p not in POINTERS and p not in GONE:
            listed[ADDONS if p.startswith("extras/") else HOW].append(p)
    return [(title, listed[title]) for title, _ in SECTIONS if listed[title]]


class Docs:
    """The docs folder, and how each link and image in it is drawn in the Guide."""

    def __init__(self, docs: Path, ref: str = "main"):
        self.docs, self.ref = docs, ref
        self.pages = doc_pages(docs)
        self.images: Dict[str, Optional[str]] = {}

    def github(self, path: str, fragment: str = "") -> str:
        return "%s/blob/%s/%s%s" % (PROJECT, urllib.parse.quote(self.ref, safe=""), urllib.parse.quote(path, safe="/"),
                                    "#" + urllib.parse.quote(fragment, safe="-_.") if fragment else "")

    def resolve(self, page: str, href: str) -> Optional[str]:
        """Where a link in `page` leads in the Guide: an anchor on the page, a
        file on GitHub, a web address as written, or None for one with no
        safe place to go, which then keeps its text only."""
        href = href.strip()
        if href.startswith(OUTSIDE):
            return href
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href):
            return None                                    # javascript:, file:, obsidian: and the like
        path, _, fragment = href.partition("#")
        if not path:
            return "#" + page_id(page, fragment)
        path = urllib.parse.unquote(path)
        if path.startswith("/"):
            return None
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
        if target in self.pages:
            if target in POINTERS and fragment:
                moved = self.moved(target, fragment)
                if moved:
                    return moved
            return "#" + page_id(target, fragment)
        repo = posixpath.normpath(posixpath.join("docs", target))
        if repo == ".." or repo.startswith("../"):
            return None
        return self.github(repo, fragment)

    def moved(self, pointer: str, fragment: str) -> Optional[str]:
        """Where a heading of a pointer page says its text went: the first link under that heading, as an anchor in the Guide, or
        None when there is none to follow."""
        try:
            lines = self.docs.joinpath(*pointer.split("/")).read_text(encoding="utf-8").split("\n")
        except OSError:
            return None
        here = False
        for line in lines:
            m = HEADING.match(line)
            if m:
                here = slug((m.group(2) or "").strip()) == fragment
                continue
            found = LINK.search(line) if here else None
            if found:
                return self.resolve(pointer, found.group(2))
        return None

    def image(self, page: str, src: str) -> Optional[str]:
        """An image beside the docs as a data: URI, or None for one that is not there."""
        if src.startswith(("data:", "http://", "https://", "/")) or ":" in src.split("/", 1)[0]:
            return None                                    # the page loads nothing, and reads nothing outside the docs
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page), urllib.parse.unquote(src.split("#", 1)[0])))
        if target.startswith("../") or target == "..":
            return None
        if target not in self.images:
            kind = IMAGE_TYPES.get(posixpath.splitext(target)[1].lower())
            try:
                data = self.docs.joinpath(*target.split("/")).read_bytes() if kind else None
            except OSError:
                data = None
            self.images[target] = "data:%s;base64,%s" % (kind, base64.b64encode(data).decode("ascii")) if data else None
        return self.images[target]

    def render(self, page: str) -> Tuple[str, str, List[Tuple[int, str, str]]]:
        """(title, html, headings) of one page."""
        seen: Dict[str, int] = {}

        def anchor(level: int, text: str) -> str:
            s = slug(text)
            k = seen.get(s, 0)
            seen[s] = k + 1
            return page_id(page, s if not k else "%s-%d" % (s, k))
        r = Renderer(lambda h: self.resolve(page, h), lambda s: self.image(page, s), anchor=anchor)
        text = self.docs.joinpath(*page.split("/")).read_text(encoding="utf-8")
        body = r.render(text)
        # A heading's old name, kept as `<a id="slug"></a>` on a line of its own: a link to it still arrives, as on GitHub.
        body = OLD_NAME.sub(lambda m: '<a id="%s"></a>' % E(page_id(page, m.group(1))), body)
        title = next((t for level, _, t in r.headings if level == 1), page_key(page))
        return title, body, r.headings


def small_map(part: str) -> str:
    """The line at the top of a page of *Reference*: the map in small with `part` lit, and its name. Both lead to that part on the map page."""
    if part not in MAP_BOXES:
        return ""
    rects = "".join('<rect x="%d" y="%d" width="%d" height="%d" rx="24"%s/>' % (box + (' class="on"' if name == part else "",))
                    for name, boxes in MAP_BOXES.items() for box in boxes)
    return ('<p class="gd-where"><a href="#%s"><svg viewBox="80 130 2220 1300" aria-hidden="true">%s</svg><span>On the map: <b>%s</b></span></a></p>'
            % (E(page_id(MAP, slug(part))), rects, E(part)))


def map_links(body: str) -> str:
    """The map page with a link over each part of its picture."""
    w, h = MAP_SIZE
    spots = "".join('<a class="gd-spot" href="#%s" title="%s" aria-label="%s" style="left:%.2f%%;top:%.2f%%;width:%.2f%%;height:%.2f%%"></a>'
                    % (E(page_id(MAP, slug(name))), E(name), E(name), 100 * x / w, 100 * y / h, 100 * bw / w, 100 * bh / h)
                    for name, boxes in MAP_BOXES.items() for x, y, bw, bh in boxes)
    return re.sub(r'(<img src="[^"]*"[^>]*>)', lambda m: '<span class="gd-map">%s%s</span>' % (m.group(1), spots), body, count=1)


def guide(docs: Optional[Path], ref: str = "main") -> Tuple[str, str]:
    """The Guide tab: (its body, what goes at the end of the page). The
    contents, a search field and each page are the text of a script element
    at the end, which GUIDE_JS puts into the tab's body when the tab first
    opens. With no docs in the workspace, a line that says how to get them."""
    pages = doc_pages(docs) if docs is not None and docs.is_dir() else []
    if not pages:
        return ('<div class="gd-empty"><h2>Guide</h2><p>This workspace has no copy of Garrick&#x27;s docs yet. Update Garrick, '
                'and they arrive in <code>System/garrick-docs/</code>; the Garrick App then shows them here.</p></div>', "")
    d = Docs(docs, ref)
    rendered = {p: d.render(p) for p in pages}
    toc, articles = [], []
    order = contents(docs, pages)
    line = [p for _, names in order for p in names]
    if MAP in rendered:
        for part, names in order:
            for p in names:
                name, body, heads = rendered[p]
                rendered[p] = (name, map_links(body) if p == MAP else body.replace("</h1>", "</h1>" + small_map(part), 1), heads)

    def beside(p: str) -> str:
        """The links to the page before and the page after, at a page's foot. A pointer page has no place in the line, so it has none."""
        if p not in line:
            return ""
        k = line.index(p)
        out = ""
        if k:
            out += '<a class="gd-prev" href="#%s"><span>Previous</span>%s</a>' % (E(page_id(line[k - 1])), E(rendered[line[k - 1]][0]))
        if k + 1 < len(line):
            out += '<a class="gd-next" href="#%s"><span>Next</span>%s</a>' % (E(page_id(line[k + 1])), E(rendered[line[k + 1]][0]))
        return '<nav class="gd-foot" aria-label="Pages beside this one">%s</nav>' % out if out else ""

    def article(p: str) -> str:
        return '<article class="gd-page" id="%s" hidden>%s%s</article>' % (E(page_id(p)), rendered[p][1], beside(p))
    part_of = {title: part for part, groups in PARTS for title, _ in groups}
    groups_of: Dict[str, List[str]] = {}
    for title, names in order:
        items = []
        for p in names:
            name, body, heads = rendered[p]
            subs = "".join('<li data-l="%d"><a href="#%s">%s</a></li>' % (level, E(hid), E(text))
                           for level, hid, text in heads if level in (2, 3))
            items.append('<li class="gd-it" data-p="%s"><a href="#%s">%s</a>%s</li>'
                         % (E(page_id(p)), E(page_id(p)), E(name), '<ul class="gd-hs">%s</ul>' % subs if subs else ""))
            articles.append(article(p))
        groups_of.setdefault(part_of[title], []).append('<div class="gd-sec"><h3>%s</h3><ul>%s</ul></div>' % (E(title), "".join(items)))
    for p in POINTERS:                           # not listed, so a link to one still opens it (#957)
        if p in rendered:
            articles.append(article(p))
    for part, _ in PARTS:
        if part not in groups_of:
            continue
        if part == REFERENCE:
            toc.append('<details class="gd-part gd-adv"><summary>%s</summary><p class="gd-note">%s</p>%s</details>' % (E(part), E(ASK_FIRST), "".join(groups_of[part])))
        else:
            toc.append('<div class="gd-part"><h2>%s</h2>%s</div>' % (E(part), "".join(groups_of[part])))
    side = ('<div class="gd-side"><div class="gd-nav"><button type="button" class="gd-back" aria-label="Back" title="Back (⌘[)" disabled>‹ Back</button>'
            '<button type="button" class="gd-fwd" aria-label="Forward" title="Forward (⌘])" disabled>Forward ›</button></div><input class="gd-q" type="search" placeholder="Search the Guide" autocomplete="off" '
            'aria-label="Search the Guide\'s titles, headings and text"><div class="gd-toc" role="navigation" aria-label="Guide contents">'
            '%s</div><p class="gd-none muted" hidden>Nothing in the Guide matches.</p></div>' % "".join(toc))
    held = '%s<div class="gd-main">%s</div>' % (side, "".join(articles))
    # Every character of the docs is escaped, so nothing in them can end the script early; this is the belt to that.
    held = re.sub(r"</(script)", r"&lt;/\1", held, flags=re.I)
    return '<div class="gd" id="guide"></div>', '<script type="text/html" id="guide-src">%s</script>' % held


GUIDE_CSS = r"""
.gd{display:grid;grid-template-columns:230px minmax(0,1fr);gap:32px;align-items:start}
.gd-side{position:sticky;top:20px;max-height:calc(100vh - 40px);overflow:auto;padding:2px 4px 12px 2px}
.gd-q{width:100%;font:inherit;font-size:var(--fs-meta);padding:7px 10px;border-radius:8px;border:1px solid var(--line);background:var(--surface);color:var(--ink);margin-bottom:12px}
.gd-q:focus{outline:2px solid var(--accent);outline-offset:-1px}
.gd-part>h2,.gd-adv>summary{font:700 var(--fs-sub)/1.3 var(--sans);color:var(--ink);margin:6px 0 2px;padding:4px 0;border:0}
.gd-adv{margin-top:18px;border-top:1px solid var(--line);padding-top:4px}.gd-adv>summary{cursor:pointer;min-height:28px;border-radius:6px}
.gd-adv>summary:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.gd-note{margin:2px 0 8px;font-size:var(--fs-meta);color:var(--ink2)}
.gd-sec h3{margin:14px 0 4px;font-size:var(--fs-meta);letter-spacing:.06em;text-transform:uppercase;color:var(--ink2)}
.gd-toc ul{list-style:none;margin:0;padding:0}.gd-toc a{display:block;padding:3px 8px;border-radius:6px;font-size:var(--fs-meta);color:var(--ink2)}
.gd-toc a:hover{background:var(--wash);color:var(--ink);text-decoration:none}.gd-it.on>a{background:var(--wash);color:var(--ink);font-weight:560}
.gd-hs{display:none;margin:2px 0 6px 10px!important;border-left:1px solid var(--line)}.gd-hs a{font-size:var(--fs-meta);padding:2px 8px}
.gd-it.on>.gd-hs,.gd-toc.q .gd-hs{display:block}.gd-toc:not(.q) .gd-hs>li[data-l="3"]{display:none}.gd-hs>li[data-l="3"] a{padding-left:18px}
.gd-main{min-width:0}
.gd-nav{display:flex;gap:8px;margin-bottom:10px}.gd-nav button{flex:1;font:inherit;font-size:var(--fs-meta);min-height:28px;border-radius:8px;border:1px solid var(--line);background:var(--raise);color:var(--ink);cursor:pointer}
.gd-nav button:disabled{color:var(--muted);opacity:.6;cursor:default}.gd-nav button:focus-visible,.gd-toc a:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.gd-foot{display:flex;justify-content:space-between;gap:16px;margin-top:36px;padding-top:16px;border-top:1px solid var(--grid)}.gd-foot a{max-width:48%}.gd-foot .gd-next{margin-left:auto;text-align:right}
.gd-foot span{display:block;font-size:var(--fs-meta);color:var(--muted)}
.gd-page :is(h1,h2,h3)[id]{scroll-margin-top:16px}
.gd-page{max-width:820px;background:var(--surface);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);padding:6px 34px 30px;line-height:1.6;font-size:var(--fs-body)}
.gd-page :is(h1,h2,h3,h4,h5,h6){line-height:1.25}
.gd-page h1{font:700 var(--fs-h1)/1.2 var(--sans);margin:22px 0 14px}.gd-page h2{font:700 var(--fs-h2)/1.25 var(--sans);margin:30px 0 10px;padding-top:14px;border-top:1px solid var(--grid)}
.gd-page h3{font-size:var(--fs-h3);margin:24px 0 8px}.gd-page h4{font-size:var(--fs-body);margin:20px 0 6px}
.gd-page a{color:var(--accent)}.gd-page a:hover{text-decoration:underline}
.gd-page code{font:var(--fs-meta)/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--raise);border:1px solid var(--line);border-radius:4px;padding:0 4px}
.gd-page pre{background:var(--raise);border:1px solid var(--line);border-radius:10px;padding:12px 14px;overflow:auto}
.gd-page pre code{border:0;padding:0;background:none;white-space:pre}
.gd-where{margin:-4px 0 18px;font-size:var(--fs-meta)}.gd-where a{display:inline-flex;align-items:center;gap:12px;color:var(--ink2)}
.gd-where svg{width:112px;height:66px;flex:none}.gd-where rect{fill:var(--raise);stroke:var(--muted);stroke-width:10}.gd-where rect.on{fill:var(--accent);stroke:var(--accent)}
.gd-map{display:block;position:relative}.gd-map img{display:block;border:0!important}.gd-spot{position:absolute;border-radius:8px}
.gd-spot:hover,.gd-spot:focus-visible{outline:3px solid var(--accent);outline-offset:2px;background:rgba(61,114,224,.12)}
.gd-page img{max-width:100%;height:auto;border-radius:8px;border:1px solid var(--line)}
.gd-page blockquote{margin:12px 0;padding:2px 16px;border-left:3px solid var(--accent);color:var(--ink2);background:var(--wash);border-radius:0 8px 8px 0}
.gd-page ul,.gd-page ol{padding-left:22px}.gd-page li{margin:3px 0}
.gd-table{overflow-x:auto;margin:12px 0}.gd-table table{border-collapse:collapse;font-size:var(--fs-meta);line-height:1.45}
.gd-table th,.gd-table td{border:1px solid var(--grid);padding:6px 10px;vertical-align:top;text-align:left}.gd-table th{background:var(--raise)}
.gd-cmd{margin:10px 0}.gd-cmd>summary{cursor:pointer;color:var(--muted);font-size:var(--fs-meta);min-height:24px}.gd-empty{max-width:620px}.gd-empty h2{font:700 var(--fs-h2)/1.25 var(--sans)}
@media (max-width:680px){.gd{grid-template-columns:1fr;gap:16px}.gd-side{position:static;max-height:none}.gd-page{padding:4px 18px 22px}}
"""

# The Guide's script. Its pages sit as text at the end of the page until the Guide opens. One page shows at a time, and the last one read is
# remembered in this window. A link to another page is an anchor on this one, and the page it names is hidden, so the browser alone would go
# nowhere: `go()` shows the page first. It answers a click. `step()` is Back and Forward, which return to where the reader was; the buttons and ⌘[ and ⌘] call it.
# The search reads titles, headings and the text under each heading; a heading listed for its text is a link to that place.
GUIDE_JS = r"""
(function(){var box=document.getElementById('guide'),KEY='garrick-guide-page',ready=false,pages=[],items=[],texts=null,at=[],now=0,spot=[],shut=null;
function get(){try{return localStorage.getItem(KEY)}catch(e){return null}}
function put(v){try{localStorage.setItem(KEY,v)}catch(e){}}
function show(id){var hit=null;pages.forEach(function(p){if(p.id===id)hit=p});if(!hit)hit=pages[0];
pages.forEach(function(p){p.hidden=p!==hit});items.forEach(function(li){var on=!!hit&&li.dataset.p===hit.id;li.classList.toggle('on',on);if(on){var d=li.closest('details');if(d)d.open=true}
if(on)li.firstElementChild.setAttribute('aria-current','page');else li.firstElementChild.removeAttribute('aria-current')});if(hit)put(hit.id);return hit}
function fold(searching){var d=box.querySelector('.gd-adv');if(!d)return;
if(searching){if(shut===null)shut=!d.open;d.open=true}else if(shut!==null){if(shut&&!d.querySelector('.gd-it.on'))d.open=false;shut=null}}
function words(s){return s.toLowerCase().split(/\s+/).filter(Boolean)}
function has(t,w){t=t.toLowerCase();return w.every(function(x){return t.indexOf(x)>=0})}
function read(){if(texts)return texts;texts={};pages.forEach(function(p){var id=p.id;texts[id]='';
[].forEach.call(p.children,function(el){if(el.tagName==='NAV'||/gd-where/.test(el.className))return;if(/^H[1-3]$/.test(el.tagName)&&el.id)id=el.tagName==='H1'?p.id:el.id;texts[id]=(texts[id]||'')+' '+el.textContent})});return texts}
function find(s){var w=words(s),toc=box.querySelector('.gd-toc'),any=false,t=w.length?read():{};toc.classList.toggle('q',w.length>0);fold(w.length>0);
items.forEach(function(li){var n=0,own=!w.length||has(li.firstElementChild.textContent,w)||has(t[li.dataset.p]||'',w);
li.querySelectorAll('.gd-hs>li').forEach(function(h){var a=h.firstElementChild,m=w.length>0&&(has(a.textContent,w)||has(t[a.getAttribute('href').slice(1)]||'',w));
h.hidden=w.length>0&&!m;if(m)n++});
li.hidden=!(own||n);if(!li.hidden)any=true});
box.querySelectorAll('.gd-sec,.gd-part').forEach(function(s){s.hidden=!s.querySelector('.gd-it:not([hidden])')});
box.querySelector('.gd-none').hidden=any}
function jump(el){if(el.classList.contains('gd-page')&&getComputedStyle(box.querySelector('.gd-side')).position==='sticky')window.scrollTo({top:0,behavior:'instant'});else el.scrollIntoView({block:'start',behavior:'instant'})}
function open(id){var el=reveal(id);if(!el)return null;jump(el);var li=box.querySelector('.gd-it.on'),side=box.querySelector('.gd-side');
if(li&&side){var a=li.getBoundingClientRect(),b=side.getBoundingClientRect();if(a.top<b.top||a.top>b.bottom-40)side.scrollTop+=a.top-b.top-60}return el}
function buttons(){var b=box.querySelector('.gd-back'),f=box.querySelector('.gd-fwd');if(b)b.disabled=now<=0;if(f)f.disabled=now>=at.length-1}
function go(id){var el=open(id);if(el&&id!==at[now]){at=at.slice(0,now+1);at.push(id);spot.length=at.length;now=at.length-1}buttons();return el}
function step(n){var to=now+n;if(to<0||to>=at.length)return;spot[now]=window.scrollY;now=to;open(at[now]);if(spot[now]!=null)window.scrollTo({top:spot[now],behavior:'instant'});buttons()}
function mount(){var src=document.getElementById('guide-src');if(ready||!box||!src)return;ready=true;box.insertAdjacentHTML('beforeend',src.textContent);src.remove();
pages=[].slice.call(box.querySelectorAll('.gd-page'));items=[].slice.call(box.querySelectorAll('.gd-it'));
var q=box.querySelector('.gd-q');if(q){q.addEventListener('input',function(){find(q.value)});
q.addEventListener('keydown',function(e){if(e.key==='Escape'&&q.value){q.value='';find('');e.stopPropagation()}
if(e.key==='Enter'&&q.value){var a=[].filter.call(box.querySelectorAll('.gd-toc a'),function(x){return x.offsetParent})[0];if(a)a.click()}})}
box.addEventListener('click',function(e){var b=e.target.closest('.gd-back,.gd-fwd');if(b){step(b.classList.contains('gd-back')?-1:1);return}
var a=e.target.closest('a[href^="#guide-"]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;e.preventDefault();spot[now]=window.scrollY;go(decodeURIComponent(a.getAttribute('href').slice(1)))});
var first=show(get());at=[first?first.id:''];now=0;buttons()}
function reveal(id){if(!id||id.indexOf('guide-')!==0)return null;mount();var el=document.getElementById(id);if(!el)return null;
var p=el.closest('.gd-page');if(p)show(p.id);return el}
window.GarrickGuide={mount:mount,reveal:reveal,go:go,step:step};
document.addEventListener('keydown',function(e){if(!e.metaKey||e.altKey||e.ctrlKey||e.shiftKey)return;if(e.key==='['){step(-1);e.preventDefault()}if(e.key===']'){step(1);e.preventDefault()}});
function opened(){mount();if(location.hash.indexOf('#guide-')===0)go(location.hash.slice(1))}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',opened);else opened();
})();
"""


# --------------------------------------------------------------------------- the Guide's own page (0.95.0, P4)

GENERATED = ("System", "generated")
PAGE_NAME = "guide.html"
STAMP = ("System", "garrick-version.json")
CHANGELOG = ("System", "garrick-changelog.md")

# The page's colours and type, as the status page sets them, light and dark, so the Guide reads the same in its own window.
PAGE_CSS = r"""
:root{color-scheme:light;--fs-meta:13px;--fs-sub:14px;--fs-body:15px;--fs-h3:17px;--fs-h2:20px;--fs-h1:38px;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
--page:#f4f2ed;--surface:#fbfaf7;--raise:#fff;--ink:#16150f;--ink2:#45443f;--muted:#6b6963;--line:rgba(22,21,15,.10);--grid:#e4e1d9;--accent:#2f5fc4;
--wash:rgba(47,95,196,.09);--shadow:0 1px 2px rgba(22,21,15,.05),0 4px 16px rgba(22,21,15,.04)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0f0f0e;--surface:#1a1a19;--raise:#222120;--ink:#f3f1ec;--ink2:#cfccc4;--muted:#a29f97;
--line:rgba(255,255,255,.09);--grid:#2c2c2a;--accent:#7ea3ee;--wash:rgba(126,163,238,.13);--shadow:none}}
*{box-sizing:border-box}html{scroll-behavior:smooth}input{font-family:inherit}
body{margin:0;background:var(--page);color:var(--ink);font:var(--fs-body)/1.55 var(--sans);-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:2px}
.gd-wrap{padding:20px 28px 40px}
"""


def _ref(ws: Path) -> str:
    """The release the Guide's links into Garrick point at, as the status page says it: from the release notes, or the edge for a clone."""
    try:
        text = ws.joinpath(*CHANGELOG).read_text(encoding="utf-8")
    except (OSError, ValueError):
        text = None
    try:
        stamp = json.loads(ws.joinpath(*STAMP).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stamp = {}
    return release_ref(text, edge=isinstance(stamp, dict) and stamp.get("from") in ("clone", "adopted"))


def page(ws: Path) -> str:
    """The Guide as a page of its own: the tab's body and pages, its style and its script, and nothing else. Its body is marked as the
    Guide's tab, so GUIDE_JS puts the pages in at once."""
    body, held = guide(ws.joinpath(*DOCS), _ref(ws))
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Garrick Guide</title><style>%s%s</style></head><body data-tab="guide"><main class="gd-wrap">%s</main>%s<script>%s</script></body></html>\n'
            % (PAGE_CSS, GUIDE_CSS, body, held, GUIDE_JS))


def write(ws: Path, out: Optional[Path] = None) -> Path:
    """Writes the Guide's page, by default to System/generated/guide.html, whole or not at all (a file beside it, then renamed)."""
    out = out or ws.joinpath(*GENERATED, PAGE_NAME)
    out.parent.mkdir(parents=True, exist_ok=True)
    _clear_left(out.parent)
    fd, tmp = tempfile.mkstemp(prefix=".guide-", suffix=".html", dir=str(out.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(page(ws))
        os.replace(tmp, str(out))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return out


# A file beside the page older than this was left by a run that was killed outright (L7): the app stops a write after 30 seconds.
LEFT_AFTER = 120


def _clear_left(folder: Path) -> None:
    """Removes the `.guide-….html` files a killed run left beside the page. One still being written by another open is younger, and stays."""
    now = time.time()
    for left in folder.glob(".guide-*.html"):
        try:
            if now - left.stat().st_mtime > LEFT_AFTER:
                left.unlink()
        except OSError:
            pass


def _stop(signum, frame):
    raise SystemExit(128 + signum)          # write()'s own clean-up then removes the file beside the page


def main(argv: Optional[List[str]] = None) -> int:
    # The app stops a write that takes too long with SIGTERM (L7): it ends as an exception, so nothing is left beside the page.
    signal.signal(signal.SIGTERM, _stop)
    ap = argparse.ArgumentParser(description="Write the Garrick Guide's own page, System/generated/guide.html.")
    ap.add_argument("--workspace", required=True, help="the workspace's root folder")
    ap.add_argument("--out", help="where to write it, if not System/generated/guide.html")
    a = ap.parse_args(argv)
    write(Path(a.workspace), Path(a.out) if a.out else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
