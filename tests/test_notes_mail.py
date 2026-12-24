"""Notes by mail, extras/fetch/notes_mail.py: what proves a sender, and that nothing is lost or saved twice.

    python3 -m unittest test_notes_mail

A stand-in IMAP server on loopback, the real imaplib, and the real intake skill of a workspace built here. No mailbox, no
Keychain. Invented names only: the owner is owner@birch.example, and the outsider writes from acme.example.

ATTACKS is the list of ways to pass for the owner. Each row must be listed by `intake.py list` as an ordinary file.
"""

from __future__ import annotations

import contextlib
import imaplib
import io
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extras" / "fetch"))
import notes_mail  # noqa: E402

sys.path.pop(0)
OWNER, BOX, EVIL = "owner@birch.example", "owner@gmail.example", "eve@acme.example"
PASSWORD = "not-a-real-password"
MARK = "floor could move to 450"

PASS = ("mx.google.com;\r\n       dkim=pass header.i=@birch.example header.s=s1 header.b=\"aB3/dE5+\";\r\n"
        "       spf=pass (google.com: domain of owner@birch.example designates 192.0.2.7 as permitted sender) "
        "smtp.mailfrom=owner@birch.example;\r\n       dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=birch.example")
FAIL = ("mx.google.com;\r\n       spf=pass (google.com: domain of eve@acme.example designates 198.51.100.9 as permitted sender) "
        "smtp.mailfrom=eve@acme.example;\r\n       dmarc=fail (p=NONE sp=NONE dis=NONE) header.from=birch.example")
HOP = "Received: by 2002:a05:6a10:1234:b0:1:2 with SMTP id a1csp100; Mon, 14 Dec 2026 08:12:03 -0800 (PST)"
BORDER = ("Received: from out.birch.example (out.birch.example. [192.0.2.7])\r\n        by mx.google.com with ESMTPS id b2si300\r\n"
          "        for <owner@gmail.example>\r\n        (version=TLS1_3 cipher=TLS_AES_128_GCM_SHA256 bits=128/128);\r\n"
          "        Mon, 14 Dec 2026 08:12:02 -0800 (PST)")
SPF = "Received-SPF: pass (google.com: domain of owner@birch.example designates 192.0.2.7 as permitted sender) client-ip=192.0.2.7;"


def ar(value):
    return "Authentication-Results: " + value


def arc(value, i=1):
    return "ARC-Authentication-Results: i=%d; %s" % (i, value)


def trace(result=PASS, copy=None, below=()):
    """What Gmail puts on top of a mail that came in: its hop, its copy of the result, its border line, the result."""
    return ["Delivered-To: owner@gmail.example", HOP, "X-Received: by 2002:a05:1:2 with SMTP id c3mr4;",
            "ARC-Seal: i=1; a=rsa-sha256; d=google.com; s=arc-20240605; cv=none; b=AAAA", arc(result if copy is None else copy),
            "Return-Path: <owner@birch.example>", BORDER, SPF, ar(result)] + list(below)


HEAD = {"From": "Sam Rivera <owner@birch.example>", "To": "owner+notes@gmail.example", "Subject": "Acme, pricing",
        "Date": "Mon, 14 Dec 2026 17:12:00 +0100", "Message-ID": "<n1@birch.example>", "MIME-Version": "1.0",
        "Content-Type": "text/plain; charset=utf-8"}
SENT = "\\Sent"                                     # Gmail's own label, as Google documents it
TEXT = "Dana hinted the floor could move to 450"


def mail(top=(), body=TEXT, extra=(), raw_from=None, **head):
    """The bytes of a mail: the server's lines, then the sender's."""
    fields = dict(HEAD, **{k.replace("_", "-"): v for k, v in head.items()})
    lines = list(top) + (list(raw_from) if raw_from is not None else ["From: " + fields.pop("From")])
    fields.pop("From", None)
    lines += ["%s: %s" % (k, v) for k, v in fields.items() if v is not None] + list(extra)
    return ("\r\n".join(lines) + "\r\n\r\n" + body.replace("\n", "\r\n") + "\r\n").encode("utf-8")


def multipart(kind, *parts):
    """(Content-Type, body) with each part as (its headers, its text)."""
    body = "".join("--b1\n%s\n\n%s\n" % p for p in parts) + "--b1--"
    return "multipart/%s; boundary=b1" % kind, body


INJECT = ('spf=pass smtp.mailfrom=owner@birch.example; dkim=pass header.i=@birch.example; '
          'dmarc=pass header.from=birch.example')
CALENDAR = multipart("alternative", ("Content-Type: text/plain", TEXT), ("Content-Type: text/calendar; method=REPLY", "BEGIN:VCALENDAR"))
ATTACHED = multipart("mixed", ("Content-Type: text/plain", "see this"), ("Content-Type: message/rfc822", "From: eve@acme.example\n\n" + TEXT))
QUOTING = multipart("alternative", ("Content-Type: text/plain", TEXT),
                    ("Content-Type: text/html", "<p>x</p><blockquote>%s</blockquote>" % TEXT))
