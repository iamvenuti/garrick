"""The check of a file that a chat sends, before it may come into the workspace (#1017): what it refuses, and the ordinary files it lets through.

The check is a process of its own (extras/remote/tools/file_check.py). Every file here is made here, with invented words.
"""

import base64
import binascii
import importlib.util
import io
import json
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.dont_write_bytecode = True

WORKER = Path(__file__).resolve().parent.parent / "extras" / "remote" / "tools" / "file_check.py"
K = "application/vnd.openxmlformats-officedocument."
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAIN = {"xlsx": ("xl/workbook.xml", K + "spreadsheetml.sheet.main+xml"), "docx": ("word/document.xml", K + "wordprocessingml.document.main+xml"),
        "pptx": ("ppt/presentation.xml", K + "presentationml.presentation.main+xml")}


def rels(*items) -> str:
    return HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        '<Relationship Id="r%d" Type="%s" Target="%s"%s/>' % (n, kind if ":" in kind else R + kind, target, ' TargetMode="External"' if out else "")
        for n, (kind, target, out) in enumerate(items)) + "</Relationships>"


def package(kind="xlsx", parts=None, kinds=None, more="", ends="", pack=zipfile.ZIP_DEFLATED, after=None) -> bytes:
    """An Office file of one of the three kinds. `parts` is written over it, `kinds` gives content types by part name."""
    main, main_kind = MAIN[kind]
    body = {"xlsx": '<workbook xmlns="%s"><sheets/></workbook>' % S, "docx": '<w:document xmlns:w="%s"><w:body/></w:document>' % W,
            "pptx": '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>'}[kind]
    held = {"_rels/.rels": rels(("officeDocument", main, False)), main: HEAD + body}
    held.update(parts or {})
    kinds = dict({main: main_kind}, **(kinds or {}))
    held.setdefault("[Content_Types].xml", HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>%s'
                    % ends + "".join('<Override PartName="/%s" ContentType="%s"/>' % (n, k) for n, k in kinds.items()) + more + "</Types>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", pack) as z:
        for name, data in held.items():
            z.writestr(name, data)
        if after:
            after(z)
    return buf.getvalue()


def sheet(inside, **kw):
    return package("xlsx", {"xl/worksheets/sheet1.xml": HEAD + '<worksheet xmlns="%s">%s</worksheet>' % (S, inside)}, {"xl/worksheets/sheet1.xml": K + "spreadsheetml.worksheet+xml"}, **kw)


def formula(text):
    return sheet("<sheetData><row><c><f>%s</f></c></row></sheetData>" % text)


def words(inside):
    return package("docx", {"word/document.xml": HEAD + '<w:document xmlns:w="%s"><w:body><w:p>%s</w:p></w:body></w:document>' % (W, inside)})


def field(*runs):
    return words("".join('<w:r><w:fldChar w:fldCharType="%s"/></w:r>' % r if r in ("begin", "separate", "end") else "<w:r><w:instrText>%s</w:instrText></w:r>" % r for r in runs))


def linked(kind, target, outside=True, book="xlsx"):
    folder, name = MAIN[book][0].split("/")
    return package(book, {"%s/_rels/%s.rels" % (folder, name): rels((kind, target, outside))})


