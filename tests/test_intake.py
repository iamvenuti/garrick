"""The inboxes, and the mechanics behind the intake skill.

    python3 -m unittest discover -s tests

Covers System/skills/intake/intake.py (list, parse, the three filing commands,
extract-attachment, learn), the mail parser in garrick_lib, and what check.py
does with what comes in: the walls on a mail page, a project's Sources/ that
came from mail, Knowledge pages with parties, and the rules for a zone's
Inbox. Also the guarantee that no command picks a destination on its own.
Invented parties only: Acme Corp (`acme`) and Birch & Co (`birch`), walled
from each other, as in fixtures.py.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import contextlib
import unittest
from unittest import mock
from email import policy
from email.message import EmailMessage
from pathlib import Path

sys.dont_write_bytecode = True

from fixtures import GIT_ENV, HAVE_GIT, TOOLS, build_workspace, commit_all, git, write  # noqa: E402

import check  # noqa: E402  (fixtures puts the tools folder on sys.path)
import garrick_lib as lib  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
INTAKE_PATH = REPO / "template" / "System" / "skills" / "intake" / "intake.py"


def _load_intake():
    spec = importlib.util.spec_from_file_location("garrick_intake", INTAKE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


intake = _load_intake()

# Wording only the Acme side ever wrote. It must never show up in a finding.
SECRET = "We will move every seal kit order to the Tilbury warehouse before the spring audit"


def eml(sender="Dana Whitlock <dana.whitlock@acmecorp.example>", to="Jo Example <jo@joexample.example>",
        cc=None, subject="Pallet forecast", date="Mon, 28 Sep 2026 09:12:00 +0200", plain=None, html=None,
        attachment=None, cte=None, headers=None) -> bytes:
    m = EmailMessage()
    m["From"] = sender
    m["To"] = to
    if cc:
        m["Cc"] = cc
    if date:
        m["Date"] = date
    m["Subject"] = subject
    for key, value in (headers or {}).items():
        m[key] = value
    if plain is not None:
        m.set_content(plain, cte=cte) if cte else m.set_content(plain)
        if html is not None:
            m.add_alternative(html, subtype="html")
    elif html is not None:
        m.set_content(html, subtype="html", cte=cte or "quoted-printable")
    if attachment:
        name, data = attachment
        m.add_attachment(data, maintype="text", subtype="csv", filename=name)
    return m.as_bytes(policy=policy.default)


class MailCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve() / "Workspace"
        build_workspace(self.root)
        self.work = self.root / "Zones" / "Work"
        self.inbox = self.work / "Inbox"
        self.meetings = self.root / "Wikis" / "Meetings"
        self.ctx = lib.load_context(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def drop(self, name, data, zone="Work"):
        path = self.root / "Zones" / zone / "Inbox" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path


# --------------------------------------------------------------------------- parsing


class TestParse(unittest.TestCase):
    def test_multipart_prefers_plain_and_lists_attachments(self):
        data = eml(plain="Plain words here.\n", html="<p>HTML words here.</p>",
                   attachment=("forecast.csv", b"quarter,pallets\nfirst,980\n"), cc="Owen Pike <owen.pike@acmecorp.example>")
        m = lib.parse_mail_bytes(data, ".eml")
        self.assertEqual("2026-09-28", m["date"])
        self.assertEqual("Pallet forecast", m["subject"])
        self.assertEqual([("Dana Whitlock", "dana.whitlock@acmecorp.example")], m["from"])
        self.assertEqual([("Owen Pike", "owen.pike@acmecorp.example")], m["cc"])
        self.assertIn("Plain words here.", m["body"])
        self.assertNotIn("HTML words", m["body"])
        self.assertEqual([{"name": "forecast.csv", "type": "text/csv", "bytes": 26}], m["attachments"])

    def test_plain_single_part(self):
        m = lib.parse_mail_bytes(eml(plain="Just text.\n"), ".eml")
        self.assertEqual("Just text.\n", m["body"])
        self.assertEqual([], m["attachments"])

    def test_html_only_is_stripped_to_text(self):
        html = ("<html><head><style>p {color: red}</style></head><body><p>First &amp; foremost.</p>"
                "<p>Second line<br>third line</p><script>alert(1)</script></body></html>")
        m = lib.parse_mail_bytes(eml(html=html), ".eml")
        self.assertIn("First & foremost.", m["body"])
        self.assertIn("Second line\nthird line", m["body"])
        self.assertNotIn("color", m["body"])
        self.assertNotIn("alert", m["body"])
        self.assertNotIn("<p>", m["body"])

    def test_base64_body_is_decoded(self):
        m = lib.parse_mail_bytes(eml(plain=SECRET + "\n", cte="base64"), ".eml")
        self.assertIn(SECRET, m["body"])

    def test_text_saved_by_a_mail_program(self):
        text = ("From: Theo Marsh <theo@birchco.example>\n"
                "Subject: Re: Launch timing\n"
                "Date: 28 September 2026 at 18:05:00 CEST\n"
                "To: Jo Example <jo@joexample.example>\n"
                "Cc: Iris Bell <iris.bell@birchco.example>,\n"
                " Owen Pike <owen.pike@acmecorp.example>\n"
                "\n"
                "The board said March.\n")
        m = lib.parse_mail_bytes(text.encode(), ".txt")
        self.assertEqual("2026-09-28", m["date"])
        self.assertEqual("Re: Launch timing", m["subject"])
        self.assertEqual(["iris.bell@birchco.example", "owen.pike@acmecorp.example"], [a for _, a in m["cc"]])
        self.assertEqual("The board said March.\n", m["body"])

    def test_markdown_with_frontmatter(self):
        text = ("---\nfrom: Theo Marsh <theo@birchco.example>\nto: jo@joexample.example\n"
                "date: 2026-09-27\nsubject: Board papers\n---\n\nPapers attached.\n")
        m = lib.parse_mail_bytes(text.encode(), ".md")
        self.assertEqual("2026-09-27", m["date"])
        self.assertEqual("Board papers", m["subject"])
        self.assertEqual([("Theo Marsh", "theo@birchco.example")], m["from"])
        self.assertEqual("Papers attached.\n", m["body"])

    def test_plain_note_without_headers(self):
        m = lib.parse_mail_bytes(b"Pasted from my phone.\n", ".txt")
        self.assertIsNone(m["date"])
        self.assertEqual([], m["from"])
        self.assertEqual("Pasted from my phone.\n", m["body"])

    def test_inline_forward_reveals_the_original_sender(self):
        body = ("See below.\n\n---------- Forwarded message ---------\n"
                "From: Dana Whitlock <dana.whitlock@acmecorp.example>\nDate: Mon, 28 Sep 2026\n"
                "Subject: Pallets\nTo: Jo <jo@gmail.com>\n\nThe forecast.\n")
        m = lib.parse_mail_bytes(eml(sender="Jo <jo@gmail.com>", to="jo+acme@gmail.com", plain=body), ".eml")
        self.assertIn(("Dana Whitlock", "dana.whitlock@acmecorp.example"), m["forwarded"])

    def test_outlook_forward_without_a_marker_line(self):
        body = ("FYI, see below.\n\n"
                "From: Dana Whitlock <dana.whitlock@acmecorp.example>\n"
                "Sent: Thursday, October 8, 2026 16:12\n"
                "To: Theo Birch <theo@birchco.example>; Owen Pike <owen.pike@acmecorp.example<mailto:owen.pike@acmecorp.example>>\n"
                "Cc: Iris Bell <iris.bell@birchco.example>\n"
                "Subject: RE: Pallets\n\nThe forecast.\n")
        m = lib.parse_mail_bytes(eml(sender="Jo <jo@joexample.example>", to="jo+work@gmail.com", plain=body), ".eml")
        found = [a for _, a in m["forwarded"]]
        for addr in ("dana.whitlock@acmecorp.example", "theo@birchco.example",
                     "owen.pike@acmecorp.example", "iris.bell@birchco.example"):
            self.assertIn(addr, found)

    def test_bold_labels_and_a_rule_above_them(self):
        body = ("See below.\n________________________________\n"
                "**From:** Dana Whitlock <dana.whitlock@acmecorp.example>\n**Date:** Monday\n"
                "**To:** Jo <jo@joexample.example>\n\nThe forecast.\n")
        m = lib.parse_mail_bytes(body.encode(), ".txt")
        self.assertIn(("Dana Whitlock", "dana.whitlock@acmecorp.example"), m["forwarded"])

    def test_a_from_inside_a_sentence_is_not_a_forward(self):
        body = "Note that From: dana.whitlock@acmecorp.example the order came\nSent: late\nTo: nobody@birchco.example\n"
        self.assertEqual([], lib.parse_mail_bytes(eml(plain=body), ".eml")["forwarded"])

    def test_dates_as_mail_programs_write_them(self):
        self.assertEqual("2026-09-28", lib.mail_date("Mon, 28 Sep 2026 09:12:00 +0200"))
        self.assertEqual("2026-09-28", lib.mail_date("Monday, September 28, 2026 9:12 AM"))
        self.assertEqual("2026-09-28", lib.mail_date("2026-09-28"))
        self.assertIsNone(lib.mail_date("next Tuesday"))


# --------------------------------------------------------------------------- parties


class TestPropose(MailCase):
    def propose(self, *addresses, zone="Work"):
        m = lib.parse_mail_bytes(b"", ".txt")
        m["from"] = [("", addresses[0])]
        m["to"] = [("", a) for a in addresses[1:]]
        return intake.suggest(self.ctx, zone, m)

    def test_domain_names_the_party(self):
        p = self.propose("dana.whitlock@acmecorp.example", "jo@joexample.example")
        self.assertEqual(["acme"], p["parties"])
        self.assertEqual([], p["ask"])
        self.assertEqual(["joexample.example"], p["unknown"])

    def test_subdomain_counts(self):
        p = self.propose("theo@mail.birchco.example", "jo@joexample.example")
        self.assertEqual(["birch"], p["parties"])
        p = self.propose("theo@eu.acmecorp.example")
        self.assertEqual(["acme"], p["parties"])

    def test_plus_tag_is_a_strong_hint_even_on_webmail(self):
        p = self.propose("jo@gmail.com", "jo+birch@gmail.com")
        self.assertEqual(["birch"], p["parties"])
        self.assertEqual([], p["ask"])

    def test_plus_tag_that_is_no_party_is_ignored(self):
        p = self.propose("dana.whitlock@acmecorp.example", "jo+work@gmail.com")
        self.assertEqual(["acme"], p["parties"])
        self.assertEqual([], p["ask"])

    def test_webmail_alone_never_names_a_party(self):
        p = self.propose("someone@gmail.com", "jo@joexample.example")
        self.assertEqual([], p["parties"])
        self.assertTrue(p["ask"])

    def test_webmail_listed_in_context_still_names_nobody(self):
        ctx = dict(self.ctx, parties={t: dict(e) for t, e in self.ctx["parties"].items()})
        ctx["parties"]["acme"]["domains"] = ["gmail.com"]
        self.assertEqual([], lib.parties_for_domain(ctx, "gmail.com"))

    def test_nothing_matches_asks(self):
        p = self.propose("pat@fernway.example")
        self.assertEqual([], p["parties"])
        self.assertIn("fernway.example", " ".join(p["ask"]))

    def test_ambiguous_domain_asks(self):
        self.ctx["parties"]["birch"]["domains"].append("shared.example")
        self.ctx["parties"]["acme"]["domains"].append("shared.example")
        p = self.propose("pat@shared.example")
        self.assertEqual([], p["parties"])
        self.assertIn("Acme Corp and Birch & Co", " ".join(p["ask"]))

    def apart(self):
        """Birch & Co in a zone of its own, walled from Work."""
        self.ctx["parties"]["birch"]["zone"] = "Personal"
        self.ctx["zone_walled"] = {"Work": True, "Personal": True}

    def test_two_walled_zones_ask_and_never_pick_a_side(self):
        self.apart()
        p = self.propose("marta@cobalt.example", "owen.pike@acmecorp.example", "iris.bell@birchco.example")
        self.assertEqual(["acme", "birch"], p["parties"])
        self.assertEqual(2, len(p["ask"]), p["ask"])            # the two zones, and the party that is not this inbox's
        self.assertIn("two walled zones", p["ask"][0])

    def test_two_parties_of_one_walled_zone_are_not_a_question(self):
        p = self.propose("marta@cobalt.example", "owen.pike@acmecorp.example", "iris.bell@birchco.example")
        self.assertEqual(["acme", "birch"], p["parties"])
        self.assertEqual([], [a for a in p["ask"] if "walled" in a])

    def test_a_party_of_an_open_zone_beside_a_walled_one_is_not_a_question(self):
        self.apart()
        self.ctx["zone_walled"] = {"Work": True, "Personal": False}
        p = self.propose("owen.pike@acmecorp.example", "iris.bell@birchco.example")
        self.assertEqual([], [a for a in p["ask"] if "walled" in a])

    def own(self, walled=False):
        """Jo works for Cobalt, open or walled, and forwards from there."""
        ctx = dict(self.ctx, parties={t: dict(e) for t, e in self.ctx["parties"].items()},
                   me=["jo@cobalt.example", "jo@gmail.com"])
        ctx["parties"]["cobalt"] = {"party": "Cobalt Ltd", "what": "Employer", "zone": "Work",
                                    "domains": ["cobalt.example"], "walled": walled}
        return ctx

    def forward(self, ctx, *inside, zone="Work", sender="jo@cobalt.example"):
        m = lib.parse_mail_bytes(b"", ".txt")
        m["from"], m["to"] = [("", sender)], [("", "jo+work@gmail.com")]
        m["forwarded"] = [("", a) for a in inside]
        return intake.suggest(ctx, zone, m)

    def test_own_address_carries_the_mail_and_the_forward_names_the_party(self):
        p = self.forward(self.own(), "dana.whitlock@acmecorp.example")
        self.assertEqual(["acme", "cobalt"], p["parties"])
        self.assertEqual([], p["ask"])
        self.assertEqual(["cobalt"], p["own"]["added"])

    def test_own_party_left_off_across_a_wall_without_a_question(self):
        ctx = self.own(True)
        ctx["parties"]["birch"]["zone"] = "Personal"
        ctx["zone_walled"] = {"Work": True, "Personal": True}
        p = self.forward(ctx, "theo@birchco.example")
        self.assertEqual(["birch"], p["parties"])
        self.assertEqual(["Birch & Co is a Personal party, but this mail is in the Work inbox."], p["ask"])
        self.assertEqual(["cobalt"], p["own"]["tags"])
        self.assertEqual([], p["own"]["added"])

    def test_two_walled_zones_in_the_forward_still_ask(self):
        ctx = self.own(True)
        ctx["parties"]["birch"]["zone"] = "Personal"
        ctx["zone_walled"] = {"Work": True, "Personal": True}
        p = self.forward(ctx, "dana.whitlock@acmecorp.example", "theo@birchco.example")
        self.assertEqual(["acme", "birch"], p["parties"])
        self.assertIn("two walled zones", " ".join(p["ask"]))

    def test_own_addresses_alone_keep_their_party(self):
        p = self.forward(self.own())
        self.assertEqual(["cobalt"], p["parties"])
        self.assertEqual([], p["ask"])

    def test_unknown_forward_still_asks(self):
        p = self.forward(self.own(), "pat@fernway.example")
        self.assertIn("fernway.example", " ".join(p["ask"]))
        self.assertEqual(["fernway.example"], p["unknown"])

    def test_own_party_never_crosses_into_another_zone(self):
        p = self.forward(self.own(), zone="Personal")
        self.assertEqual([], p["parties"])
        self.assertIn("own addresses", " ".join(p["ask"]))

    def test_me_section_lists_own_addresses(self):
        ctx_file = self.root / "System" / "context.md"
        text = ctx_file.read_text().replace("Jo Example. Independent advisor.",
                                            "Jo Example. Independent advisor. My addresses: jo@cobalt.example, Jo@Gmail.com.")
        ctx_file.write_text(text)
        ctx = lib.load_context(self.root)
        self.assertEqual(["jo@cobalt.example", "jo@gmail.com"], ctx["me"])
        self.assertTrue(lib.is_own_address(ctx, "jo+acme@gmail.com"))
        self.assertFalse(lib.is_own_address(ctx, "dana@cobalt.example"))

    def test_party_from_another_zone_asks(self):
        p = self.propose("dana.whitlock@acmecorp.example", zone="Personal")
        self.assertEqual(["acme"], p["parties"])
        self.assertIn("Personal inbox", " ".join(p["ask"]))


# --------------------------------------------------------------------------- list and parse


def run_intake(root, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(INTAKE_PATH), "--root", str(root), *[str(a) for a in args]],
                          capture_output=True, text=True, env=env)


NEWSLETTER = dict(sender="The Freight Ledger <newsletter@freightledger.example>", subject="Freight Ledger Weekly",
                  plain="Winter surcharges arrive early this year, the weekly reports.\n",
                  headers={"List-Unsubscribe": "<mailto:leave@freightledger.example>"})


class TestListAndParse(MailCase):
    def test_parse_reports_zone_kind_parties_and_text(self):
        path = self.drop("forecast.eml", eml(plain="Only one quarter clears twelve hundred.\n",
                                             attachment=("forecast.csv", b"q,p\n")))
        info = intake.parse(self.root, path)
        self.assertEqual(("Work", "mail"), (info["zone"], info["kind"]))
        self.assertEqual("2026-09-28", info["date"])
        self.assertEqual("header", info["date_from"])
        self.assertEqual(["acme"], info["suggested"]["parties"])
        self.assertEqual([], info["suggested"]["ask"])
        self.assertFalse(info["suggested"]["sender_webmail"])
        self.assertFalse(info["mailing_list"])
        self.assertIn("twelve hundred", info["text"])
        self.assertEqual("forecast.csv", info["attachments"][0]["name"])

    def test_parse_flags_webmail_and_mailing_lists(self):
        info = intake.parse(self.root, self.drop("n.eml", eml(**NEWSLETTER)))
        self.assertTrue(info["mailing_list"])
        info = intake.parse(self.root, self.drop("w.eml", eml(sender="Pat <pat@gmail.com>", plain="x\n")))
        self.assertTrue(info["suggested"]["sender_webmail"])
        self.assertEqual([], info["suggested"]["parties"])

    def test_parse_falls_back_to_the_file_time(self):
        path = self.drop("note.txt", "From: dana.whitlock@acmecorp.example\n\nNo date on this one.\n")
        info = intake.parse(self.root, path)
        self.assertEqual(("mail", "file time"), (info["kind"], info["date_from"]))

    def test_parse_a_dropped_file(self):
        info = intake.parse(self.root, self.drop("Rates.csv", "lane,rate\nnorth,140\n"))
        self.assertEqual(("file", "Work"), (info["kind"], info["zone"]))
        self.assertIn("north,140", info["text"])
        info = intake.parse(self.root, self.drop("Contract.pdf", b"%PDF-1.4\0\0binary"))
        self.assertEqual(("file", None), (info["kind"], info["text"]))
        info = intake.parse(self.root, self.drop("call.m4a", b"\0\0"))
        self.assertEqual("unreadable", info["kind"])
        article = self.drop("Article.md", "# Lanes in winter\n\nPublished by a trade paper.\n")
        self.assertEqual("file", intake.parse(self.root, article)["kind"])

    def test_parse_refuses_a_file_outside_an_inbox(self):
        outside = write(self.work / "Acme Review" / "Sources" / "stray.eml", "From: a@acmecorp.example\n\nx\n")
        with self.assertRaises(intake.Refusal):
            intake.parse(self.root, outside)

    def test_nothing_parsed_names_a_destination(self):
        """Parsing says what an item is, never where it goes."""
        for name, data in (("m.eml", eml(plain="x\n", attachment=("a.csv", b"q,p\n"))), ("f.csv", "a,b\n")):
            info = intake.parse(self.root, self.drop(name, data))
            words = json.dumps(sorted(info)).lower()
            for word in ("destination", "project", "knowledge", "meetings", "sources", "route", "target"):
                self.assertNotIn(word, words)
        for item in intake.list_items(self.root):
            self.assertIn(item["kind"], intake.KINDS)
            self.assertEqual({"kind", "zone", "file", "date", "from", "subject"}, set(item))

    def test_list_puts_transcripts_first_then_mail_by_date_then_files(self):
        write(self.meetings / "raw" / "inbox" / "call.vtt", "WEBVTT\n")
        self.drop("later.eml", eml(plain="x\n", date="Mon, 28 Sep 2026 16:40:00 +0200"))
        self.drop("earlier.eml", eml(plain="x\n", date="Mon, 28 Sep 2026 09:12:00 +0200"))
        self.drop("home.txt", "Date: 2026-09-20\n\nx\n", zone="Personal")  # no sender: a file, not mail
        self.drop("letter.txt", "From: ray@larkandsons.example\nDate: 2026-09-21\n\nx\n", zone="Personal")
        self.drop("voice.m4a", b"\0")
        self.drop("Rates.pdf", b"%PDF")
        got = [(i["kind"], i["zone"], Path(i["file"]).name) for i in intake.list_items(self.root)]
        self.assertEqual([("transcript", "", "call.vtt"),
                          ("mail", "Personal", "letter.txt"), ("mail", "Work", "earlier.eml"),
                          ("mail", "Work", "later.eml"), ("file", "Personal", "home.txt"),
                          ("file", "Work", "Rates.pdf"), ("unreadable", "Work", "voice.m4a")], got)

    def test_cli_list_and_parse(self):
        self.drop("forecast.eml", eml(plain="Figures.\n"))
        r = run_intake(self.root, "list")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(["mail", "Work", "Zones/Work/Inbox/forecast.eml", "2026-09-28"], r.stdout.split("\t")[:4])
        r = run_intake(self.root, "list", "--json")
        self.assertEqual("mail", json.loads(r.stdout)[0]["kind"])
        r = run_intake(self.root, "parse", "--file", self.inbox / "forecast.eml")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(["acme"], json.loads(r.stdout)["suggested"]["parties"])
        self.assertFalse(list(INTAKE_PATH.parent.glob("__pycache__")))


# --------------------------------------------------------------------------- a conversation


class TestFileConversation(MailCase):
    def test_a_mail_already_filed_is_refused_by_its_message_id(self):
        first = self.drop("forecast.eml", eml(plain="Figures inside.\n", headers={"Message-ID": "<abc@acmecorp.example>"}))
        slug, _, page = intake.file_conversation(self.root, first, ["acme"], today="2026-09-29")
        self.assertEqual("abc@acmecorp.example", lib.parse_frontmatter(page)["source-id"])
        again = self.drop("forecast2.eml", eml(plain="Figures inside.\n\n-- \nsent from my phone\n",
                                               headers={"Message-ID": "<ABC@acmecorp.example>"}))
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_conversation(self.root, again, ["acme"])
        self.assertIn("already filed as " + slug, str(caught.exception))
        self.assertTrue(again.exists())

    def apart(self):
        """Birch & Co in a zone of its own, walled from Work."""
        from fixtures import CONTEXT
        write(self.root / "System" / "context.md", CONTEXT.replace("| Work | `birch` |", "| Personal | `birch` |"))

    def test_a_mail_from_another_walled_zones_domain_is_a_question_not_a_filing(self):
        self.apart()
        path = self.drop("offer.eml", eml(sender="Theo Marsh <theo@birchco.example>", plain="A word for Dana.\n"))
        for given in ([], ["acme"]):                     # whatever party the caller names, the addresses are read
            with self.assertRaises(intake.Confirm) as caught:
                intake.file_conversation(self.root, path, given, today="2026-09-29")
            self.assertIn("walled zone Personal", str(caught.exception))
            self.assertTrue(path.exists())                # nothing was filed
        self.assertEqual([], list((self.meetings / "wiki" / "sources").glob("260928-*")))
        slug, _, page = intake.file_conversation(self.root, path, ["acme"], today="2026-09-29", confirmed=True)
        self.assertEqual("Work", lib.parse_frontmatter(page)["zone"])        # the user's answer: it is filed in Work

    def test_a_mail_whose_addresses_settle_nothing_asks_when_no_party_is_given(self):
        path = self.drop("note.eml", eml(sender="Pat <pat@webmail.example>", plain="Hello.\n"))
        with self.assertRaises(intake.Confirm):
            intake.file_conversation(self.root, path, [], today="2026-09-29")
        self.assertTrue(path.exists())
        intake.file_conversation(self.root, path, [], today="2026-09-29", confirmed=True)

    def test_moves_the_raw_and_writes_the_page(self):
        data = eml(subject="Re: Fwd: Pallet forecast", plain="Figures inside.\n",
                   attachment=("forecast.csv", b"q,p\n"), cc="Owen Pike <owen.pike@acmecorp.example>")
        path = self.drop("forecast.eml", data)
        slug, raw, page = intake.file_conversation(self.root, path, ["acme"], today="2026-09-29")
        self.assertEqual("260928-pallet-forecast", slug)
        self.assertFalse(path.exists())
        self.assertEqual(self.meetings / "raw" / "260928-pallet-forecast.eml", raw)
        self.assertEqual(data, raw.read_bytes())
        fm = lib.parse_frontmatter(page)
        self.assertEqual("email", fm["type"])
        self.assertEqual("Work", fm["zone"])
        self.assertEqual(["acme"], fm["parties"])
        self.assertEqual("Pallet forecast", fm["title"])
        self.assertEqual("[[raw/260928-pallet-forecast]]", fm["raw"])
        self.assertEqual(["Owen Pike <owen.pike@acmecorp.example>"], fm["cc"])
        self.assertIn("forecast.csv", page.read_text())
        # The finished shape passes the meeting-page checks as it stands.
        found = [f for f in check.run_checks(self.root) if f.check in ("meetings", "inbox", "walls", "sources")]
        self.assertEqual([], [(f.check, f.message) for f in found])

    def test_never_overwrites(self):
        first = self.drop("a.eml", eml(plain="One.\n"))
        second = self.drop("b.eml", eml(plain="Two.\n"))
        s1, r1, _ = intake.file_conversation(self.root, first, ["acme"])
        s2, r2, _ = intake.file_conversation(self.root, second, ["acme"])
        self.assertNotEqual(s1, s2)
        self.assertIn("One.", r1.read_text())
        self.assertIn("Two.", r2.read_text())

    def test_refusals(self):
        path = self.drop("forecast.eml", eml(plain="x\n"))
        intake.file_conversation(self.root, self.drop("none.eml", eml(plain="y\n")), [], confirmed=True)      # parties are an index: none is no refusal, the zone is the inbox's
        with self.assertRaises(intake.Refusal):
            intake.file_conversation(self.root, path, ["cedar"])
        undated = self.drop("undated.eml", eml(date=None, plain="x\n"))
        with self.assertRaises(intake.Refusal):
            intake.file_conversation(self.root, undated, ["acme"])
        outside = write(self.work / "Acme Review" / "Sources" / "stray.eml", "From: a@acmecorp.example\n\nx\n")
        with self.assertRaises(intake.Refusal):
            intake.file_conversation(self.root, outside, ["acme"])
        dropped = self.drop("Rates.csv", "lane,rate\n")
        with self.assertRaises(intake.Refusal):
            intake.file_conversation(self.root, dropped, ["acme"])
        call = write(self.meetings / "raw" / "inbox" / "call.vtt", "WEBVTT\n")
        with self.assertRaises(intake.Refusal):
            intake.file_conversation(self.root, call, ["acme"])
        self.assertTrue(all(p.exists() for p in (path, undated, outside, dropped, call)))

    def test_cli(self):
        path = self.drop("forecast.eml", eml(plain="Figures.\n"))
        r = run_intake(self.root, "file-conversation", "--file", path, "--parties", "acme")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("260928-pallet-forecast", r.stdout.split("\t")[0])
        r = run_intake(self.root, "file-conversation", "--file", path, "--parties", "acme")
        self.assertEqual(1, r.returncode)
        self.assertEqual(1, len(r.stderr.strip().splitlines()))
        r = run_intake(self.root, "file-conversation", "--file", self.drop("b.eml", eml(plain="y\n")))
        self.assertEqual(0, r.returncode, r.stderr)  # --parties is an index, and optional
        self.assertNotIn("parties:", (self.root / r.stdout.split("\t")[2].strip()).read_text())


# --------------------------------------------------------------------------- something to read


class TestFileReading(MailCase):
    def test_a_newsletter_goes_to_knowledge_without_parties(self):
        data = eml(**NEWSLETTER)
        path = self.drop("weekly.eml", data)
        slug, raw, page = intake.file_reading(self.root, path, today="2026-09-29")
        self.assertEqual("freight-ledger-weekly", slug)
        self.assertEqual(self.root / "Wikis" / "Knowledge" / "raw" / "freight-ledger-weekly.eml", raw)
        frozen = raw.read_bytes()
        self.assertNotIn(b"jo@joexample.example", frozen.lower())
        self.assertIn(b"Freight Ledger Weekly", frozen)
        self.assertIn(b"newsletter@freightledger.example", frozen)
        self.assertFalse(path.exists())
        fm = lib.parse_frontmatter(page)
        self.assertEqual(("source", "The Freight Ledger", "2026-09-28"), (fm["type"], fm["author"], fm["published"]))
        self.assertNotIn("parties", fm)
        self.assertNotIn("zone", fm)
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check in ("knowledge", "inbox", "placeholders")])

    def test_a_newsletter_loses_every_trace_of_its_reader(self):
        data = eml(to="Jo Example <Jo@JoExample.example>", cc="jo.alias@joexample.example",
                   sender="The Freight Ledger <newsletter@freightledger.example>", subject="Freight Ledger Weekly",
                   plain="Sent to jo@joexample.example. Leave: https://fl.example/u?e=jo%40joexample.example\n",
                   html="<p>Sent to <a href='mailto:jo.alias@joexample.example'>you</a></p>",
                   attachment=("rates.csv", b"lane,rate\njo@joexample.example,1\n"),
                   headers={"Delivered-To": "jo@joexample.example",
                            "Received": "from mx.example by mx.joexample.example for <jo@joexample.example>"})
        _, raw, _ = intake.file_reading(self.root, self.drop("weekly.eml", data), today="2026-09-29")
        from email import policy
        from email.parser import BytesParser
        m = BytesParser(policy=policy.default).parsebytes(raw.read_bytes())
        for h in ("To", "Cc", "Delivered-To", "Received"):
            self.assertIsNone(m[h], h)
        texts = [p.get_content() for p in m.walk() if p.get_content_maintype() == "text" and not p.get_filename()]
        self.assertEqual(2, len(texts))
        for text in texts:
            self.assertNotIn("joexample", text.lower())
        self.assertIn("you%40removed.invalid", texts[0])
        attached = [p.get_content() for p in m.walk() if p.get_filename() == "rates.csv"]
        self.assertEqual(["lane,rate\njo@joexample.example,1\n"], attached)  # attachments are left as they are

    def test_a_mail_saved_as_markdown_loses_its_reader_too(self):
        ctx = self.root / "System" / "context.md"
        ctx.write_text(ctx.read_text().replace("Jo Example. Independent advisor.\n",
                                               "Jo Example. Independent advisor.\n\nMy addresses: jo@joexample.example\n"))
        text = "\n".join([
            "---", "from: The Freight Ledger <newsletter@freightledger.example>",
            "to: Jo Example <jo+work@joexample.example>", "cc:", "  - jo.alias@joexample.example",
            "delivered-to: jo+work@joexample.example", "subject: Freight Ledger Weekly", "date: 2026-09-28", "---", "",
            "Jo, worth a read.", "", "---------- Forwarded message ---------",
            "From: Jo Example <jo@joexample.example>", "Date: Mon, 28 Sep 2026 09:00", "Subject: Freight Ledger Weekly",
            "To: Jo Example <jo+work@joexample.example>", "", "Lanes are tight this winter.",
            "Sent to jo+work@joexample.example", ""])
        slug, raw, _ = intake.file_reading(self.root, self.drop("weekly.md", text), today="2026-09-29")
        frozen = raw.read_text()
        self.assertNotIn("joexample", frozen.lower())
        self.assertNotIn("delivered-to", frozen.lower())
        self.assertNotIn("\nto:", frozen.lower())
        self.assertIn("newsletter@freightledger.example", frozen)
        self.assertIn("Lanes are tight this winter.", frozen)
        self.assertIn("From: Jo Example <you@removed.invalid>", frozen)
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check in ("knowledge", "inbox")])

    def test_a_to_line_in_the_prose_is_text_and_stays(self):
        text = ("From: The Freight Ledger <newsletter@freightledger.example>\nTo: jo@joexample.example\n"
                "Subject: Weekly\n\nThe memo opened like this:\n\nTo: all hauliers, from the board.\n"
                "  We expect higher rates.\n")
        out = lib.strip_recipients(text.encode(), ".md").decode()
        self.assertNotIn("To: jo@", out)
        self.assertIn("To: all hauliers, from the board.\n  We expect higher rates.", out)

    def test_a_mail_it_cannot_strip_is_refused(self):
        ctx = self.root / "System" / "context.md"
        ctx.write_text(ctx.read_text().replace("Jo Example. Independent advisor.\n",
                                               "Jo Example. Independent advisor.\n\nMy addresses: jo@joexample.example\n"))
        with mock.patch.object(intake, "strip_recipients", lambda data, *a, **k: data):
            path = self.drop("weekly.md", "From: newsletter@freightledger.example\nTo: jo@joexample.example\n\nBody.\n")
            with self.assertRaises(intake.Refusal) as caught:
                intake.file_reading(self.root, path)
        self.assertIn("jo@joexample.example", str(caught.exception))
        self.assertTrue(path.exists())

    def test_a_wiki_that_declares_its_layout_is_filed_by_it(self):
        write(self.root / "Wikis" / "Knowledge" / "schema.json", json.dumps({
            "raw": "raw/{kind}/{date} {publisher} - {title}.{ext}", "kinds": ["papers", "articles"],
            "source": {"type": "reading", "fields": ["author", "published", "raw", "publisher"]},
            "index": "tables", "log": "section"}))
        path = self.drop("weekly.eml", eml(**NEWSLETTER))
        with self.assertRaisesRegex(intake.Refusal, "pass --kind"):
            intake.file_reading(self.root, path, today="2026-09-29")
        with self.assertRaisesRegex(intake.Refusal, "not a kind"):
            intake.file_reading(self.root, path, today="2026-09-29", shelf="books")
        slug, raw, page = intake.file_reading(self.root, path, today="2026-09-29", shelf="articles")
        self.assertEqual(self.root / "Wikis" / "Knowledge" / "raw" / "articles" /
                         "2026-09-28 The Freight Ledger - Freight Ledger Weekly.eml", raw)
        fm = lib.parse_frontmatter(page)
        self.assertEqual("reading", fm["type"])
        self.assertEqual("[[raw/articles/2026-09-28 The Freight Ledger - Freight Ledger Weekly]]", fm["raw"])
        self.assertEqual("<publisher>", fm["publisher"])
        warned = [f.path for f in check.run_checks(self.root) if f.check == "knowledge"]
        self.assertNotIn("Wikis/Knowledge/wiki/sources/%s.md" % slug, warned)          # the draft has every field
        self.assertIn("Wikis/Knowledge/wiki/sources/supply-chain-report.md", warned)      # an older page does not

    def test_a_schema_that_does_not_read_keeps_garricks_layout_and_says_so(self):
        write(self.root / "Wikis" / "Knowledge" / "schema.json", json.dumps({"raw": "../elsewhere/{slug}.{ext}", "index": "grid"}))
        schema, problems = lib.knowledge_schema(self.root)
        self.assertEqual("raw/{slug}.{ext}", schema["raw"])
        self.assertEqual(2, len(problems))
        found = [f for f in check.run_checks(self.root) if f.path == "Wikis/Knowledge/schema.json"]
        self.assertEqual(2, len(found))

    def test_a_dropped_article(self):
        path = self.drop("Lanes in winter.md", "# Lanes in winter\n\nA trade paper's view.\n")
        slug, raw, page = intake.file_reading(self.root, path, today="2026-09-29")
        self.assertEqual(("lanes-in-winter", ".md"), (slug, raw.suffix))
        self.assertIn("<who wrote or published it>", page.read_text())

    def test_refusals(self):
        first = self.drop("weekly.eml", eml(**NEWSLETTER))
        intake.file_reading(self.root, first)
        again = self.drop("weekly2.eml", eml(**NEWSLETTER))
        with self.assertRaises(intake.Refusal):
            intake.file_reading(self.root, again)  # the slug is taken: a word, never a number
        slug, _, _ = intake.file_reading(self.root, again, slug="freight-ledger-weekly-winter")
        self.assertEqual("freight-ledger-weekly-winter", slug)
        for name, data in (("call.m4a", b"\0"), ("call.vtt", "WEBVTT\n")):
            path = self.drop(name, data)
            with self.assertRaises(intake.Refusal):
                intake.file_reading(self.root, path)
            self.assertTrue(path.exists())

    def test_cli(self):
        path = self.drop("weekly.eml", eml(**NEWSLETTER))
        r = run_intake(self.root, "file-reading", "--file", path, "--title", "Winter surcharges")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("winter-surcharges\tWikis/Knowledge/raw/winter-surcharges.eml", "\t".join(r.stdout.split("\t")[:2]))


APART = "| Work | `birch` |", "| Personal | `birch` |"


class TestReadingAsksFirst(MailCase):
    """Every zone reads Knowledge, so a mail that names a party is asked about before it is filed there."""

    def setUp(self):
        super().setUp()
        from fixtures import CONTEXT
        text = CONTEXT.replace(*APART).replace("| Personal | Everything else | | walled |",
                                               "| Personal | Everything else | | walled |\n| Open | Ventures | | open |")
        text = text.replace("## People", "| Maple Works | Venture partner | Open | `maple` | no | maple.example |\n\n## People", 1)
        text = re.sub(r"\n\n(\| Maple Works)", r"\n\1", text)
        text = text.replace("Jo Example. Independent advisor.\n",
                            "Jo Example. Independent advisor.\n\nMy addresses: jo@joexample.example, jo@acmecorp.example\n")
        write(self.root / "System" / "context.md", text)
        ctx = lib.load_context(self.root)
        self.assertEqual({"acme": "Work", "birch": "Personal", "maple": "Open"},
                         {t: e["zone"] for t, e in ctx["parties"].items()})
        self.assertIn("jo@acmecorp.example", ctx["me"])
        self.knowledge = self.root / "Wikis" / "Knowledge"

    def held(self):
        return sorted(p.relative_to(self.knowledge).as_posix() for p in self.knowledge.rglob("*") if p.is_file())

    def asks(self, path, needle="", **env):
        """The command stops with the question, files nothing and leaves the item where it is; nothing named but a zone."""
        before, data = self.held(), path.read_bytes()
        with mock.patch.dict(os.environ, dict({"GARRICK_BACKGROUND": "", "GARRICK_HEADLESS": ""}, **env)):
            r = run_intake(self.root, "file-reading", "--file", path)
        self.assertEqual(1, r.returncode, r.stdout)
        self.assertTrue(r.stderr.startswith("Needs your answer first: "), r.stderr)
        self.assertIn(needle, r.stderr)
        for word in ("acme", "birch", "maple", "dana", "theo"):
            self.assertNotIn(word, r.stderr.lower())
        self.assertEqual((before, data), (self.held(), path.read_bytes()))
        return r

    def files(self, path, *flags):
        r = run_intake(self.root, "file-reading", "--file", path, *flags)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse(path.exists())
        return self.root / r.stdout.split("\t")[1]

    def test_a_partys_mail_is_a_question_and_is_filed_after_the_answer(self):
        path = self.drop("prices.eml", eml(plain="Our prices.\n"))
        self.asks(path, "walled zone Work")
        self.assertTrue(self.files(path, "--confirmed").is_file())

    def test_unattended_it_is_the_same_question_and_the_flag_is_refused(self):
        for marker in ("GARRICK_BACKGROUND", "GARRICK_HEADLESS"):
            with self.subTest(marker=marker):
                path = self.drop("%s.eml" % marker, eml(plain="Our prices.\n", subject=marker))
                self.asks(path, "walled zone Work", **{marker: "1"})
                with mock.patch.dict(os.environ, {marker: "1"}):
                    r = run_intake(self.root, "file-reading", "--file", path, "--confirmed")
                self.assertEqual(2, r.returncode)
                self.assertIn("never passes --confirmed", r.stderr)
                self.assertTrue(path.exists())

    def test_a_newsletter_no_party_owns_is_filed_with_no_question(self):
        self.files(self.drop("weekly.eml", eml(**NEWSLETTER)))
        self.files(self.drop("mine.eml", eml(**dict(NEWSLETTER, to="jo@acmecorp.example", subject="To my work address"))))
        self.files(self.drop("webmail.eml", eml(sender="Pat <pat@gmail.com>", subject="An article", plain="Worth a read.\n")))
        self.files(self.drop("saved.txt", "From: news@freightledger.example\nTo: jo@acmecorp.example\nSubject: Lanes\n\nText.\n"))

    def test_a_file_that_is_no_mail_is_filed_with_no_question_whatever_it_prints(self):
        self.files(self.drop("Lanes.md", "# Lanes\n\nBy Acme. Write to press@acmecorp.example for the full report.\n"))
        self.files(self.drop("Page.html", "<p>Contact: press@acmecorp.example</p>"))
        self.files(self.drop("Report.pdf", b"%PDF-1.4 press@acmecorp.example"))

    def test_every_zones_party_asks_the_open_zones_too(self):
        self.asks(self.drop("other.eml", eml(sender="Theo <theo@birchco.example>", plain="x\n")), "walled zone Personal")
        self.asks(self.drop("open.eml", eml(sender="Lee <lee@maple.example>", plain="x\n")), "of the zone Open")
        self.asks(self.drop("two.eml", eml(cc="theo@birchco.example", plain="x\n")), "walled zone Personal")

    def test_every_form_a_mail_waits_in(self):
        inner = eml(plain="The figures.\n", subject="Inner")
        deep = eml(sender="news@bulk.example", to="list@bulk.example", subject="Deep", plain="fyi\n")

        def wrapped(data, name=None, subject="Outer", sender="jo@joexample.example"):
            m = EmailMessage()
            m["From"], m["To"], m["Subject"] = sender, "jo@joexample.example", subject
            m.set_content("See this.\n")
            if name:
                m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
            else:
                from email.parser import BytesParser
                m.add_attachment(BytesParser(policy=policy.default).parsebytes(data))
            return m.as_bytes(policy=policy.default)
        forward = "FYI\n\n---------- Forwarded message ---------\nFrom: Dana <dana@acmecorp.example>\nDate: 1 Sep 2026\nSubject: Rates\n\nx\n"
        rows = {
            "saved.txt": "From: Dana <dana@acmecorp.example>\nTo: jo@joexample.example\nSubject: Rates\n\nHello.\n",
            "saved.md": "---\nfrom: dana@acmecorp.example\nsubject: Rates\n---\n\nHello.\n",
            "wide.txt": "From: Dana <dana@acmecorp.example>\nSubject: Rates\n\nHello.\n".encode("utf-16"),
            "note-then-forward.txt": forward,
            "forward.html": "<div>FYI</div><div>---------- Forwarded message ---------</div><div>From: Dana &lt;dana@acmecorp.example&gt;</div>"
                            "<div>Date: 1 Sep 2026</div><div>Subject: Rates</div>",
            "inside.eml": wrapped(inner), "inside-as-file.eml": wrapped(inner, "note.eml"),
            "twice.eml": wrapped(wrapped(inner)), "inline.eml": eml(sender="jo@joexample.example", plain=forward),
            "quoted.eml": eml(sender="jo@joexample.example", plain="Yes.\n\nOn Mon, 1 Sep 2026, Dana Whitlock <dana@acmecorp.example>\nwrote:\n> x\n"),
            "reply-to.eml": eml(sender="news@bulk.example", plain="x\n", headers={"Reply-To": "Dana <dana@acmecorp.example>"}),
            "copied.eml": eml(sender="news@bulk.example", cc="'dana@acmecorp.example' <dana@acmecorp.example>", plain="x\n"),
            "plus.eml": eml(sender="news@bulk.example", to="jo+acme@joexample.example", plain="x\n"),
        }
        for name, data in rows.items():
            with self.subTest(form=name):
                self.asks(self.drop(name, data), "walled zone Work")
        for name, data in {"outlook.msg": b"\xd0\xcf\x11\xe0", "carried.eml": wrapped(b"\xd0\xcf", "mail.msg")}.items():
            with self.subTest(form=name):
                self.asks(self.drop(name, data), "cannot be read")
        self.files(self.drop("deep.eml", wrapped(deep, subject="Nobody inside", sender="news@bulk.example")))

    def test_a_mail_forwarded_in_any_language_asks(self):
        block = "%s: Dana Whitlock <dana@acmecorp.example>\n%s: 1 %s 2026 09:12\n%s: Lee <lee@bulk.example>\n%s: Rates\n\nx\n"
        bare = block.replace("Dana Whitlock <dana@acmecorp.example>", "dana@acmecorp.example")
        languages = {"italian": ("Da", "Inviato", "settembre", "A", "Oggetto"), "german": ("Von", "Gesendet", "September", "An", "Betreff"),
                     "french": ("De ", "Envoy\u00e9 ", "septembre", "\u00c0 ", "Objet "), "english": ("From", "Sent", "September", "To", "Subject")}
        for name, words in languages.items():
            marked = "\n".join("> " + l for l in (block % words).split("\n"))
            html = "<p>FYI</p>" + "".join("<div><b>%s:</b> %s</div>" % tuple(l.split(":", 1)) for l in
                                          (block % words).replace("<", "&lt;").split("\n") if ":" in l)
            rows = {"block": "FYI\n\n" + block % words, "no blank line": "FYI\n" + block % words, "quoted": "FYI\n" + marked,
                    "bare address": "FYI\n" + bare % words, "starred": "FYI\n" + re.sub(r"(?m)^([^:\n]+):", r"*\1:*", block % words)}
            for form, text in rows.items():
                with self.subTest(language=name, form=form):
                    self.asks(self.drop("%s %s.eml" % (name, form), eml(sender="news@bulk.example", subject="%s %s" % (name, form), plain=text)), "walled zone Work")
            with self.subTest(language=name, form="web page"):
                m = EmailMessage()
                m["From"], m["To"], m["Subject"] = "news@bulk.example", "jo@joexample.example", "%s page" % name
                m.set_content("FYI\n")
                m.add_alternative(html, subtype="html")
                self.asks(self.drop("%s page.eml" % name, m.as_bytes()), "walled zone Work")
        copied = "FYI\nVon: Pat <pat@bulk.example>\nAn: Lee <lee@bulk.example>,\n Dana <dana@acmecorp.example>\nBetreff: x\n"
        self.asks(self.drop("second line.eml", eml(sender="news@bulk.example", subject="Second line", plain=copied)), "walled zone Work")

    def test_a_newsletter_that_prints_a_partys_contact_address_is_filed_with_no_question(self):
        for n, foot in enumerate(("Contact: press@acmecorp.example", "Write to Acme <press@acmecorp.example> for the full report.",
                                  "Contact: press@acmecorp.example\nPhone: +39 051 555 0100\nWeb: https://acmecorp.example/lanes",
                                  "Contact us:\npress@acmecorp.example", "https://bulk.example/?who=press@acmecorp.example")):
            with self.subTest(foot=foot):
                self.files(self.drop("foot%d.eml" % n, eml(**dict(NEWSLETTER, subject="Lanes %d" % n, plain="The week in lanes.\n\n%s\n" % foot))))

    def test_every_header_that_names_a_sender_is_read(self):
        for name in ("Return-Path", "Resent-From", "X-Original-From", "X-Google-Original-From", "X-Original-Sender", "X-Envelope-From",
                     "Mail-Reply-To"):
            with self.subTest(header=name):
                self.asks(self.drop(name + ".eml", eml(sender="news@bulk.example", subject=name, plain="x\n", headers={name: "<dana@acmecorp.example>"})),
                          "walled zone Work")
        self.asks(self.drop("box.eml", b"From dana@acmecorp.example Mon Sep  7 09:12:00 2026\n" + eml(sender="news@bulk.example", subject="Box", plain="x\n")),
                  "walled zone Work")
        self.files(self.drop("bounce.eml", eml(**dict(NEWSLETTER, subject="Bounce", headers={
            "Return-Path": "<bounce+jo=acmecorp.example@freightledger.example>"}))))

    def test_an_attached_mail_with_no_name_or_another_name_asks(self):
        inner = eml(plain="The figures.\n", subject="Inner")

        def carrying(data, name):
            m = EmailMessage()
            m["From"], m["To"], m["Subject"] = "news@bulk.example", "jo@joexample.example", "Outer %s" % name
            m.set_content("See this.\n")
            m.add_attachment(data, maintype="application", subtype="octet-stream", **({"filename": name} if name else {}))
            return m.as_bytes(policy=policy.default)
        for name in (None, "mail.dat", "mail.gz", "mail.zip"):
            with self.subTest(name=name):
                self.asks(self.drop("carried %s.eml" % name, carrying(inner, name)), "walled zone Work")
        self.files(self.drop("figures.eml", carrying(b"\x1f\x8b\x08 press@acmecorp.example", "figures.gz")))
        self.files(self.drop("notes.eml", carrying(b"Subject: lanes\nwrite to press@acmecorp.example\n", "notes.dat")))

    def test_the_workspaces_own_inbox_asks_too(self):
        path = self.root / "Inbox" / "prices.eml"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(eml(plain="Our prices.\n"))
        self.asks(path, "walled zone Work")

    def test_a_saved_attachment_is_in_a_project_and_is_no_reading_until_it_waits_in_an_inbox(self):
        inner = eml(plain="The figures.\n", subject="Inner")
        m = EmailMessage()
        m["From"], m["To"], m["Subject"], m["Date"] = "dana@acmecorp.example", "jo@joexample.example", "Figures", "Mon, 28 Sep 2026 09:12:00 +0200"
        m.set_content("Attached.\n")
        m.add_attachment(inner, maintype="application", subtype="octet-stream", filename="figures.eml")
        slug, _, _ = intake.file_conversation(self.root, self.drop("figures.eml", m.as_bytes()), ["acme"])
        _, saved = intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        with self.assertRaisesRegex(intake.Refusal, "not in an inbox"):
            intake.file_reading(self.root, saved)
        self.asks(self.drop("again.eml", saved.read_bytes()), "walled zone Work")         # and a mail stays a mail


# --------------------------------------------------------------------------- material for a project


class TestFileToProject(MailCase):
    def test_moves_a_dropped_file_into_sources(self):
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        dest = intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assertEqual(self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv", dest)
        self.assertFalse(path.exists())
        self.assertEqual([], [f for f in check.run_checks(self.root)])

    def test_never_without_an_explicit_project(self):
        path = self.drop("Rates.csv", "lane,rate\n")
        for project in (None, "", "  "):
            with self.assertRaises(intake.Refusal):
                intake.file_to_project(self.root, path, project, ["acme"])
        r = run_intake(self.root, "file-to-project", "--file", path, "--parties", "acme")
        self.assertEqual(2, r.returncode)
        self.assertIn("--project", r.stderr)
        self.assertTrue(path.exists())

    def test_a_project_of_another_party_in_the_same_zone_takes_it(self):
        """The zone is the wall: nothing below it is, so Birch's project takes a file for Acme."""
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        dest = intake.file_to_project(self.root, path, "Zones/Work/Birch Entry", ["acme"])
        self.assertTrue(dest.is_file())

    def test_no_party_is_needed(self):
        path = self.drop("Notes.csv", "a,b\n")
        dest = intake.file_to_project(self.root, path, "Zones/Work/Acme Review", [])
        self.assertTrue(dest.is_file())

    def test_other_refusals(self):
        path = self.drop("Rates.csv", "lane,rate\n")
        for project, parties in (("Zones/Work/Acme Review", ["zzz"]),
                                 ("Zones/Work/Inbox", ["acme"]), ("Zones/Work/Nowhere", ["acme"]),
                                 ("Wikis/Knowledge", ["acme"]), ("Zones/Work", ["acme"])):
            with self.assertRaises(intake.Refusal, msg=project):
                intake.file_to_project(self.root, path, project, parties)
        personal = write(self.root / "Zones" / "Personal" / "House" / "House.md",
                         "---\ntitle: House\ntype: project\nzone: Personal\nparty: acme\n---\n")
        with self.assertRaises(intake.Refusal):  # another zone: zones never mix
            intake.file_to_project(self.root, path, personal.parent, ["acme"])
        mail = self.drop("forecast.eml", eml(plain="x\n", attachment=("a.csv", b"q,p\n")))
        with self.assertRaises(intake.Refusal):  # a mail is a conversation first
            intake.file_to_project(self.root, mail, "Zones/Work/Acme Review", ["acme"])
        write(self.work / "Acme Review" / "Sources" / "Rates.csv", "older\n")
        with self.assertRaises(intake.Refusal):  # never overwrites
            intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        dest = intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"], name="Rates, September.csv")
        self.assertEqual("Rates, September.csv", dest.name)
        self.assertTrue(mail.exists())

    def test_cli(self):
        path = self.drop("Rates.csv", "lane,rate\n")
        write(self.root / "Zones" / "Personal" / "House" / "House.md",
              "---\ntitle: House\ntype: project\nzone: Personal\n---\n")
        r = run_intake(self.root, "file-to-project", "--file", path, "--project", "Zones/Personal/House",
                       "--parties", "acme")
        self.assertEqual(1, r.returncode)                      # zones never mix
        self.assertTrue(path.exists())
        r = run_intake(self.root, "file-to-project", "--file", path, "--project", "Zones/Work/Acme Review",
                       "--parties", "acme")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("Zones/Work/Acme Review/Sources/Rates.csv", r.stdout.strip())