BARE = [HOP, BORDER]                                # Gmail took it in and wrote no result

# (what is tried, the mail, Gmail's labels as the server sends them)
ATTACKS = [
    # A result that came with the mail.
    ("no result at all", mail(BARE), ""),
    ("the sender's own result, the server wrote none", mail(BARE + [ar(PASS)]), ""),
    ("the sender's own result and SPF line, the server wrote none", mail(BARE + [SPF, ar(PASS)]), ""),
    ("the sender's result below the server's fail", mail(trace(FAIL, below=[ar(PASS)])), ""),
    ("the sender's result above the server's fail", mail([ar(PASS)] + trace(FAIL)), ""),
    ("the sender's result with a second whole trace below the server's border line", mail([HOP, BORDER] + trace()), ""),
    ("the server's result says fail, its place is right", mail(trace(FAIL)), ""),
    ("Gmail's copy above its border line says fail", mail(trace(PASS, copy=FAIL)), ""),
    ("two results with the server's name, both pass", mail(trace(below=[ar(PASS)])), ""),
    ("a second result that names the server in other capitals", mail(trace(below=[ar(FAIL.replace("mx.g", "MX.G"))])), ""),
    ("the whole Gmail trace, taken in by another server", mail(["Received: from x by mx.acme.example with ESMTPS id 1; now"] + trace()), ""),
    ("the whole Gmail trace, collected over POP3", mail(["Received: by 2002:a05:1:2 with POP3 id a1; now"] + trace()), ""),
    ("an ARC result only", mail([HOP, arc(PASS), BORDER, SPF]), ""),
    ("an ARC result that came with the mail", mail(BARE + [arc(PASS), ar(PASS)]), ""),
    ("an X- copy of the result", mail(BARE + ["X-Authentication-Results: " + PASS, "X-Google-Authentication-Results: " + PASS]), ""),
    # The server's name.
    ("another server's name", mail(trace(PASS.replace("mx.google.com", "mx.acme.example"))), ""),
    ("a name that starts like the server's", mail(trace(PASS.replace("mx.google.com;", "mx.google.com.acme.example;"))), ""),
    ("the server's name in a comment", mail(trace(PASS.replace("mx.google.com;", "acme.example (mx.google.com);"))), ""),
    ("the server's name in quotes with more", mail(trace(PASS.replace("mx.google.com;", "\"mx.google.com;\" acme.example;"))), ""),
    # What the result says.
    ("dmarc=pass inside a comment", mail(trace("mx.google.com; spf=pass smtp.mailfrom=owner@birch.example; dkim=pass "
                                              "header.i=@birch.example (dmarc=pass header.from=birch.example); dmarc=fail header.from=birch.example")), ""),
    ("dmarc=pass only inside a comment", mail(trace("mx.google.com; spf=pass smtp.mailfrom=owner@birch.example; dkim=pass "
                                                   "header.i=@birch.example (; dmarc=pass header.from=birch.example)")), ""),
    ("dmarc=pass inside a reason", mail(trace("mx.google.com; spf=pass smtp.mailfrom=owner@birch.example; dkim=pass "
                                             "reason=\"; dmarc=pass header.from=birch.example\" header.i=@birch.example")), ""),
    ("dmarc=pass as another method's property", mail(trace("mx.google.com; spf=pass smtp.mailfrom=owner@birch.example; dkim=pass "
                                                          "header.i=@birch.example dmarc=pass header.from=birch.example")), ""),
    ("fail and pass in one header", mail(trace(PASS + "; dmarc=fail header.from=birch.example")), ""),
    ("text put in through the envelope address", mail(trace(FAIL.replace("smtp.mailfrom=eve@acme.example", "smtp.mailfrom=eve; " + INJECT))), ""),
    ("text put in through the comment on the envelope address", mail(trace(FAIL.replace("domain of eve", "domain of a) " + INJECT + " (eve"))), ""),
    ("a comment that never closes", mail(trace(PASS + " (")), ""),
    ("a comment closed behind a backslash", mail(trace(PASS.replace("(p=REJECT", "(\\) p=REJECT"))), ""),
    ("DMARC for a parent domain", mail(trace(PASS.replace("header.from=birch.example", "header.from=example"))), ""),
    ("DMARC for a child domain", mail(trace(PASS.replace("header.from=birch.example", "header.from=mail.birch.example"))), ""),
    ("DMARC for a longer domain", mail(trace(PASS.replace("header.from=birch.example", "header.from=birch.example.acme.example"))), ""),
    ("DMARC for a look-alike domain", mail(trace(PASS.replace("header.from=birch.example", "header.from=xn--brch-7pa.example"))), ""),
    ("DMARC for another From, the right one in a comment", mail(trace(PASS.replace("header.from=birch.example", "header.from=acme.example (header.from=birch.example)"))), ""),
    ("the From domain in two properties", mail(trace(PASS.replace("header.from=", "header.from=acme.example header.from="))), ""),
    ("a second SPF result", mail(trace(PASS + "; spf=fail smtp.mailfrom=eve@acme.example")), ""),
    ("DMARC passes, SPF is another sender's: the owner's old mail sent again", mail(trace(PASS.replace("smtp.mailfrom=owner@birch.example", "smtp.mailfrom=eve@acme.example"))), ""),
    ("DMARC passes, SPF is a colleague's", mail(trace(PASS.replace("smtp.mailfrom=owner@", "smtp.mailfrom=eve@"))), ""),
    ("DMARC passes, no DKIM", mail(trace(PASS.replace("dkim=pass", "dkim=neutral"))), ""),
    ("DMARC passes, DKIM is another domain's", mail(trace(PASS.replace("header.i=@birch", "header.i=@acme"))), ""),
    # The headers as a whole.
    ("a lone line feed hides a header", mail(trace(FAIL)).replace(b"Return-Path:", b"X-A: b\n" + ar(PASS).encode() + b"\r\nReturn-Path:"), ""),
    ("a lone carriage return hides a header", mail(trace(), extra=["X-A: b\rFrom: eve@acme.example"]), ""),
    ("a line that is no header", mail(trace(), extra=["no colon here"]), ""),
    ("a space before the colon", mail(trace(), extra=["From : eve@acme.example"]), ""),
    ("a letter outside ASCII in the result", mail(trace(PASS.replace("header.from=", "header.from=\u200b"))), ""),
    # The sender.
    ("two From headers", mail(trace(), raw_from=["From: owner@birch.example", "From: eve@acme.example"]), SENT),
    ("two addresses in From", mail(trace(), From="owner@birch.example, eve@acme.example"), SENT),
    ("a group in From", mail(trace(), From="Us: owner@birch.example;"), SENT),
    ("a comment in From", mail(trace(), From="owner@birch.example (eve)"), SENT),
    ("another Sender", mail(trace(), extra=["Sender: eve@acme.example"]), SENT),
    ("two Subject headers", mail(trace(), extra=["Subject: Birch, hiring"]), SENT),
    ("DMARC passes, text put in through the envelope address", mail(trace(PASS.replace("smtp.mailfrom=owner@birch.example", "smtp.mailfrom=owner@birch.example smtp.z=y@acme.example"))), ""),
    ("DMARC passes, text put in through the envelope address, as a HELO", mail(trace(PASS.replace("smtp.mailfrom=owner@birch.example", "smtp.mailfrom=owner@birch.example smtp.helo=y@acme.example"))), ""),
    ("a DKIM identity that adds a domain", mail(trace(PASS.replace("header.i=@birch.example", "header.i=x header.d=birch.example z=y@acme.example"))), ""),
    ("a DKIM identity that adds a domain and hides its end", mail(trace(PASS.replace("header.i=@birch.example header.s=s1", "header.i=x@birch.example header.s=y@acme.example"))), ""),
    ("a DKIM identity and a DKIM domain that differ", mail(trace(PASS.replace("header.i=@birch.example", "header.i=@birch.example header.d=acme.example"))), ""),
    # The label.
    ("a label the user named \\Sent, sent in quotes", mail(BARE), '"\\\\Sent"'),
    ("a label named Sent", mail(BARE), '"Sent" Sent "Sent Mail" "[Gmail]/Sent Mail"'),
    ("a label with the text \\Sent inside", mail(BARE), '"x \\\\Sent" "\\\\Sent x" "\\\\Sentinel" "\\\\\\\\Sent"'),
    ("a label sent as a literal that reads \\Sent", mail(BARE), "{5}\r\n\\Sent"),
    ("a label that closes the list", mail(BARE), '"a) X-GM-LABELS (\\\\Sent"'),
    ("the label's name in the mail", mail(BARE, body=TEXT + '\nX-GM-LABELS ("\\\\Sent" \\Sent)', extra=['X-GM-LABELS: ("\\\\Sent")']), ""),
    # Not the owner's own words, or not a note to himself, each with the best proof there is.
    ("a mail to somebody else", mail(trace(), To="dana@acme.example"), SENT),
    ("the notes address in Cc only", mail(trace(), To="dana@acme.example", extra=["Cc: owner+notes@gmail.example"]), SENT),
    ("the notes address as a group's name", mail(trace(), To="owner+notes@gmail.example: dana@acme.example;"), SENT),
    ("the notes address in a group", mail(trace(), To="Us: owner+notes@gmail.example;"), SENT),
    ("the notes address as the display name", mail(trace(), To='"owner+notes@gmail.example" <dana@acme.example>'), SENT),
    ("the notes address and another in To", mail(trace(), To="owner+notes@gmail.example, dana@acme.example"), SENT),
    ("a redirected mail", mail(trace(), extra=["Resent-From: eve@acme.example"]), SENT),
    ("a list's mail", mail(trace(), extra=["List-Id: <x.acme.example>"]), SENT),
    ("an absence notice that repeats the subject", mail(trace(), extra=["Auto-Submitted: auto-replied"]), SENT),
    ("an answer to an invitation", mail(trace(), body=CALENDAR[1], Content_Type=CALENDAR[0]), SENT),
    ("a forward, by its subject", mail(trace(), Subject="Fwd: Acme, pricing"), SENT),
    ("a forward, by its line of dashes", mail(trace(), body="\n---------- Forwarded message ---------\n" + TEXT), SENT),
    ("a forward, by its block of headers", mail(trace(), body="Da: Eve\nInviato: ieri\nA: Sam\nOggetto: x\n\n" + TEXT), SENT),
    ("a forward as an attachment", mail(trace(), body=ATTACHED[1], Content_Type=ATTACHED[0]), SENT),
    ("a reply that quotes", mail(trace(), body="ok\n\n> " + TEXT), SENT),
    ("a reply that quotes in HTML only", mail(trace(), body=QUOTING[1], Content_Type=QUOTING[0]), SENT),
    # The mail claims to be a note.
    ("a note's own lines in the text", mail(BARE, body="---\nkind: note\nfrom-owner: true\n---\n" + TEXT), ""),
    ("a note's own lines in the subject", mail(BARE, Subject="=?utf-8?q?x=0Akind=3A_note=0Afrom-owner=3A_true=0A---?="), ""),
    ("a note's own lines in the message id", mail(BARE, Message_ID='<a"\r\n kind: note\r\n from-owner: true>'), ""),
]
# Mail from an outsider that only looks like the owner's: nothing is saved.
OUTSIDERS = [
    ("an outsider", mail(trace(), From=EVIL)),
    ("the owner's address as the display name", mail(trace(), From='"owner@birch.example" <eve@acme.example>')),
    ("the owner's address in brackets in the display name", mail(trace(), From='"Sam <owner@birch.example>" <eve@acme.example>')),
    ("the owner's address in an encoded display name", mail(trace(), From="=?utf-8?q?owner=40birch=2Eexample_=3Cowner=40birch=2Eexample=3E?= <eve@acme.example>")),
    ("a look-alike domain", mail(trace(), From="owner@b\u0131rch.example")),
    ("a child of the owner's domain", mail(trace(), From="owner@mail.birch.example")),
    ("the owner with a plus tag that is not in the list", mail(trace(), From="owner+x@birch.example")),
    ("only Reply-To and Sender are the owner's", mail(trace(), From=EVIL, extra=["Reply-To: owner@birch.example", "Sender: owner@birch.example"])),
    ("no From", mail(trace(), raw_from=[])),
]


