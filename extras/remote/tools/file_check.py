"""file_check.py: the process that says whether a file from a chat may come into the workspace (#1017). It never runs inside the service.

One request as JSON on stdin (`path`, the file where the service put it, and `name`, the name it will have), one answer as JSON on stdout:
{"kind": ..., "note": ...} for a file that may go on, else {"say": the reason}. files_in.py starts it with a limit on time and on memory
and ends it with everything it started. It opens one file, reads it, and writes nothing.

**The type is read from the content** and the name's ending must agree. Everything that is not known to be harmless is refused:

    xlsx docx pptx   a zip with fair sizes, plain names, no link and no password. Every part is of a kind on the list below. No macro, no
                     embedded program or object, no ActiveX, no add-in, no data connection, no DDE, no link to an outside file. An outside
                     link is allowed for one thing: a plain hyperlink to a web page or a mail address. An embedded workbook is allowed
                     for one thing: the numbers of a chart, and it is checked as any workbook is, with nothing embedded in it.
    pdf              no script, no action that starts a program or fetches a file, no embedded file, no password. The file is read whole,
                     object by object. A part that is packed in a way not read here is refused, because it cannot be looked into.
    png jpg          the picture's own structure, from its first byte
    csv txt          UTF-8 with no control characters. A CSV cell that opens as a formula is let through and said in the answer (`note`); one
                     that calls another program (DDE) is refused.

It is a check for what is known to do harm, not a virus scanner. Standard library only, on the Python macOS ships.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import resource
import stat
import struct
import sys
import zipfile
import zlib
from xml.parsers import expat

sys.dont_write_bytecode = True

MB = 1024 * 1024
FILE_LIMIT = 25 * MB
ENTRIES = 5000                      # parts in one Office file
PART_LIMIT = 64 * MB                # what one part may unpack to
UNPACKED_LIMIT = 200 * MB           # and all of them
RATIO, RATIO_FROM = 200, 5 * MB     # how many times smaller a part may be packed, for one that unpacks to more than this
CPU = 40                            # seconds of work

KINDS = {".xlsx": "xlsx", ".docx": "docx", ".pptx": "pptx", ".pdf": "pdf", ".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".csv": "csv", ".txt": "txt"}
CALLED = {"xlsx": "an Excel workbook", "docx": "a Word document", "pptx": "a PowerPoint presentation", "pdf": "a PDF", "png": "a PNG picture",
          "jpg": "a JPG picture", "zip": "a zip archive", "ole": "an old Office file or one with a password", "program": "a program",
          "text": "plain text", "other": "none of the kinds that can be saved"}

NOT_TAKEN = "That kind of file cannot be saved. It can be .xlsx, .docx, .pptx, .pdf, .png, .jpg, .csv or .txt."
NOT_THE_NAME = "The name ends in %s, but the content is %s."
TOO_LARGE = "That file is too large, or it unpacks to too much."
DAMAGED = "That file is damaged, or it is not made as its kind is."
LOCKED = "That file is protected by a password, so it cannot be checked."
MACRO = "That file holds a macro."
EMBEDDED = "That file holds an embedded file, program or object."
CONTROL = "That file holds a control or an add-in."
CONNECTED = "That file has a data connection, or a formula that asks another program or the web."
OUTSIDE = "That file has a link to an outside file. Only a plain link to a web page or a mail address is allowed."
UNKNOWN_PART = "That file holds a part that is not known to be safe."
SCRIPT = "That PDF holds a script or an action that starts something."
PDF_FILE = "That PDF holds another file."
PDF_SHUT = "That PDF has parts that cannot be looked into."
NOT_UTF8 = "That text is not plain UTF-8."
FORMULAS = "Some cells of this CSV open with a formula sign. A spreadsheet program may run them as formulas."


class Say(Exception):
    """Why a file is refused."""


# ---------------------------------------------------------------- an Office file

BEHIND = "That picture has something else behind it, such as the film of a live photo. Save it again as a plain picture."
TAIL_MOST = 16384                   # the small tail that some phones write after a photo
PROGRAM = (b"MZ", b"\x7fELF", b"\xfe\xed\xfa", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"#!", b"PK\x03\x04", b"PK\x05\x06",
           b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", b"%PDF-", b"Rar!", b"7z\xbc\xaf")
MAIN = {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml": "xlsx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml": "docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml": "pptx"}
VML = "application/vnd.openxmlformats-officedocument.vmldrawing"
BOOK = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
RELS = "application/vnd.openxmlformats-package.relationships+xml"
# Parts that are neither XML nor a picture, a sound or a film, and that programs write into ordinary files.
PLAIN_PARTS = frozenset(("application/vnd.openxmlformats-officedocument.spreadsheetml.printersettings",
                         "application/vnd.openxmlformats-officedocument.wordprocessingml.printersettings",
                         "application/vnd.openxmlformats-officedocument.presentationml.printersettings",
                         "application/vnd.openxmlformats-officedocument.obfuscatedfont", "application/x-fontdata"))
# What a content type or a kind of link says when the part does something. The first word found decides the reason.
BAD_KINDS = ((re.compile(r"macro|vba|xlm|keymapcustomization|attachedtoolbars"), MACRO),
             (re.compile(r"activex|/control|ctrlprop|controlproperties|webextension|customui|/ui/|extensibility|userform"), CONTROL),
             (re.compile(r"connections|querytable|powerpivot|datamodel|mailmerge|recipientdata|externallink"), CONNECTED),
             (re.compile(r"oleobject|afchunk|package$|embed(?!ding\+xml)"), EMBEDDED),
             (re.compile(r"attachedtemplate|subdocument|/frame$|dialogsheet"), OUTSIDE))
BAD_ELEMENTS = {"oleObj": EMBEDDED, "oleObject": EMBEDDED, "oleObjects": EMBEDDED, "OLEObject": EMBEDDED, "altChunk": EMBEDDED,
                "ddeLink": CONNECTED, "oleLink": CONNECTED, "externalReference": CONNECTED, "dbPr": CONNECTED, "webPr": CONNECTED, "olapPr": CONNECTED,
                "control": CONTROL, "controls": CONTROL, "ocx": CONTROL, "webextension": CONTROL, "script": SCRIPT.replace("PDF", "file"),
                "foreignObject": CONTROL, "subDoc": OUTSIDE, "attachedTemplate": OUTSIDE}
OFFICE_NS = re.compile(r"schemas\.(?:openxmlformats|microsoft)\.|purl\.oclc\.org/ooxml|schemas-microsoft-com|w3\.org/2000/svg")
FORMULA = frozenset(("f", "definedName", "formula", "formula1", "formula2", "calculatedColumnFormula", "totalsRowFormula", "FmlaMacro", "FmlaLink", "FmlaRange"))
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
ASKS = re.compile(r"(?i)(?<!\w)(?:_xlfn\.|_xludf\.)*(?:WEBSERVICE|RTD|IMAGE|CALL|REGISTER(?:\.ID)?|EXEC|EVALUATE|SQL\.REQUEST|DDE|INITIATE|EXECUTE|POKE)\s*\(")
FIELD_BAD = frozenset(("DDE", "DDEAUTO", "LINK", "INCLUDETEXT", "INCLUDEPICTURE", "INCLUDE", "IMPORT", "DATABASE", "RD", "EMBED", "CONTROL", "MACROBUTTON",
                       "HTMLACTIVEX"))
EVENT = re.compile(r"(?i)on\w{3,}\Z")
LINKING = frozenset(("hyperlink", "hlinkClick", "hlinkHover", "hlinkMouseOver"))
SAFE_ACTION = re.compile(r"(?i)ppaction://(?:hlinksldjump|hlinkshowjump|noaction|media|customshow)(?:\?.*)?\Z")
WEB = re.compile(r"(?i)(?:https?://[^\s\\]+|mailto:[^\s\\]+)\Z")
SCHEME = re.compile(r"\s*(?:[A-Za-z][A-Za-z0-9+.-]*:|//|\\\\)")


def zip_of(data: bytes, inner: bool = False) -> zipfile.ZipFile:
    """The package, once its list of parts is fair: sizes, names, no link, no password, nothing beside it in the file."""
    if data[:4] != b"PK\x03\x04" or data[-22:-18] != b"PK\x05\x06":        # the zip is the whole file: nothing before it, no words after it
        raise Say(DAMAGED)
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except Exception:
        raise Say(DAMAGED)
    every = z.infolist()
    if len(every) > ENTRIES or sum(i.file_size for i in every) > UNPACKED_LIMIT:
        raise Say(TOO_LARGE)
    seen, end = set(), 0
    for i in sorted(every, key=lambda i: i.header_offset):
        name = i.orig_filename
        bits = name.split("/")
        if (not name or name.startswith("/") or "\\" in name or ":" in name or ".." in bits or any(ord(c) < 32 or ord(c) == 127 for c in name)
                or name.casefold() in seen or stat.S_ISLNK(i.external_attr >> 16)):
            raise Say(DAMAGED)
        seen.add(name.casefold())
        if i.flag_bits & 0x41:
            raise Say(LOCKED)
        if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or i.header_offset < end:           # parts that lie over one another
            raise Say(DAMAGED)
        end = i.header_offset + 30 + i.compress_size
        if i.file_size > PART_LIMIT or i.file_size > RATIO_FROM and i.file_size > RATIO * max(1, i.compress_size):
            raise Say(TOO_LARGE)
    return z


def unpacked(z: zipfile.ZipFile, info) -> bytes:
    """One part, whole, of the size the list gave and with the checksum it gave."""
    try:
        with z.open(info) as f:
            body = f.read(info.file_size + 1)
            more = f.read(1)
    except MemoryError:
        raise Say(TOO_LARGE)
    except Exception:
        raise Say(DAMAGED)
    if len(body) != info.file_size or more:
        raise Say(DAMAGED)
    return body


def reason_of(kind: str):
    kind = kind.lower()
    return next((why for words, why in BAD_KINDS if words.search(kind)), None)


class Fields:
    """The fields of a Word part: the first word of each, however it is cut into runs and whatever is nested in it."""

    def __init__(self):
        self.open = []                                              # one [the words so far, still in the instruction] for each open field

    def begin(self):
        if self.open and self.open[-1][1] and not re.match(r"\s*(?:=|\S+\s)", self.open[-1][0]):
            raise Say(CONNECTED)                                    # its name comes from another field: what it does cannot be known
        self.open.append(["", True])

    def said(self, text):
        if self.open:
            if self.open[-1][1]:
                self.open[-1][0] += text
        else:
            self.look(text)

    def separate(self):
        if self.open:
            self.open[-1][1] = False
            self.look(self.open[-1][0])

    def end(self):
        if self.open:
            self.look(self.open.pop()[0])

    @staticmethod
    def look(text):
        word = re.match(r"[\s\"\\]*([^\s\"\\]*)", text).group(1).upper()
        if word in FIELD_BAD:
            raise Say(CONNECTED)


def formula(text: str) -> None:
    """A formula that asks another program (`cmd|'/C calc'!A0`) or the web."""
    bare = QUOTED.sub(" ", text)
    sheets = "".join(m.group() for m in QUOTED.finditer(text) if m.group()[0] == "'")
    if '"' in bare or "'" in bare:
        bare = text                                                 # a quote that does not end: nothing is taken out
    if "|" in bare + sheets or ASKS.search(bare):
        raise Say(CONNECTED)


def look_at_xml(body: bytes, svg: bool = False, outside=frozenset()) -> None:
    """One XML part: no document type, nothing that does something, no formula and no field that asks outside. `outside` holds the ids of its links to
    the web, which only a hyperlink may use."""
    fields, words, taken = Fields(), [None], []

    def doctype(name, system, public, inside):
        if inside or not svg:
            raise Say(DAMAGED)

    def start(name, attrs):
        where, _, local = name.rpartition("}")
        if local in BAD_ELEMENTS and (not where or OFFICE_NS.search(where)):
            raise Say(BAD_ELEMENTS[local])
        for key, value in attrs.items():
            short = key.rpartition("}")[2]
            if short == "macro" and value.strip() or short in ("onLoad", "onAction", "onload", "onclick") or EVENT.match(short) and (svg or "vml" in where):
                raise Say(MACRO)
            if value in outside and local not in LINKING and (short == "relid" or key.rpartition("}")[0].endswith("/relationships")):
                raise Say(OUTSIDE)
            if short == "action" and value.strip() and value.lower().startswith("ppaction:") and not SAFE_ACTION.match(value):
                raise Say(OUTSIDE)
            if short in ("vbProcedure", "xlm") and value.strip().lower() in ("1", "true"):
                raise Say(MACRO)
            if short in ("src", "href") and (svg or "schemas-microsoft-com" in where or "vml" in where) and SCHEME.match(value) \
                    and not value.lstrip().lower().startswith("data:image/") and not (short == "href" and WEB.match(value.strip()) and not svg):
                raise Say(OUTSIDE)
        if local == "cacheSource" and attrs.get("type") == "external":
            raise Say(CONNECTED)
        if local == "definedName" and re.match(r"(?i)(?:_xlnm\.)?auto_(?:open|close|activate|deactivate)", attrs.get("name", "")):
            raise Say(MACRO)
        if local == "fldSimple":
            Fields.look(next((v for k, v in attrs.items() if k.rpartition("}")[2] == "instr"), ""))
        elif local == "fldChar":
            how = next((v for k, v in attrs.items() if k.rpartition("}")[2] == "fldCharType"), "")
            {"begin": fields.begin, "separate": fields.separate, "end": fields.end}.get(how, lambda: None)()
        if local in FORMULA or local in ("instrText", "delInstrText"):
            words[0], taken[:] = local, []

    def data(text):
        if words[0]:
            taken.append(text)

    def end(name):
        local = name.rpartition("}")[2]
        if words[0] == local:
            text = "".join(taken)
            words[0] = None
            if local in ("instrText", "delInstrText"):
                fields.said(text)
            elif local == "FmlaMacro" and text.strip():
                raise Say(MACRO)
            else:
                formula(text)

    p = expat.ParserCreate(namespace_separator="}")
    p.buffer_text = True
    p.StartDoctypeDeclHandler, p.StartElementHandler, p.CharacterDataHandler, p.EndElementHandler = doctype, start, data, end
    try:
        p.Parse(body, True)
    except (expat.ExpatError, ValueError, LookupError):
        raise Say(DAMAGED)
    for left in fields.open:
        fields.look(left[0])


def links(body: bytes, source: str, outside: set) -> list:
    """[(its kind, the part it names, or "" for an outside hyperlink)] of one list of links. The ids of the outside ones go into `outside`."""
    found = []

    def start(name, attrs):
        local = name.rpartition("}")[2]
        if local == "Relationships":
            return
        if local != "Relationship":
            raise Say(DAMAGED)
        kind, target = attrs.get("Type", ""), attrs.get("Target", "")
        mode = attrs.get("TargetMode") or "Internal"
        if mode != "Internal":
            if mode != "External" or not kind.endswith("/hyperlink") or not WEB.match(target.strip()):
                raise Say(reason_of(kind) or OUTSIDE)
            found.append((kind, ""))
            outside.add(attrs.get("Id", ""))
            return
        if SCHEME.match(target) or "\\" in target:
            raise Say(OUTSIDE)
        path = target.split("#")[0]
        if not path:
            return                                                  # a place in the same part
        parts = [] if path.startswith("/") else source.split("/")[:-1]
        for bit in path.split("/"):
            if bit == "..":
                if not parts:
                    raise Say(OUTSIDE)
                parts.pop()
            elif bit not in ("", "."):
                parts.append(bit)
        found.append((kind, "/".join(parts)))
    p = expat.ParserCreate(namespace_separator="}")

    def refuse(*_):
        raise Say(DAMAGED)
    p.StartDoctypeDeclHandler, p.StartElementHandler = refuse, start
    try:
        p.Parse(body, True)
    except (expat.ExpatError, ValueError, LookupError):
        raise Say(DAMAGED)
    return found


def types_of(body: bytes):
    """name -> its content type, from the package's own list."""
    by_end, by_name = {}, {}

    def start(name, attrs):
        kind = attrs.get("ContentType", "").split(";")[0].strip().lower()
        if attrs.get("Extension"):
            by_end[attrs["Extension"].lower()] = kind
        elif attrs.get("PartName"):
            by_name[attrs["PartName"].lstrip("/").casefold()] = kind

    def refuse(*_):
        raise Say(DAMAGED)
    p = expat.ParserCreate(namespace_separator="}")
    p.StartDoctypeDeclHandler, p.StartElementHandler = refuse, start
    try:
        p.Parse(body, True)
    except (expat.ExpatError, ValueError, LookupError):
        raise Say(DAMAGED)
    for kind in list(by_end.values()) + list(by_name.values()):     # a kind that is named for no part is still what the maker meant to hold
        why = reason_of(kind)
        if why and kind != "application/vnd.openxmlformats-officedocument.oleobject":       # some programs list this one in every file
            raise Say(why)
    return lambda name: by_name.get(name.casefold()) or by_end.get(name.rpartition("/")[2].rpartition(".")[2].lower() if "." in name.rpartition("/")[2] else "") or ""