FIRST = (b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [] /Count 0 >>")


def raw(body) -> bytes:
    return body if isinstance(body, bytes) else body.encode("latin-1")


def pdf(*objects, trailer="", first=FIRST, head=b"%PDF-1.5\n", start=None) -> bytes:
    """A whole PDF with a true table: the catalog and the pages, then the objects from number 3 on."""
    out, places = head, []
    for n, body in enumerate(tuple(first) + objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n" % n + raw(body) + b"\nendobj\n"
    rows = b"0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in places)
    return out + b"xref\n0 %d\n" % (len(places) + 1) + rows + b"trailer\n<< /Size %d /Root 1 0 R %s >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(places) + 1, raw(trailer), len(out) if start is None else start)


SCRIPTED = b"<< /S /JavaScript /JS (app.alert) >>"


def hidden(said=b"", filters=b"/FlateDecode", pack=zlib.compress, held=SCRIPTED, more=(), kind=b"/Type /ObjStm") -> bytes:
    """A PDF that runs what lies in a pack of objects when it is opened, with a table made as a stream, as a reader follows it."""
    out, places = b"%PDF-1.5\n", {}
    packed = pack(b"4 0 " + held)
    bodies = [(1, b"<< /Type /Catalog /Pages 2 0 R /OpenAction 4 0 R >>"), (2, FIRST[1]),
              (5, b"<< " + kind + b" /N 1 /First 4 /Filter " + filters + b" " + said + b" /Length %d >>\nstream\n" % len(packed) + packed + b"\nendstream")]
    bodies += list(enumerate(more, 6))
    for n, body in bodies:
        places[n] = len(out)
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    last = 6 + len(more)
    places[last] = len(out)
    row = lambda kind, a, b: bytes([kind]) + struct.pack(">I", a) + bytes([b])
    rows = b"".join(row(2, 5, 0) if n == 4 else row(1, places[n], 0) if n in places else row(0, 0, 0) for n in range(last + 1))
    return out + b"%d 0 obj\n<< /Type /XRef /Size %d /W [1 4 1] /Root 1 0 R /Length %d >>\nstream\n" % (last, last + 1, len(rows)) + rows \
        + b"\nendstream\nendobj\nstartxref\n%d\n%%%%EOF\n" % places[last]


def small_window(body) -> bytes:
    c = zlib.compressobj(9, zlib.DEFLATED, 9)
    return c.compress(body) + c.flush()


def stream(said, body, packed=True) -> bytes:
    body = zlib.compress(body) if packed else body
    return b"<< " + said + b" /Length %d >>\nstream\n" % len(body) + body + b"\nendstream"


def png(*more) -> bytes:
    piece = lambda name, body: struct.pack(">I", len(body)) + name + body + struct.pack(">I", binascii.crc32(name + body) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + piece(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + piece(b"IDAT", zlib.compress(b"\0\0")) + piece(b"IEND", b"")


JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\xff\xda\x00\x02" + b"\x12\x34" + b"\xff\xd9"


class Case(unittest.TestCase):
    def setUp(self):
        self.assertTrue(WORKER.is_file(), "no process checks what is in a file from a chat")
        spec = importlib.util.spec_from_file_location("file_check_under_test", str(WORKER))
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)

    def why(self, data, name="Quote.xlsx"):
        try:
            return "let through: %s" % self.m.check(data, name)
        except self.m.Say as e:
            return str(e)

    def refused(self, say, data, name="Quote.xlsx", of=""):
        with self.subTest(of or say):
            self.assertEqual(say, self.why(data, name))

    def fine(self, data, name="Quote.xlsx", note="", of=""):
        with self.subTest(of or name):
            try:
                got = self.m.check(data, name)
            except self.m.Say as e:
                self.fail("refused: %s" % e)
            self.assertEqual(note, got["note"])


class TheKind(Case):
    def test_each_kind_is_let_through_under_its_own_name(self):
        for name, data in (("Quote.xlsx", package()), ("Quote.XLSX", package()), ("Offer.docx", package("docx")), ("Talk.pptx", package("pptx")), ("Plan.pdf", pdf()),
                           ("Lift.png", png()), ("Lift.jpg", JPG), ("Lift.jpeg", JPG), ("List.csv", b"a,b\n1,2\n"), ("Note.txt", "Caff\u00e8\n".encode())):
            self.fine(data, name)

    def test_a_name_that_says_another_kind_is_refused(self):
        m = self.m
        for name, data, called in (("Quote.xlsx", package("docx"), "docx"), ("Plan.pdf", png(), "png"), ("Lift.png", JPG, "jpg"), ("Note.txt", pdf(), "pdf"),
                                   ("List.csv", package(), "xlsx"), ("Plan.pdf", b"plain words", "text"), ("Lift.jpg", b"MZ\x90\x00", "program"),
                                   ("Quote.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "ole")):
            self.refused(m.NOT_THE_NAME % (name[name.index("."):], m.CALLED[called]), data, name, of="%s is %s" % (name, called))

    def test_no_other_kind_is_taken(self):
        for name in ("run.sh", "Quote.xlsm", "Quote", "page.html", "a.docm", "b.xls", "c.svg", "d.zip", "e.md"):
            self.refused(self.m.NOT_TAKEN, b"words", name, of=name)
        self.refused("That file is empty.", b"")
        plain = io.BytesIO()
        with zipfile.ZipFile(plain, "w") as z:
            z.writestr("a.txt", "x")
        self.refused(self.m.NOT_TAKEN, plain.getvalue(), of="a zip archive")
        self.refused(self.m.TOO_LARGE, b"a" * (self.m.FILE_LIMIT + 1), "a.txt")


class TheZip(Case):
    def test_names_that_lead_out_or_hide(self):
        def named(*names):
            return lambda z: [z.writestr(n, "x") for n in names]
        for names in (("../a.xml",), ("/a.xml",), ("xl/../../a.xml",), ("xl\\a.xml",), ("C:a.xml",), ("xl/a.xml", "xl/A.XML"), ("xl/a\x01.xml",)):
            self.refused(self.m.DAMAGED, package(after=named(*names)), of=repr(names))

        def link(z):
            info = zipfile.ZipInfo("xl/a.xml")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "/etc/hosts")
        self.refused(self.m.DAMAGED, package(after=link), of="a link")

    def test_a_double_name(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.refused(self.m.DAMAGED, package(after=lambda z: z.writestr("xl/workbook.xml", "<x/>")))

    def test_a_file_that_unpacks_to_too_much(self):
        self.refused(self.m.TOO_LARGE, package(after=lambda z: z.writestr("xl/a.xml", b" " * (6 * 1024 * 1024))), of="the ratio")
        self.refused(self.m.TOO_LARGE, package(after=lambda z: [z.writestr("xl/a%d.xml" % n, "") for n in range(self.m.ENTRIES)]), of="the number of parts")
        self.refused(self.m.TOO_LARGE, package(after=lambda z: z.writestr("xl/a.xml", b" " * (self.m.PART_LIMIT + 1))), of="one part")

    def test_a_size_the_list_does_not_tell_truly(self):
        data = bytearray(package())
        at = data.rindex(b"PK\x01\x02")
        real = struct.unpack("<I", data[at + 24:at + 28])[0]
        data[at + 24:at + 28] = struct.pack("<I", real - 1)
        self.refused(self.m.DAMAGED, bytes(data))

    def test_what_stands_before_or_after_the_zip(self):
        self.refused(self.m.DAMAGED, package() + b"more", of="after")
        self.refused(self.m.NOT_THE_NAME % (".xlsx", self.m.CALLED["program"]), b"MZ" + package(), of="before")

    def test_a_password(self):
        data = bytearray(package())
        at = data.rindex(b"PK\x01\x02")
        data[at + 8] |= 1
        self.refused(self.m.LOCKED, bytes(data))


class AnOfficeFile(Case):
    def test_a_macro(self):
        m = self.m
        self.refused(m.MACRO, package(parts={"xl/vbaProject.bin": b"x"}, kinds={"xl/vbaProject.bin": "application/vnd.ms-office.vbaProject"}), of="the project")
        self.refused(m.MACRO, package(parts={"xl/vbaProject.bin": b"x"}, kinds={"xl/vbaProject.bin": "image/png"}), of="the project, called a picture")
        self.refused(m.MACRO, linked("http://schemas.microsoft.com/office/2006/relationships/vbaProject", "other.bin", False), of="a link to one")
        self.refused(m.MACRO, package(kinds={"xl/workbook.xml": "application/vnd.ms-excel.sheet.macroEnabled.main+xml"}), of="a macro workbook under another ending")
        self.refused(m.MACRO, package(parts={"xl/workbook.xml": '<workbook xmlns="%s"><definedNames><definedName name="_xlnm.Auto_Open">A1</definedName></definedNames></workbook>' % S}),
                     of="an old macro that starts by itself")
        self.refused(m.MACRO, sheet('<drawing macro="Run"/>'), of="a button")

    def test_an_embedded_program_or_object(self):
        m = self.m
        self.refused(m.EMBEDDED, linked("oleObject", "embeddings/a.bin", False), of="an object")
        self.refused(m.EMBEDDED, linked("package", "embeddings/a.docx", False, "docx"), of="a file")
        self.refused(m.EMBEDDED, sheet("<oleObjects/>"), of="its element")
        self.refused(m.EMBEDDED, package(parts={"xl/media/a.png": b"MZ\x90"}, ends='<Default Extension="png" ContentType="image/png"/>'), of="a program called a picture")
        self.refused(m.EMBEDDED, package(parts={"xl/a.bin": b"abc"}, ends='<Default Extension="bin" ContentType="application/octet-stream"/>'), of="a part of no kind")
        self.refused(m.EMBEDDED, linked("aFChunk", "a.html", False, "docx"), of="a chunk of another file")

    def test_a_control_or_an_add_in(self):
        self.refused(self.m.CONTROL, linked("control", "activeX/activeX1.xml", False), of="ActiveX")
        self.refused(self.m.CONTROL, package(parts={"xl/x.xml": "<x/>"}, kinds={"xl/x.xml": "application/vnd.ms-office.activeX+xml"}), of="its part")
        self.refused(self.m.CONTROL, linked("http://schemas.microsoft.com/office/2011/relationships/webextensiontaskpanes", "x.xml", False), of="an add-in")

    def test_a_data_connection_and_what_asks_another_program(self):
        m = self.m
        self.refused(m.CONNECTED, linked("connections", "connections.xml", False), of="a connection")
        self.refused(m.CONNECTED, linked("externalLink", "externalLinks/externalLink1.xml", False), of="another workbook")
        for text in ("cmd|'/C calc'!A0", "WEBSERVICE(\"https://example.com\")", "_xlfn.WEBSERVICE(A1)", "RTD(\"a\",,\"b\")", "1+ CALL (\"a\")", "IMAGE(A1)"):
            self.refused(m.CONNECTED, formula(text), of=text)
        for runs in (("begin", " DDEAUTO c:\\\\a", "end"), ("begin", "DD", "EAUTO x", "separate", "end"), ("begin", " INCLUDETEXT \"/etc/hosts\" ", "end"), ("begin", " LINK Excel.Sheet a", "separate", "end"),
                     ("begin", "begin", " QUOTE 68 ", "end", " x ", "end"), ("begin", "DDE x")):
            self.refused(m.CONNECTED, field(*runs), "Offer.docx", of=str(runs))
        self.refused(m.CONNECTED, words('<w:fldSimple w:instr=" DDE a b"/>'), "Offer.docx", of="a simple field")

    def test_a_link_to_an_outside_file(self):
        m = self.m
        for kind, target in (("hyperlink", "file:///Volumes/share/a.exe"), ("hyperlink", "\\\\server\\share\\a"), ("hyperlink", "javascript:alert(1)"), ("image", "https://example.com/a.png"),
                             ("attachedTemplate", "https://example.com/a.dotm"), ("subDocument", "https://example.com/a.docx"), ("frame", "https://example.com/a")):
            self.refused(m.OUTSIDE, linked(kind, target), of="%s %s" % (kind, target))
        self.refused(m.OUTSIDE, linked("image", "file:///etc/hosts", False), of="an outside file that says it is inside")
        self.refused(m.OUTSIDE, linked("image", "../../../a.png", False), of="out of the package")

    def test_a_call_that_hides_between_two_sheet_names(self):
        for text in ("'a\"b'!A1+cmd|'/c calc'!A0+'c\"d'!A1", "'cmd|/c calc'!A0", "cmd|'/c calc'!A0&\"", "_xlfn._xlws.WEBSERVICE(A1)", "x.WEBSERVICE(A1)"):
            self.refused(self.m.CONNECTED, formula(text.replace("&", "&amp;").replace("<", "&lt;")), of=text)
        for text in ("'It''s \"new\"'!A1&\" | \"&B1", "IF(A1=\"it's\",\"a|b\",'Q1 plan'!B2)", "MYIMAGE(A1)"):
            self.fine(formula(text.replace("&", "&amp;").replace("<", "&lt;")), of=text)

    def test_a_picture_that_a_web_link_names(self):
        web = "https://example.com/a.png"
        attr = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        doc = lambda inside: package("docx", {"word/_rels/document.xml.rels": rels(("hyperlink", web, True)),
                                              "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                                                                   'xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:v="urn:schemas-microsoft-com:vml" %s><w:body>%s</w:body></w:document>' % (attr, inside)})
        named = re.search(r'Id="([^"]+)"', rels(("hyperlink", web, True))).group(1)
        for inside in ('<a:blip r:link="%s"/>', '<a:blip r:embed="%s"/>', '<a:videoFile r:link="%s"/>', '<v:imagedata r:id="%s"/>', '<v:imagedata o:relid="%s"/>'):
            self.refused(self.m.OUTSIDE, doc(inside % named), "Plan.docx", of=inside)
        self.fine(doc('<w:hyperlink r:id="%s"/><a:hlinkClick r:id="%s"/>' % (named, named)), "Plan.docx")

    def test_a_picture_in_a_file_is_a_picture(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><rect %s="x()"/></svg>'
        kinds = lambda name: {"xl/media/" + name: {"png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"}[name[-3:]]}
        for of, name, body, say in (("a page", "a.png", b"<html><script>x()</script></html>", self.m.DAMAGED), ("a page as a photo", "a.jpg", b"<html></html>", self.m.DAMAGED),
                                    ("a zip behind a photo", "a.jpg", JPG + b"PK\x03\x04", getattr(self.m, "BEHIND", "")), ("a script on a drawing", "a.svg", svg % "onmouseover", self.m.MACRO),
                                    ("another one", "a.svg", svg % "onfocusin", self.m.MACRO)):
            self.refused(say, package(parts={"xl/media/" + name: body}, kinds=kinds(name)), of=of)
        for name, body in (("a.png", png()), ("a.jpg", JPG), ("b.png", JPG), ("a.svg", svg % "one")):
            self.fine(package(parts={"xl/media/" + name: body}, kinds=kinds(name)), of=name)

    def test_an_entity_is_never_read(self):
        self.refused(self.m.DAMAGED, package(parts={"xl/workbook.xml": '<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>'}))
        self.refused(self.m.DAMAGED, package(parts={"xl/workbook.xml": "<a>"}), of="XML that does not end")

    def test_a_part_of_an_unknown_kind(self):
        self.refused(self.m.UNKNOWN_PART, package(parts={"xl/a.dat": "x"}, ends='<Default Extension="dat" ContentType="application/x-strange"/>'))
        self.refused(self.m.UNKNOWN_PART, package(parts={"xl/a.dat": "x"}), of="of no kind at all")

    def test_ordinary_files_are_let_through(self):
        self.fine(linked("hyperlink", "https://example.com/a?b=c"), of="a link to a page")
        self.fine(linked("hyperlink", "mailto:ada@example.com"), of="a mail address")
        self.fine(formula("SUM(A1:A9)*2"))
        self.fine(formula("IF(A1=\"a|b\",1,2)"), of="a bar in words")
        self.fine(field("begin", " PAGE ", "separate", "end"), "Offer.docx", of="a page number")
        self.fine(field("begin", " HYPERLINK \"https://example.com\" ", "separate", "end"), "Offer.docx", of="a link field")
        self.fine(package(parts={"xl/media/a.png": png()}, ends='<Default Extension="png" ContentType="image/png"/>'), of="a picture")

    def test_a_chart_has_its_numbers_and_nothing_else(self):
        chart, book = "ppt/charts/chart1.xml", "ppt/embeddings/Book1.xlsx"

        def deck(inner, kind=K + "drawingml.chart+xml"):
            return package("pptx", {chart: "<c/>", "ppt/charts/_rels/chart1.xml.rels": rels(("package", "../embeddings/Book1.xlsx", False)), book: inner},
                           {chart: kind, book: K + "spreadsheetml.sheet"})
        self.fine(deck(package()), "Talk.pptx")
        self.refused(self.m.CONNECTED, deck(formula("cmd|'/C calc'!A0")), "Talk.pptx", of="a workbook that asks a program")
        self.refused(self.m.EMBEDDED, deck(package("docx")), "Talk.pptx", of="not a workbook")
        self.refused(self.m.EMBEDDED, deck(package(), K + "presentationml.slide+xml"), "Talk.pptx", of="not a chart")


class APdf(Case):
    def test_a_script_an_action_and_a_file(self):
        m = self.m
        for say, body in ((m.SCRIPT, "<< /S /JavaScript /JS (app.alert) >>"), (m.SCRIPT, "<< /S /Launch /F (a) >>"), (m.SCRIPT, "<< /S /J#61vaScript >>"), (m.SCRIPT, "<< /XFA 9 0 R >>"),
                          (m.SCRIPT, "<< /S /SubmitForm >>"), (m.PDF_FILE, "<< /EmbeddedFiles 9 0 R >>"), (m.PDF_FILE, "<< /Type /EmbeddedFile >>"), (m.PDF_FILE, "<< /Subtype /RichMedia >>"),
                          (m.LOCKED, "<< /Encrypt 9 0 R >>")):
            self.refused(say, pdf(body), "Plan.pdf", of=body)

    def test_what_is_hidden_in_a_packed_part(self):
        m, held = self.m, b"5 0 << /S /JavaScript /JS (x) >>"
        self.refused(m.SCRIPT, pdf(stream(b"/Type /ObjStm /N 1 /First 4 /Filter /FlateDecode", held)), "Plan.pdf", of="packed")
        self.refused(m.SCRIPT, pdf(stream(b"/N 1 /First 4 /Filter /FlateDecode", held)), "Plan.pdf", of="packed, and it does not say so")
        self.refused(m.SCRIPT, pdf(stream(b"/Type /ObjStm /N 1 /First 4", held, False)), "Plan.pdf", of="not packed")
        self.refused(m.SCRIPT, pdf(stream(b"/Type /ObjStm /N 1 /First 4 /Filter [/ASCIIHexDecode /FlateDecode]", binascii.hexlify(zlib.compress(held)) + b">", False)), "Plan.pdf", of="packed twice")
        self.refused(m.PDF_SHUT, pdf(stream(b"/Type /ObjStm /N 1 /First 4 /Filter /FlateDecode", b"no zlib", False)), "Plan.pdf", of="packed wrongly")
        self.refused(m.PDF_SHUT, pdf(stream(b"/Type /Obj#53tm /N 1 /First 4 /Filter /LZWDecode", b"x", False)), "Plan.pdf", of="another packing")

    def test_a_script_in_a_pack_that_a_dictionary_disguises(self):
        m, decoy = self.m, (b"<< /Type /ObjStmNot /Length 0 >>\nstream\n\nendstream",)
        hexed = lambda body: binascii.hexlify(body) + b">"
        for of, file in (("a string that says endobj", hidden(b"/X (endobj)", more=decoy)), ("another subtype", hidden(b"/Subtype /Y", more=decoy)),
                         ("both", hidden(b"/X (endobj) /Subtype /Y", more=decoy)), ("a small window", hidden(b"/X (endobj)", pack=small_window, more=decoy)),
                         ("in hex", hidden(b"/X (endobj)", b"/ASCIIHexDecode", hexed, more=decoy)), ("in hex, then packed", hidden(b"/X (endobj)", b"[/FlateDecode /ASCIIHexDecode]", lambda b: zlib.compress(hexed(b)), more=decoy)),
                         ("in base 85", hidden(b"/X (endobj)", b"/ASCII85Decode", lambda b: base64.a85encode(b) + b"~>", more=decoy)),
                         ("a comment that says endobj", hidden(b"%endobj\n/X 1", more=decoy)), ("a hex string", hidden(b"/X <656e646f626a> /Y (\\) endobj (x) stream)", more=decoy)),
                         ("a long dictionary", hidden(b"/X (" + b"endobj " * 3000 + b")", more=decoy)), ("the kind in escapes", hidden(kind=b"/T#79pe /Obj#53tm", more=decoy)),
                         ("the name in escapes", hidden(held=b"<< /S /J#61vaScript /J#53 (x) >>")), ("packed twice", hidden(b"/X (endobj)", b"[/FlateDecode /FlateDecode]", lambda b: zlib.compress(zlib.compress(b)), more=decoy))):
            self.refused(m.SCRIPT, file, "Plan.pdf", of=of)

    def test_what_is_not_read_whole_is_refused(self):
        m = self.m
        run = lambda body: bytes([len(body) - 1]) + body + b"\x80"
        for of, file in (("a packing not read here", hidden(filters=b"/RunLengthDecode", pack=run, held=b"<< /S /GoTo >>")), ("a short name for a packing", hidden(filters=b"/Fl")),
                         ("a key twice", hidden(b"/Filter /ASCIIHexDecode")), ("a pack that does not say it is one", hidden(kind=b"/Type /Other", held=b"<< /S /GoTo >>")),
                         ("a picture's packing on a pack", hidden(filters=b"[/FlateDecode /DCTDecode]", held=b"<< /S /GoTo >>")),
                         ("a stream that lies in another file", pdf(b"<< /F (other) /Length 0 >>\nstream\n\nendstream")),
                         ("a stream cut short", pdf(b"<< /Filter /FlateDecode /Length 6 >>\nstream\n" + zlib.compress(b"words" * 9)[:6] + b"\nendstream")),
                         ("a length that is not true", pdf(b"<< /Length 3 >>\nstream\nmore words\nendstream")), ("no length", pdf(b"<< /X 1 >>\nstream\nwords\nendstream")),
                         ("a length two objects give", pdf(b"<< /Length 4 0 R >>\nstream\nwords\nendstream", b"5", b"<< /X (4 0 obj 9 endobj) >>")),
                         ("a dictionary that does not end", pdf(b"<< /X [ (a) >>")), ("a string that does not end", pdf(b"<< /X (a >>")), ("a word that is none", pdf(b"<< /X maybe >>")),
                         ("an escape that is none", pdf(b"<< /X#ZZ 1 >>")), ("too deep", pdf(b"[" * 200 + b"]" * 200)), ("words between objects", pdf(head=b"%PDF-1.5\nwords\n")),
                         ("a table elsewhere", pdf(start=9))):
            self.refused(m.PDF_SHUT, file, "Plan.pdf", of=of)
        with self.subTest("a table that points into a string"):
            whole = pdf(b"<< /X (9 0 obj << /S /GoTo >> endobj) >>")
            at = whole.index(b"9 0 obj")
            self.assertEqual(m.PDF_SHUT, self.why(whole.replace(b"%010d" % whole.index(b"3 0 obj"), b"%010d" % at), "Plan.pdf"))

    def test_a_script_in_a_later_or_an_older_part_of_the_file(self):
        plain, asks = pdf(), pdf(SCRIPTED)
        add = lambda before, body: before + b"3 0 obj\n" + body + b"\nendobj\nxref\n3 1\n%010d 00000 n \ntrailer\n<< /Size 4 /Root 1 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(before), before.index(b"xref\n0"), len(before) + len(body) + 16)
        self.fine(add(plain, b"<< /S /GoTo >>"), "Plan.pdf", of="changed after it was made")
        self.refused(self.m.SCRIPT, add(plain, SCRIPTED), "Plan.pdf", of="added later")
        self.refused(self.m.SCRIPT, add(asks, b"<< /S /GoTo >>"), "Plan.pdf", of="taken out later, and still there")
        self.refused(self.m.SCRIPT, plain + asks, "Plan.pdf", of="two files in one")
        self.refused(self.m.LOCKED, pdf(trailer="/Encrypt << /Filter /Standard >>"), "Plan.pdf", of="a password")
        self.refused(self.m.LOCKED, hidden(b"/Encrypt 7 0 R", held=b"<< >>"), "Plan.pdf", of="a password, said elsewhere")

    def test_an_object_where_a_reader_that_repairs_the_file_finds_it(self):
        """A table that a reader finds broken is made again from the bytes, by the words that start an object, wherever they stand."""
        packed = binascii.hexlify(zlib.compress(b"9 0 " + SCRIPTED)) + b">"
        inner = b"8 0 obj\n<< /Type /ObjStm /N 1 /First 4 /Filter [/ASCIIHexDecode /FlateDecode] /Length %d >>\nstream\n" % len(packed) + packed + b"\nendstream\nendobj\n"
        for of, body in (("in a string", b"<< /X (\n" + inner + b") >>"), ("in a plain stream", b"<< /Length %d >>\nstream\n" % len(inner) + inner + b"\nendstream"),
                         ("with a comment between", b"<< /X (8 0 %x\nobj) >>"), ("with no gap", b"<< /X (8 0obj) >>"), ("with a comment before the second number", b"<< /X (8 %x\n0 obj) >>"), ("in a comment", b"<< >> % 8 0 obj << >>\n"),
                         ("after a long gap", b"<< /X (8 0" + b" " * 400 + b"obj) >>"), ("a trailer", b"<< /X (trailer << /Root 3 0 R >>) >>")):
            self.refused(self.m.PDF_SHUT, pdf(body), "Plan.pdf", of=of)
        self.refused(self.m.PDF_SHUT, pdf() + b"%startxref\n%9\n", "Plan.pdf", of="a place of a table in a comment")
        self.fine(pdf(b"<< /Title (An object, an obj and 12 objects) >>"), "Plan.pdf")

    def test_a_photo_in_a_pdf(self):
        said = b"/Type /XObject /Subtype /Image /Width 1 /Height 1 /Filter /DCTDecode"
        self.fine(pdf(stream(said, JPG, False)), "Plan.pdf")
        self.refused(self.m.PDF_SHUT, pdf(stream(said, SCRIPTED.replace(b"JavaScript", b"Other"), False)), "Plan.pdf", of="no photo")

    def test_an_ordinary_one(self):
        self.fine(pdf(stream(b"/Type /ObjStm /N 1 /First 4 /Filter /FlateDecode", b"5 0 << /Type /Page >>"), stream(b"/Filter /FlateDecode", b"BT (words) Tj ET"),
                      "<< /S /URI /URI (https://example.com) >>", "<< /S /GoTo /D [1 0 R /Fit] >>"), "Plan.pdf")
        self.fine(hidden(held=b"<< /S /GoTo /D [2 0 R /Fit] >>"), "Plan.pdf", of="its objects in a pack, as most programs write them")
        self.assertNotIn("let through", self.why(b"%PDF-1.5\nwords", "Plan.pdf"))

    def test_one_that_unpacks_to_too_much(self):
        big = zlib.compress(b"\0" * (self.m.PART_LIMIT + 1))
        self.refused(self.m.TOO_LARGE, pdf(b"<< /Filter /FlateDecode /Length %d >>\nstream\n" % len(big) + big + b"\nendstream"), "Plan.pdf")


class PicturesAndText(Case):
    def test_a_picture_with_something_behind_it(self):
        self.refused(self.m.DAMAGED, png() + b"PK\x03\x04", "Lift.png")
        self.refused(self.m.DAMAGED, png()[:-6], "Lift.png", of="cut off")
        self.refused(self.m.DAMAGED, JPG[:22], "Lift.jpg", of="a photo cut off")

    def test_what_stands_after_a_photo(self):
        """Phones write more whole pictures after the first one, and one maker a small tail with a list of what is in it."""
        piece = b"\0\0\x01\x0a\x0e\0\0\0Image_UTC_Data1700000000000"
        tail = lambda piece, long=None: piece + b"SEFH" + struct.pack("<IIHHII", 106, 1, 0, 0x0a01, len(piece), len(piece) if long is None else long) + struct.pack("<I", 24) + b"SEFT"
        for of, file in (("a second picture", JPG + JPG), ("a gap, then two", JPG + b"\0" * 9 + JPG + JPG), ("a phone's tail", JPG + tail(piece)), ("a picture and the tail", JPG + JPG + tail(piece))):
            self.fine(file, "Lift.jpg", of=of)
        for of, more in (("a zip", package()), ("a program", b"MZ" + b"\0" * 90), ("a page", b"<script>alert(1)</script>"), ("a film", b"\0\0\0\x18ftypmp42" + b"\0" * 40), ("after a second picture", JPG + b"PK\x03\x04"),
                         ("a tail that leaves bytes out", tail(piece, 9)), ("bytes before the tail", b"words" + tail(piece)), ("a tail too long", tail(piece + b"\0" * 20000))):
            self.refused(getattr(self.m, "BEHIND", "a reason that names what is behind it"), JPG + more, "Lift.jpg", of=of)
        self.refused(self.m.DAMAGED, JPG + JPG[:20], "Lift.jpg", of="a second picture cut off")

    def test_text_is_utf_8(self):
        for name in ("Note.txt", "List.csv"):
            self.refused(self.m.NOT_UTF8, b"a\x00b", name, of="a NUL")
            self.refused(self.m.NOT_UTF8, "Caff\u00e8".encode("latin-1"), name, of="latin-1")
            self.refused(self.m.NOT_UTF8, "words".encode("utf-16"), name, of="UTF-16")

    def test_a_cell_that_opens_as_a_formula_is_said(self):
        for text in ("a,=1+1\n", "a;@SUM(A1)\n", "a\t+A1\n", "a, =1\n", "-A1\n"):
            self.fine(text.encode(), "List.csv", self.m.FORMULAS, of=repr(text))
        for text in ("a,-12\n", "a,+3.5\n", "a,-12%\n", "a,b=c\n", "a;-1,5\n"):
            self.fine(text.encode(), "List.csv", of=repr(text))
        self.fine(b"=1+1\n", "Note.txt", of="plain text is no table")

    def test_a_cell_that_asks_another_program_is_refused(self):
        for text in ("a,=cmd|'/C calc'!A0\n", "a;\"=WEBSERVICE(\"\"https://example.com\"\")\"\n", "a\t@SUM(1)|b\n"):
            self.refused(self.m.CONNECTED, text.encode(), "List.csv", of=repr(text))


class TheProcess(Case):
    def ask(self, path, name):
        p = subprocess.run([sys.executable, "-I", "-B", str(WORKER)], input=json.dumps({"path": str(path), "name": name}).encode(), capture_output=True, timeout=60)
        self.assertEqual((0, b""), (p.returncode, p.stderr))
        return json.loads(p.stdout.decode())

    def test_it_answers_in_words_and_follows_no_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            real, link = Path(tmp) / "a", Path(tmp) / "b"
            real.write_bytes(package())
            link.symlink_to(real)
            self.assertEqual({"kind": "xlsx", "note": ""}, self.ask(real, "Quote.xlsx"))
            self.assertEqual({"say": self.m.DAMAGED}, self.ask(link, "Quote.xlsx"))
            self.assertEqual({"say": self.m.DAMAGED}, self.ask(Path(tmp) / "none", "Quote.xlsx"))
            real.write_bytes(package(parts={"xl/vbaProject.bin": b"x"}))
            self.assertEqual({"say": self.m.MACRO}, self.ask(real, "Quote.xlsx"))


if __name__ == "__main__":
    unittest.main()
