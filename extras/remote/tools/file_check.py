"""file_check.py: the process that says whether a file from a chat may come into the workspace (#1017). It never runs inside the service.

One request as JSON on stdin (`path`, the file where the service put it, and `name`, the name it will have), one answer as JSON on stdout:
{"kind": ..., "note": ...} for a file that may go on, else {"say": the reason}. files_in.py starts it with a limit on time and on memory
and ends it with everything it started. It opens one file, reads it, and writes nothing.

**The type is read from the content** and the name's ending must agree. Everything that is not known to be harmless is refused:

    xlsx docx pptx   a zip with fair sizes, plain names, no link and no password. Every part is of a kind on the list below. No macro, no
                     embedded program or object, no ActiveX, no add-in, no data connection, no DDE, no link to an outside file. An outside
                     link is allowed for one thing: a plain hyperlink to a web page or a mail address. An embedded workbook is allowed
                     for one thing: the numbers of a chart, and it is checked as any workbook is, with nothing embedded in it.
    png jpg          the picture's own structure, from its first byte
    csv txt          UTF-8 with no control characters. A CSV cell that opens as a formula is let through and said in the answer (`note`); one
                     that calls another program (DDE) is refused.

It is a check for what is known to do harm, not a virus scanner. Standard library only, on the Python macOS ships.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import resource
import stat
import struct
import sys
import unicodedata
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

KINDS = {".xlsx": "xlsx", ".docx": "docx", ".pptx": "pptx", ".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".csv": "csv", ".txt": "txt"}
CALLED = {"xlsx": "an Excel workbook", "docx": "a Word document", "pptx": "a PowerPoint presentation", "png": "a PNG picture",
          "jpg": "a JPG picture", "zip": "a zip archive", "ole": "an old Office file or one with a password", "program": "a program",
          "text": "plain text", "other": "none of the kinds that can be saved"}

NOT_TAKEN = "That kind of file cannot be saved. It can be .xlsx, .docx, .pptx, .png, .jpg, .csv or .txt."
PDF = "A PDF cannot be saved this way yet. Put it in the project's folder at the Mac."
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
SCRIPT = "That file holds a script or an action that starts something."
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
CHART = "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"
BOOK = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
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
                "control": CONTROL, "controls": CONTROL, "ocx": CONTROL, "webextension": CONTROL, "script": SCRIPT,
                "foreignObject": CONTROL, "subDoc": OUTSIDE, "attachedTemplate": OUTSIDE}
OFFICE_NS = re.compile(r"schemas\.(?:openxmlformats|microsoft)\.|purl\.oclc\.org/ooxml|schemas-microsoft-com|w3\.org/2000/svg")
FORMULA = frozenset(("f", "definedName", "formula", "formula1", "formula2", "calculatedColumnFormula", "totalsRowFormula", "FmlaMacro", "FmlaLink", "FmlaRange"))
CAUGHT = FORMULA | {"instrText", "delInstrText", "HyperlinkBase"}
# A string, a sheet's name, and a column of a table in its brackets, where ' says that the next sign is a part of the name.
QUOTED = re.compile(r""""(?:[^"]|"")*"|'(?:[^']|'')*'|\[(?:[^\[\]']|'.|\[(?:[^\[\]']|'.)*\])*\]""", re.S)
LINK_WORD = re.compile(QUOTED.pattern + r"""|(?<![\w.])(?:_xl[a-z]+\.)*(?P<link>HYPERLINK)(?![\w.])""", re.S | re.I)
ANY_LINK = re.compile(r"(?i)(?P<link>HYPERLINK)")
LINK_CALL = re.compile(r"""\s*\(\s*(?P<to>"(?:[^"]|"")*")\s*(?P<whole>[,;)])?""")
WEB_START = re.compile(r"(?ai:https?://|mailto:)")
WEB = re.compile(WEB_START.pattern + r"[^\s\\]+\Z")
# A place in the same file, as a link may name it: a cell, cells, columns or rows, of a sheet or not, a name, or what is left of a place that is gone.
SHEET = r"""(?:'(?:[^'\[\]/\\:*?]|'')+'|[^'!\[\]/\\:*?"<>|\#]+)"""
PLACE = re.compile(r"""\#?(?:%s!)?(?:(?ai:\$?[A-Z]{1,3}\$?[0-9]{1,7}(?::\$?[A-Z]{1,3}\$?[0-9]{1,7})?|\$?[A-Z]{1,3}:\$?[A-Z]{1,3}|\$?[0-9]{1,7}:\$?[0-9]{1,7})|[^\W\d][\w.]*|\#REF!)\Z""" % SHEET)
# What the place of a cell's own link may name beside it: a table or a column of it, and cells whose sheet is named at both ends.
CELL_PLACE = re.compile(PLACE.pattern + r"""|[^\W\d][\w.]*\[\#?[^\[\]/\\:*?"'<>|!\#@.\x00-\x1f]+\]\Z|(?P<sheet>%s)!(?ai:\$?[A-Z]{1,3}\$?[0-9]{1,7}):(?P=sheet)!(?ai:\$?[A-Z]{1,3}\$?[0-9]{1,7})\Z""" % SHEET)
MARK = re.compile(r"[^\[\]/\\:<>\x00-\x1f]*\Z")                       # a bookmark of a document, which may be called as its heading is
# One colon in a sheet's name in quotes is a range over sheets, 'Jan 2026:Mar 2026'!B2, unless it is a disk, an address, a machine and its port, or a workbook on a volume.
ONE_COLON = re.compile(r"'[^\[\]/\\:]+:[^\[\]/\\:]+'\Z")
ADDRESS = r"file|https?|ftps?|sftp|smb|cifs|afp|nfs|davs?|webdavs?|data|javascript|vbscript|mailto|ms-[\w.+-]+|search-ms"
BOOK_NAME = r"\.(?:xl[a-z]{1,2}|ods|ots|fods|csv|numbers)"
NO_SHEETS = re.compile(r"(?i)'\s*(?:(?:[a-z]|%s)\s*:|(?:(?:[\w-]+\.)+[a-z][\w-]*|[0-9]+(?:\.[0-9]+){3})\s*:\s*[0-9]{1,5}\s*'\Z|.*%s\s*'\Z)" % (ADDRESS, BOOK_NAME))
# It ends in cells. A workbook with no sheet ends in a name.
TO_CELLS = re.compile(r"(?ai)!\s*(?:\$?[A-Z]{1,3}\$?[0-9]{1,7}|\$?[A-Z]{1,3}:\$?[A-Z]{1,3}|\$?[0-9]{1,7}:\$?[0-9]{1,7}|\#REF!)(?![\w.(\[!'])")
ELSEWHERE = re.compile(r"""(?://|\\|:/)[^\s"']*!""")                 # a path before a sheet or a name, with no quotes
# The same in a cell that opens with +, - or @, which may be words: there the path has to stand where a value does, and a name has to follow the !.
PATH_CELL = re.compile(r"""(?i)(?:\A\s*[-+@]\s*[\w.-]{1,255}\\|[-+*/^&=<>(,;@]\s*(?:\\\\|//|[a-z][\w.]{0,30}:[/\\]))[^\s"'=,;()<>*&^]{0,2000}![\w$'\#\[]""")
A_FILE = re.compile(r"(?i)[\[\]/\\]|%s\b|(?<!\w)(?:[a-z]|%s)\s*:" % (BOOK_NAME, ADDRESS))       # what words may not hold to be taken for words alone
WORDS_END = re.compile(r"[^!]*!\s*(?=[,;]|\Z)")                       # nothing follows the first !, or the next cell does, so it stands after no sheet
WORDS_NUMBER = re.compile(r"\s*\#\s+(?!['$])(?![^\s.]+\.\$?[A-Za-z]{1,3}\$?[0-9])")            # 'A:B' # is wrong
WORDS_MARK = re.compile(r"\s*-\s*\[[^\W\d_]+\]![^\W\d_]+(?:[.:?!]?(?:\s+\w|\s*\Z)|\s*[,;])")              # -[TODO]!important
BOOK_SHEET = re.compile(r"""(?:'(?:[^']|'')*'|(?!:)[^\s"'(),;+*/&=<>^{}\[\]-]*)![\w$'\#]""")
NOT_CLOSED = re.compile(r"""[\[\]/\\:][^!\r\n]{0,400}'\s*[!\#]|\][^\s"'(),;+*&=<>^-]{0,400}!""")
ASKS = re.compile(r"(?i)(?<!\w)(?:_xlfn\.|_xludf\.)*(?:WEBSERVICE|RTD|IMAGE|CALL|REGISTER(?:\.ID)?|EXEC|EVALUATE|SQL\.REQUEST|DDE|INITIATE|EXECUTE|POKE|IMPORT(?:XML|DATA|HTML|FEED|RANGE|TEXT|CSV))\s*\(|_xleta\.(?:WEBSERVICE|RTD|IMAGE|CALL)|(?<![\w.])WEBSERVICE(?![\w.!])")
FIELD_BAD = frozenset(("DDE", "DDEAUTO", "LINK", "INCLUDETEXT", "INCLUDEPICTURE", "INCLUDE", "IMPORT", "DATABASE", "RD", "EMBED", "CONTROL", "MACROBUTTON",
                       "HTMLACTIVEX"))
