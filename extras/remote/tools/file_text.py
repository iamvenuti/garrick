"""file_text.py: the process that looks at a project's files for files.py. It never runs inside the service.

One request as JSON on stdin, one answer as JSON on stdout. It runs on the Python macOS ships, with the workspace's
own code beside it: Ask's read server for what a note may show, `garrick_lib.py` for the zones, `extract.py` for Office text.

    list   the plain files under a project's or a thread's folder
    read   a part of one file's text, or a picture of one slide
    whole  the size and the SHA-256 of one file, and on request a copy of it for a download (#951)

It opens every file step by step from the workspace, each step without following a link, so what was checked is what is
read. It writes only in the folder it is given for a picture or a copy, which files.py makes and removes. Standard library only.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import resource
import stat
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path
from xml.parsers import expat

sys.dont_write_bytecode = True

MB = 1024 * 1024
FILE_LIMIT = 64 * MB                # the most an Office file or a PDF may be on the disk
PLAIN_LIMIT = 4 * MB                # and a table of plain text; a note's is Ask's own MAX_FILE
PART_LIMIT = 24 * MB                # the most one part of an Office file may unpack to
PARTS_LIMIT = 64 * MB               # and all the parts that are read, together
UNPACKED_LIMIT = 512 * MB           # what the whole file says it unpacks to
WHOLE_LIMIT = 100 * MB              # and a file that is sent whole
COPY_LIMIT = 96 * MB                # and for a picture, which needs a copy of all of it
ENTRIES = 10000                     # parts in one Office file
CPU = 30                            # seconds of work
PDF_WAIT, DRAW_WAIT = 25, 25        # seconds a PDF's text and a slide's picture may take
LOOKED, DEEP = 20000, 12            # entries one list looks at, and folders below one another
PIXELS, PICTURE = 1200, 700 * 1024  # a picture's longest side, and the size over which it is made a JPEG
TOP_PICTURE = 3 * MB                # a picture larger than this is not sent
PDF_KIND, NOTE_KINDS, TABLE_KINDS = ".pdf", (".md", ".txt"), (".csv",)
CALLED = {"word": "Word", "slides": "PowerPoint", "sheets": "Excel"}
TOO_LARGE = "That file is too large to read here."
TOO_LARGE_TO_SEND = "That file is too large to send. A link takes a file of up to 100 MB."
NOT_TEXT = "The text of that kind of file cannot be read here."
DAMAGED = "That file is damaged, or it is not the kind of file its name says."
LOCKED = "That file is protected by a password, so its text cannot be read here."
EMPTY = "(The file has no text that can be read. It may hold only pictures.)"
NO_SLIDE = "A picture can be made of a slide of a PowerPoint file only. Give the number of a slide it has."
LARGE_PICTURE = "That presentation is too large for a picture of a slide. Its text can still be read."
NO_PICTURE = "No picture of that slide could be made here. Its text can still be read."
PDF_SCRIPT = """
ObjC.import('Foundation'); ObjC.import('PDFKit');
function run() {
  var doc = $.PDFDocument.alloc.initWithData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile);
  if (doc.isNil()) return JSON.stringify({bad: 'damaged'});
  if (doc.isLocked) return JSON.stringify({bad: 'locked'});
  var pages = [], size = 0, n = doc.pageCount;
  for (var i = 0; i < n && size < 4194304; i++) {
    var text = ObjC.unwrap(doc.pageAtIndex(i).string) || '';
    size += text.length; pages.push(text);
  }
  return JSON.stringify({pages: pages, all: n});
}
"""
JPEG_SCRIPT = """
ObjC.import('Foundation'); ObjC.import('AppKit');
function run() {
  var rep = $.NSBitmapImageRep.imageRepWithData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile);
  if (rep.isNil()) return '';
  return ObjC.unwrap(rep.representationUsingTypeProperties(3, $({NSImageCompressionFactor: 0.75})).base64EncodedStringWithOptions(0));
}
"""
# No network and no file written while a file somebody sent is read.
BOX = "(version 1)(allow default)(deny network*)(deny file-write*)"


class Gone(Exception):
    """Not a file this may show. The caller says it as an id that was never given, and never why."""


class Say(Exception):
    """A plain answer about a file the caller may see."""


# ---------------------------------------------------------------- opening, without a link anywhere

FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def kept_out(lib, name: str) -> bool:
    """A folder whose notes no search gives: a cache, build output, a folder that starts with an underscore. recall.zone_entries' rule."""
    return name in lib.SKIP_DIRS or (bool(lib.NOT_LIVE_DIR_RE.match(name)) and name.casefold() != "archive")