def office(data: bytes, inner: bool = False) -> str:
    """Which of the three it is, once every part of it was looked at."""
    z = zip_of(data)
    names = {i.filename.casefold(): i for i in z.infolist() if not i.filename.endswith("/")}
    listed = names.get("[content_types].xml")
    if listed is None or "_rels/.rels" not in names:
        raise Say(NOT_TAKEN)                                        # a zip archive, and not an Office file
    kind_of = types_of(unpacked(z, listed))
    books, main, outside = set(), "", {}
    for low, info in names.items():
        if not low.endswith(".rels"):
            continue
        folder, _, own = info.filename.rpartition("/")
        source = folder[:-len("_rels")] + own[:-len(".rels")] if folder.endswith("_rels") else ""
        for kind, target in links(unpacked(z, info), source, outside.setdefault(source.casefold(), set())):
            if kind.endswith("/package"):
                if inner or kind_of(source) != "application/vnd.openxmlformats-officedocument.drawingml.chart+xml" or kind_of(target) != BOOK:
                    raise Say(EMBEDDED)
                books.add(target.casefold())
                continue
            why = reason_of(kind)
            if why:
                raise Say(why)
            if low == "_rels/.rels" and kind.endswith("/officeDocument"):
                if main or target.casefold() not in names:
                    raise Say(DAMAGED)
                main = target
    for low, info in names.items():
        if low == "[content_types].xml":
            continue
        kind, body = kind_of(info.filename), unpacked(z, info)
        if low.rpartition("/")[2] in ("vbaproject.bin", "vbadata.xml"):
            raise Say(MACRO)
        if low in books:
            if office(body, inner=True) != "xlsx":
                raise Say(EMBEDDED)
        elif kind == "image/svg+xml" or low.endswith(".svg"):
            look_at_xml(body, svg=True, outside=outside.get(low, ()))
        elif low.endswith((".xml", ".rels", ".vml")) or kind.endswith(("/xml", "+xml")) or kind == VML:
            if reason_of(kind):
                raise Say(reason_of(kind))
            if not kind:
                raise Say(UNKNOWN_PART)
            look_at_xml(body, outside=outside.get(low, ()))
        elif kind.startswith(("image/", "audio/", "video/")) or kind in PLAIN_PARTS:
            if body.startswith(PROGRAM):
                raise Say(EMBEDDED)
            if body.startswith((b"\x89PNG", b"\xff\xd8\xff")) or kind in ("image/png", "image/jpeg"):      # either, for some programs give one the other's name
                (png if body.startswith(b"\x89PNG") else jpg)(body)
        else:
            raise Say(reason_of(kind) or (EMBEDDED if body.startswith(PROGRAM) or low.endswith(".bin") else UNKNOWN_PART))
    kind = MAIN.get(kind_of(main) if main else "")
    if kind is None:
        raise Say(NOT_TAKEN)
    return kind