EVENT = re.compile(r"(?i)on\w{3,}\Z")
LINKING = frozenset(("hyperlink", "hlinkClick", "hlinkHover", "hlinkMouseOver"))
SAFE_ACTION = re.compile(r"(?ai)ppaction://(?:hlinksldjump|hlinkshowjump|noaction|media|customshow)(?:\?.*)?\Z")
PLACES = {"location": CELL_PLACE, "docLocation": MARK, "anchor": MARK}      # attributes of a link that name a place in a file
FIELD_PART = re.compile(r'\s*(?:\\([A-Za-z*#@!])(?=[\s"]|\Z)|"((?:[^"\\]|\\.)*)"|(\S+))', re.S)
SCHEME = re.compile(r"\s*(?:[A-Za-z][A-Za-z0-9+.-]*:|//|\\\\)")
BLANK = frozenset("\u115f\u1160\u2800\u3164\uffa0")                    # letters and a sign that show nothing


def accented(c: str) -> bool:
    """A letter of ASCII with an accent on it."""
    plain = unicodedata.normalize("NFD", c) if c > "\x7f" else ""
    return len(plain) > 1 and plain[0].isascii() and plain[0].isalpha() and all(unicodedata.combining(m) for m in plain[1:])


def another_word(text: str) -> bool:
    """Whether a field holds one word and nothing else, with an accented letter between its others: D\u00c9DE, which is not DDE. With anything beside it
    the word is read without that letter, as every sign outside ASCII is, so that nothing that names a file or a page gets by."""
    word = text.strip()
    return word.isalpha() and not word.isascii() and word[0].isascii() and word[-1].isascii() and all(c.isascii() or accented(c) for c in word)