class TestAFiledItemClosesItsQuestion(MailCase):
    """#991: a command that files, skips or moves an item closes the open question about it, and says so in its record."""

    def ask(self, item, question="Acme Review or Birch Entry?", options=(("Acme Review", "File it in Acme Review"),)):
        q, _ = intake.ask_question(self.root, item, question, list(options), "2026-09-29")
        return q

    def closed(self, q, how):
        fm = lib.parse_frontmatter(q)
        self.assertEqual(("answered", how), (fm.get("status"), fm.get("closed")), q.read_text())
        self.assertEqual(intake.CLOSED_BY[how], fm.get("answer"))
        for word in ("Acme Review/Sources", "Wikis/"):
            self.assertNotIn(word, q.read_text().split("---")[1])

    def test_every_command_that_ends_an_item_closes_its_question(self):
        mail = self.drop("forecast.eml", eml(plain="Figures.\n"))
        q = self.ask(mail)
        intake.file_conversation(self.root, mail, ["acme"], today="2026-09-29")
        self.closed(q, "filed")
        material = self.drop("notes.txt", "Some numbers.\n")
        q = self.ask(material)
        intake.file_to_project(self.root, material, "Zones/Work/Acme Review", [])
        self.closed(q, "filed")
        thin = self.drop("promo.txt", "Sale.\n")
        q = self.ask(thin)
        intake.skip(self.root, thin, "thin", "2026-09-29")
        self.closed(q, "skipped")
        reading = self.drop("paper.txt", "A published paper.\n")
        q = self.ask(reading)
        intake.file_reading(self.root, reading, today="2026-09-29", confirmed=True)
        self.closed(q, "filed")

    def test_a_question_that_is_no_utf8_does_not_fail_the_filing(self):
        mail = self.drop("forecast.eml", eml(plain="Figures.\n"))
        q = self.ask(mail)
        q.write_bytes(q.read_bytes() + b"\xff\n")
        written = q.read_bytes()
        intake.file_conversation(self.root, mail, ["acme"], today="2026-09-29")
        self.assertFalse(mail.exists())
        self.assertEqual(written, q.read_bytes())

    def test_only_its_own_zones_question_is_closed_and_a_failed_filing_leaves_it_open(self):
        mine = self.drop("same.txt", "One.\n")
        other = self.drop("same.txt", "Two.\n", zone="Personal")
        q, q2 = self.ask(mine), self.ask(other, "Which one?", [("Home", "File it at home")])
        with self.assertRaises(intake.Refusal):
            intake.file_to_project(self.root, mine, "Zones/Work/No Such Project", [])
        self.assertEqual("open", lib.parse_frontmatter(q)["status"])
        intake.skip(self.root, mine, "thin", "2026-09-29")
        self.closed(q, "skipped")
        self.assertEqual("open", lib.parse_frontmatter(q2)["status"])

    def test_an_item_removed_by_hand_leaves_the_question_and_a_later_item_of_its_name_gets_its_own(self):
        item = self.drop("same.txt", "One.\n")
        q = self.ask(item)
        item.unlink()
        self.assertEqual("open", lib.parse_frontmatter(q)["status"])
        item = self.drop("same.txt", "One.\n")
        intake.skip(self.root, item, "thin", "2026-09-29")
        item = self.drop("same.txt", "Another.\n")
        fresh = self.ask(item)
        self.assertNotEqual(q, fresh)

    def answer_and_file(self, item, q, env=True):
        """What the answered run does: the question is marked answered, then filing is asked from the command line."""
        q.write_text(q.read_text().replace("status: open", "status: answered\nanswer: \"Acme Review\""), encoding="utf-8")
        said = {"GARRICK_BACKGROUND": "1"} if env else {}
        with mock.patch.dict(os.environ, said), contextlib.redirect_stderr(io.StringIO()):
            return intake.main(["--root", str(self.root), "file-conversation", "--file", str(item), "--parties", "acme"])

    def test_a_further_question_shows_on_the_card_with_its_own_words(self):
        item = self.drop("plain.eml", eml(sender="Someone <someone@nowhere.example>", plain="Hello.\n"))
        q = self.ask(item)
        self.assertEqual(1, intake.main(["--root", str(self.root), "file-conversation", "--file", str(item)]))     # no run: as before
        self.assertIn("**Acme Review or Birch Entry?**", q.read_text())
        q.write_text(q.read_text().replace("status: open", "status: answered\nanswer: x"), encoding="utf-8")
        with mock.patch.dict(os.environ, {"GARRICK_BACKGROUND": "1"}), contextlib.redirect_stderr(io.StringIO()):
            intake.main(["--root", str(self.root), "file-conversation", "--file", str(item)])
        text = q.read_text()
        self.assertNotIn("Acme Review or Birch Entry", text)
        self.assertNotIn("- [", text)
        self.assertIn("in a session", text)
        self.assertIn("status: open", text)

    def test_a_further_question_names_no_other_walled_zone(self):
        from fixtures import CONTEXT
        write(self.root / "System" / "context.md", CONTEXT.replace("| Work | `birch` |", "| Personal | `birch` |"))
        item = self.drop("offer.eml", eml(sender="Theo Marsh <theo@birchco.example>", plain="A word.\n"))
        q = self.ask(item, "Which zone files this?")
        self.answer_and_file(item, q)
        low = q.read_text().casefold()
        for name in ("personal", "birch", "theo"):
            self.assertNotIn(name, low)
        self.assertIn("say 'file this mail' in a session", low)

    def test_asking_again_in_the_answered_run_replaces_the_question(self):
        item = self.drop("a.txt", "x\n")
        q = self.ask(item)
        q.write_text(q.read_text().replace("status: open", "status: answered\nanswer: x"), encoding="utf-8")
        again, fresh = intake.ask_question(self.root, item, "Which thread?", [("Pricing", "File it under Pricing")], "2026-09-30")
        self.assertEqual((q, True), (again, fresh))
        self.assertIn("**Which thread?**", q.read_text())