# ---------------------------------------------------------------- a PDF

# The file is read whole, from its first byte to its last, as a PDF is written: objects, their streams, the tables that say where each object is.
# Anything else in it is a refusal, and so is anything two readers could take in two ways. A table may point only at an object that was read here, and
# only at streams that were opened here for the objects that lie in them. A reader that finds a table broken looks for the objects itself, by their words in
# the bytes: so those words may stand nowhere else, not in a string, a stream or a comment. There is no object for a reader to find that was not looked at.

NAMED = {b"JavaScript": SCRIPT, b"JS": SCRIPT, b"Launch": SCRIPT, b"XFA": SCRIPT, b"ImportData": SCRIPT, b"SubmitForm": SCRIPT, b"Rendition": SCRIPT, b"OnInstantiate": SCRIPT,
         b"RichMedia": PDF_FILE, b"EmbeddedFile": PDF_FILE, b"EmbeddedFiles": PDF_FILE, b"GoToE": PDF_FILE,
         b"GoToR": OUTSIDE.replace("That file", "That PDF"), b"Encrypt": LOCKED}
NAMES = re.compile(rb"/(JavaScript|Launch|XFA|ImportData|SubmitForm|Rendition|RichMedia|EmbeddedFiles?|GoToE|GoToR|Encrypt)(?=[\0\s()<>\[\]{}/%]|\Z)")
HEXED = re.compile(rb"#([0-9A-Fa-f]{2})")
GAP = re.compile(rb"(?:[\0\t\n\f\r ]+|%[^\r\n]*(?:[\r\n]|\Z))*")
WHITE = b"\0\t\n\f\r "
TOKEN = re.compile(rb"(?P<name>/[^\0\t\n\f\r ()<>\[\]{}/%]*)|(?P<open><<)|(?P<close>>>)|(?P<hex><[0-9A-Fa-f\0\t\n\f\r ]*>)|(?P<mark>[\[\]])"
                   rb"|(?P<number>[+-]?(?:\d+\.?\d*|\.\d+)(?=[\0\t\n\f\r ()<>\[\]{}/%]|\Z))|(?P<word>[A-Za-z]+(?=[\0\t\n\f\r ()<>\[\]{}/%]|\Z))")