def shown(text: str) -> str:
    """The text without the signs that nobody sees, and without the marks that are set on a letter."""
    return "".join(c for c in text if c.isspace() or c not in BLANK and unicodedata.category(c)[0] not in "CM")


def zip_of(data: bytes) -> zipfile.ZipFile:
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
        if self.open and self.open[-1][1] and self.split(self.open[-1][0])[0] == "HYPERLINK":
            raise Say(OUTSIDE)                                      # where it leads comes from another field
        if self.open and self.open[-1][1] and another_word(self.open[-1][0]) and self.split(self.open[-1][0])[0] in FIELD_BAD:
            raise Say(CONNECTED)                                    # what stands beside that word comes from another field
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
    def split(text):
        """The first word, and what follows it. Read from the letters alone: a sign that nobody sees is no part of a name, and hides none."""
        seen = [(i, " " if c.isspace() else c) for i, c in enumerate(text) if c.isspace() or " " < c < "\x7f"]
        m = re.match(r"[\s\"\\]*([^\s\"\\]*)", "".join(c for _, c in seen))
        return m.group(1).upper(), text[seen[m.end() - 1][0] + 1:] if m.end() else text

    @staticmethod
    def look(text):
        word, rest = Fields.split(text)
        if word in FIELD_BAD and not another_word(text):
            raise Say(CONNECTED)
        if word == "HYPERLINK":
            Fields.leads(rest)

    @staticmethod
    def leads(text):
        """Where a link field leads: to a web page or a mail address, or, with \\l alone, to a place in the same file."""
        at, takes, inside, targets, places = 0, "", False, [], []
        while text[at:].strip():
            m = FIELD_PART.match(text, at)
            at = m.end()
            if m.group(1):
                takes = m.group(1).lower()
                continue
            said = m.group(2) if m.group(2) is not None else m.group(3)
            if takes in ("l", "o", "t", "*"):                       # the word after it belongs to it
                if takes == "l":
                    inside = True
                    places.append(said)
            else:
                targets.append(said)
            takes = ""
        if not all(WEB.match(t) for t in targets) or not targets and not (inside and all(MARK.match(p) for p in places)):
            raise Say(OUTSIDE)