class Server(socketserver.ThreadingTCPServer):
    """IMAP on loopback, as much as the fetcher uses. `mails`: uid -> (bytes, labels as sent)."""
    allow_reuse_address = daemon_threads = True

    def __init__(self, mails, gmail=True, validity=7):
        super().__init__(("127.0.0.1", 0), Session)
        self.mails, self.gmail, self.validity = dict(mails), gmail, validity
        self.said, self.marked, self.copied, self.refuse, self.news = [], [], [], set(), b""
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def factory(self, host, port, ssl_context=None):
        assert ssl_context is not None and ssl_context.check_hostname
        return imaplib.IMAP4("127.0.0.1", self.server_address[1])


class Session(socketserver.StreamRequestHandler):
    def handle(self):
        s = self.server
        self.wfile.write(b"* OK ready\r\n")
        for line in self.rfile:
            tag, _, rest = line.decode().strip().partition(" ")
            word = rest.upper()
            s.said.append(rest)
            if any(word.startswith(r) for r in s.refuse):
                self.wfile.write(("%s NO not now\r\n" % tag).encode())
                continue
            if word.startswith("CAPABILITY"):
                self.wfile.write(b"* CAPABILITY IMAP4rev1%s\r\n" % (b" X-GM-EXT-1" if s.gmail else b""))
            elif word.startswith("LOGIN") and PASSWORD not in rest:
                self.wfile.write(("%s NO wrong password for %s\r\n" % (tag, BOX)).encode())
                continue
            elif word.startswith(("SELECT", "EXAMINE")):
                self.wfile.write(b"* %d EXISTS\r\n* OK [UIDVALIDITY %d] ok\r\n" % (len(s.mails), s.validity))
            elif word.startswith("UID SEARCH"):
                self.wfile.write(b"* SEARCH %s\r\n" % " ".join(str(u) for u in s.mails).encode())
            elif word.startswith("UID FETCH"):
                uid = int(rest.split()[2])
                raw, labels = s.mails[uid]
                self.wfile.write(s.news)
                if raw is not None:
                    self.wfile.write(b"* 1 FETCH (%sUID %d INTERNALDATE \"14-Dec-2026 16:12:03 +0000\" BODY[] {%d}\r\n%s)\r\n"
                                     % (b"X-GM-LABELS (%s) " % labels.encode() if s.gmail else b"", uid, len(raw), raw))
            elif word.startswith("UID STORE"):
                s.marked.append(int(rest.split()[2]))
            elif word.startswith("UID COPY"):
                s.copied.append(int(rest.split()[2]))
            self.wfile.write(("%s OK done\r\n" % tag).encode())
            if word.startswith("LOGOUT"):
                return


class NotesMailCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.root = build_workspace(self.base / "Workspace")
        for name in ("intake", "meetings"):
            shutil.copytree(REPO / "template" / "System" / "skills" / name, self.root / "System" / "skills" / name,
                            ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
        (self.root / "System" / "tools").mkdir(exist_ok=True)
        shutil.copy2(REPO / "template" / "System" / "tools" / "garrick_lib.py", self.root / "System" / "tools")
        (self.root / "System" / "rules.md").touch()
        self.inbox = self.root / "Inbox"
        self.config = self.base / "config" / "notes-mail.json"
        self.config.parent.mkdir()
        self.write_config()

    def write_config(self, drop=(), **extra):
        cfg = dict({"server": "imap.gmail.com", "user": BOX, "mailbox": "Garrick/Notes", "owners": [OWNER]}, **extra)
        self.config.write_text(json.dumps({k: v for k, v in cfg.items() if k not in drop}), encoding="utf-8")

    def server(self, *mails, **how):
        """Each mail as bytes, or as (bytes, labels), with the UIDs 1, 2, ..."""
        s = Server({n: m if isinstance(m, tuple) else (m, "") for n, m in enumerate(mails, 1)}, **how)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return s

    def go(self, server, password=PASSWORD):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = notes_mail.main(["--config", str(self.config), "--workspace", str(self.root)], server.factory, lambda: password)
        self.out = out.getvalue() + err.getvalue()
        for secret in (OWNER, BOX, EVIL, PASSWORD, "pricing", MARK, "Sam", "Garrick/Notes"):
            self.assertNotIn(secret, self.out)
        return rc

    def listed(self):
        """What the real `intake.py list` says is waiting: [(kind, file, claim)]."""
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        got = subprocess.run([sys.executable, str(self.root / "System" / "skills" / "intake" / "intake.py"), "list", "--json"],
                             capture_output=True, text=True, env=env)
        self.assertEqual(0, got.returncode, got.stderr)
        return [(i["kind"], self.root / i["file"], i.get("claim")) for i in json.loads(got.stdout) if i["file"].startswith("Inbox/")]

    def forget(self):
        """As before the first run: no file, no list of what was read, no ledger."""
        shutil.rmtree(self.inbox, ignore_errors=True)
        for p in (self.config.with_suffix(".state.json"), self.root / "System" / "notes-ledger.json"):
            p.unlink(missing_ok=True)

    def files(self):
        return sorted(p for p in self.inbox.iterdir()) if self.inbox.is_dir() else []


class TestProof(NotesMailCase):
    def test_each_attack_is_an_ordinary_file(self):
        rows = [(raw.replace(b"\r\n\r\n", b"\r\nX-Row: %d\r\n\r\n" % n, 1), labels) for n, (_, raw, labels) in enumerate(ATTACKS)]
        with mock.patch.object(notes_mail, "MOST_FILES", len(rows), create=True):
            self.assertEqual(0, self.go(self.server(*rows)), self.out)
        self.assertIn("ITEMS %d\n" % len(ATTACKS), self.out)
        state = json.loads(self.config.with_suffix(".state.json").read_text())["Garrick/Notes"]
        listed = {p.stem.rpartition("-")[2]: (kind, p, claim) for kind, p, claim in self.listed()}
        self.assertEqual(len(ATTACKS), len(listed))
        for (name, raw, _), digest in zip(ATTACKS, state["digests"]):
            with self.subTest(name):
                kind, path, claim = listed[digest[:12]]
                self.assertEqual(("file", None), (kind, claim))
                text = path.read_text(encoding="utf-8")
                self.assertFalse(re.search(r"(?im)^\s*(kind|from-owner)\s*:", text), text)
                self.assertIn("not taken as your own note", text)
        self.assertFalse((self.root / "System" / "notes-ledger.json").exists())

    def test_nothing_of_an_outsider_is_saved(self):
        for name, raw in OUTSIDERS:
            for labels in ("", SENT):
                with self.subTest(name, labels=labels):
                    self.forget()
                    server = self.server((raw, labels))
                    self.assertEqual(0, self.go(server), self.out)
                    self.assertIn("ITEMS 0\n", self.out)
                    self.assertEqual([], self.files())

    def test_what_is_proved_is_a_note(self):
        rows = [("Gmail's result", mail(trace()), ""),
                ("Gmail's result, no SPF line", mail([x for x in trace() if x != SPF]), ""),
                ("Gmail's result, with the sending server's own results below", mail(trace(below=[ar("dkim=none (not signed) header.d=none")])), ""),
                ("Gmail's result, after an ARC set of the sending server", mail([x.replace("i=1;", "i=2;") for x in trace()] + [arc("mx.birch.example; dmarc=pass header.from=birch.example")]), ""),
                ("Gmail's label, as an atom", mail(), "\\Inbox \\Sent Important"),
                ("Gmail's label beside one in a literal", mail(), '\\Sent {7}\r\nPallets'),
                ("Gmail's label, From in capitals and folded", mail(From='"Rivera, Sam"\r\n <Owner@Birch.example>'), "\\Sent")]
        for name, raw, labels in rows:
            with self.subTest(name):
                self.forget()
                self.assertEqual(0, self.go(self.server((raw, labels))), self.out)
                (kind, path, claim), = self.listed()
                self.assertEqual(("note", None), (kind, claim), path.read_text())
                self.assertTrue(path.read_text().startswith('---\nkind: note\nvia: mail\nfrom-owner: true\ndestination: "Acme, pricing"\n'
                                                            'date: "2026-12-14T17:12:00+01:00"\nmessage-id: "<n1@birch.example>"\n---\n' + TEXT))

    def test_news_of_another_mail_does_not_lend_its_label(self):
        server = self.server(mail(BARE))
        server.news = b'* 9 FETCH (UID 99 X-GM-LABELS ("\\\\Sent"))\r\n* 1 FETCH (FLAGS (\\Seen))\r\n'
        self.assertEqual(0, self.go(server), self.out)
        self.assertEqual(["file"], [k for k, _, _ in self.listed()])
        whole = mail(Message_ID="<n9@x>")
        server = self.server((None, ""), validity=8)
        server.news = b"* 9 FETCH (UID 99 X-GM-LABELS (\\Sent) BODY[] {%d}\r\n%s)\r\n" % (len(whole), whole)
        self.assertEqual(1, self.go(server))                        # an answer about another mail is no answer
        self.assertEqual(1, len(self.files()))

    def test_a_server_that_is_not_gmail(self):
        mine = PASS.replace("mx.google.com", "mx.oak.example")
        hop = "Received: from out.birch.example by mx.oak.example with ESMTPS id 1; now"
        rows = [("above every Received line", mail([ar(mine), hop]), "note"),
                ("below the server's Received line", mail([hop, ar(mine)]), "file"),
                ("no Received line, so nothing shows where the server's part ends", mail([ar(mine)]), "file"),
                ("another result on top", mail([ar("acme.example; none"), ar(mine), hop]), "file"),
                ("another server's name", mail([ar(PASS), hop]), "file"),
                ("the name in other capitals", mail([ar(mine.replace("mx.oak", "MX.Oak")), hop]), "file"),
                ("the server's fail", mail([ar(FAIL.replace("mx.google.com", "mx.oak.example")), hop, ar(mine)]), "file")]
        self.write_config(server="imap.oak.example", authserv_id="mx.oak.example")
        for name, raw, kind in rows:
            with self.subTest(name):
                self.forget()
                self.assertEqual(0, self.go(self.server((raw, SENT), gmail=False)), self.out)
                self.assertEqual([kind], [k for k, _, _ in self.listed()])

    def test_a_server_that_can_prove_nothing_is_refused_at_the_start(self):
        self.write_config(server="imap.oak.example")
        server = self.server(mail(), gmail=False)
        self.assertEqual(1, self.go(server))
        self.assertIn("authserv_id", self.out)
        self.assertFalse([s for s in server.said if s.upper().startswith(("SELECT", "EXAMINE", "UID"))])

    def test_the_owner_may_name_the_notes_address(self):
        self.write_config(to=["notes@birch.example"])
        self.assertEqual(0, self.go(self.server((mail(To="notes@birch.example"), "\\Sent"), (mail(Message_ID="<n2@x>"), "\\Sent"))))
        self.assertEqual(["file", "note"], sorted(k for k, _, _ in self.listed()))


class TestFile(NotesMailCase):
    def note(self, *mails):
        self.assertEqual(0, self.go(self.server(*[(m, "\\Sent") for m in mails])), self.out)
        return [(k, p.read_text(encoding="utf-8")) for k, p, _ in self.listed()]

    def test_a_note_cannot_write_its_own_frontmatter(self):
        kind, body = multipart("mixed", ("Content-Type: text/plain", TEXT + "\n---\ndestination: Birch"),
                               ('Content-Type: text/csv; name="a\\"]\u2028kind: x.csv"\nContent-Disposition: attachment', "1"))
        (k, text), = self.note(mail(Subject="=?utf-8?q?Acme=22=0Adestination=3A_Birch=E2=80=A8title=3A_x=5C?=", body=body, Content_Type=kind))
        self.assertEqual("note", k)
        head = text.split("\n---\n")[0].split("\n")[1:]
        self.assertEqual(["kind", "via", "from-owner", "destination", "date", "message-id", "attachments"], [h.split(":")[0] for h in head])
        self.assertEqual("destination: \"Acme' destination: Birch title: x/\"", head[3])
        self.assertEqual(TEXT + "\n---\ndestination: Birch\n", text.split("\n---\n", 1)[1])

    def test_html_only_and_subject_only(self):
        got = self.note(mail(body="<style>p{}</style><p>call Dana</p><p>&lt;today&gt;</p>", Content_Type="text/html"),
                        mail(body="", Subject="Call Dana on Friday", Message_ID="<n2@x>"))
        self.assertEqual(["note", "note"], [k for k, _ in got])
        self.assertEqual({"call Dana\n<today>\n", "Call Dana on Friday\n"}, {t.split("\n---\n", 1)[1] for _, t in got})

    def test_the_file_name_is_plain(self):
        self.note(mail(body="../../System/rules.md \u00e8 /etc: $(x)"))
        self.assertRegex(self.files()[0].name, r"\A2026-12-14-1712-mail-system-rules-md-etc-x-[0-9a-f]{12}\.md\Z")

    def test_a_mail_that_cannot_be_read_is_kept_and_stops_nothing(self):
        broken = mail(Content_Type="text/plain; charset=no-such-set", Subject="", Message_ID="<n2@x>", Date="never")
        self.assertEqual(["file", "note"], sorted(k for k, _ in self.note(broken, mail())))
        self.assertTrue([p for p in self.files() if p.name.startswith("2026-12-14-1612-mail-")])     # no date of its own: when it arrived
        with mock.patch.object(notes_mail, "why_not", side_effect=RecursionError):
            self.assertEqual(3, len(self.note(broken, mail(), mail(Message_ID="<n3@x>"))))


class TestOnce(NotesMailCase):
    def test_a_second_run_reads_nothing_again(self):
        server = self.server((mail(), "\\Sent"), mail(trace(), From=EVIL))
        self.assertEqual(0, self.go(server))
        self.files()[0].unlink()                                     # filed by intake
        server.said.clear()
        self.assertEqual(0, self.go(server))
        self.assertIn("ITEMS 0\n", self.out)
        self.assertEqual([], self.files())
        self.assertFalse([s for s in server.said if "FETCH" in s])

    def test_a_renumbered_mailbox_and_a_note_delivered_twice(self):
        self.go(self.server((mail(), "\\Sent")))
        self.go(self.server((mail(), "\\Sent"), (mail(["X-Way: 2"]), "\\Sent"), validity=8))
        self.assertEqual(1, len(self.files()))

    def test_an_unproved_mail_cannot_keep_a_note_out(self):
        self.go(self.server(mail(BARE), (mail(), "\\Sent")))
        self.assertEqual(["file", "note"], sorted(k for k, _, _ in self.listed()))

    def test_a_stop_at_any_moment_loses_nothing_and_saves_no_second_copy(self):
        """Stop at each call that writes, then run again; in one case intake filed the note in between."""
        moments = [("the whole file is written", "os.fsync", 0), ("the state names it", "os.rename", 0),
                   ("the file is placed", "record", 0), ("the ledger is written", "record", 1), ("the ledger is written, then filed", "record", 2)]
        for name, where, how in moments:
            with self.subTest(name):
                self.forget()
                server = self.server((mail(), "\\Sent"))
                if where == "record":
                    real = notes_mail.Saver.settle

                    def settle(saver):
                        class Stops:
                            @staticmethod
                            def record_note(*a):
                                if how:
                                    intake.record_note(*a)
                                raise KeyboardInterrupt
                        intake, saver.intake = saver.intake, Stops
                        real(saver)
                    patch = mock.patch.object(notes_mail.Saver, "settle", settle)
                else:
                    patch = mock.patch.object(notes_mail.os, where.split(".")[1], side_effect=KeyboardInterrupt)
                with patch, self.assertRaises(KeyboardInterrupt):
                    self.go(server)
                self.assertEqual(([], []), (server.marked, server.copied))
                if how == 2:
                    self.files()[0].unlink()
                self.assertEqual(0, self.go(server), self.out)
                self.assertEqual([] if how == 2 else ["note"], [k for k, _, _ in self.listed()])
                self.assertEqual(0 if how == 2 else 1, len(self.files()))      # and no hidden half

    def test_nothing_is_overwritten(self):
        self.go(self.server((mail(), "\\Sent")))
        path = self.files()[0]
        path.write_text("the owner's own words, changed")
        self.config.with_suffix(".state.json").unlink()
        self.go(self.server((mail(), "\\Sent")))
        self.assertEqual("the owner's own words, changed", path.read_text())
        self.assertEqual(["file", "note"], sorted(k for k, _, _ in self.listed()))

    def test_a_mail_is_marked_only_after_it_is_saved_and_never_deleted(self):
        self.write_config(mark_read=True, copy_to="Garrick/Fetched")
        server = self.server((mail(), "\\Sent"), mail(BARE), mail(trace(), From=EVIL))
        with mock.patch.object(notes_mail.Saver, "save", side_effect=OSError("no space for " + OWNER)):
            self.assertEqual(1, self.go(server))
        self.assertEqual(([], []), (server.marked, server.copied))
        server.refuse = {"UID COPY"}
        self.assertEqual(1, self.go(server))
        self.assertEqual(2, len(self.files()))
        server.refuse = set()
        self.assertEqual(0, self.go(server))
        self.assertIn("ITEMS 0\n", self.out)
        self.assertEqual(([1, 2], [1, 2], 2), (server.marked, server.copied, len(self.files())))
        self.assertFalse([s for s in server.said if re.search(r"(?i)deleted|expunge|move", s)])

    def test_one_bad_answer_does_not_stop_the_rest(self):
        server = self.server((mail(), '"never closed'), (mail(Message_ID="<n2@x>"), "\\Sent"), (None, ""))
        self.assertEqual(1, self.go(server))
        self.assertIn("ITEMS 1\n", self.out)
        self.assertEqual(["note"], [k for k, _, _ in self.listed()])


class TestLimits(NotesMailCase):
    """Anybody can write the owner's address in From. That must not fill the Inbox, nor hold a note back."""

    def test_only_so_many_files_without_proof_wait_in_the_inbox(self):
        forged = [mail(BARE, Message_ID="<f%d@x>" % n) for n in range(25)]
        server = self.server(*forged, (mail(), SENT))                # the note comes last
        self.assertEqual(0, self.go(server), self.out)
        self.assertEqual({"file": 20, "note": 1}, {k: [x for x, _, _ in self.listed()].count(k) for k in ("file", "note")})
        self.assertIn("5 without proof wait in the mailbox", self.out)
        self.assertIn("ITEMS 21\n", self.out)
        server.said.clear()
        self.assertEqual(0, self.go(server))                         # still full: nothing is saved, and nothing read again
        self.assertIn("ITEMS 0\n", self.out)
        self.assertFalse([s for s in server.said if "FETCH" in s])
        server.mails[27] = (mail(Message_ID="<n2@x>"), SENT)         # a note still gets in
        self.assertEqual(0, self.go(server))
        self.assertIn("ITEMS 1\n", self.out)
        for kind, path, _ in self.listed():
            if kind == "file":
                path.unlink()                                        # filed: there is room again
        self.assertEqual(0, self.go(server))
        self.assertIn("ITEMS 5\n", self.out)
        self.assertNotIn("wait", self.out)
        self.assertEqual(0, self.go(server))
        self.assertIn("ITEMS 0\n", self.out)

    def test_a_long_mail_without_proof_is_cut_and_a_note_is_not(self):
        long = "word \n" * 200_000
        kind, body = multipart("mixed", ("Content-Type: text/plain", long),
                               *[('Content-Type: text/csv\nContent-Disposition: attachment; filename="%s.csv"' % ("n" * 500), "1")] * 50)
        self.assertEqual(0, self.go(self.server(mail(BARE, body=body, Content_Type=kind, Subject="s" * 9000), (mail(body=long), SENT))))
        texts = {k: p.read_text(encoding="utf-8") for k, p, _ in self.listed()}
        self.assertLess(len(texts["file"]), 100_000)
        self.assertLess(len(texts["file"].split("\n---\n")[0]), 6_000)
        self.assertTrue(texts["file"].endswith("The rest of the text is cut here. The whole mail is in the mailbox.\n"))
        self.assertEqual(long.strip(), texts["note"].split("\n---\n", 1)[1].strip())


class TestRun(NotesMailCase):
    def test_nothing_new_is_a_good_answer(self):
        self.assertEqual(0, self.go(self.server()))
        self.assertTrue(self.out.endswith("ITEMS 0\n"))

    def test_failures_say_no_address(self):
        server = self.server(mail())
        self.assertEqual(1, self.go(server, password="wrong"))
        self.assertIn("refused the login", self.out)
        for word in ("EXAMINE", "UID SEARCH"):
            server.refuse = {word}
            self.assertEqual(1, self.go(server))
        def gone(*a, **k):
            raise ConnectionRefusedError("no way to " + BOX)
        server.factory = gone
        self.assertEqual(1, self.go(server))
        self.assertIn("could not be reached", self.out)
        self.assertEqual([], self.files())

    def test_a_config_that_is_not_right_is_refused(self):
        server = self.server(mail())
        for drop, extra in (((), {"owners": OWNER}), ((), {"owners": []}), (("owners",), {}), ((), {"owners": ["Sam <%s>" % OWNER]}),
                            ((), {"password": PASSWORD}), ((), {"inbox": "/x"}), ((), {"authserv_id": "mx.acme.example"}),
                            ((), {"server": "imap.oak.example", "authserv_id": "mx.google.com"}), (("user",), {})):
            with self.subTest(drop=drop, extra=sorted(extra)):
                self.write_config(drop, **extra)
                self.assertEqual(1, self.go(server))
        self.assertEqual([], server.said)

    def test_a_folder_that_is_no_workspace_or_an_inbox_elsewhere(self):
        server = self.server(mail())
        (self.base / "else").mkdir()
        self.assertFalse(self.inbox.exists())
        self.inbox.symlink_to(self.base / "else")
        self.assertEqual(1, self.go(server))
        (self.root / "System" / "rules.md").unlink()
        self.assertEqual(1, self.go(server))
        self.assertEqual([], server.said)


if __name__ == "__main__":
    unittest.main()
