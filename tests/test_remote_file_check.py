"""The check of a file that a chat sends, before it may come into the workspace (#1017): what it refuses, and the ordinary files it lets through.

The check is a process of its own (extras/remote/tools/file_check.py). Every file here is made here, with invented words.
"""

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
        for name, data in (("Quote.xlsx", package()), ("Quote.XLSX", package()), ("Offer.docx", package("docx")), ("Talk.pptx", package("pptx")),
                           ("Lift.png", png()), ("Lift.jpg", JPG), ("Lift.jpeg", JPG), ("List.csv", b"a,b\n1,2\n"), ("Note.txt", "Caff\u00e8\n".encode())):
            self.fine(data, name)

    def test_a_name_that_says_another_kind_is_refused(self):
        m = self.m
        for name, data, called in (("Quote.xlsx", package("docx"), "docx"), ("Lift.png", JPG, "jpg"), ("Note.txt", JPG, "jpg"),
                                   ("List.csv", package(), "xlsx"), ("Lift.jpg", b"MZ\x90\x00", "program"),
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

    ELSEWHERE = ("file:///opt/tools/a", "FILE:///a", "\\\\server\\share\\a.exe", "//server/share/a.exe", "javascript:alert(1)", "vbscript:x", "data:text/html,x", "ftp://example.com/a", "smb://server/a",
                 "ms-word:ofe|u|https://example.com/a", "C:\\a.exe")

    @staticmethod
    def safe(text):
        return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")

    def test_a_link_leads_to_the_web_or_a_mail_address_and_nowhere_else(self):
        """In each of the three programs, and in each way a file can say where a link leads."""
        for to in self.ELSEWHERE:
            for book in ("xlsx", "docx", "pptx"):
                self.refused(self.m.OUTSIDE, linked("hyperlink", to, True, book), "a." + book, of="%s, a link: %s" % (book, to))
                self.refused(self.m.OUTSIDE, linked("hyperlink", to, False, book), "a." + book, of="%s, a link that says it is inside: %s" % (book, to))
            for of, data in (("a formula", formula(self.safe('HYPERLINK("%s","x")' % to))), ("a cell's link", sheet('<hyperlinks><hyperlink ref="A1" location="%s"/></hyperlinks>' % self.safe(to)))):
                with self.subTest(of="xlsx, %s: %s" % (of, to)):
                    self.assertNotIn("let through", self.why(data))
            for of, data in (("a field", field("begin", self.safe('HYPERLINK "%s"' % to.replace("\\", "\\\\")), "separate", "end")), ("a short field", words('<w:fldSimple w:instr="%s"/>' % self.safe("HYPERLINK " + to))),
                             ("a link's place", words('<w:hyperlink w:docLocation="%s"/>' % self.safe(to)))):
                self.refused(self.m.OUTSIDE, data, "a.docx", of="docx, %s: %s" % (of, to))
        for to in ("https://example.com/a?b=1", "http://example.com", "mailto:ada@example.com"):
            for book in ("xlsx", "docx", "pptx"):
                self.fine(linked("hyperlink", to, True, book), "a." + book, of=book + to)
            self.fine(formula(self.safe('HYPERLINK("%s","x")' % to)), of="a formula " + to)
            self.fine(field("begin", self.safe('HYPERLINK "%s" \\o "a tip" \\t "_blank"' % to), "separate", "end"), "a.docx", of="a field " + to)

    def test_a_link_whose_target_cannot_be_known(self):
        for text in ("HYPERLINK(A1)", 'HYPERLINK("fi"&"le:///a")', 'hyperlink ( +"file:///a")', 'HYPERLINK(IF(A1,"file:///a"))', 'IF(A1,"https://example.com",HYPERLINK(B1))', 'HYPERLINK("[Other.xlsx]Sheet1!A1")',
                     "T['#x]+HYPERLINK(A1)+T['#y]", "'a\"b'!A1+T['#x]+HYPERLINK(A1)+T['#y]", "_xleta.HYPERLINK", 'A1&"+HYPERLINK(A1)'):
            self.refused(self.m.OUTSIDE, formula(self.safe(text)), of=text)
        self.refused(self.m.CONNECTED, formula("T['#x]+WEBSERVICE(A1)+T['#y]"), of="another call behind a column's sign")
        for text in ('HYPERLINK("https://example.com/?q="&A1,B1)', 'IF(A1="HYPERLINK(x)",1,2)', "SUM(T[[#This Row],[A b]])", "SUM(Hyperlink!A1)"):
            self.fine(formula(self.safe(text)), of=text)
        for of, data in (("from another field", field("begin", "HYPERLINK ", "begin", "QUOTE x", "end", "separate", "end")), ("cut into runs", field("begin", "HYPER", 'LINK "fi', 'le:///a"', "separate", "end")),
                         ("no target", field("begin", "HYPERLINK", "separate", "end")), ("two", field("begin", 'HYPERLINK "https://example.com" file:///a', "separate", "end")),
                         ("a place and a file", field("begin", 'HYPERLINK "file:///a" \\l "x"', "separate", "end"))):
            self.refused(self.m.OUTSIDE, data, "a.docx", of=of)
        self.fine(field("begin", 'HYPERLINK \\l "_Toc1"', "separate", "begin", "PAGEREF _Toc1 \\h", "separate", "end", "end"), "a.docx", of="a table of contents")
        base = lambda to: package(parts={"docProps/app.xml": HEAD + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><HyperlinkBase>%s</HyperlinkBase></Properties>' % to},
                                  kinds={"docProps/app.xml": K + "extended-properties+xml"})
        self.refused(self.m.OUTSIDE, base("file://server/"), of="what is put before each link")
        self.fine(base("https://example.com/"))
        self.fine(sheet('<hyperlinks><hyperlink ref="A1" location="Sheet1!A1:B2"/><hyperlink ref="A2" location="A1:B2"/><hyperlink ref="A3" location="MK:MZ"/></hyperlinks>'))
        self.refused(self.m.OUTSIDE, sheet('<hyperlinks><hyperlink ref="A1" location="java&#9;script:x"/></hyperlinks>'), of="a tab in the scheme")
        for cell in ('"=HYPERLINK(""file:///a"",""x"")"\n', "=HYPERLINK(A1)\n"):
            self.refused(self.m.OUTSIDE, cell.encode(), "List.csv", of=cell)
        self.fine(b'"=HYPERLINK(""https://example.com"",""x"")"\n', "List.csv", note=self.m.FORMULAS)

    OTHER_BOOKS = (r"'\\host.example\share\[b.xlsx]S'!A1", "'file:///x/[b.xlsx]S'!A1", "'https://a.example/[b.xlsx]S'!A1", "'smb://host.example/s/[b.xlsx]S'!A1", "'/Volumes/x/[b.xlsx]S'!A1", "'[b.xlsx]S'!A1",
                   "[b.xlsx]S!A1", "SUM(1,[b.xlsx]S!A1:B2)", "[b.xlsx]!Total", "[b.xlsx] S!A1", "[b.xlsx]'S'!A1", r"'C:\x\b.xlsx'!Total", r"C:\x\[b.xlsx]S!A1", r"\\host.example\share\b.xlsx!Total",
                   "'file:///etc/hosts'#$Sheet1.A1", "'It''s/[b.xlsx]S'!A1", 'INDIRECT("\'[b.xlsx]S\'!A1")', r"""INDIRECT("'\\host.example\s\[b.xlsx]S'!A1")""", "T['#x]+'file:///x/[b.xlsx]S'!A1",
                   r"\\host.example\share\[1]S!A1", "https://a.example/[1]S!A1", r"C:\x\[1]S!A1", "SUM(/Volumes/x/[1]S!A1)", "'C:b.xlsx'!A1", "'smb:host'!A1", "'Jan 2026:Mar 2026'#$S.A1", "'[1]Jan 2026:Mar 2026'!A1")

    def test_a_formula_that_names_another_workbook(self):
        for text in self.OTHER_BOOKS:
            self.refused(self.m.OUTSIDE, formula(self.safe(text)), of="xlsx: " + text)
            self.refused(self.m.OUTSIDE, ('a,b\n"=%s",1\n' % text.replace('"', '""')).encode(), "List.csv", of="csv: " + text)
        for text in ("+'file:///x/[b.xlsx]S'!A1", "-[b.xlsx]S!A1", "@'file:///etc/hosts'#$Sheet1.A1"):
            self.refused(self.m.OUTSIDE, ('a;"%s"\n' % text).encode(), "List.csv", of="csv: " + text)
        for tag in ("<definedNames><definedName name=\"a\">%s</definedName></definedNames>", "<dataValidations><dataValidation><formula1>%s</formula1></dataValidation></dataValidations>"):
            self.refused(self.m.OUTSIDE, sheet(tag % "'file:///x/[b.xlsx]S'!A1"), of=tag)

    def test_ordinary_formulas(self):
        for text in ("SUM(A1:B2)/C1", "Sheet2!A1", "'My Sheet'!$A$1:$B$2", "'It''s here'!A1+'a & b (2)'!B2", "SUM(Jan:Dec!A1)", "SUM('Jan 2026:Mar 2026'!B2)", "[@Qty]/[@Price]", "AVERAGE('It''s 1:Week 2'!A1:B2)", "SUM(Table1[Column])", "Table1[[#This Row],[Net price]]*Table1[@Qty]", "[@Qty]*[@[Net price]]",
                     "SUM(Table1[[#Headers],[a]:[b]])", "Table1[Col'[1']]+1", "Table1[a]/Sheet2!B1", "Table1[a]*'My Sheet'!B1", "Table1[a] Sheet2!B:B", "[0]!Total", "XLOOKUP(A1,Table1[a],Table1[b])", "A1#", "SUM(Sheet2!A1#)",
                     'IF(A1="a/b [c]!","https://x: \\\\y","it\'s")', 'TEXT(A1,"dd/mm/yyyy hh:mm")', 'INDIRECT("\'"&A1&"\'!B2")', 'INDIRECT("Table1[a]")', "#REF!+Sheet1!#REF!", "{1,2;3,4}", "A1:INDEX(B:B,3)", "_xlfn.LET(_xlpm.x,1,_xlpm.x+1)",
                     "'Caff\u00e8 1.2'!A1", "SUM('My Sheet'!A:A)-SUM(Table1[a])", "1/2*(3-4)^2&\"!\""):
            self.fine(formula(self.safe(text)), of="xlsx: " + text)
            self.fine(('a,b\n"=%s",1\n' % text.replace('"', '""')).encode(), "List.csv", note=self.m.FORMULAS, of="csv: " + text)
        for text in ("- [x] done!", "- [ ] call the 'a/b' team!", "- see https://example.com/a!", "- don't use C:\\old\\path", "+39 051 123/456", "@acme: see [notes]", "- a hyperlink, or two", "- it's [here]: yes!"):
            self.fine(('a,b\n"%s",1\n' % text).encode(), "List.csv", note=self.m.FORMULAS, of="words: " + text)

    # What a cell or a link names and is let in since 0.111.0: each was refused, and none names a path, a share or an address.
    WORDS_IN = ("- it's 3:1, see 'x'!", "- the 'A:B' # is wrong", "-[TODO]!important")
    # Beside each of them, the forms that stay as they were.
    WORDS_STAY_OUT = ("- it's 3:1, see 'x'!A1", "- it's //host.example/s, see 'x'!", r"- it's C:\x, see 'x'!", "- it's C:b.xlsx, see 'x'!", "- it's file:b, see 'x'!", "- it's [b.xlsx], see 'x'!",
                      "+it's 3:1, see 'x'!", "- 'C:b.xlsx' # is wrong", "-'A:B'#$S.A1", "-'A:B' #S.A1", "-'A:B' # $S.A1", "- the '//host.example/b' # is wrong", "+'A:B' # is wrong", "- the 'A:B' ! is wrong",
                      "-[b.xlsx]!important", "-[TODO]!A1", "-[TODO]S!important", "-[Book1]!Total", "+[TODO]!important", "-[TODO]!important+1", "-[a/b]!important", "-1+[TODO]!important",
                      "-'https://a.example/[b.xlsx]S'!A1", "-[b.xlsx]S!A1", r"-'\\host.example\s\b.xlsx'!Total", "- ratio 'x:y'! good")
    # A disk, a volume or an address where a range over sheets stands: it was let in, and is refused since 0.111.0.
    NO_SHEETS = ("'Shared Disk:Budget.xlsx'!Total", "'HD:b.xlsx'!Total", "' C:b.xlsx'!Total", "'C :b.xlsx'!Total", "' file:b.xlsx'!A1", "' smb:host.example'!A1", "' https:a.example'!A1", "'mailto:dana@a.example'!A1",
                 "'vbscript:x'!A1", "'ms-excel:ofe'!A1", "'search-ms:query=x'!A1", "'host.example:8080'!A1", """INDIRECT("'HD:b.xlsx'!Total")""", "'C :Data'!A1", "' C:Data'!A1", "'\u200bC:Data'!A1", "'\u00a0D:Data'!A1",
                 "'fi\u200ble:Data'!A1", "'file :Data'!A1", "'10.0.0.1:80'!A1", "'Shared Disk:Budget.xlsx'!A1", "'Jan 2026:Mar 2026'!Total", "'Jan 2026:Mar 2026'!A1B", "'Jan 2026:Mar 2026'!A1(1)", "'Jan 2026:Mar 2026'![b.xlsx]S!A1",
                 """INDIRECT("' C:b.xlsx'!A1")""")
    SHEETS_IN = ("'Jan 2026:Mar 2026'!B2", "SUM('Q1-2026:Q4-2026'!C5)", "AVERAGE('Week 1:Week 52'!$B$2:$B$8)", "SUM('It''s 1:Week 2'!A1:B2)", "SUM('Data v1.2:Data v1.9'!B2)", "SUM('v1.2:2026'!B2)", "SUM('a b:c d'!A:A)", "SUM('1:12'!$3:4)",
                 "SUM('Jan:Mar'!A1,'Apr:Jun'!A1)", "SUM('Notes, file:Notes, last'!A1)", "SUM('Jan 2026:Mar 2026'!#REF!)", "SUM('Jan 2026:Mar 2026'!A1#)", """INDIRECT("'Jan 2026:Mar 2026'!B2")""", """INDIRECT(TEXT(A1,"h:mm")&"it's 3:1, isn't it!")""")
    # A path with no quotes around it, in a cell that opens with another sign than =, and a numbered workbook at the end of a path.
    PATH_CELLS = (r"+\\host.example\s\[1]S!A1", r"-2+\\host.example\s\[1]S!A1", r"@\\host.example\s\[1]S!A1", r"-\\host.example\s\[12]S!A1", "+https://a.example/[1]S!A1", r"+C:\x\[1]S!A1", r"+\\host.example\s\b.xlsx!Total",
                  "+//host.example/s/b.xlsx!Total", "=C:[1]S!A1", "=HD:[1]S!A1", r"=\\host.example\share\ [1]S!A1", r"-2+\\host.example\s\b.xlsx!Total", r"@\\host.example\s\b.xlsx!Total", "+https://a.example/b.xlsx!Total",
                  r"+C:\x\b.xlsx!Total", r"+ \\host.example\s\b.xlsx!Total", r"+SUM(1, \\host.example\s\b.xlsx!A1)", r'+"a"&\\host.example\s\b.xlsx!Total', r"+1/ \\host.example\s\b.xlsx!Total", "+HD:[1]S!A1",
                  r"+\\host.example\share\ [1]S!A1", r"+host.example\s\b.xlsx!Total")
    WORDS_STAY_IN = ("- see https://a.example/x!", "- see https://a.example/x!y", "- https://a.example/x!", "- https://a.example/maps/@51.5,-0.1/data=!3m1!4b1", "- https://a.example/#!/page", "- [x] https://a.example/x!y", "- see a/[1] for more!",
                     "- see [1] and [2]", "+1/[1]", "-/x/[1] it!s", r"- see \\office\share\doc for more!", "- path C:/x/y!", "- a/b tested: ok!", "- 10:30 Dana's call (Bo's too)!", "- see also: [2] it's there!", "+[1]S!A1",
                     "- Dana's ratio 3:1 isn't final!", "- [draft] ready!", "+49 30 1234 (office)", "@dana", "- HYPERLINK is a function", "-'Jan 2026:Mar 2026'!A1")

    def cell(self, text):
        return ('a,b\n"%s",1\n' % text.replace('"', '""')).encode()

    def test_words_that_name_no_other_file_are_let_in(self):
        for text in self.WORDS_IN + self.WORDS_STAY_IN:
            self.fine(self.cell(text), "List.csv", note=self.m.FORMULAS, of=text)
            self.fine(('%s;"%s"\n' % (text, "https://a.example")).encode(), "List.csv", note=self.m.FORMULAS, of="beside a web page: " + text)

    def test_words_beside_them_that_may_name_one_stay_refused(self):
        for text in self.WORDS_STAY_OUT:
            self.refused(self.m.OUTSIDE, self.cell(text), "List.csv", of=text)
        self.refused(self.m.OUTSIDE, b"- it's 3:1, see 'x'!,-'C:b.xlsx'!Total\n", "List.csv", of="another cell of the line")
        self.refused(self.m.OUTSIDE, b"- it's 3:1, see 'x'!;+it's //host.example/s'!A1\n", "List.csv", of="another cell that does not close")

    def test_a_disk_a_volume_or_an_address_is_no_range_over_sheets(self):
        name = "<definedNames><definedName name=\"a\">%s</definedName></definedNames>"
        for text in self.NO_SHEETS:
            for of, data, book in (("a formula", formula(self.safe(text)), "Quote.xlsx"), ("a name", sheet(name % self.safe(text)), "Quote.xlsx"), ("a CSV", self.cell("=" + text), "List.csv"), ("words", self.cell("+" + text), "List.csv")):
                self.refused(self.m.OUTSIDE, data, book, of="%s: %r" % (of, text))
            with self.subTest("a chart: %r" % text), self.assertRaises(self.m.Say):
                self.m.formula(text, named=True)
        for text in self.SHEETS_IN:
            self.fine(formula(self.safe(text)), of=text)
            self.fine(self.cell("=" + text), "List.csv", note=self.m.FORMULAS, of="csv: " + text)
            self.m.formula(text, named=True)

    def test_a_path_with_no_quotes_in_a_cell_that_opens_with_another_sign(self):
        for text in self.PATH_CELLS:
            self.refused(self.m.OUTSIDE, self.cell(text), "List.csv", of=text)
            self.refused(self.m.OUTSIDE, formula(self.safe(text.lstrip("="))), of="xlsx: " + text)

    @staticmethod
    def link_of(target, attrs="", inside="", book="xlsx"):
        """What openpyxl writes for `cell.hyperlink = target`: an outside relationship, whatever the target is."""
        part = {"xlsx": "xl/worksheets/sheet1.xml", "docx": "word/document.xml"}[book]
        body = {"xlsx": '<worksheet xmlns="%s" xmlns:r="%s"><hyperlinks><hyperlink ref="A1" r:id="r0" %s/></hyperlinks>%s</worksheet>' % (S, R[:-1], attrs, inside),
                "docx": '<w:document xmlns:w="%s" xmlns:r="%s"><w:body><w:hyperlink r:id="r0"/></w:body></w:document>' % (W, R[:-1])}[book]
        return package(book, {part: HEAD + body, "%s/_rels/%s.rels" % tuple(part.rsplit("/", 1)): rels(("hyperlink", target.replace("&", "&amp;"), True))},
                       {part: K + "spreadsheetml.worksheet+xml"} if book == "xlsx" else None)

    def test_a_link_inside_a_workbook_as_openpyxl_writes_it(self):
        for to in ("'Q1-2026'!A1",) + self.A_PLACE:
            self.fine(self.link_of("#" + to), of=to)
        for to in self.NO_PLACE + ("", "'Q1-2026'!A1 ", " A1", "#A1", "Table1[#All]", "A1?x=//host.example", "//host.example/s"):
            self.refused(self.m.OUTSIDE, self.link_of("#" + to), of="#" + to)
        for to in ("#%5Bb.xlsx%5DS!A1", "#%5C%5Chost.example%5Cs%5Cb.xlsx!Total", "#%2F%2Fhost.example%2Fs%2Fb.xlsx!Total", "#file%3A%2F%2F%2Fx%2Fb.xlsx!Total", "#C%3A%5Cx%5Cb.xlsx!Total", "#'Growth %'!A1"):
            self.refused(self.m.OUTSIDE, self.link_of(to), of="with a percent sign: " + to)
        for to in ("b.xlsx#Sheet1!A1", " #A1", "'Q1-2026'!A1", "https:#A1"):
            self.refused(self.m.OUTSIDE, self.link_of(to), of=to)
        self.refused(self.m.OUTSIDE, self.link_of("#A1", 'location="//host.example/s"'), of="with another place beside it")
        self.refused(self.m.OUTSIDE, self.link_of("#A1", inside='<drawing r:id="r0"/>'), of="used by something else than a link")
        self.refused(self.m.OUTSIDE, self.link_of("#A1", book="docx"), "Offer.docx", of="in a document")
        self.refused(self.m.OUTSIDE, package("xlsx", {"xl/_rels/workbook.xml.rels": rels(("image", "#A1", True))}), of="a picture")

    def test_a_cell_link_to_a_table_and_to_cells_that_name_their_sheet_twice(self):
        cell = lambda to: sheet('<hyperlinks><hyperlink ref="A1" location="%s"/></hyperlinks>' % self.safe(to))
        for to in ("Table1[#All]", "Table1[Price]", "Table1[Net price]", "Sheet1!A1:Sheet1!B2", "'My Sheet'!$A$1:'My Sheet'!$B$2"):
            self.fine(cell(to), of=to)
        for to in ("Table1[b.xlsx]S!A1", "Table1[b.xlsx]", "Table1[//host.example/s]", r"Table1[\\host.example\s]", "Table1[a:b]", "[Price]", "Table1[a]!A1", "file:Table1[a]", "Sheet1!A1:Sheet2!B2", "Sheet1!A1:C:b!A1", "Table1[#All", "smb:h!A1:smb:h!B2"):
            self.refused(self.m.OUTSIDE, cell(to), of=to)

    def test_a_field_whose_name_holds_an_accented_letter(self):
        for word in ("D\u00c9DE", "D\u00e9\u00e8DE", "\u00dcBERSCHRIFT", "R\u00c9F"):
            self.fine(field("begin", " %s " % word, "separate", "end"), "Offer.docx", of=word)
        for word in ("DDE", "DDEAUTO", "LINK", "INCLUDETEXT", "INCLUDEPICTURE", "IMPORT", "DATABASE", "EMBED", "MACROBUTTON"):       # plain, and alone in its field
            self.refused(self.m.CONNECTED, field("begin", " %s " % word, "separate", "end"), "Offer.docx", of=word + " alone")
            self.refused(self.m.CONNECTED, words('<w:fldSimple w:instr=" %s "/>' % word), "Offer.docx", of=word + " alone, a simple field")
        for sign in ("\u200b", "\u034f", "\u00ad", "\u2060", "\ufe0f", "\u3164", "\u115f", "\u180b", "\u0301", "\ue000", "\U000e0041", "\u2800", "\u00bb", "\u201c"):
            for word in (sign + "HYPERLINK", "HYPER%sLINK" % sign, "HYPERLINK" + sign):
                self.refused(self.m.OUTSIDE, field("begin", ' %s "file:///x" ' % word, "separate", "end"), "Offer.docx", of=repr(word))
            self.refused(self.m.CONNECTED, field("begin", " D%sDE a b" % sign, "separate", "end"), "Offer.docx", of="%r in DDE" % sign)
        # With anything beside it, before or after a refused name, or as a word of its own, it hides nothing. Nor does a letter that is no accented one.
        self.refused(self.m.CONNECTED, field("begin", " D\u00c9DE ", "begin", " QUOTE x ", "end", "separate", "end"), "Offer.docx", of="another field beside it")
        file = '"file:///x"'
        for text, say in ((" \u00e9 HYPERLINK " + file, self.m.OUTSIDE), ("HYPERLINK\u00e9 " + file, self.m.OUTSIDE), (" DDE\u00e9 excel a b", self.m.CONNECTED), (" \u00aaDDE excel a b", self.m.CONNECTED),
                          (' INCLUDEPICTURE\u00e9 "https://a.example/x.png"', self.m.CONNECTED), (' LINK\u017f Excel.Sheet.12 "x"', self.m.CONNECTED), ("\u00e9HYPERLINK " + file, self.m.OUTSIDE), ("\u00e9\u00e8HYPERLINK\u00e9\u00e8 " + file, self.m.OUTSIDE),
                          (" \u00c9LINK Excel.Sheet a", self.m.CONNECTED), (" D\u00c9DE excel a b", self.m.CONNECTED), ("HYPER\u00e9LINK " + file, self.m.OUTSIDE), (" INCLUDE\u00c9TEXT " + file, self.m.CONNECTED), (" D\u02b0DE ", self.m.CONNECTED), (" D\u02b0DE a b", self.m.CONNECTED), (" D\u0416DE a b", self.m.CONNECTED), (" \u00e9 \u00e8 DDEAUTO a b", self.m.CONNECTED), ('HYPERLINK\u00e9"file:///x"', self.m.OUTSIDE)):
            self.refused(say, field("begin", text, "separate", "end"), "Offer.docx", of=ascii(text))
            self.refused(say, words('<w:fldSimple w:instr="%s"/>' % self.safe(text)), "Offer.docx", of="a simple field: " + ascii(text))

    def test_a_formula_longer_than_any_program_takes(self):
        self.refused(self.m.TOO_LARGE, formula("1+" * 40000 + "1"))
        self.refused(self.m.TOO_LARGE, b"=" + b"'a" * 40000, "List.csv", of="csv")
        self.fine(formula("1+" * 4000 + "1"))

    def test_the_numbers_of_a_chart_may_say_what_their_workbook_was_called(self):
        chart = lambda book, text: package(book, {"%s/charts/chart1.xml" % {"docx": "word", "pptx": "ppt", "xlsx": "xl"}[book]: HEAD + '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:f>%s</c:f></c:chartSpace>' % text},
                                           {"%s/charts/chart1.xml" % {"docx": "word", "pptx": "ppt", "xlsx": "xl"}[book]: K + "drawingml.chart+xml"})
        for book in ("docx", "pptx"):
            self.fine(chart(book, "[Chart in Microsoft PowerPoint]Sheet1!$A$1"), "a." + book, of=book)
            self.fine(chart(book, "'[Book 1.xlsx]Sheet1'!$A$1"), "a." + book, of=book + ", quoted")
            self.refused(self.m.OUTSIDE, chart(book, "'file:///x/[b.xlsx]S'!$A$1"), "a." + book, of=book + ", a path")
        self.refused(self.m.OUTSIDE, chart("xlsx", "'[b.xlsx]S'!$A$1"), of="xlsx")

    def test_a_call_that_is_handed_on_as_a_value(self):
        for text in ('LET(f,HYPERLINK,f("file:///x"))', 'IF(1,HYPERLINK)("file:///x")', 'APPLY(HYPERLINK,"file:///x")', '(HYPERLINK)("file:///x")', '_xlfn.LET(_xlpm.f,_xlfn.HYPERLINK,_xlpm.f("file:///x"))'):
            self.refused(self.m.OUTSIDE, formula(self.safe(text)), of="xlsx: " + text)
            for sign in "=+-@":
                self.refused(self.m.OUTSIDE, ('"%s%s"\n' % (sign, text.replace('"', '""'))).encode(), "List.csv", of="csv: " + sign + text)
        for text in ('LET(f,WEBSERVICE,f("https://a.example"))', '_xleta.WEBSERVICE', 'IMPORTXML("https://a.example","//a")', 'IMPORTDATA("https://a.example")'):
            self.refused(self.m.CONNECTED, formula(self.safe(text)), of=text)

    NO_PLACE = ("file:///etc/hosts", r"'\\host.example\share\[b.xlsx]S'!A1", "[//host.example/share/b.xlsx]S!A1", "[b.xlsx]S!A1", "smb:host", "calculator:", "x-apple.systempreferences:", "tel:1", "/etc/hosts", "~/x", "javascript:alert(1)")
    A_PLACE = ("Sheet1!A1", "'My Sheet'!$A$1:$B$2", "My Sheet!A1", "'It''s'!A1", "A1", "MK:MZ", "Sheet1!3:4", "Total_2026", "Sheet1!Total", "#REF!", "Sheet1!#REF!")

    def test_a_place_in_the_same_workbook(self):
        for to in self.NO_PLACE:
            self.refused(self.m.OUTSIDE, formula(self.safe('HYPERLINK("#%s","x")' % to)), of="a formula: #" + to)
            self.refused(self.m.OUTSIDE, sheet('<hyperlinks><hyperlink ref="A1" location="%s"/></hyperlinks>' % self.safe(to)), of="a cell's link: " + to)
        for to in self.A_PLACE:
            self.fine(formula(self.safe('HYPERLINK("#%s","x")' % to)), of="a formula: #" + to)
            self.fine(sheet('<hyperlinks><hyperlink ref="A1" location="%s"/></hyperlinks>' % self.safe(to)), of="a cell's link: " + to)
        for text in ('HYPERLINK("#"&A1)', 'HYPERLINK("#\'"&B2&"\'!A1","go")', 'HYPERLINK("#A1"&B2)'):
            self.refused(self.m.OUTSIDE, formula(self.safe(text)), of=text)
        page = package("xlsx", {"xl/worksheets/sheet1.xml": HEAD + '<worksheet xmlns="%s" xmlns:r="%s"><hyperlinks><hyperlink ref="A1" r:id="r0" location="/a/b:c"/></hyperlinks></worksheet>' % (S, R[:-1]),
                                "xl/worksheets/_rels/sheet1.xml.rels": rels(("hyperlink", "https://example.com/x", True))}, {"xl/worksheets/sheet1.xml": K + "spreadsheetml.worksheet+xml"})
        self.fine(page, of="a place in a web page")

    def test_a_link_that_says_no_mode_names_a_part_of_the_file(self):
        for to in ("other.docx", "/etc/hosts", "%2e%2e/x", "#file:///x"):
            for book in ("xlsx", "docx", "pptx"):
                self.refused(self.m.OUTSIDE, linked("hyperlink", to, False, book), "a." + book, of="%s: %s" % (book, to))
        self.fine(linked("hyperlink", "document.xml", False, "docx"), "a.docx")
        self.fine(linked("hyperlink", "#Heading 1", False, "docx"), "a.docx")

    def test_letters_that_only_look_like_a_scheme(self):
        for to in ("http\u017f://a.example", "ma\u0131lto:a@b.example"):
            self.refused(self.m.OUTSIDE, linked("hyperlink", to), of="a link: " + to)
            self.refused(self.m.OUTSIDE, formula(self.safe('HYPERLINK("%s")' % to)), of="a formula: " + to)

    def test_signs_that_nobody_sees(self):
        for sign in ("\u200b", "\u200d", "\ufeff", "\u00ad", "\u2060", "\u034f", "\u00a0"):
            self.refused(self.m.OUTSIDE, field("begin", sign + 'HYPER%sLINK "file:///x"' % sign.strip(), "separate", "end"), "a.docx", of="a link: %r" % sign)
            self.refused(self.m.CONNECTED, field("begin", sign + 'INCLUDETEXT "file:///x"', "separate", "end"), "a.docx", of="another file: %r" % sign)
        self.refused(self.m.OUTSIDE, field("begin", 'HYPERLINK "ht\u200btps://example.com"', "separate", "end"), "a.docx", of="in the scheme")
        self.refused(self.m.OUTSIDE, field("begin", 'HYPERLINK \\l "file:///x"', "separate", "end"), "a.docx", of="as a bookmark")

    def test_a_link_of_a_slide_that_opens_a_file(self):
        p = lambda action: package("pptx", {"ppt/presentation.xml": HEAD + '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                                                                    '<a:hlinkClick action="%s"/></p:presentation>' % action})
        for action in ("ppaction://hlinkfile", "ppaction://program", "ppaction://hlinkpres?slideindex=1", "ppaction://ole?verb=0", " ppaction://program", "\u200bppaction://program", "program"):
            self.refused(self.m.OUTSIDE, p(action), "a.pptx", of=action)
        self.fine(p("ppaction://hlinksldjump"), "a.pptx")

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
    def test_it_is_refused_in_its_own_words_whatever_it_is_called(self):
        m, body = self.m, b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
        self.assertEqual("A PDF cannot be saved this way yet. Put it in the project's folder at the Mac.", m.PDF)
        for name, data in (("Plan.pdf", body), ("Plan.PDF", body), ("Plan.pdf", b"words"), ("Plan.pdf", png()), ("Note.txt", body), ("List.csv", body), ("Lift.png", body), ("Lift.jpg", body), ("Quote.xlsx", body),
                           ("Note.txt", b"\n\n  \r\n" + body), ("List.csv", b"\n" + body), ("Note.txt", b"\xef\xbb\xbf" + body), ("Offer.docx", b"\n" + body)):
            self.refused(m.PDF, data, name, of="%s %r" % (name, data[:12]))
        self.assertNotIn("let through", self.why(b"\0\1" * 300 + body, "Offer.docx"))

    def test_words_about_one_are_words(self):
        self.fine(b"The first line of such a file is %PDF-1.7\n", "Note.txt")
        self.fine(b"name,kind\nreport,%PDF-1.4\n", "Log.csv")

    def test_no_words_and_no_code_of_a_kind_that_is_not_taken(self):
        self.assertNotIn(".pdf", self.m.KINDS)
        self.assertNotIn("pdf", self.m.CALLED)
        self.assertNotIn(".pdf", self.m.NOT_TAKEN)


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