LONG = 32768                        # signs in a formula: more than any of the three programs takes


def formula(text: str, cell: bool = False, named: bool = False) -> None:
    """A formula that asks another program (`cmd|'/C calc'!A0`) or the web, that names another workbook, or that makes a link to anything but a web page or a
    mail address. `cell` is the cell of a CSV, which may be words that only open as a formula does. `named` is a chart of a document or of slides: it may say
    what the workbook was called that its numbers came from, and never where that is."""
    if len(text) > LONG:
        raise Say(TOO_LARGE)
    bare = QUOTED.sub(" ", text)
    sheets = "".join(m.group() for m in QUOTED.finditer(text) if m.group()[0] != '"')
    whole = not re.search(r"""["'\[\]]""", bare)
    if not whole:
        bare = text                                                 # a quote that does not end: nothing is taken out
    if "|" in bare + sheets or ASKS.search(bare):
        raise Say(CONNECTED)
    words = cell and not text.lstrip().startswith("=")
    if other_book(text, whole, named, words) or (PATH_CELL.search(QUOTED.sub("x", text) if whole else text) if words else ELSEWHERE.search(bare)):
        raise Say(OUTSIDE)
    link_call(text, whole, words)


def over_sheets(said: str, after: str) -> bool:
    """Whether a name in quotes that holds a colon is a range over sheets of this file, with cells behind it."""
    name = shown(said)
    return bool(ONE_COLON.match(said) and TO_CELLS.match(after) and not NO_SHEETS.match(name))