IN_STRING = re.compile(rb"[^()\\]*(?:\\.[^()\\]*)*", re.S)
DEEP = 100                          # one inside another
OBJECTS = 400000


class Name(bytes):
    pass


class Ref(tuple):
    pass


class Cos:
    """The objects of a PDF, read by their tokens. What it cannot read is a refusal."""

    def __init__(self, data: bytes):
        self.data, self.at = data, 0

    def gap(self) -> int:
        self.at = GAP.match(self.data, self.at).end()
        return self.at

    def token(self) -> tuple:
        """(its kind, its bytes) of the next one."""
        at = self.gap()
        if self.data[at:at + 1] == b"(":
            deep = 0
            while True:
                if self.data[at:at + 1] == b"(":
                    deep += 1
                elif self.data[at:at + 1] == b")":
                    deep -= 1
                else:
                    raise Say(PDF_SHUT)
                at += 1
                if not deep:
                    self.at = at
                    return "string", b""
                at = IN_STRING.match(self.data, at).end()
        m = TOKEN.match(self.data, at)
        if m is None:
            raise Say(PDF_SHUT)
        self.at = m.end()
        return m.lastgroup, m.group()

    @staticmethod
    def name(raw: bytes) -> Name:
        raw = raw[1:]
        if b"#" in raw:
            if raw.count(b"#") != len(HEXED.findall(raw)):
                raise Say(PDF_SHUT)
            raw = HEXED.sub(lambda m: bytes((int(m.group(1), 16),)), raw)
        if raw in NAMED:
            raise Say(NAMED[raw])
        return Name(raw)

    def value(self, deep: int = 0):
        """One object: a dict, a list, a Name, a Ref, a number, or None for what says nothing here."""
        kind, raw = self.token()
        if kind == "open" or raw == b"[":
            if deep > DEEP:
                raise Say(PDF_SHUT)
            items = []
            end = b">>" if kind == "open" else b"]"
            while True:
                before = self.at
                kind, raw = self.token()
                if raw == end and kind in ("close", "mark"):
                    break
                if kind == "word" and raw == b"R":
                    if len(items) < 2 or not all(type(i) is int and i >= 0 for i in items[-2:]):
                        raise Say(PDF_SHUT)
                    items[-2:] = [Ref(items[-2:])]
                    continue
                self.at = before
                items.append(self.value(deep + 1))
            if end == b"]":
                return items
            if len(items) % 2 or not all(isinstance(k, Name) for k in items[::2]):
                raise Say(PDF_SHUT)
            return Dict(zip(items[::2], items[1::2]), twice=len(set(items[::2])) * 2 != len(items))
        if kind == "name":
            return self.name(raw)
        if kind == "number":
            return float(raw) if b"." in raw else int(raw)
        if kind in ("string", "hex") or kind == "word" and raw in (b"true", b"false", b"null"):
            return None
        raise Say(PDF_SHUT)