class TestMailAsMaterial(MailCase):
    """A mail the Meetings wiki will not hold, which the user said is material:
    saved whole into the project's Sources/, after the same checks."""

    def setUp(self):
        super().setUp()
        self.data = eml(subject="Pallet forecast", plain=SECRET + "\n")

    def test_a_mail_is_still_refused_by_default(self):
        mail = self.drop("forecast.eml", self.data)
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_to_project(self.root, mail, "Zones/Work/Acme Review", ["acme"])
        self.assertIn("file-conversation", str(caught.exception))
        self.assertIn("--as-material", str(caught.exception))
        self.assertTrue(mail.exists())
        self.assertFalse((self.work / "Acme Review" / "Sources" / "forecast.eml").exists())

    def test_saves_the_mail_itself_after_the_checks(self):
        mail = self.drop("forecast.eml", self.data)
        dest = intake.file_to_project(self.root, mail, "Zones/Work/Acme Review", ["acme"], as_material=True)
        self.assertEqual(self.work / "Acme Review" / "Sources" / "forecast.eml", dest)
        self.assertFalse(mail.exists())
        saved = dest.read_bytes()
        self.assertTrue(saved.startswith(b"X-Garrick-Parties: acme\n"), saved[:60])
        self.assertEqual(self.data, saved.split(b"\n", 1)[1])  # nothing else changed
        self.assertEqual(["acme"], lib.stamped_parties(saved))
        self.assertEqual(lib.parse_mail_bytes(self.data)["subject"], lib.parse_mail_bytes(saved)["subject"])
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check in ("sources", "walls")])

    def test_a_mail_saved_as_text_moves_unchanged(self):
        text = "From: Dana Whitlock <dana.whitlock@acmecorp.example>\nSubject: Pallet forecast\n\n%s\n" % SECRET
        mail = self.drop("forecast.md", text)
        dest = intake.file_to_project(self.root, mail, "Zones/Work/Acme Review", ["acme"], as_material=True)
        self.assertEqual(text, dest.read_text())

    def test_the_other_checks_still_hold(self):
        mail = self.drop("forecast.eml", self.data)
        for project, parties in (("Zones/Work/Nowhere", ["acme"]), (None, ["acme"])):
            with self.assertRaises(intake.Refusal, msg=project):
                intake.file_to_project(self.root, mail, project, parties, as_material=True)
        personal = write(self.root / "Zones" / "Personal" / "House" / "House.md",
                         "---\ntitle: House\ntype: project\nzone: Personal\nparty: acme\n---\n")
        with self.assertRaises(intake.Refusal):  # another zone: zones never mix
            intake.file_to_project(self.root, mail, personal.parent, ["acme"], as_material=True)
        loose = self.root / "Inbox" / "loose.eml"
        loose.parent.mkdir(parents=True, exist_ok=True)
        loose.write_bytes(self.data)
        with self.assertRaises(intake.Refusal):  # its zone is settled first
            intake.file_to_project(self.root, loose, "Zones/Work/Acme Review", ["acme"], as_material=True)
        call = self.drop("call.vtt", "WEBVTT\n")
        with self.assertRaises(intake.Refusal):  # a transcript is a conversation, flag or not
            intake.file_to_project(self.root, call, "Zones/Work/Acme Review", ["acme"], as_material=True)
        write(self.work / "Acme Review" / "Sources" / "forecast.eml", "older\n")
        with self.assertRaises(intake.Refusal):  # never overwrites
            intake.file_to_project(self.root, mail, "Zones/Work/Acme Review", ["acme"], as_material=True)
        self.assertTrue(mail.exists())

    def test_cli(self):
        mail = self.drop("forecast.eml", self.data)
        r = run_intake(self.root, "file-to-project", "--file", mail, "--project", "Zones/Work/Acme Review",
                       "--parties", "acme")
        self.assertEqual(1, r.returncode)
        self.assertIn("--as-material", r.stderr)
        write(self.root / "Zones" / "Personal" / "House" / "House.md",
              "---\ntitle: House\ntype: project\nzone: Personal\n---\n")
        r = run_intake(self.root, "file-to-project", "--file", mail, "--project", "Zones/Personal/House",
                       "--parties", "acme", "--as-material")
        self.assertEqual(1, r.returncode)
        self.assertIn("Zones never mix", r.stderr)
        r = run_intake(self.root, "file-to-project", "--file", mail, "--project", "Zones/Work/Acme Review",
                       "--parties", "acme", "--as-material")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("Zones/Work/Acme Review/Sources/forecast.eml", r.stdout.strip())