def hidden(name: str) -> bool:
    return name.startswith(".") or name in ("", "..") or "/" in name or "\0" in name


class Walk:
    """One zone of the workspace, and the folder of one project or thread in it."""

    def __init__(self, ws: str, zone: str, place, lib):
        self.ws, self.zone, self.lib = Path(os.path.realpath(ws)), zone, lib
        self.place = tuple(place)                                   # the folders from the zone down to the place
        if not self.place or any(hidden(p) for p in self.place) or hidden(zone):
            raise Gone()
        self.zone_dir = self.ws / "Zones" / zone

    def step(self, fd: int, name: str, top: bool = False) -> int:
        """The folder `name` in the open folder, which closes. A folder that is a repository of its own is not the zone's."""
        try:
            new = os.open(name, FOLDER, dir_fd=fd)
        except OSError:
            raise Gone()
        finally:
            os.close(fd)
        if not top and self.foreign(new):
            os.close(new)
            raise Gone()
        return new

    @staticmethod
    def foreign(fd: int) -> bool:
        def there(name):
            try:
                os.stat(name, dir_fd=fd, follow_symlinks=False)
                return True
            except FileNotFoundError:
                return False
        try:
            return there(".git") or (there("VERSION") and there("install.py") and there("template"))
        except OSError:
            return True

    def folder(self, parts=()) -> int:
        """The place's folder, or one below it, open."""
        try:
            fd = os.open(str(self.ws), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            raise Gone()
        fd = self.step(fd, "Zones", top=True)
        fd = self.step(fd, self.zone, top=True)
        for n, name in enumerate(self.place + tuple(parts)):
            if hidden(name) or (n >= len(self.place) and kept_out(self.lib, name)):
                os.close(fd)
                raise Gone()
            fd = self.step(fd, name)
        return fd

    def fits(self, st) -> bool:
        """A plain file with one name. A second name (a hard link) may be in another zone, and nothing says where it is."""
        return stat.S_ISREG(st.st_mode) and st.st_nlink == 1

    def in_zone(self, parts) -> bool:
        return self.lib.zone_of(self.ws, self.zone_dir.joinpath(*self.place, *parts)) == self.zone

    def ignored(self, rels) -> set:
        """Those of the files, as parts below the place, that git leaves out. An answer git cannot give is every one of them."""
        rels = list(rels)
        if not rels:
            return set()
        asked = {}
        for parts in rels:
            path = "/".join(self.place + tuple(parts))
            for form in {path, unicodedata.normalize("NFC", path)}:        # a pattern is written with one form of an accent, a name may have the other
                asked[os.fsencode(form)] = parts
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
        try:
            done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.zone_dir), "check-ignore", "-z", "--stdin"],
                                  input=b"\0".join(asked) + b"\0", capture_output=True, timeout=30, env=env)
        except (OSError, subprocess.SubprocessError):
            return set(rels)
        if done.returncode not in (0, 1):
            return set(rels)
        out = set()
        for raw in done.stdout.split(b"\0"):
            if raw:
                if raw not in asked:
                    return set(rels)
                out.add(asked[raw])
        return out

    def files(self) -> list:
        """[(parts below the place, size, time)] of what may be shown. A project's list has none of its threads' files."""
        found, looked = [], [0]

        def look(parts, fd):
            try:
                with os.scandir(fd) as entries:
                    names = sorted(e.name for e in entries)
                for name in names:
                    looked[0] += 1
                    if looked[0] > LOOKED:
                        return
                    if hidden(name):
                        continue
                    try:
                        st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        threads = not parts and len(self.place) == 1 and name.casefold() == "threads"
                        if threads or kept_out(self.lib, name) or len(parts) >= DEEP:
                            continue
                        try:
                            below = self.step(os.dup(fd), name)
                        except Gone:
                            continue
                        look(parts + (name,), below)
                    elif self.fits(st) and self.in_zone(parts + (name,)):
                        found.append((parts + (name,), st.st_size, st.st_mtime))
            except OSError:
                return
            finally:
                os.close(fd)
        look((), self.folder())
        out = self.ignored(f[0] for f in found)
        return [f for f in found if f[0] not in out]

    def opened(self, parts, may) -> tuple:
        """(the one file, open, its fstat), once it was checked. `may` is asked before anything is said of the file."""
        parts = tuple(parts)
        if not parts or any(hidden(p) for p in parts) or (len(self.place) == 1 and parts[0].casefold() == "threads"):
            raise Gone()
        fd = self.folder(parts[:-1])
        try:
            f = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except OSError:
            raise Gone()
        finally:
            os.close(fd)
        st = os.fstat(f)
        if not self.fits(st):
            os.close(f)
            raise Gone()
        fh = os.fdopen(f, "rb")
        try:
            if not self.in_zone(parts) or self.ignored([parts]) or not may():
                raise Gone()
        except BaseException:
            fh.close()
            raise
        return fh, st

    def whole(self, parts, may, to=None) -> tuple:
        """(the SHA-256 of the one file that was opened and checked, its fstat). The same bytes go to the path `to`, where there is one."""
        fh, st = self.opened(parts, may)
        with fh:
            if st.st_size > WHOLE_LIMIT:
                raise Say(TOO_LARGE_TO_SEND)
            sha, size = hashlib.sha256(), 0
            out = os.fdopen(os.open(str(to), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") if to else None
            try:
                while True:
                    piece = fh.read(MB)
                    if not piece:
                        break
                    size += len(piece)
                    if size > WHOLE_LIMIT:
                        raise Say(TOO_LARGE_TO_SEND)
                    sha.update(piece)
                    if out:
                        out.write(piece)
            finally:
                if out:
                    out.close()
        if size != st.st_size:
            raise Gone()                                            # it is being written
        return sha.hexdigest(), st

    def read(self, parts, limit_of, may) -> tuple:
        """(the file's bytes, its fstat), from the one file that was opened and checked."""
        parts = tuple(parts)
        fh, st = self.opened(parts, may)
        with fh:
            limit = limit_of(parts[-1])
            if st.st_size > limit:
                raise Say(TOO_LARGE)
            data = fh.read(limit + 1)
        if len(data) > limit:
            raise Say(TOO_LARGE)
        return data, st


KEEPS = "deliverables"


def folder_said(place) -> str:
    """A folder of a zone as the owner is told of it."""
    bits = list(place)
    return " / ".join(bits[:1] + (bits[2:] if bits[1:2] == ["Threads"] else bits[1:]))


def way_in(ws, zone, place, lib=None):
    """(the Walk, the folder open) where a file for this place goes, the best first: the thread's own Deliverables, the project's, then the place itself.
    The save asks, and the page before it, so that what the owner is told is what happens."""
    place = list(place)
    for at, deliverables in [(place, True)] + [(place[:1], True)] * (len(place) > 1) + [(place, False)]:
        walk = Walk(ws, zone, at, lib)
        fd = walk.folder()
        if not deliverables:
            return walk, fd
        try:
            found = [n for n in os.listdir(fd) if unicodedata.normalize("NFC", n).casefold() == KEEPS]
        finally:
            os.close(fd)
        for name in found:
            try:
                inner = Walk(ws, zone, at + [name], lib)
                return inner, inner.folder()
            except Gone:
                continue                                            # a link, a file, or a repository of its own: not a folder of this zone
    raise Gone()


def what_it_is(fd) -> str:
    """Which folder an open one is, however it is called: one that is made again in its place is another."""
    st = os.fstat(fd)
    return "%d:%d:%s" % (st.st_dev, st.st_ino, getattr(st, "st_birthtime", ""))


# ---------------------------------------------------------------- text

def no_doctype(data: bytes) -> None:
    """Refuses a part that declares a document type, in whatever encoding: that is where an entity comes from. Stops at the first element."""
    class Done(Exception):
        pass

    def stop(*_):
        raise Done()

    def refuse(*_):
        raise Say(DAMAGED)
    p = expat.ParserCreate()
    p.StartDoctypeDeclHandler, p.StartElementHandler = refuse, stop
    try:
        p.Parse(data, True)
    except Done:
        pass
    except (expat.ExpatError, ValueError, LookupError):         # the last two: an encoding this reader does not have
        raise Say(DAMAGED)


# What some XML reader could take for XML, in any encoding a reader finds by itself: a tag after white space, zero bytes and byte order marks, or EBCDIC.
OPENS_A_TAG = re.compile(rb"[\x00 \t\r\n\xef\xbb\xbf\xfe\xff]*<|\x4c\x6f\xa7\x94")


def package(data: bytes) -> zipfile.ZipFile:
    """An Office file, once its sizes are known to be fair."""
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise Say(LOCKED)
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except Exception:
        raise Say(DAMAGED)
    every = z.infolist()
    if len(every) > ENTRIES or sum(i.file_size for i in every) > UNPACKED_LIMIT:
        raise Say(TOO_LARGE)
    return z


@contextlib.contextmanager
def guarded(ex):
    """extract.py's one way to a part of an Office file, with a limit on all the parts that are read and no document type in any. Both the
    text and the picture read inside it, so that no reader opens a part that was not looked at."""
    own, most, used = ex.part, ex.PART_LIMIT, [0]

    def part(z, name, needed=True):
        try:
            info = z.getinfo(name)
        except KeyError:
            return own(z, name, needed)
        used[0] += info.file_size
        if info.file_size > PART_LIMIT or used[0] > PARTS_LIMIT:
            raise Say(TOO_LARGE)
        no_doctype(z.read(info))
        return own(z, name, needed)
    ex.part, ex.PART_LIMIT = part, min(most, PART_LIMIT)
    try:
        yield
    except (Say, Gone):
        raise
    except MemoryError:
        raise Say(TOO_LARGE)
    except Exception:
        raise Say(DAMAGED)
    finally:
        ex.part, ex.PART_LIMIT = own, most


def office(ex, kind: str, data: bytes) -> str:
    """The text by extract.py's own readers."""
    z = package(data)
    with guarded(ex):
        return ex.READERS[kind](z)


def boxed(script: str, data: bytes, wait: int) -> str:
    """What one of the Mac's own frameworks says of a file, by a script in a sandbox with no network and no file written. It opens no window."""
    if not all(os.access(p, os.X_OK) for p in ("/usr/bin/osascript", "/usr/bin/sandbox-exec")):
        raise Say(NOT_TEXT)
    done = subprocess.run(["/usr/bin/sandbox-exec", "-p", BOX, "/usr/bin/osascript", "-l", "JavaScript", "-e", script],
                          input=data, capture_output=True, timeout=wait)
    return done.stdout.decode("utf-8", "replace").strip() if done.returncode == 0 else ""


def pdf(data: bytes) -> str:
    """The text of a PDF by the Mac's own PDF code, page by page. It needs no window and no app."""
    if b"%PDF-" not in data[:1024]:
        raise Say(DAMAGED)
    try:
        got = json.loads(boxed(PDF_SCRIPT, data, PDF_WAIT) or '{"bad": "damaged"}')
    except subprocess.TimeoutExpired:
        raise Say(TOO_LARGE)
    except (OSError, ValueError):
        raise Say(DAMAGED)
    if got.get("bad"):
        raise Say(LOCKED if got["bad"] == "locked" else DAMAGED)
    pages = got.get("pages") or []
    if not any(p.strip() for p in pages):
        return ""
    text = "\n\n".join("## Page %d\n%s" % (n, p.strip()) for n, p in enumerate(pages, 1))
    return text + ("\n\n(The rest of the text is not taken out: the file is very long.)" if len(pages) < int(got.get("all") or 0) else "")


def table(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data:
        raise Say(DAMAGED)
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def note(sc, lib, data: bytes, plain: bool) -> str:
    """A note's text as `read` gives it, never its frontmatter."""
    text = data.decode("utf-8", "replace")
    return text if plain or not lib.parse_frontmatter_text(text) else sc._body(text)


# ---------------------------------------------------------------- a picture of a slide

OUTSIDE = re.compile(r"\s*(?:[A-Za-z][A-Za-z0-9+.-]*:|//|\\\\)")


def inside_only(ex, body: bytes) -> bytes:
    """A part's list of links, made again with only those that stay in the file. Nothing else that stood in it is kept."""
    root = ex.ET.fromstring(body)
    if root.tag != ex.PR + "Relationships":
        raise Say(DAMAGED)
    ex.ET.register_namespace("", ex.PR[1:-1])
    out = ex.ET.Element(root.tag)
    for link in root:
        if link.tag != ex.PR + "Relationship" or (link.get("TargetMode") or "Internal") != "Internal" or OUTSIDE.match(link.get("Target") or ""):
            continue
        ex.ET.SubElement(out, link.tag, {k: link.get(k) for k in ("Id", "Type", "Target") if link.get(k) is not None})
    return ex.ET.tostring(out, encoding="utf-8", xml_declaration=True)


# An SVG picture is made again from what is listed here and nothing else, so that what is handed on names nothing outside itself. What draws nothing (a title, an
# editor's own notes) is left out; anything else that is not on the list gets no picture of the slide.
SVG, XLINK, XMLNS = "{http://www.w3.org/2000/svg}", "{http://www.w3.org/1999/xlink}", "{http://www.w3.org/XML/1998/namespace}"
SVG_DRAWN = frozenset("""svg g defs symbol use path rect circle ellipse line polyline polygon text tspan textPath image linearGradient radialGradient stop pattern
    clipPath mask marker style filter feBlend feColorMatrix feComponentTransfer feComposite feDropShadow feFlood feFuncA feFuncB feFuncG feFuncR feGaussianBlur
    feMerge feMergeNode feMorphology feOffset""".split())
SVG_SAID = frozenset(("title", "desc", "metadata"))                  # words about the picture, which are not drawn
SVG_WORDS = frozenset(("text", "tspan", "textPath"))
SVG_STYLES = frozenset("""alignment-baseline baseline-shift clip-path clip-rule color color-interpolation color-interpolation-filters display dominant-baseline fill
    fill-opacity fill-rule filter flood-color flood-opacity font-family font-size font-stretch font-style font-variant font-weight isolation kerning letter-spacing
    marker-end marker-mid marker-start mask mask-type mix-blend-mode opacity overflow paint-order shape-rendering stop-color stop-opacity stroke stroke-dasharray
    stroke-dashoffset stroke-linecap stroke-linejoin stroke-miterlimit stroke-opacity stroke-width text-anchor text-decoration text-rendering transform-origin
    vector-effect visibility white-space word-spacing writing-mode""".split())
SVG_ATTRIBUTES = SVG_STYLES | frozenset("""amplitude class clipPathUnits cx cy d dx dy exponent filterUnits fr fx fy gradientTransform gradientUnits height id in in2
    intercept k1 k2 k3 k4 lengthAdjust markerHeight markerUnits markerWidth maskContentUnits maskUnits mode offset operator orient pathLength patternContentUnits
    patternTransform patternUnits points preserveAspectRatio primitiveUnits r radius refX refY result rotate rx ry slope spreadMethod startOffset stdDeviation
    tableValues textLength transform type values version viewBox width x x1 x2 y y1 y2""".split())
SVG_CALLS = frozenset("matrix translate scale rotate skewX skewY rgb rgba hsl hsla".split())
SVG_HERE = re.compile(r"""url\(\s*(["']?)#[\w.:-]+\1\s*\)""")
SVG_VALUE = re.compile(r"""[\w\s.,;%#+()'"!*&-]*""")
SVG_PICTURE = re.compile(r"data:image/(?:png|jpeg|jpg|gif);base64,[A-Za-z0-9+/=\s]+")
CSS_RULE = re.compile(r"([\w\s.,#*>-]+)\{([^{}]*)\}")


def svg_value(text: str) -> str:
    """A value that can name only a thing in the same picture, or nothing."""
    rest = SVG_HERE.sub(" ", text)
    if not SVG_VALUE.fullmatch(rest) or any(f not in SVG_CALLS for f in re.findall(r"([\w-]*)\s*\(", rest) if f):
        raise Say(NO_PICTURE)
    return text


def svg_style(text: str) -> str:
    """The declarations of a style that are on the list."""
    out = []
    for one in text.split(";"):
        name, colon, value = one.partition(":")
        if colon and name.strip().lower() in SVG_STYLES:
            out.append("%s:%s" % (name.strip().lower(), svg_value(value.strip())))
        elif re.search(r"url|import|expression|\\|@", one, re.I):
            raise Say(NO_PICTURE)
    return ";".join(out)


def svg_sheet(text: str) -> str:
    """A style element, when it is plain rules and nothing else: no rule that starts with @, and no escape."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    if CSS_RULE.sub("", text).strip():
        raise Say(NO_PICTURE)
    return "".join("%s{%s}" % (" ".join(who.split()), svg_style(what)) for who, what in CSS_RULE.findall(text))


def svg_made_again(ex, body: bytes) -> bytes:
    """The same picture from the elements, attributes and values on the lists. A document type goes: the line that programs write names a file on the web, and
    nothing here asks for it. One with declarations of its own, an entity's place, gets no picture."""
    if opening(body)[1] == "declares":
        raise Say(NO_PICTURE)
    try:
        root = ex.ET.fromstring(body)                               # an entity that is not XML's own is an error here
    except (ex.ET.ParseError, ValueError, LookupError):
        raise Say(NO_PICTURE)

    def again(old):
        name = old.tag[len(SVG):]
        new = ex.ET.Element(old.tag)
        for key, value in old.attrib.items():
            if key in ("href", XLINK + "href"):
                if not re.fullmatch(r"\s*#[\w.:-]+\s*", value) and not (name == "image" and SVG_PICTURE.fullmatch(value.strip())):
                    raise Say(NO_PICTURE)
                new.set(key, value)
            elif key == "style":
                new.set(key, svg_style(value))
            elif key in SVG_ATTRIBUTES:
                new.set(key, svg_value(value))
            elif key == XMLNS + "space" and value in ("default", "preserve"):
                new.set(key, value)
        if name == "style":
            if len(old):
                raise Say(NO_PICTURE)
            new.text = svg_sheet(old.text or "")
            return new
        words = name in SVG_WORDS
        new.text = old.text if words else None
        for child in old:
            tag = child.tag if isinstance(child.tag, str) else ""
            if tag.startswith(SVG) and tag[len(SVG):] in SVG_DRAWN:
                made = again(child)
                new.append(made)
                made.tail = child.tail if words else None
                continue
            if not tag.startswith("{") or tag.startswith(SVG) and tag[len(SVG):] not in SVG_SAID:
                raise Say(NO_PICTURE)
            if words and child.tail:                               # what stood after a part that is left out
                if len(new):
                    new[-1].tail = (new[-1].tail or "") + child.tail
                else:
                    new.text = (new.text or "") + child.tail
        return new
    if root.tag != SVG + "svg":
        raise Say(NO_PICTURE)
    ex.ET.register_namespace("", SVG[1:-1])
    ex.ET.register_namespace("xlink", XLINK[1:-1])
    try:
        return ex.ET.tostring(again(root), encoding="utf-8", xml_declaration=True)
    except RecursionError:                                          # groups in groups, thousands deep
        raise Say(NO_PICTURE)


def opening(data: bytes) -> tuple:
    """(the name of the first element or "", "none", "names" or "declares": its document type). `declares` is one with declarations inside it.
    No name means that the part is not XML as far as its first element."""
    got, typed = [], ["none"]

    class Done(Exception):
        pass

    def first(name, *_):
        got.append(name)
        raise Done()

    def doctype(name, system, public, inside):
        typed[0] = "declares" if inside else "names"
    p = expat.ParserCreate(namespace_separator="}")
    p.StartDoctypeDeclHandler, p.StartElementHandler = doctype, first
    try:
        p.Parse(data, True)
    except Done:
        return got[0], typed[0]
    except (expat.ExpatError, ValueError, LookupError):
        pass
    return "", typed[0]


def kinds(ex, z: zipfile.ZipFile):
    """name -> what the file's own list of content types calls that part, in small letters, or "" for one it does not name."""
    info = next((i for i in z.infolist() if i.filename.lower() == "[content_types].xml"), None)
    if info is None:
        raise Say(DAMAGED)
    body = z.read(info)
    no_doctype(body)
    by_end, by_name = {}, {}
    try:
        listed = ex.ET.fromstring(body)
    except (ex.ET.ParseError, ValueError, LookupError):
        raise Say(DAMAGED)
    for el in listed:
        kind = (el.get("ContentType") or "").split(";")[0].strip().lower()
        if el.get("Extension"):
            by_end[el.get("Extension").lower()] = kind
        elif el.get("PartName"):
            by_name[el.get("PartName").lstrip("/").lower()] = kind
    return lambda name: by_name.get(name.lower()) or by_end.get(name.lower().rpartition("/")[2].rpartition(".")[2] if "." in name.rpartition("/")[2] else "") or ""


# The first box of a film (MP4, MOV): its length, then its name. No XML in any encoding opens so.
FILM = re.compile(rb"\x00[\x00-\xff]{3}(?:ftyp|moov|mdat|wide|free|skip|pnot)")


def handed_on(ex, name: str, kind: str, body: bytes) -> bytes:
    """A part as the drawing program gets it, or the refusal. The parts the list of content types calls XML, and the ones it does not name, have no document type.
    An SVG picture is known by its own first element, whatever its name or type says, and is made again. A part that opens a tag and cannot be read
    as XML is refused, whatever it is called: the program that draws may read it more loosely."""
    named_xml = name.endswith((".xml", ".rels", ".vml"))
    called_svg = kind == "image/svg+xml" or name.endswith(".svg")
    if not (named_xml or called_svg or kind.endswith("/xml") or kind.endswith("+xml") or OPENS_A_TAG.match(body)):
        return body
    first, typed = opening(body)
    if called_svg or first.rpartition("}")[2].lower() == "svg":
        return svg_made_again(ex, body)
    if named_xml:
        no_doctype(body)
        return body
    if typed == "none" and (first or FILM.match(body) and kind and not kind.endswith(("/xml", "+xml"))):
        return body
    raise Say(NO_PICTURE)


def one_slide(data: bytes, ex, number: int, to) -> None:
    """Writes to `to`, a file or a path, the same presentation with one slide in its list, so that the first slide drawn is the one asked for.
    Every link to something outside the file is taken out, no part with a document type is handed on, and an SVG picture is made again (`handed_on`)."""
    z = package(data)
    if sum(i.file_size for i in z.infolist()) > COPY_LIMIT:
        raise Say(LARGE_PICTURE)
    with guarded(ex):
        main = ex.main_part(z, "ppt/presentation.xml")
        found = ex.rels(z, main)
        ex.part(z, main)
        text = z.read(main).decode("utf-8")
        lst = re.search(r"<((?:\w+:)?)sldIdLst\b[^>]*>(.*?)</\1sldIdLst>", text, re.S)
        ids = re.findall(r"<(?:\w+:)?sldId\b(?:[^>]*/>|[^>]*>.*?</(?:\w+:)?sldId>)", lst.group(2), re.S) if lst else []
        if not 1 <= number <= len(ids):
            raise Say(NO_SLIDE)
        text = text[:lst.start(2)] + ids[number - 1] + text[lst.end(2):]
        slide = next((found[r][1] for r in re.findall(r'\b\w+:id="([^"]+)"', ids[number - 1]) if r in found), "")
        kind = kinds(ex, z)
        with zipfile.ZipFile(to, "w") as new:
            for info in z.infolist():
                name = info.filename.lower()
                body = handed_on(ex, name, kind(name), z.read(info))
                if info.filename == main:
                    body = text.encode("utf-8")
                elif name.endswith(".rels"):
                    body = inside_only(ex, body)
                elif info.filename == slide:                            # a hidden slide is drawn too
                    body = re.sub(rb"(<(?:\w+:)?sld\b[^>]*?)\sshow=\"(?:0|false)\"", rb"\1", body, count=1)
                new.writestr(info.filename, body)


def picture(data: bytes, ex, number: int, work: Path) -> tuple:
    """(the picture's type, its bytes), drawn by Quick Look, which opens no window and needs no PowerPoint. qlmanage makes a sandbox of its own
    and does not start inside another, so it is the one program here that BOX does not hold."""
    if not os.access("/usr/bin/qlmanage", os.X_OK):
        raise Say(NO_PICTURE)
    src = work / "slide.pptx"
    one_slide(data, ex, number, str(src))
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        subprocess.run(["/usr/bin/qlmanage", "-t", "-s", str(PIXELS), "-o", str(work), str(src)], timeout=DRAW_WAIT, **quiet)
        body, kind = (work / "slide.pptx.png").read_bytes(), "image/png"
        if len(body) > PICTURE:
            body, kind = base64.b64decode(boxed(JPEG_SCRIPT, body, DRAW_WAIT)), "image/jpeg"
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Say(NO_PICTURE)
    if not body or len(body) > TOP_PICTURE:
        raise Say(NO_PICTURE)
    return kind, body


# ---------------------------------------------------------------- the two requests

def shown(inert, parts) -> str:
    """A file's name for an answer: on one line, and unable to open or close a tag."""
    return inert("".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in "/".join(parts)))


def called(ex, name: str) -> str:
    suffix = os.path.splitext(name)[1].lower()
    if suffix in ex.KINDS:
        return CALLED[ex.KINDS[suffix]]
    return {".pdf": "PDF", ".md": "Markdown", ".txt": "text", ".csv": "CSV"}.get(suffix) or \
        (suffix[1:] if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix) else "file")


def day(when: float) -> str:
    try:
        return datetime.date.fromtimestamp(when).isoformat()
    except (OverflowError, ValueError, OSError):
        return "no date"


def answer(ask: dict) -> dict:
    ws = Path(ask["workspace"])
    sys.path[:0] = [str(ws / "System" / "status"), str(ws / "System" / "tools")]
    import ask_tools
    import extract as ex
    import garrick_lib as lib
    walk = Walk(str(ws), ask["zone"], ask["place"], lib)
    if ask["do"] == "list":
        return {"files": [{"parts": list(parts), "name": shown(ask_tools.inert, parts), "kind": called(ex, parts[-1]), "size": size, "day": day(when),
                           "when": when} for parts, size, when in walk.files()]}
    parts = tuple(ask["parts"])
    if not parts:
        raise Gone()
    name = parts[-1]
    suffix = os.path.splitext(name)[1].lower()
    sc = ask_tools.scope_mod()

    def limit_of(_):
        return sc.MAX_FILE if suffix in NOTE_KINDS else PLAIN_LIMIT if suffix in TABLE_KINDS else FILE_LIMIT

    conv = ask_tools.Conversation(ws, Path(ask["state"]), ask["zone"])

    def may():
        """A note is shown only where Ask's `read` would show it. Any other gets the words of an id that was never given, whatever its size."""
        return suffix not in NOTE_KINDS or conv.describe("/".join(("Zones", ask["zone"]) + walk.place + parts)) is not None
    head = {"name": shown(ask_tools.inert, parts), "kind": called(ex, name)}
    if ask["do"] == "whole":
        sha, st = walk.whole(parts, may, Path(ask["work"]) / "whole" if ask.get("copy") else None)
        return dict(head, size=st.st_size, day=day(st.st_mtime), sha256=sha, file=unicodedata.normalize("NFC", name))
    data, st = walk.read(parts, limit_of, may)
    head = dict(head, size=st.st_size, day=day(st.st_mtime))
    if ask.get("slide") is not None:
        number = ask["slide"]
        if ex.KINDS.get(suffix) != "slides" or isinstance(number, bool) or not isinstance(number, int):
            raise Say(NO_SLIDE)
        kind, body = picture(data, ex, number, Path(ask["work"]))
        return dict(head, picture=base64.b64encode(body).decode("ascii"), type=kind)
    if suffix in NOTE_KINDS:
        text = note(sc, lib, data, suffix != ".md")
    elif suffix in TABLE_KINDS:
        text = table(data)
    elif suffix in ex.KINDS:
        text = office(ex, ex.KINDS[suffix], data)
    elif suffix == PDF_KIND:
        text = pdf(data)
    else:
        raise Say(NOT_TEXT)
    if len(text) > ex.TEXT_LIMIT:
        text = text[:ex.TEXT_LIMIT] + "\n\n(The rest of the text is not taken out: the file is very long.)"
    return dict(head, text=conv.part(ask_tools.inert(text.strip()) or EMPTY, {"offset": ask.get("offset")}))


def main() -> int:
    resource.setrlimit(resource.RLIMIT_CPU, (CPU, CPU + 5))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    ask = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    out = sys.stdout
    sys.stdout = sys.stderr                                          # nothing the workspace's code prints is part of the answer
    try:
        got = answer(ask)
    except Gone:
        got = {"gone": True}
    except Say as e:
        got = {"say": str(e)}
    out.write(json.dumps(got))
    out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