class Dict(dict):
    def __init__(self, pairs, twice=False):
        super().__init__(pairs)
        self.twice = twice                                          # a key that is there twice: one reader takes the first and another the last


def inflated(view, exact: bool) -> bytes:
    """What a packed stream holds, read in small pieces so that no step copies the rest of it. It is packed from its first byte to its end, or it is refused."""
    opener, out, size, at = zlib.decompressobj(), [], 0, 0
    try:
        while not opener.eof and at < len(view):
            piece = bytes(view[at:at + 65536])
            at += len(piece)
            while piece and not opener.eof:
                got = opener.decompress(piece, 4 * MB)
                piece, size = opener.unconsumed_tail, size + len(got)
                out.append(got)
                if size > PART_LIMIT:
                    raise Say(TOO_LARGE)
    except zlib.error:
        raise Say(PDF_SHUT)
    if not opener.eof or (opener.unused_data + bytes(view[at:])).strip(WHITE) and exact:
        raise Say(PDF_SHUT)
    return b"".join(out)


def unhex(data: bytes) -> bytes:
    body, end, after = data.translate(None, WHITE).partition(b">")
    if not end or after or re.search(rb"[^0-9A-Fa-f]", body):
        raise Say(PDF_SHUT)
    return bytes.fromhex((body + b"0" * (len(body) % 2)).decode("ascii"))


def un85(data: bytes) -> bytes:
    body = data.translate(None, WHITE)
    if not body.endswith(b"~>") or re.search(rb"[^!-uz]", body[:-2]):
        raise Say(PDF_SHUT)
    try:
        return base64.a85decode(body[:-2])
    except ValueError:
        raise Say(PDF_SHUT)


