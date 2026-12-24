"""file_text.py: the process that looks at a project's files for files.py. It never runs inside the service.

One request as JSON on stdin, one answer as JSON on stdout. It runs on the Python macOS ships, with the workspace's
own code beside it: Ask's read server for what a note may show, `garrick_lib.py` for the zones, `extract.py` for Office text.

    list   the plain files under a project's or a thread's folder
    read   a part of one file's text, or a picture of one slide

It opens every file step by step from the workspace, each step without following a link, so what was checked is what is
read. It writes only in the folder it is given for a picture, which files.py makes and removes. Standard library only.
"""

from __future__ import annotations

import base64
import contextlib
import datetime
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

    def read(self, parts, limit_of, may) -> tuple:
        """(the file's bytes, its fstat), from the one file that was opened and checked. `may` is asked before anything is said of the file."""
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
        with os.fdopen(f, "rb") as fh:
            if not self.in_zone(parts) or self.ignored([parts]) or not may():
                raise Gone()
            limit = limit_of(parts[-1])
            if st.st_size > limit:
                raise Say(TOO_LARGE)
            data = fh.read(limit + 1)
        if len(data) > limit:
            raise Say(TOO_LARGE)
        return data, st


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


def one_slide(data: bytes, ex, number: int, to) -> None:
    """Writes to `to`, a file or a path, the same presentation with one slide in its list, so that the first slide drawn is the one asked for.
    Every link to something outside the file is taken out, and no part with a document type is handed on."""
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
        with zipfile.ZipFile(to, "w") as new:
            for info in z.infolist():
                body, name = z.read(info), info.filename.lower()
                if name.endswith((".xml", ".rels", ".vml")):
                    no_doctype(body)
                elif OPENS_A_TAG.match(body):                              # the list of content types can call a part of any name XML
                    try:
                        no_doctype(body)
                    except Say:
                        raise Say(NO_PICTURE)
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
    data, st = walk.read(parts, limit_of, may)
    head = {"name": shown(ask_tools.inert, parts), "kind": called(ex, name), "size": st.st_size, "day": day(st.st_mtime)}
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