QUOTES =b"maker,part,unit_price_eur\nKeld Seals,seal kit,4.10\nAnsel Gaskets,seal kit,3.85\n"


class TestExtractAttachment(MailCase):
    def filed(self, parties=("acme",), name="quotes.eml"):
        path = self.drop(name, eml(sender="Owen Pike <owen.pike@acmecorp.example>", subject="Seal kit quotes",
                                   plain="Both quotes attached.\n", attachment=("Seal kit quotes.csv", QUOTES)))
        slug, raw, _ = intake.file_conversation(self.root, path, list(parties))
        return slug, raw

    def test_saves_the_attachment_once_the_mail_is_recorded(self):
        slug, raw = self.filed()
        how, dest = intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", name="Seal kit quotes.csv")
        self.assertEqual(("saved", QUOTES), (how, dest.read_bytes()))
        self.assertTrue(raw.exists())  # the raw record keeps its own copy
        self.assertEqual("already", intake.extract_attachment(self.root, raw, "Zones/Work/Acme Review", index=1)[0])
        self.assertEqual([], [f for f in check.run_checks(self.root)])

    def test_refuses_a_mail_not_yet_recorded(self):
        path = self.drop("quotes.eml", eml(plain="x\n", attachment=("Seal kit quotes.csv", QUOTES)))
        with self.assertRaises(intake.Refusal):
            intake.extract_attachment(self.root, str(path), "Zones/Work/Acme Review", name="Seal kit quotes.csv")
        self.assertFalse((self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv").exists())

    def test_refuses_a_project_of_another_zone(self):
        slug, _ = self.filed()
        write(self.root / "Zones" / "Personal" / "House" / "House.md", "---\ntitle: House\ntype: project\nzone: Personal\n---\n")
        with self.assertRaisesRegex(intake.Refusal, "Zones never mix"):
            intake.extract_attachment(self.root, slug, "Zones/Personal/House", name="Seal kit quotes.csv")
        self.assertFalse((self.root / "Zones" / "Personal" / "House" / "Sources").exists())

    def test_a_mail_naming_two_parties_of_one_zone_goes_to_either_project_of_it(self):
        slug, _ = self.filed(parties=("acme", "birch"), name="both.eml")
        for project in ("Zones/Work/Acme Review", "Zones/Work/Birch Entry"):
            self.assertEqual("saved", intake.extract_attachment(self.root, slug, project, index=1)[0])

    def test_other_refusals(self):
        slug, _ = self.filed()
        for kwargs in (dict(name="missing.csv"), dict(), dict(index=2)):
            with self.assertRaises(intake.Refusal):
                intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", **kwargs)
        with self.assertRaises(intake.Refusal):
            intake.extract_attachment(self.root, slug, None, index=1)
        write(self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv", "someone else's file\n")
        with self.assertRaises(intake.Refusal):
            intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        _, dest = intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1, save_as="Quotes.csv")
        self.assertEqual("Quotes.csv", dest.name)

    def test_cli(self):
        slug, _ = self.filed()
        r = run_intake(self.root, "extract-attachment", "--mail", slug, "--name", "Seal kit quotes.csv")
        self.assertEqual(2, r.returncode)  # --project is required
        r = run_intake(self.root, "extract-attachment", "--mail", slug, "--project", "Zones/Work/Acme Review",
                       "--name", "Seal kit quotes.csv")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual("saved\tZones/Work/Acme Review/Sources/Seal kit quotes.csv", r.stdout.strip())


class TestNeverThroughALink(MailCase):
    """A filing command lands a file in the folder it checked, or nowhere: a
    symbolic link anywhere between the workspace and the destination, or a
    linked file in an inbox, is refused before anything moves."""

    def birch_sources(self):
        return {p.name for p in (self.work / "Birch Entry" / "Sources").iterdir()}

    def link(self, path, target):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(str(target), str(path))
        return path

    def setUp(self):
        super().setUp()
        write(self.work / "Birch Entry" / "Sources" / "Birch contacts.csv", "name\n")
        self.before = self.birch_sources()

    def assert_refused_cleanly(self, caught):
        message = str(caught.exception)
        self.assertIn("link", message)
        self.assertIn("Nothing was moved", message)
        self.assertNotIn("birch", message.lower())

    def test_a_linked_sources_folder(self):
        self.link(self.work / "Acme Review" / "Sources", self.work / "Birch Entry" / "Sources")
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assert_refused_cleanly(caught)
        self.assertTrue(path.exists())
        self.assertEqual(self.before, self.birch_sources())
        r = run_intake(self.root, "file-to-project", "--file", path, "--project", "Zones/Work/Acme Review",
                       "--parties", "acme")
        self.assertEqual(1, r.returncode)
        self.assertTrue(path.exists())

    def test_a_linked_file_in_sources(self):
        dangling = self.work / "Birch Entry" / "Sources" / "Seal kit quotes.csv"
        self.link(self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv", dangling)
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assert_refused_cleanly(caught)
        self.assertTrue(path.exists())
        self.assertFalse(dangling.exists())


    def test_an_attachment_into_a_linked_sources_folder(self):
        mail = self.drop("quotes.eml", eml(subject="Seal kit quotes", plain="Attached.\n",
                                           attachment=("Seal kit quotes.csv", QUOTES)))
        slug, raw, _ = intake.file_conversation(self.root, mail, ["acme"])
        self.link(self.work / "Acme Review" / "Sources", self.work / "Birch Entry" / "Sources")
        with self.assertRaises(intake.Refusal) as caught:
            intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        self.assert_refused_cleanly(caught)
        self.assertEqual(self.before, self.birch_sources())
        self.assertTrue(raw.exists())

    def test_an_attachment_onto_a_linked_file(self):
        mail = self.drop("quotes.eml", eml(subject="Seal kit quotes", plain="Attached.\n",
                                           attachment=("Seal kit quotes.csv", QUOTES)))
        slug, _, _ = intake.file_conversation(self.root, mail, ["acme"])
        dangling = self.work / "Birch Entry" / "Sources" / "Seal kit quotes.csv"
        self.link(self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv", dangling)
        with self.assertRaises(intake.Refusal) as caught:
            intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        self.assert_refused_cleanly(caught)
        self.assertFalse(dangling.exists())

    def test_a_conversation_into_a_linked_meetings_folder(self):
        for linked in (self.meetings / "raw", self.meetings / "wiki" / "sources"):
            with self.subTest(linked=linked.name):
                aside = linked.with_name(linked.name + "-aside")
                linked.rename(aside)
                os.symlink(str(self.work / "Birch Entry" / "Sources"), str(linked))
                path = self.drop("forecast.eml", eml(plain="Figures inside.\n"))
                with self.assertRaises(intake.Refusal) as caught:
                    intake.file_conversation(self.root, path, ["acme"])
                self.assert_refused_cleanly(caught)
                self.assertTrue(path.exists())
                self.assertEqual(self.before, self.birch_sources())
                linked.unlink()
                aside.rename(linked)

    def test_reading_into_a_linked_knowledge_folder(self):
        self.link(self.root / "Wikis" / "Knowledge" / "raw", self.work / "Birch Entry" / "Sources")
        path = self.drop("weekly.eml", eml(**NEWSLETTER))
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_reading(self.root, path)
        self.assert_refused_cleanly(caught)
        self.assertTrue(path.exists())
        self.assertEqual(self.before, self.birch_sources())

    def test_a_linked_file_in_an_inbox(self):
        outside = write(self.root / "Zones" / "Work" / "Inbox" / "real" / "Seal kit quotes.csv", "maker\n")
        path = self.link(self.inbox / "Seal kit quotes.csv", outside)
        with self.assertRaises(intake.Refusal) as caught:
            intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assertIn("link", str(caught.exception))
        self.assertTrue(path.is_symlink())
        self.assertTrue(outside.exists())

    def test_a_link_inside_the_project_is_followed(self):
        archive = self.work / "Acme Review" / "Archive" / "Sources"
        archive.mkdir(parents=True)
        self.link(self.work / "Acme Review" / "Sources", archive)
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assertFalse(path.exists())
        self.assertEqual("maker,price\nKeld,4.10\n", (archive / "Seal kit quotes.csv").read_text())
        self.assertEqual(self.before, self.birch_sources())

    def test_a_file_put_at_the_destination_since_the_check_is_a_refusal(self):
        mail = self.drop("quotes.eml", eml(subject="Seal kit quotes", plain="Attached.\n",
                                           attachment=("Seal kit quotes.csv", QUOTES)))
        slug, _, _ = intake.file_conversation(self.root, mail, ["acme"])
        dest = self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv"
        checked = lib.landing

        def plant(*args):
            out = checked(*args)
            out.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("theirs\n")
            return out
        with mock.patch.object(lib, "landing", plant), self.assertRaises(intake.Refusal) as caught:
            intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        self.assertIn("already exists", str(caught.exception))
        self.assertEqual("theirs\n", dest.read_text())

    def test_a_refused_record_leaves_no_page_behind(self):
        # Something appears at the raw record's name after the check: the draft
        # page is taken back and the item waits in its inbox, as it was.
        cases = (("file_conversation", "forecast.eml", eml(plain="Figures inside.\n"), ["acme"],
                  self.meetings / "raw", self.meetings / "wiki" / "sources", "move_new"),
                 ("file_reading", "weekly.eml", eml(**NEWSLETTER), None,
                  self.root / "Wikis" / "Knowledge" / "raw", self.root / "Wikis" / "Knowledge" / "wiki" / "sources",
                  "write_new"))
        for command, name, data, parties, raw, sources, writer in cases:
            with self.subTest(command=command):
                path = self.drop(name, data)
                pages = set(sources.glob("*.md"))
                raws = set(raw.iterdir())
                real = getattr(intake, writer)

                def plant(root, home, *args, _real=real, _raw=raw):
                    target = args[-1] if writer == "move_new" else args[0]
                    if target.parent == _raw:
                        write(target, "theirs\n")
                    return _real(root, home, *args)
                with mock.patch.object(intake, writer, plant), self.assertRaises(intake.Refusal) as caught:
                    getattr(intake, command)(self.root, path, *([parties] if parties else []))
                self.assertIn("already exists", str(caught.exception))
                self.assertTrue(path.exists())
                self.assertEqual(pages, set(sources.glob("*.md")))
                self.assertEqual(1, len(set(raw.iterdir()) - raws))          # only the planted file

    def test_ordinary_filing_still_works(self):
        path = self.drop("Seal kit quotes.csv", "maker,price\nKeld,4.10\n")
        dest = intake.file_to_project(self.root, path, "Zones/Work/Acme Review", ["acme"])
        self.assertEqual(self.work / "Acme Review" / "Sources" / "Seal kit quotes.csv", dest)
        self.assertEqual(self.before, self.birch_sources())


class TestLearn(MailCase):
    def test_adds_the_domain_and_the_next_mail_files_itself(self):
        path = self.drop("fernway.eml", eml(sender="Pat Rowe <pat@acmelabs.example>", plain="x\n"))
        self.assertTrue(intake.parse(self.root, path)["suggested"]["ask"])
        self.assertEqual("added", intake.learn(self.root, "acmelabs.example", "acme"))
        self.assertEqual("already", intake.learn(self.root, "@AcmeLabs.example", "acme"))
        self.assertEqual(["acmecorp.example", "acmelabs.example"],
                         lib.load_context(self.root)["parties"]["acme"]["domains"])
        again = intake.parse(self.root, path)["suggested"]
        self.assertEqual((["acme"], []), (again["parties"], again["ask"]))
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check == "context"])

    def test_adds_the_column_to_an_older_table(self):
        ctx = self.root / "System" / "context.md"
        text = ctx.read_text()
        text = text.replace("| Party | What it is | Zone | Tag | Walled | Domains |\n|---|---|---|---|---|---|",
                            "| Party | What it is | Zone | Tag | Walled |\n|---|---|---|---|---|")
        text = text.replace(" | yes | acmecorp.example |", " | yes |").replace(" | yes | birchco.example, mail.birchco.example |", " | yes |")
        ctx.write_text(text)
        self.assertEqual([], lib.load_context(self.root)["parties"]["birch"]["domains"])
        intake.learn(self.root, "birchco.example", "birch")
        self.assertIn("| Party | What it is | Zone | Tag | Walled | Domains |", ctx.read_text())
        self.assertIn("| Acme Corp | Client. Supply-chain review | Work | `acme` | yes |  |", ctx.read_text())
        loaded = lib.load_context(self.root)["parties"]
        self.assertEqual((["birchco.example"], []), (loaded["birch"]["domains"], loaded["acme"]["domains"]))

    def test_refusals(self):
        with self.assertRaises(intake.Refusal):
            intake.learn(self.root, "gmail.com", "acme")
        with self.assertRaises(intake.Refusal):
            intake.learn(self.root, "birchco.example", "acme")  # already Birch's
        with self.assertRaises(intake.Refusal):
            intake.learn(self.root, "not a domain", "acme")
        with self.assertRaises(intake.Refusal):
            intake.learn(self.root, "cedar.example", "cedar")


# --------------------------------------------------------------------------- check.py


class TestWallsOnMail(MailCase):
    """A mail page is a meeting page to the walls: links, names and quotes."""

    def setUp(self):
        super().setUp()
        self.birch = self.work / "Birch Entry" / "Threads" / "Market Sizing"
        path = self.drop("tilbury.eml", eml(subject="Warehouse move", plain=SECRET + ".\n", cte="base64"))
        self.slug, _, _ = intake.file_conversation(self.root, path, ["acme"], today="2026-09-29")

    def walls(self):
        return [f for f in check.run_checks(self.root) if f.check == "walls"]

    def assertNoLeak(self, findings):
        text = check.report_text(findings, self.root) + check.report_ear(findings)
        for word in ("tilbury", "seal kit", "spring audit"):
            self.assertNotIn(word, text.lower())

    def test_clean(self):
        self.assertEqual([], self.walls())


    def test_same_quote_on_the_near_side_is_fine(self):
        write(self.work / "Acme Review" / "Threads" / "Pricing" / "Notes.md", SECRET + ".\n")
        self.assertEqual([], self.walls())


class TestInboxChecks(MailCase):
    def findings(self, name):
        return [f for f in check.run_checks(self.root) if f.check == name]

    def test_inbox_is_not_a_project(self):
        self.drop("forecast.eml", eml(plain="x\n"))
        self.assertEqual([], [f for f in check.run_checks(self.root)])

    def test_zone_without_inbox_is_warned(self):
        (self.root / "Zones" / "Personal" / "Inbox" / ".gitkeep").unlink()
        (self.root / "Zones" / "Personal" / "Inbox").rmdir()
        found = self.findings("zones")
        self.assertEqual(["warning"], [f.severity for f in found])
        self.assertIn("Inbox", found[0].message)

    def test_audio_is_warned_and_any_other_file_is_welcome(self):
        self.drop("call.m4a", b"\0\0")
        self.drop("Contract.pdf", b"%PDF-1.4\0binary")
        self.drop("Rates.csv", "lane,rate\n")
        found = self.findings("inbox")
        self.assertEqual([("warning", "Zones/Work/Inbox/call.m4a")], [(f.severity, f.path) for f in found])

    def test_filed_to_knowledge_or_a_project_but_not_moved(self):
        data = eml(**NEWSLETTER)
        intake.file_reading(self.root, self.drop("weekly.eml", data))
        self.drop("weekly copy.eml", data)
        intake.file_to_project(self.root, self.drop("Rates.csv", "lane,rate\nnorth,140\n"),
                               "Zones/Work/Acme Review", ["acme"])
        self.drop("Rates copy.csv", "lane,rate\nnorth,140\n")
        found = self.findings("inbox")
        self.assertEqual(2, len(found), found)
        self.assertTrue(all("already filed" in f.message for f in found))

    def test_filed_but_not_moved(self):
        data = eml(plain="x\n")
        path = self.drop("forecast.eml", data)
        intake.file_conversation(self.root, path, ["acme"])
        self.drop("forecast copy.eml", data)
        found = self.findings("inbox")
        self.assertEqual(1, len(found), found)
        self.assertIn("already filed", found[0].message)

    def test_context_domain_rules(self):
        ctx = self.root / "System" / "context.md"
        ctx.write_text(ctx.read_text().replace("| acmecorp.example |", "| acmecorp.example, gmail.com, birchco.example |"))
        messages = " ".join(f.message for f in self.findings("context"))
        self.assertIn("gmail.com", messages)
        self.assertIn("birchco.example is listed for acme and birch", messages)

    def real_repo(self, zone):
        shutil.rmtree(zone / ".git")
        git(zone, "init", "-q")
        lib.install_wall_hook(zone)
        commit_all(zone, "start")

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_committed_mail_is_an_error(self):
        self.real_repo(self.work)
        self.drop("forecast.eml", eml(plain="x\n"))
        commit_all(self.work, "oops")  # the fixture zone has no .gitignore, so the mail goes in
        found = self.findings("inbox")
        self.assertEqual(["error"], [f.severity for f in found])
        self.assertIn("history", found[0].message)

    @unittest.skipUnless(HAVE_GIT, "git is not installed")
    def test_hook_refuses_staged_mail(self):
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        for name in ("check.py", "garrick_lib.py"):
            shutil.copy2(TOOLS / name, tools / name)
        self.real_repo(self.work)
        self.drop("forecast.eml", eml(plain="x\n"))
        git(self.work, "add", "-f", "Inbox/forecast.eml")
        res = subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "mail"], cwd=str(self.work),
                             env=dict(GIT_ENV, PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True)
        self.assertNotEqual(0, res.returncode, res.stdout + res.stderr)
        lines = [l for l in res.stderr.splitlines() if l.strip()]
        self.assertEqual(1, len(lines), res.stderr)
        self.assertIn("Commit refused: Zones/Work/Inbox/forecast.eml", lines[0])

class TestSourcesFromMail(MailCase):
    """A file in a project's Sources/ that came from mail: the mail is filed in
    Meetings with its zone and parties, and those parties are not walled from
    the project's."""

    def setUp(self):
        super().setUp()
        self.acme_sources = self.work / "Acme Review" / "Sources"
        self.birch_sources = self.work / "Birch Entry" / "Sources"
        self.quotes = eml(sender="Owen Pike <owen.pike@acmecorp.example>", subject="Seal kit quotes",
                          plain="Both attached.\n", attachment=("Seal kit quotes.csv", QUOTES))

    def findings(self, *names):
        return [f for f in check.run_checks(self.root) if f.check in names]

    def test_extracted_attachment_is_clean(self):
        slug, _, _ = intake.file_conversation(self.root, self.drop("q.eml", self.quotes), ["acme"])
        intake.extract_attachment(self.root, slug, "Zones/Work/Acme Review", index=1)
        self.assertEqual([], self.findings("sources", "walls"))


    def test_ordinary_sources_are_left_alone(self):
        write(self.acme_sources / "Supplier list.csv", "supplier,part\nKeld Seals,seal kit\n")
        write(self.acme_sources / "tiny.csv", "q,p\n")
        self.drop("forecast.eml", eml(plain="x\n", attachment=("tiny.csv", b"q,p\n")))  # too small to prove anything
        self.assertEqual([], self.findings("sources", "walls"))


class TestKnowledgeCarriesNoParties(MailCase):
    def test_a_knowledge_page_with_parties_is_an_error(self):
        slug, _, page = intake.file_reading(self.root, self.drop("weekly.eml", eml(**NEWSLETTER)))
        self.assertEqual([], [f for f in check.run_checks(self.root) if f.check == "knowledge"])
        page.write_text(page.read_text().replace("type: source", "type: source\nparties: [acme]\nzone: Work"))
        found = [f for f in check.run_checks(self.root) if f.check == "knowledge"]
        self.assertEqual(["error"], [f.severity for f in found])
        self.assertIn("`parties` and `zone`", found[0].message)


class TestUnattendedNeverConfirms(MailCase):
    def test_the_confirmed_flag_is_refused_when_the_run_is_unattended_n4(self):
        item = self.drop("a.eml", eml())
        for sub, extra in (("file-conversation", []), ("file-reading", []), ("file-to-project", ["--project", "Acme Review"])):
            argv = ["--root", str(self.root), sub, "--file", str(item), "--confirmed"] + extra
            with mock.patch.dict(os.environ, {"GARRICK_BACKGROUND": "1"}), mock.patch("sys.stderr", new=io.StringIO()) as err:
                self.assertEqual(2, intake.main(argv))
            self.assertIn("never passes --confirmed", err.getvalue())
            self.assertTrue(item.exists())
        with mock.patch.dict(os.environ, {"GARRICK_BACKGROUND": ""}):
            self.assertNotEqual(2, intake.main(["--root", str(self.root), "file-conversation", "--file", str(item), "--confirmed"]))


if __name__ == "__main__":
    unittest.main()