def predicted(body: bytes, how: Dict) -> bytes:
    """The bytes before a predictor changed them: only the one that a table or a pack of objects is written with, whole bytes and PNG's own five ways."""
    kind = how.get(b"Predictor", 1)
    if kind == 1:
        return body
    wide, colours, bits = how.get(b"Columns", 1), how.get(b"Colors", 1), how.get(b"BitsPerComponent", 8)
    if how.twice or type(kind) is not int or not 10 <= kind <= 15 or type(wide) is not int or not 0 < wide <= 65536 or colours != 1 or bits != 8 or len(body) % (wide + 1):
        raise Say(PDF_SHUT)
    out, last = bytearray(), bytes(wide)
    for at in range(0, len(body), wide + 1):
        way, row = body[at], bytearray(body[at + 1:at + 1 + wide])
        if way > 4:
            raise Say(PDF_SHUT)
        for i in range(wide) if way else ():
            left, up, corner = row[i - 1] if i else 0, last[i], last[i - 1] if i else 0
            if way == 4:
                p = left + up - corner
                near = min((abs(p - left), 0, left), (abs(p - up), 1, up), (abs(p - corner), 2, corner))[2]
            row[i] = (row[i] + (left if way == 1 else up if way == 2 else (left + up) // 2 if way == 3 else near)) & 255
        out += row
        last = row
    return bytes(out)


class Pdf:
    def __init__(self, data: bytes):
        self.data, self.view = data, memoryview(data)
        self.objects = {}                                           # where each object starts -> its number and generation
        self.words = set()                                          # where the word stands that starts each object
        self.pointed = self.trailers = 0
        self.packs, self.tables, self.wanted, self.starts, self.total, self.heads = {}, set(), [], [], 0, None

    def length(self, said) -> int:
        """The length of a stream. One that stands in another object is taken when the file holds one object of that number, and it is a plain number."""
        if isinstance(said, Ref):
            if self.heads is None:                                  # looked up once for the whole file
                self.heads = {}
                for m in re.finditer(rb"(?<![0-9])([0-9]{1,10})[\0\t\n\f\r ]+([0-9]{1,5})[\0\t\n\f\r ]+obj(?![A-Za-z])", self.data):
                    self.heads.setdefault((int(m.group(1)), int(m.group(2))), []).append(m.end())
            found = self.heads.get(tuple(said), [])
            m = re.compile(rb"[\0\t\n\f\r ]+([0-9]{1,12})[\0\t\n\f\r ]+endobj").match(self.data, found[0]) if len(found) == 1 else None
            if m is None:
                raise Say(PDF_SHUT)
            return int(m.group(1))
        if type(said) is not int or said < 0:
            raise Say(PDF_SHUT)
        return said

    def body(self, d: Dict, view) -> bytes:
        """What a stream holds, unpacked. A way of packing that is not unpacked here is a refusal, but for one: a JPG picture, which is read as the picture it is."""
        ways, how = d.get(b"Filter", []), d.get(b"DecodeParms")
        ways = ways if isinstance(ways, list) else [ways]
        how = how if isinstance(how, list) else [how] * (len(ways) or 1)
        if d.twice or any(k in d for k in (b"F", b"FFilter", b"FDecodeParms", b"DP", b"Fl")) or len(how) != max(1, len(ways)) or len(ways) > 4 \
                or not all(isinstance(w, Name) for w in ways) or not all(h is None or isinstance(h, Dict) for h in how):
            raise Say(PDF_SHUT)
        ruled = d.get(b"Type") in (b"ObjStm", b"XRef") or b"First" in d
        body = None
        for n, (way, h) in enumerate(zip(ways, how)):
            last = body if body is not None else view
            if way == b"FlateDecode":
                body = inflated(last, ruled)
                if ruled and h:
                    body = predicted(body, h)
            elif way == b"ASCII85Decode":
                body = un85(bytes(last))
            elif way == b"ASCIIHexDecode":
                body = unhex(bytes(last))
            elif way == b"DCTDecode" and n == len(ways) - 1 and d.get(b"Subtype") == b"Image" and not ruled and bytes(last[:3]) == b"\xff\xd8\xff":
                body = bytes(last)
                after_jpg(body)
            else:
                raise Say(PDF_SHUT)
            self.total += len(body)
            if self.total > UNPACKED_LIMIT:
                raise Say(TOO_LARGE)
        return bytes(view) if body is None else body

    def stream(self, c: Cos, d: Dict, number: int) -> None:
        data = self.data
        if data[c.at:c.at + 2] == b"\r\n":
            at = c.at + 2
        elif data[c.at:c.at + 1] == b"\n":
            at = c.at + 1
        else:
            raise Say(PDF_SHUT)
        end = at + self.length(d.get(b"Length"))
        tail = re.compile(rb"[\0\t\n\f\r ]*endstream(?=[\0\t\n\f\r ]|e)").match(data, end)
        if end > len(data) or tail is None:
            raise Say(PDF_SHUT)
        c.at = tail.end()
        body = self.body(d, self.view[at:end])
        for given in (body, HEXED.sub(lambda m: bytes((int(m.group(1), 16),)), body) if b"#" in body else b""):
            hit = NAMES.search(given)
            if hit:
                raise Say(NAMED[hit.group(1)])
        if d.get(b"Type") == b"XRef":
            self.table_in(d, body)
        elif d.get(b"Type") == b"ObjStm":
            self.packs[number] = self.pack(d, body)
        elif b"First" in d and b"N" in d:                           # a pack of objects that does not say it is one
            raise Say(PDF_SHUT)

    def pack(self, d: Dict, body: bytes) -> int:
        """The objects that lie in one stream, each read from where the list says it starts to where the next one does. How many there are."""
        n, first = d.get(b"N"), d.get(b"First")
        if type(n) is not int or type(first) is not int or not 0 <= n <= OBJECTS or not 0 <= first <= len(body):
            raise Say(PDF_SHUT)
        head = Cos(body[:first])
        places = []
        for _ in range(n):
            pair = [head.token(), head.token()]
            if any(kind != "number" or not raw.isdigit() for kind, raw in pair):
                raise Say(PDF_SHUT)
            places.append(first + int(pair[1][1]))
        if body[head.gap():first] or places != sorted(set(places)) or places and body[first:places[0]].strip(WHITE):
            raise Say(PDF_SHUT)
        c = Cos(body)
        for start, end in zip(places, places[1:] + [len(body)]):
            if start >= len(body) or start and body[start - 1:start] not in (b"\0", b"\t", b"\n", b"\f", b"\r", b" ", b">", b"]", b")") and body[start:start + 1] not in (b"<", b"[", b"(", b"/"):
                raise Say(PDF_SHUT)
            c.at = start
            if isinstance(c.value(), int):                          # a number, or a reference to another object
                here = c.at
                rest = body[here:end].split()
                if rest and not (len(rest) == 2 and rest[0].isdigit() and rest[1] == b"R"):
                    raise Say(PDF_SHUT)
                c.at = end if rest else here
            if c.gap() < end if end < len(body) else body[c.at:end].strip(WHITE):
                raise Say(PDF_SHUT)
            if c.at > end and body[end:c.at].strip(WHITE):
                raise Say(PDF_SHUT)
        return n

    def table_in(self, d: Dict, body: bytes) -> None:
        wide, index = d.get(b"W"), d.get(b"Index", [0, d.get(b"Size")])
        if not isinstance(wide, list) or len(wide) != 3 or not isinstance(index, list) or len(index) % 2 or not all(type(i) is int and 0 <= i <= 0x7fffffff for i in wide + index) \
                or max(wide) > 8 or not sum(wide):
            raise Say(PDF_SHUT)
        a, b, step, at = wide[0], wide[0] + wide[1], sum(wide), 0
        for start, count in zip(index[::2], index[1::2]):
            if count > OBJECTS or at + count * step > len(body):
                raise Say(PDF_SHUT)
            for number in range(start, start + count):
                row = body[at:at + step]
                at += step
                kind = int.from_bytes(row[:a], "big") if a else 1
                if kind in (1, 2):
                    self.wanted.append((kind, number, int.from_bytes(row[a:b], "big"), int.from_bytes(row[b:], "big")))
                elif kind:
                    raise Say(PDF_SHUT)
        if body[at:].strip(WHITE):
            raise Say(PDF_SHUT)
        self.before(d)

    def before(self, d: Dict) -> None:
        """The tables that a trailer names."""
        if d.twice:
            raise Say(PDF_SHUT)
        for key in (b"Prev", b"XRefStm"):
            if key in d:
                if type(d[key]) is not int:
                    raise Say(PDF_SHUT)
                self.starts.append(d[key])

    def table(self, c: Cos) -> None:
        """A plain table and its trailer."""
        while True:
            c.gap()
            m = re.compile(rb"([0-9]{1,10})[ \t]+([0-9]{1,10})[\0\t\n\f\r ]+").match(self.data, c.at)
            if m is None:
                break
            start, count = int(m.group(1)), int(m.group(2))
            c.at = m.end()
            if count > OBJECTS:
                raise Say(PDF_SHUT)
            row = re.compile(rb"([0-9]{10}) ([0-9]{5}) ([nf])(?: \r| \n|\r\n|[ \t]*[\r\n]+|[ \t]*(?=trailer))")
            for number in range(start, start + count):
                m = row.match(self.data, c.at)
                if m is None:
                    raise Say(PDF_SHUT)
                c.at = m.end()
                if m.group(3) == b"n" and int(m.group(1)):          # macOS writes place 0 for a number that has no object: the file's first line is there
                    self.wanted.append((1, number, int(m.group(1)), int(m.group(2))))
        if c.token() != ("word", b"trailer"):
            raise Say(PDF_SHUT)
        self.trailers += 1
        d = c.value()
        if not isinstance(d, Dict):
            raise Say(PDF_SHUT)
        self.before(d)

    def read(self) -> None:
        data, c, ended = self.data, Cos(self.data), False
        if not re.match(rb"%PDF-[12]\.[0-9][\0\t\n\f\r %]", data):
            raise Say(DAMAGED)
        while c.gap() < len(data):
            at = c.at
            kind, raw = c.token()
            if kind == "number":
                rest = [c.token(), c.token()]
                if not raw.isdigit() or rest[0][0] != "number" or not rest[0][1].isdigit() or rest[1] != ("word", b"obj"):
                    raise Say(PDF_SHUT)
                number = int(raw)
                self.words.add(c.at - 3)
                self.objects[at] = (number, int(rest[0][1]))
                if len(self.objects) > OBJECTS:
                    raise Say(TOO_LARGE)
                d = c.value()
                kind, raw = c.token()
                if type(d) is int and kind == "number":             # an object that is a reference to another
                    if not raw.isdigit() or c.token() != ("word", b"R"):
                        raise Say(PDF_SHUT)
                    kind, raw = c.token()
                if raw == b"stream" and isinstance(d, Dict):
                    if d.get(b"Type") == b"XRef":
                        self.tables.add(at)
                    self.stream(c, d, number)
                    kind, raw = c.token()
                if (kind, raw) != ("word", b"endobj"):
                    raise Say(PDF_SHUT)
            elif raw == b"xref":
                self.tables.add(at)
                self.table(c)
            elif raw == b"startxref":
                kind, raw = c.token()
                if kind != "number" or not raw.isdigit():
                    raise Say(PDF_SHUT)
                if int(raw) or self.pointed:
                    self.starts.append(int(raw))                    # the first of a file made for the web may say 0
                self.pointed += 1
                c.at = re.compile(rb"[\0\t\n\f\r ]*").match(data, c.at).end()
                if data[c.at:c.at + 5] != b"%%EOF":
                    raise Say(PDF_SHUT)
                ended = True
                continue
            else:
                raise Say(PDF_SHUT)
            ended = False
        if not ended or not self.starts:
            raise Say(DAMAGED)
        self.nothing_else()
        for start in self.starts:
            if self.after(start) not in self.tables:
                raise Say(PDF_SHUT)
        for kind, number, where, more in self.wanted:
            if kind == 1:
                if self.objects.get(self.after(where)) != (number, more):
                    raise Say(PDF_SHUT)
            elif more >= self.packs.get(where, 0):
                raise Say(PDF_SHUT)

    def nothing_else(self) -> None:
        """No words of an object, of a place of a table or of a trailer but the ones that were read as such."""
        if self.data.count(b"startxref") != self.pointed or self.data.count(b"trailer") != self.trailers:
            raise Say(PDF_SHUT)
        for m in re.finditer(b"obj", self.data):
            if m.start() in self.words:
                continue
            before = self.data[max(0, m.start() - 300):m.start()]
            for number in (1, 2):                                   # two numbers stand before the word, with white space or a comment between
                bare = before.rstrip(WHITE)
                if not bare or bare != before and b"%" in re.split(rb"[\r\n]", bare)[-1]:
                    raise Say(PDF_SHUT)                             # a gap longer than is looked at, or one that may hold a comment
                before = bare.rstrip(b"0123456789")
                if before == bare:
                    break
            else:
                raise Say(PDF_SHUT)

    def after(self, at: int) -> int:
        """A place, past the white space that some programs count into it."""
        return re.compile(rb"[\0\t\n\f\r ]*").match(self.data, at).end() if at <= len(self.data) else -1


def pdf(data: bytes) -> None:
    """Refuses a PDF that holds a script, an action that starts something, a file, or anything that is not read here."""
    for given in (data, HEXED.sub(lambda m: bytes((int(m.group(1), 16),)), data) if b"#" in data else b""):
        hit = NAMES.search(given)                                   # everywhere first, whatever it is a part of: it costs little and gives the reason
        if hit:
            raise Say(NAMED[hit.group(1)])
    Pdf(data).read()


# ---------------------------------------------------------------- pictures and text

def png(data: bytes) -> None:
    at, first = 8, True
    while True:
        if at + 12 > len(data):
            raise Say(DAMAGED)
        size, name = struct.unpack(">I4s", data[at:at + 8])
        end = at + 12 + size
        if end > len(data) or first != (name == b"IHDR") or struct.unpack(">I", data[end - 4:end])[0] != zlib.crc32(data[at + 4:end - 4]) & 0xffffffff:
            raise Say(DAMAGED)
        first, at = False, end
        if name == b"IEND":
            if at != len(data):
                raise Say(DAMAGED)
            return


def after_jpg(data: bytes) -> int:
    """Where the first picture in a JPG ends, by its own markers."""
    at = 2
    if data[:3] != b"\xff\xd8\xff":
        raise Say(DAMAGED)
    while True:
        while data[at:at + 2] == b"\xff\xff":
            at += 1
        if at + 2 > len(data) or data[at] != 0xff:
            raise Say(DAMAGED)
        mark = data[at + 1]
        if mark == 0xd9:
            return at + 2
        if mark in (0x00, 0xd8) or 0xd0 <= mark <= 0xd7 or at + 4 > len(data) or struct.unpack(">H", data[at + 2:at + 4])[0] < 2:
            raise Say(DAMAGED)
        at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
        if mark == 0xda:                                            # the picture itself: up to the next marker that is not a part of it
            m = re.compile(rb"\xff+[^\x00\xd0-\xd7\xff]").search(data, at)
            if m is None:
                raise Say(DAMAGED)
            at = m.start()


def phone_tail(data: bytes) -> bool:
    """Whether these bytes are the small tail that one maker's phones write after a photo: pieces, and a list that accounts for every byte of them."""
    if not 24 <= len(data) <= TAIL_MOST or data[-4:] != b"SEFT":
        return False
    size = struct.unpack("<I", data[-8:-4])[0]
    top = len(data) - 8 - size
    if size < 12 or top < 0 or data[top:top + 4] != b"SEFH" or size != 12 + 12 * struct.unpack("<I", data[top + 8:top + 12])[0]:
        return False
    at, pieces = 0, sorted((top - back, long) for back, long in (struct.unpack("<II", data[i + 4:i + 12]) for i in range(top + 12, top + size, 12)))
    for start, long in pieces:
        if start != at or long < 8 or data[start:start + 2] != b"\0\0":
            return False
        at = start + long
    return at == top


def jpg(data: bytes) -> None:
    """A photo, and what phones write after it: more whole JPGs (the light of an HDR photo, its depth, a small copy) and one maker's small tail."""
    at = 0
    while data[at:at + 3] == b"\xff\xd8\xff" or not at:
        at += after_jpg(data[at:])
        more = data[at:].lstrip(b"\0")
        if not more or more.startswith(b"\xff\xd8\xff"):           # padding
            at = len(data) - len(more)
    if at < len(data) and not phone_tail(data[at:]):
        raise Say(BEHIND)


def text_of(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Say(NOT_UTF8)
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", text):
        raise Say(NOT_UTF8)
    return text


OPENS = re.compile(r"\s*(?:[=@]|[+-](?!\s*[\d.,]+\s*%?\s*\Z))")


def table(text: str) -> str:
    """What to say of a CSV's cells. Read with each separator in use, because a spreadsheet program chooses its own."""
    note, whole = "", text.splitlines(True)
    csv.field_size_limit(FILE_LIMIT)
    for mark in (",", ";", "\t"):
        try:
            for row in csv.reader(whole, delimiter=mark):
                for cell in row:
                    if cell and cell.strip()[:1] in "=@+-" and cell.strip() and OPENS.match(cell):
                        if "|" in cell or ASKS.search(cell):
                            raise Say(CONNECTED)
                        note = FORMULAS
        except csv.Error:
            raise Say(DAMAGED)
    return note


# ---------------------------------------------------------------- the one request

def content_kind(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "ole"
    if data.startswith(PROGRAM) and not data.startswith(b"#!"):
        return "program"
    try:
        text_of(data)
    except Say:
        return "other"
    return "text"


def check(data: bytes, name: str) -> dict:
    ending = os.path.splitext(name)[1].lower()
    kind = KINDS.get(ending)
    if kind is None:
        raise Say(NOT_TAKEN)
    if not data:
        raise Say("That file is empty.")
    if len(data) > FILE_LIMIT:
        raise Say(TOO_LARGE)
    found, note = content_kind(data), ""
    if found == "zip":
        found = office(data)
    elif found == "text" and kind in ("csv", "txt"):
        found = kind
    if found != kind:
        if found == "other" and kind in ("csv", "txt"):
            raise Say(NOT_UTF8)
        raise Say(NOT_THE_NAME % (ending, CALLED[found]))
    if kind == "pdf":
        pdf(data)
    elif kind in ("png", "jpg"):
        (png if kind == "png" else jpg)(data)
    elif kind == "csv":
        note = table(text_of(data))
    return {"kind": kind, "note": note}


def main() -> int:
    resource.setrlimit(resource.RLIMIT_CPU, (CPU, CPU + 5))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    ask = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    try:
        fd = os.open(ask["path"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise Say(DAMAGED)
            data = f.read(FILE_LIMIT + 1)
        got = check(data, ask["name"])
    except Say as e:
        got = {"say": str(e)}
    except (MemoryError, RecursionError):
        got = {"say": TOO_LARGE}
    except Exception:
        got = {"say": DAMAGED}                                      # a file that this code did not foresee is refused, never let through
    sys.stdout.write(json.dumps(got))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