def other_book(text: str, whole: bool, named: bool, words: bool) -> bool:
    """Whether it names a sheet of another file. No sheet's name holds a bracket, a slash of either kind or a colon, and a bracket that a sheet follows is a workbook, but for
    [1], which is a number in the file's own list, and that list is refused: with a slash or a colon before it, it is the end of a path. One colon is a
    range over sheets, 'Jan 2026:Mar 2026'!B2. A bracket of a table has no sheet behind it. A cell of a CSV that opens with - is often a line of a list."""
    dash = words and text.lstrip().startswith("-")
    end = WORDS_END.match(text) if dash else None
    if not whole and NOT_CLOSED.search(text, end.end() if end and not A_FILE.search(shown(end.group())) else 0):
        return True
    asks = re.search(r"(?i)(?<![\w.])INDIRECT\s*\(", text)
    for m in QUOTED.finditer(text):
        said, after = m.group(), text[m.end():m.end() + 400]
        if said[0] == "'" and re.search(r"[/\\:]" if named else r"[\[\]/\\:]", said) and not over_sheets(said, after) and not (dash and re.match(r"'\w{1,2}:\w{1,2}'\Z", said) and WORDS_NUMBER.match(after)) \
                and (whole and not words or re.match(r"\s*[!#]|\.\$?[A-Za-z]", after)):
            return True
        if said[0] == "[" and BOOK_SHEET.match(after):
            before = text[:m.start()]
            if before.rstrip()[-1:] in ("/", "\\") or (before if words else before.rstrip())[-1:] == ":":
                return True
        if said[0] == "[" and dash and WORDS_MARK.match(text) and not text[:m.start()].strip(" -"):
            continue
        if said[0] == "[" and not named and not re.match(r"\[[0-9]+\]\Z", said):
            table = m.start() and re.match(r"[\w.]", text[m.start() - 1])               # with a space behind it: where two ranges meet
            if BOOK_SHEET.match(after if words or table else after.lstrip()):
                return True
        if said[0] == '"' and asks and (re.search(r"""//|\\|\][^\]"]*!""", said) or any(":" in n.group() and re.match(r"\s*[!#]|\.\$?[A-Za-z]", said[n.end():]) and not over_sheets(n.group(), said[n.end():])
                                                                                            for n in re.finditer(r"'(?:[^']|'')*'", said))):
            return True                                             # INDIRECT reads a place out of a string
    return False


def link_call(text: str, whole: bool, words: bool) -> None:
    """A link that a formula makes. How it starts must stand there as a string, and a place in the file has to stand there whole: what comes from a cell
    cannot be known. `words` says that the text may be no formula: there the bare word is a word, unless something is called."""
    for m in (LINK_WORD if whole else ANY_LINK).finditer(text):
        if not m.group("link"):
            continue
        rest = text[m.end():]
        call = LINK_CALL.match(rest)
        if call:
            to = call.group("to")[1:-1].replace('""', '"')
            if WEB_START.match(to) and "\\" not in to or call.group("whole") and to.startswith("#") and PLACE.match(to):
                continue
        elif rest[:1] in ("!", "[") or words and not re.match(r"\s*\(", rest) and not re.search(r"[\w)]\(", text):
            continue                                                # a sheet or a table of that name; a word
        raise Say(OUTSIDE)


def look_at_xml(body: bytes, svg: bool = False, outside={}, named: bool = False) -> None:
    """One XML part: no document type, nothing that does something, no formula and no field that asks outside. `outside` holds the ids of the
    links that only a hyperlink may use, and whether each leads to the web."""
    fields, words, taken = Fields(), [None], []

    def doctype(name, system, public, inside):
        if inside or not svg:
            raise Say(DAMAGED)

    def start(name, attrs):
        where, _, local = name.rpartition("}")
        if local in BAD_ELEMENTS and (not where or OFFICE_NS.search(where)):
            raise Say(BAD_ELEMENTS[local])
        web = any(outside.get(v) and k.rpartition("}")[0].endswith("/relationships") for k, v in attrs.items())
        for key, value in attrs.items():
            short = key.rpartition("}")[2]
            if short == "macro" and value.strip() or short in ("onLoad", "onAction", "onload", "onclick") or EVENT.match(short) and (svg or "vml" in where):
                raise Say(MACRO)
            if value in outside and local not in LINKING and (short == "relid" or key.rpartition("}")[0].endswith("/relationships")):
                raise Say(OUTSIDE)
            if short in PLACES and value and not web and OFFICE_NS.search(where) and not PLACES[short].match(value):        # with a web page, it is a place in that page
                raise Say(OUTSIDE)
            if short == "action" and value and (local in LINKING or "ppaction" in value.lower()) and not SAFE_ACTION.match(value):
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
        if local in CAUGHT:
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
            elif local == "HyperlinkBase":                          # what is put before the links that say no whole address
                if text.strip() and not WEB.match(text.strip()):
                    raise Say(OUTSIDE)
            elif local == "FmlaMacro" and text.strip():
                raise Say(MACRO)
            else:
                formula(text, named=named)

    p = expat.ParserCreate(namespace_separator="}")
    p.buffer_text = True
    p.StartDoctypeDeclHandler, p.StartElementHandler, p.CharacterDataHandler, p.EndElementHandler = doctype, start, data, end
    try:
        p.Parse(body, True)
    except (expat.ExpatError, ValueError, LookupError):
        raise Say(DAMAGED)
    for left in fields.open:
        fields.look(left[0])


