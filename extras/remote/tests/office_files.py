"""Files for the tests of list_files and read_file: a deck Quick Look can draw, a PDF, and Office files made to do harm. Nothing here is a real document."""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests"))
from test_extract import docx, package, pptx, xlsx  # noqa: E402,F401

HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
P, A = "http://schemas.openxmlformats.org/presentationml/2006/main", "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = 'xmlns:p="%s" xmlns:a="%s" xmlns:r="%s"' % (P, A, R)
TREE = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
KIND = "application/vnd.openxmlformats-officedocument."
COLOURS = ("FF0000", "00FF00", "0000FF")


def links(*items, more=""):
    return HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        '<Relationship Id="%s" Type="%s/%s" Target="%s"/>' % (i, R, t, g) for i, t, g in items) + more + "</Relationships>"


def with_parts(data: bytes, **parts) -> bytes:
    """The same package with the parts given (by name) written over."""
    old, buf = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            new.writestr(name, parts.pop(name, None) or old.read(name))
        for name, body in parts.items():
            new.writestr(name, body)
    return buf.getvalue()


def deck(hidden=(), more="") -> bytes:
    """Three slides, each filled with its own colour, with the parts a drawing program asks for. `more` goes in each slide's links."""
    n = len(COLOURS)
    colour = lambda name, v: '<a:%s><a:srgbClr val="%s"/></a:%s>' % (name, v, name)
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    theme = HEAD + '<a:theme xmlns:a="%s" name="t"><a:themeElements><a:clrScheme name="c">' % A + colour("dk1", "000000") + colour("lt1", "FFFFFF") \
        + colour("dk2", "222222") + colour("lt2", "EEEEEE") + "".join(colour("accent%d" % i, "4472C4") for i in range(1, 7)) + colour("hlink", "0000FF") \
        + colour("folHlink", "800080") + '</a:clrScheme><a:fontScheme name="f">' + "".join(
            '<a:%s><a:latin typeface="Helvetica"/><a:ea typeface=""/><a:cs typeface=""/></a:%s>' % (f, f) for f in ("majorFont", "minorFont")) \
        + '</a:fontScheme><a:fmtScheme name="m"><a:fillStyleLst>' + fill * 3 + "</a:fillStyleLst><a:lnStyleLst>" + ("<a:ln>%s</a:ln>" % fill) * 3 \
        + "</a:lnStyleLst><a:effectStyleLst>" + "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3 + "</a:effectStyleLst><a:bgFillStyleLst>" + fill * 3 \
        + "</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"
    names = " ".join('%s="%s"' % p for p in (("bg1", "lt1"), ("tx1", "dk1"), ("bg2", "lt2"), ("tx2", "dk2"), ("hlink", "hlink"), ("folHlink", "folHlink"))
                     + tuple(("accent%d" % i, "accent%d" % i) for i in range(1, 7)))
    keep = "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
    parts = {"/ppt/presentation.xml": "presentation.main", "/ppt/slideMasters/slideMaster1.xml": "slideMaster",
             "/ppt/slideLayouts/slideLayout1.xml": "slideLayout"}
    parts.update({"/ppt/slides/slide%d.xml" % i: "slide" for i in range(1, n + 1)})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   + "".join('<Override PartName="%s" ContentType="%spresentationml.%s+xml"/>' % (p, KIND, k) for p, k in parts.items())
                   + '<Override PartName="/ppt/theme/theme1.xml" ContentType="%stheme+xml"/></Types>' % KIND)
        z.writestr("_rels/.rels", links(("rId1", "officeDocument", "ppt/presentation.xml")))
        z.writestr("ppt/presentation.xml", HEAD + '<p:presentation %s><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId100"/></p:sldMasterIdLst>'
                   "<p:sldIdLst>" % NS + "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i) for i in range(1, n + 1))
                   + '</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels", links(*[("rId%d" % i, "slide", "slides/slide%d.xml" % i) for i in range(1, n + 1)],
                                                            ("rId100", "slideMaster", "slideMasters/slideMaster1.xml"), ("rId101", "theme", "theme/theme1.xml")))
        z.writestr("ppt/slideMasters/slideMaster1.xml", HEAD + '<p:sldMaster %s><p:cSld><p:spTree>%s</p:spTree></p:cSld><p:clrMap %s/>'
                   '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>' % (NS, TREE, names))
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", links(("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"),
                                                                         ("rId2", "theme", "../theme/theme1.xml")))
        z.writestr("ppt/slideLayouts/slideLayout1.xml", HEAD + '<p:sldLayout %s><p:cSld name="b"><p:spTree>%s</p:spTree></p:cSld>%s</p:sldLayout>' % (NS, TREE, keep))
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", links(("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")))
        z.writestr("ppt/theme/theme1.xml", theme)
        for i, c in enumerate(COLOURS, 1):
            z.writestr("ppt/slides/slide%d.xml" % i, HEAD + '<p:sld %s%s><p:cSld><p:spTree>%s<p:sp><p:nvSpPr><p:cNvPr id="2" name="T"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
                       '<p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="9144000" cy="6858000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                       '<a:solidFill><a:srgbClr val="%s"/></a:solidFill></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="1800"/>'
                       "<a:t>Slide %d</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>%s</p:sld>" % (NS, ' show="0"' if i in hidden else "", TREE, c, i, keep))
            z.writestr("ppt/slides/_rels/slide%d.xml.rels" % i, links(("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"), more=more))
    return buf.getvalue()


def pdf(pages) -> bytes:
    kids = " ".join("%d 0 R" % (4 + 2 * i) for i in range(len(pages)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages)),
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        drawn = "BT /F1 18 Tf 72 700 Td (%s) Tj ET" % text if text else ""
        objects += ["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (5 + 2 * i),
                    "<< /Length %d >>\nstream\n%s\nendstream" % (len(drawn), drawn)]
    out, at = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        at.append(len(out))
        out += ("%d 0 obj\n%s\nendobj\n" % (n, body)).encode("ascii")
    start = len(out)
    out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)).encode("ascii") + b"".join(b"%010d 00000 n \n" % o for o in at)
    return out + ("trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)).encode("ascii")


def word(body: str, encoding="utf-8", before="") -> bytes:
    """A Word file whose main part is written as given: `before` stands between the XML line and the document."""
    text = '<?xml version="1.0" encoding="%s"?>%s<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' \
           "<w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>" % (encoding, before, body)
    return package({"_rels/.rels": links(("rId1", "officeDocument", "word/document.xml")), "word/document.xml": text.encode(encoding)})