def links(body: bytes, source: str, outside: dict) -> list:
    """[(its kind, the part it names, or "" for an outside hyperlink)] of one list of links. The ids of the outside ones go into `outside`,
    with whether they lead to the web: a workbook's link to a place in itself may be written as an outside one, "#'Q1-2026'!A1"."""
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
            place = source.startswith("xl/") and target.startswith("#") and "%" not in target and bool(PLACE.match(target))     # the same as for HYPERLINK("#..."), but this is an address: %5B is a [ there
            if mode != "External" or not kind.endswith("/hyperlink") or not (place or WEB.match(target.strip())):
                raise Say(reason_of(kind) or OUTSIDE)
            found.append((kind, ""))
            outside[attrs.get("Id", "")] = not place
            return
        if SCHEME.match(target) or "\\" in target:
            raise Say(OUTSIDE)
        path = target.split("#")[0]
        if ":" in path or not MARK.match(target.partition("#")[2]):
            raise Say(OUTSIDE)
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
        for kind, target in links(unpacked(z, info), source, outside.setdefault(source.casefold(), {})):
            if kind.endswith("/package"):
                if inner or kind_of(source) != CHART or kind_of(target) != BOOK:
                    raise Say(EMBEDDED)
                books.add(target.casefold())
                continue
            why = reason_of(kind)
            if why:
                raise Say(why)
            if target and kind.endswith("/hyperlink") and target.casefold() not in names:
                raise Say(OUTSIDE)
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
            look_at_xml(body, svg=True, outside=outside.get(low, {}))
        elif low.endswith((".xml", ".rels", ".vml")) or kind.endswith(("/xml", "+xml")) or kind == VML:
            if reason_of(kind):
                raise Say(reason_of(kind))
            if not kind:
                raise Say(UNKNOWN_PART)
            look_at_xml(body, outside=outside.get(low, {}), named=kind == CHART and MAIN.get(kind_of(main)) != "xlsx")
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
                        formula(cell, cell=True)
                        note = FORMULAS
        except csv.Error:
            raise Say(DAMAGED)
    return note


# ---------------------------------------------------------------- the one request

def content_kind(data: bytes) -> str:
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:1024].lstrip(b"\xef\xbb\xbf\0\t\n\f\r ")[:5] == b"%PDF-":        # after empty lines, where a reader still finds its start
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
        raise Say(PDF if ending == ".pdf" else NOT_TAKEN)
    if not data:
        raise Say("That file is empty.")
    if len(data) > FILE_LIMIT:
        raise Say(TOO_LARGE)
    found, note = content_kind(data), ""
    if found == "zip":
        found = office(data)
    elif found == "text" and kind in ("csv", "txt"):
        found = kind
    if found == "pdf":
        raise Say(PDF)
    if found != kind:
        if found == "other" and kind in ("csv", "txt"):
            raise Say(NOT_UTF8)
        raise Say(NOT_THE_NAME % (ending, CALLED[found]))
    if kind in ("png", "jpg"):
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
