"""The two pages of a link: one that gives a whole file and one that takes one, with no sign-in (#951, #1017).

    <runtime python> -m unittest test_file_links        (from extras/remote/tests)

The real service on a loopback port, with the real tools, over the workspace of test_save_file. The refusals come first: a link that is wrong, old,
used or dead has one answer, and every way to turn a link off counts at once. Invented names only.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx2  # noqa: E402
import test_save_file as way  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402
from remote_fixture import mod  # noqa: E402
from service_fixture import Memory, Served, sdk_client  # noqa: E402

PLACE = way.PLACE
QUOTE = "Quote \u00e8.xlsx"
SAME = ("cache-control", "content-security-policy", "content-type", "content-length", "referrer-policy", "x-content-type-options", "x-frame-options", "x-robots-tag")


class Clock:
    now = 0.0

    def __call__(self):
        return time.time() + self.now


class Pages(way.Way):
    def setUp(self):
        self.state, self.now, self.served = mod("state"), Clock(), None
        super().setUp()
        self.quote = self.put_file(QUOTE, self.book)
        way.git(self.work, "add", "-A")
        way.git(self.work, "commit", "-q", "-m", "a quote")
        self.before = self.head()

    def server(self, gid):
        """The tools that the running service serves, so that its links are the ones made here."""
        if self.served is None:
            self.ws = self.root
            self.served = Served(self, clock=self.now).__enter__()
            self.addCleanup(self.served.__exit__)
            self.http = httpx2.Client(timeout=60)
            self.addCleanup(self.http.close)
        server = MCPServer("t")
        sys.modules["garrick_remote_tools"].register(server, lambda ctx: self.ctx.session_for(self.root, gid))
        return server

    @property
    def links(self):
        return sys.modules["garrick_remote_tools.file_links"].LINKS

    def out(self, name=QUOTE):
        got = self.call(self.srv, "file_link", {"id": self.id_of(name)}, self.h)
        self.assertIn("link", got, got)
        return got

    def page(self, place=PLACE):
        got = self.call(self.srv, "upload_link", {"place": place}, self.h)
        self.assertIn("link", got, got)
        return got

    def send(self, url, data=None, name="Offer.xlsx"):
        return self.http.post(url, files={"file": (name, self.book if data is None else data)})

    def dead(self, r, say=""):
        self.assertEqual(404, r.status_code, say)
        self.assertIn("This link does not work", r.text, say)

    def receipt(self, got):
        return self.end(self.call(self.srv, "status", {"operation_id": got["operation_id"]}, self.h))


class ADeadLink(Pages):
    def each_kind(self):
        return (self.out()["link"], self.page()["link"])

    def test_one_answer_for_wrong_old_used_and_dead(self):
        old = self.each_kind()
        self.now.now += 601
        used = self.page()["link"]
        self.assertEqual(200, self.send(used).status_code)
        spent = self.out()["link"]
        for _ in range(5):
            self.assertEqual(200, self.http.post(spent).status_code)
        wrong = [self.served.url + "/%s/%s" % (k, s) for k in ("file", "upload") for s in ("A" * 43, "", "x", "a/b", "%00")]
        answers = {}
        with unittest.mock.patch.object(mod("limits").Limiter, "hit", lambda *a: ("ok", 0)):
            for url in list(old) + [used, spent] + wrong + [used.replace("/upload/", "/file/"), spent.replace("/file/", "/upload/")]:
                for how in ("get", "post"):
                    began = time.monotonic()
                    r = getattr(self.http, how)(url)
                    self.assertGreaterEqual(time.monotonic() - began, 0.24, url)
                    self.dead(r, url)
                    answers.setdefault((r.status_code, r.text, tuple((k, r.headers.get(k)) for k in SAME), tuple(sorted(set(r.headers) - {"date"}))), []).append(url)
        self.assertEqual(1, len(answers), list(answers.values()))

    def test_what_the_owner_turns_off_ends_a_link_at_once_and_for_good(self):
        turns = {
            "the switch": (lambda: mod("switches").put(self.gid, "files", False), lambda: mod("switches").put(self.gid, "files", True)),
            "the zone's read": (lambda: self.put(self.gid, ("Work",), read=False, write=False), lambda: self.put(self.gid, ("Work",))),
        }
        for name, (off, on) in turns.items():
            urls = self.each_kind()
            for url in urls:
                self.assertEqual(200, self.http.get(url).status_code, name)
            off()
            for url in urls:
                self.dead(self.http.get(url), name)
                self.dead(self.http.post(url), name)
            on()
            self.h = self.chat(self.srv, "Work")
            for url in urls:
                self.dead(self.http.get(url), name + ", on again")

    def test_a_link_nobody_opens_dies_too_when_something_is_off_for_a_moment(self):
        urls = self.each_kind()
        mod("switches").put(self.gid, "files", False)
        self.wait_for(lambda: not self.links.kept, "the links are still there")
        mod("switches").put(self.gid, "files", True)
        for url in urls:
            self.dead(self.http.get(url))

    def test_the_zone_s_write_ends_an_upload(self):
        url = self.page()["link"]
        self.put(self.gid, ("Work",), write=False)
        self.dead(self.send(url))
        self.nothing({"say": ""})

    def test_a_revoke(self):
        urls = self.each_kind()
        self.store.revoke(self.gid)
        for url in urls:
            self.dead(self.http.get(url))

    def test_a_pause(self):
        urls = self.each_kind()
        self.state.set_status("paused")
        for url in urls:
            r = self.http.get(url)
            self.assertEqual((503, '{"error":"unavailable"}'), (r.status_code, r.text))
        self.wait_for(lambda: not self.links.kept, "a pause leaves the links open")
        self.state.set_status("on")
        for url in urls:
            self.dead(self.http.get(url))

    def owner_sets(self, on):
        """The box of a zone on the connection's card, as Settings sets it."""
        made = self.zone(self.gid, "Work", read=on, write=on)
        self.assertTrue(made["ok"], made)

    def test_a_pause_that_was_over_before_anybody_looked(self):
        """With no request and no watcher in between: neither saw the pause, and the links are dead all the same."""
        turns = {"a pause": (lambda: self.state.set_status("paused"), lambda: self.state.set_status("on")),
                 "a zone off": (lambda: self.owner_sets(False), lambda: self.owner_sets(True)),
                 "files off": (lambda: mod("switches").put(self.gid, "files", False), lambda: mod("switches").put(self.gid, "files", True))}
        for name, (off, on) in turns.items():
            with unittest.mock.patch.object(type(self.links), "watch", lambda *a: None):
                self.links.kept.clear()
                urls = self.each_kind()
                off()
                on()
                self.assertEqual(2, len(self.links.kept), "something looked: this proves nothing")
                for url, kind in zip(urls, ("download", "upload")):
                    with self.subTest(turn=name, link=kind):
                        self.dead(self.http.get(url))
                        self.dead(self.http.post(url))
            self.links.watcher = None

    def test_the_count_of_zone_changes_is_no_part_of_the_reach(self):
        context = mod("context")
        def seen():
            return (self.ctx.session_for(self.root, self.gid).at(self.h).reach_id(), json.dumps(self.store.listing(), sort_keys=True), json.dumps(context.reach_rows(self.root, self.gid), sort_keys=True))
        self.owner_sets(False)
        self.owner_sets(True)                                        # so that the day it was turned on is today, before and after
        before, count = seen(), self.store.get_grant(self.gid)["zone_changes"]
        self.owner_sets(False)
        self.owner_sets(True)
        self.assertEqual(before, seen())
        self.assertGreater(self.store.get_grant(self.gid)["zone_changes"], count)
        reach = sys.modules["garrick_remote_tools.file_reach"]
        url = self.out()["link"]
        with self.store.txn() as db:                                 # as a store from before it, or one that lost it: the count is 0, and a link made under another one is dead
            del db["grants"][self.gid]["zone_changes"]
        self.assertEqual(0, reach.kept_now(self.gid)[-1])
        self.dead(self.http.get(url))
        url = self.out()["link"]
        self.assertEqual(200, self.http.get(url).status_code)
        self.owner_sets(True)
        self.assertEqual(1, self.store.get_grant(self.gid)["zone_changes"])
        self.dead(self.http.get(url))

    def test_an_answer_during_a_pause_ends_the_links(self):
        with unittest.mock.patch.object(type(self.links), "watch", lambda *a: None):
            for ask in (lambda url: self.http.get(url), lambda url: self.http.get(self.served.url + "/file/x")):
                got = self.page()
                self.out()
                self.state.set_status("paused")
                self.assertEqual(503, ask(got["link"]).status_code)
                self.assertEqual({}, self.links.kept)
                self.state.set_status("on")
                self.assertEqual("refused", self.receipt(got)["state"])
        self.links.watcher = None

    def test_a_restart_ends_them_all(self):
        url = self.out()["link"]
        self.links.start(self.served.url, lambda: True)
        self.dead(self.http.get(url))

    def test_a_link_is_not_made_where_it_would_be_refused(self):
        fid = self.id_of(QUOTE)
        mod("switches").put(self.gid, "files", False)
        for name, args in (("file_link", {"id": fid}), ("upload_link", {"place": PLACE})):
            self.assertNotIn("link", self.call(self.srv, name, args, self.h))
        mod("switches").put(self.gid, "files", True)
        self.assertNotIn("link", self.call(self.srv, "file_link", {"id": "0" * 12 + "~f" + "0" * 16}, self.h))
        self.put(self.gid, ("Work",), write=False)
        self.h = self.chat(self.srv, "Work")
        self.assertNotIn("link", self.call(self.srv, "upload_link", {"place": PLACE}, self.h))
        self.out()

    def test_an_id_of_another_connection_gives_nothing(self):
        fid = self.id_of(QUOTE)
        other = self.grant("Another")
        mod("switches").put(other, "files", True)
        srv = self.server(other)
        self.assertNotIn("link", self.call(srv, "file_link", {"id": fid}, self.chat(srv, "Work")))

    def test_five_at_once_for_one_connection(self):
        for _ in range(5):
            self.out()
        self.assertEqual("too_many", self.call(self.srv, "upload_link", {"place": PLACE}, self.h).get("error"))
        self.now.now += 601
        self.page()

    def test_a_flood_is_slowed_apart_from_the_sign_in_and_the_tools(self):
        limiter = mod("limits").file_pages()
        self.assertEqual("refuse", [limiter.hit("a", 1.0)[0] for _ in range(limiter.hard + 1)][-1])
        with unittest.mock.patch.object(mod("limits").Limiter, "hit", lambda s, *a: ("refuse", 5) if (s.hard, s.shared_hard) == (90, 360) else ("ok", 0)):
            r = self.http.get(self.served.url + "/file/" + "A" * 43)
            self.assertEqual((429, "6"), (r.status_code, r.headers.get("retry-after")))
            self.assertNotEqual(429, self.http.get(self.served.url + "/authorize").status_code)
            self.assertNotEqual(429, self.http.post(self.served.url + "/mcp", json={}).status_code)

    def test_a_flood_of_bad_links_never_shuts_out_a_good_one(self):
        out, page = self.each_kind()
        bad = self.served.url + "/file/x"
        guard = mod("service").Guard
        with unittest.mock.patch.object(guard, "SLOW_SECONDS", 0), unittest.mock.patch.object(sys.modules["garrick_remote_file_pages"], "FLOOR", 0):
            said = [self.http.get(bad).status_code for _ in range(95)]
            self.assertEqual((404, 429), (said[0], said[-1]))
            for _ in range(3):
                self.assertEqual([200, 200], [self.http.get(u).status_code for u in (out, page)])
            self.assertEqual(200, self.http.post(out).status_code)
            self.assertEqual(200, self.send(page).status_code)
            self.assertEqual(429, self.http.get(page).status_code, "a link that is used up is one that is not there")
            for _ in range(100):                                     # and it is slowed by its own count alone, never refused
                self.assertEqual(200, self.http.get(out).status_code)
        limiter = mod("limits").good_links()
        self.assertEqual("slow", [limiter.hit("a", 1.0)[0] for _ in range(500)][-1])

    def test_the_two_kinds_are_the_guard_s(self):
        m = sys.modules["garrick_remote_tools.file_links"]
        self.assertEqual({"/%s/" % m.OUT, "/%s/" % m.IN}, set(mod("limits").FILE_PAGES))


class NoSecretAnywhere(Pages):
    def test_the_secret_is_in_no_log_no_record_and_no_error(self):
        home = Path(os.environ["GARRICK_REMOTE_HOME"])
        a, b = self.out(), self.page()
        self.http.post(a["link"])
        with unittest.mock.patch.object(sys.modules["garrick_remote_tools.files_in"], "copy_of", side_effect=RuntimeError("no " + a["link"])):
            r = self.http.post(a["link"])
        self.assertEqual(500, r.status_code)
        self.send(b["link"], b"MZ", "a.xlsx")
        self.http.get(b["link"])
        for secret in [urlsplit(x["link"]).path.rpartition("/")[2] for x in (a, b)]:
            self.assertEqual(43, len(secret))
            self.assertNotIn(secret, r.text)
            self.assertNotIn(secret, json.dumps(self.receipt(b)))
            self.assertNotIn(secret, repr(vars(self.links)))
            for path in home.rglob("*"):
                if path.is_file():
                    self.assertNotIn(secret.encode(), path.read_bytes(), path)
        log = "".join(p.read_text() for p in home.rglob("*.log"))
        self.assertRegex(log, r"\bfile\b")
        self.assertRegex(log, r"\bupload\b")
        self.assertNotIn("Quote", log)

    def test_the_pages_load_nothing_and_say_nothing_of_the_workspace(self):
        for url in (self.out()["link"], self.page()["link"], self.served.url + "/file/x"):
            r = self.http.get(url)
            self.assertIn("default-src 'none'", r.headers["content-security-policy"])
            self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
            self.assertNotIn("script-src", r.headers["content-security-policy"])
            self.assertEqual(("no-store", "no-referrer", "nosniff", "DENY"), tuple(r.headers[k] for k in ("cache-control", "referrer-policy", "x-content-type-options", "x-frame-options")))
            self.assertIn("noindex", r.headers["x-robots-tag"])
            self.assertIsNone(re.search(r"<script|src=|href=|url\(|@import", r.text))
            self.assertIn("width=device-width", r.text)
            self.assertNotIn(urlsplit(url).path, r.text)
            for word in ("Acme", "Pricing", "Work", str(self.root)):
                self.assertNotIn(word, r.text)


class ADownload(Pages):
    def test_the_file_as_it_is_with_its_name_and_what_the_chat_was_told(self):
        got = self.out()
        self.assertEqual((hashlib.sha256(self.book).hexdigest(), len(self.book)), (got["sha256"], got["size"]))
        r = self.http.post(got["link"])
        self.assertEqual((200, self.book), (r.status_code, r.content))
        self.assertEqual("attachment; filename=\"Quote e.xlsx\"; filename*=UTF-8''Quote%20%C3%A8.xlsx", r.headers["content-disposition"])
        self.assertEqual("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", r.headers["content-type"])
        self.assertEqual(("nosniff", "no-store", str(len(self.book))), tuple(r.headers[k] for k in ("x-content-type-options", "cache-control", "content-length")))

    def test_a_robot_that_looks_uses_nothing_up(self):
        url = self.out()["link"]
        for _ in range(6):
            self.assertEqual(200, self.http.get(url).status_code)
            self.assertEqual(200, self.http.head(url).status_code)
        for _ in range(5):
            self.assertEqual(self.book, self.http.post(url).content)
        self.dead(self.http.post(url))

    def test_five_at_the_same_time_and_no_sixth(self):
        url, got = self.out()["link"], []
        ts = [threading.Thread(target=lambda: got.append(httpx2.post(url, timeout=60).status_code)) for _ in range(9)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual([200] * 5 + [404] * 4, sorted(got))

    def test_a_mac_that_is_busy_uses_nothing_up(self):
        url, files = self.out()["link"], sys.modules["garrick_remote_tools.files"]
        with unittest.mock.patch.object(files, "PATIENCE", 0.05), unittest.mock.patch.object(files, "AT_ONCE", threading.BoundedSemaphore(1)):
            with files.AT_ONCE:
                for _ in range(7):
                    r = self.http.post(url)
                    self.assertEqual(503, r.status_code)
                    self.assertIn("The link still works", r.text)
        for _ in range(5):
            self.assertEqual(200, self.http.post(url).status_code)
        self.dead(self.http.post(url))

    def test_a_part_of_it_is_the_whole_and_counts(self):
        url = self.out()["link"]
        r = self.http.post(url, headers={"Range": "bytes=0-9"})
        self.assertEqual((200, self.book, "none"), (r.status_code, r.content, r.headers["accept-ranges"]))
        self.assertEqual(1, next(iter(self.links.kept.values())).uses)

    def test_a_file_that_changed_since_is_not_sent(self):
        url = self.out()["link"]
        self.quote.write_bytes(way.package("docx"))
        self.dead(self.http.post(url))
        self.quote.write_bytes(self.book)
        self.dead(self.http.post(url), "the link came back")

    def test_a_link_put_in_its_place_is_not_followed(self):
        url = self.out()["link"]
        away = self.root / "outside.xlsx"
        away.write_bytes(self.book)
        self.quote.unlink()
        self.quote.symlink_to(away)
        self.dead(self.http.post(url))

    def test_a_file_that_git_leaves_out_now(self):
        self.put_file("New.xlsx", self.book)
        url = self.out("New.xlsx")["link"]
        (self.work / ".git" / "info").mkdir(exist_ok=True)
        (self.work / ".git" / "info" / "exclude").write_text("*.xlsx\n")
        self.dead(self.http.post(url))

    def test_a_download_stops_when_the_owner_revokes(self):
        self.put_file("Long.bin", b"x" * (40 * 1024 * 1024))
        url = urlsplit(self.out("Long.bin")["link"])
        s = socket.socket()
        self.addCleanup(s.close)
        s.settimeout(30)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
        s.connect(("127.0.0.1", self.served.port))
        s.sendall(("POST %s HTTP/1.1\r\nHost: %s\r\nContent-Length: 0\r\nConnection: close\r\n\r\n" % (url.path, url.netloc)).encode())
        got = len(s.recv(65536))
        self.store.revoke(self.gid)
        time.sleep(1.5)
        while True:
            try:
                piece = s.recv(1024 * 1024)
            except OSError:
                break
            if not piece:
                break
            got += len(piece)
        self.assertLess(got, 39 * 1024 * 1024)

    def test_a_name_with_anything_in_it(self):
        for name in ('a"b.xlsx', "a\r\nSet-Cookie: x=1.xlsx", "a\\b;c.xlsx", "\u65e5\u672c.xlsx", "\u202exslx.a", "%0d%0a.txt"):
            said = mod("file_pages").attachment(name)
            self.assertRegex(said, r"\Aattachment; filename=\"[A-Za-z0-9 ._()+,=-]+\"; filename\*=UTF-8''[A-Za-z0-9%._~-]+\Z", name)
            self.assertNotIn("%0D", said.replace("%250D", ""))


class AnUpload(Pages):
    def raw(self, url, head, *pieces, end=True):
        """An upload by hand; the answer, or "" for a connection that was cut."""
        at = urlsplit(url)
        s = socket.create_connection(("127.0.0.1", self.served.port), timeout=60)
        s.sendall(("POST %s HTTP/1.1\r\nHost: %s\r\n%s\r\n\r\n" % (at.path, at.netloc, head)).encode())
        for piece in pieces:
            s.sendall(piece)
        return self.rest(s) if end else s

    @staticmethod
    def rest(s):
        out = b""
        try:
            while True:
                piece = s.recv(65536)
                if not piece:
                    break
                out += piece
        except OSError:
            pass
        s.close()
        return out.decode("utf-8", "replace")

    @staticmethod
    def first(said):
        return (said.splitlines() or [""])[0]

    @staticmethod
    def form(*parts):
        return b"".join(b"--B\r\nContent-Disposition: form-data; name=\"%s\"%s\r\n\r\n%s\r\n" % (n.encode(), b"" if f is None else b"; filename=\"%s\"" % f, d) for n, f, d in parts) + b"--B--\r\n"

    HEAD = "Content-Type: multipart/form-data; boundary=B\r\nConnection: close\r\nContent-Length: %d"

    def by_hand(self, url, body, length=None):
        return self.first(self.raw(url, self.HEAD % (len(body) if length is None else length), body))

    def half(self, url, size=300000, sent=200000):
        """(an upload that stands still half way, what is left of it)."""
        body = self.form(("file", b"a.txt", b"x" * size))
        s = self.raw(url, self.HEAD % len(body), body[:sent], end=False)
        self.addCleanup(s.close)
        self.wait_for(lambda: any(p.endswith("/file") for p in self.standing()), "nothing arrives")
        return s, body[sent:]

    def test_one_file_and_then_the_link_is_spent(self):
        got = self.page()
        self.assertIn("Nothing has arrived", self.receipt(got)["say"])
        r = self.send(got["link"])
        self.assertEqual(200, r.status_code, r.text)
        self.assertIn("The file was saved", r.text)
        out = self.receipt(got)
        self.assertEqual((True, "saved"), (out["saved"], out["state"]))
        self.assertIn(hashlib.sha256(self.book).hexdigest(), out["say"])
        self.assertIn("Offer.xlsx", out["say"])
        self.assertIn("Written remotely", out["say"])
        self.assertEqual(self.book, (self.thread / "Offer.xlsx").read_bytes())
        self.dead(self.send(got["link"]))

    def test_a_robot_that_looks_uses_nothing_up(self):
        got = self.page()
        for _ in range(6):
            self.http.get(got["link"])
            self.http.head(got["link"])
        self.assertEqual(200, self.send(got["link"]).status_code)

    def test_a_large_one(self):
        got = self.page()
        data = b"a line of plain words\n" * (24 * 1024 * 1024 // 22)
        self.assertEqual(200, self.send(got["link"], data, "Long.txt").status_code)
        self.assertIn(hashlib.sha256(data).hexdigest(), self.receipt(got)["say"])

    def test_what_the_way_in_refuses_is_said_and_the_link_is_spent(self):
        for name, data in (("a.xlsx", b"MZ\x90"), ("a.exe", b"MZ"), ("AGENTS.txt", b"x"), ("../../a.txt", b"x"), ("a.xlsx", way.package(parts={"xl/vbaProject.bin": b"x"}))):
            with self.subTest(name):
                got = self.page()
                r = self.send(got["link"], data, name)
                self.assertEqual(400, r.status_code)
                self.assertIn("The file was not saved", r.text)
                self.dead(self.http.get(got["link"]))
                self.nothing(self.receipt(got))

    def test_the_chat_says_where_the_file_goes_and_the_page_names_no_place(self):
        for made, folder in ((None, "Acme Review / Pricing"), (self.deliverables, "Acme Review / Deliverables"), (self.thread / "Deliverables", "Acme Review / Pricing / Deliverables")):
            if made:
                made.mkdir()
            got = self.page()
            self.assertEqual((PLACE, folder), (got["place"], got["folder"]))
            self.assertIn('say beside it, in the same message: "The file goes to %s, in the folder %s."' % (PLACE, folder), got["say"])
            shown = self.http.get(got["link"]).text
            self.assertIn("The chat named the place beside this link. If you do not see it there, ask before you send.", shown)
            for name in ("Acme", "Pricing", "Work", "Deliverables"):
                self.assertNotIn(name, shown)
            self.assertEqual(200, self.send(got["link"], name="Offer.xlsx").status_code)
            self.assertIn(" in Work, %s. " % folder, self.receipt(got)["say"])            # and there it went
        told = {t.name: t.description for t in asyncio.run(self.srv.list_tools())}["upload_link"]
        self.assertIn("say it beside the link", told)

    def test_the_file_goes_to_the_folder_the_link_named_whatever_was_made_after_it(self):
        for later in (self.deliverables, self.thread / "Deliverables"):
            got = self.page()
            self.assertEqual("Acme Review / Pricing", got["folder"])
            later.mkdir()
            r = self.send(got["link"], name="Offer.xlsx")
            self.assertEqual(200, r.status_code, r.text)
            self.assertIn(" in Work, Acme Review / Pricing. ", self.receipt(got)["say"])
            self.assertEqual([], os.listdir(str(later)))
            later.rmdir()

    def test_a_folder_that_is_gone_or_another_by_the_save_takes_nothing(self):
        own = self.thread / "Deliverables"

        def replaced(folder):
            folder.rename(folder.with_name("Was"))
            folder.mkdir()

        def linked(folder):
            folder.rename(folder.with_name("Was"))
            folder.symlink_to("Was")
        gone, other = "The folder that this link named is not there any more, so nothing was saved. Ask for a new link.", "The folder that this link named was replaced by another one, so nothing was saved. Ask for a new link."
        for of, folder, turn, say in (("gone, and the project has one", own, lambda f: (f.rmdir(), self.deliverables.mkdir()), gone), ("gone", own, lambda f: f.rmdir(), gone), ("made again", own, replaced, other),
                                      ("a link in its place", own, linked, gone), ("a file in its place", own, lambda f: (f.rmdir(), f.write_text("x")), gone), ("the thread itself", self.thread, replaced, other),
                                      ("the thread is called something else", self.thread, lambda f: f.rename(f.with_name("Was")), gone)):
            with self.subTest(of):
                if folder is own:
                    own.mkdir()
                got = self.page()
                try:
                    turn(folder)
                    r = self.send(got["link"], name="Offer.xlsx")
                    self.assertEqual(400, r.status_code, self.receipt(got))
                    self.assertIn(say, r.text)
                    self.assertNotIn("Deliverables", r.text)
                    self.assertEqual((False, "refused", say), tuple(self.receipt(got)[k] for k in ("saved", "state", "say")))
                    self.dead(self.http.get(got["link"]))
                    self.assertEqual([], [str(p) for p in self.work.rglob("Offer*")])
                    self.assertEqual(self.before, self.head())
                finally:
                    was = folder.with_name("Was")
                    if was.exists():
                        folder.unlink() if folder.is_symlink() else shutil.rmtree(str(folder), ignore_errors=True)
                        was.rename(folder)
                    if own.is_file():
                        own.unlink()
                    for made in (own, self.deliverables):
                        shutil.rmtree(str(made), ignore_errors=True)
                    way.git(self.work, "reset", "-q", "--hard", self.before)

    def test_a_folder_that_history_knows_by_other_capitals(self):
        if way.git(self.work, "config", "--default", "false", "core.ignorecase").strip() != "true":
            self.skipTest("this disk tells capitals apart, so git knows the folder's new name")
        os.rename(str(self.work / "Acme Review"), str(self.work / "away"))
        os.rename(str(self.work / "away"), str(self.work / "ACME review"))
        got, say = self.page(), "has that folder under a name with other capitals. Commit the folder"
        r = self.send(got["link"], name="Offer.xlsx")
        self.assertEqual(400, r.status_code)
        self.assertIn(say, r.text)
        self.nothing(self.receipt(got), say)

    def test_a_link_that_keeps_no_folder_saves_nothing(self):
        got = self.page()
        for link in self.links.kept.values():
            self.assertTrue(link.what.pop("named", None), "the link does not keep the folder it named")
        self.assertEqual(400, self.send(got["link"]).status_code)
        self.nothing(self.receipt(got), "The upload page has ended")
        self.assertEqual([], self.standing())

    def test_a_pdf_is_refused_before_there_is_a_page_and_on_the_page(self):
        say = "A PDF cannot be saved this way yet. Put it in the project's folder at the Mac."
        for name in ("Plan.pdf", "Plan.PDF"):
            out = self.call(self.srv, "upload_link", {"place": PLACE, "name": name}, self.h)
            self.assertNotIn("link", out)
            self.assertIn(say, out["say"])
        self.assertEqual({}, self.links.kept)
        self.assertIn("link", self.call(self.srv, "upload_link", {"place": PLACE, "name": "Offer.xlsx"}, self.h))
        for name, data in (("Plan.pdf", b"%PDF-1.7\n%%EOF\n"), ("Note.txt", b"%PDF-1.7\n%%EOF\n")):
            got = self.page()
            self.assertNotIn(".pdf", self.http.get(got["link"]).text)
            r = self.send(got["link"], data, name)
            self.assertEqual(400, r.status_code)
            self.assertIn(say.replace("'", "&#x27;"), r.text)
            self.nothing(self.receipt(got), say)

    def test_a_pdf_of_the_owner_s_can_still_be_had(self):
        body = b"%PDF-1.7\nany words\n%%EOF\n"
        self.put_file("Plan.pdf", body)
        r = self.http.post(self.out("Plan.pdf")["link"])
        self.assertEqual((200, body, "application/pdf"), (r.status_code, r.content, r.headers["content-type"]))

    def test_the_wall_s_own_sentence(self):
        way.stand_in_hook(self.work, way.WALL_HOOK)
        got = self.page()
        self.assertIn(way.run_op.WALL_SAYS, self.send(got["link"]).text)
        self.nothing(self.receipt(got), way.run_op.WALL_SAYS)

    def test_too_large_is_refused_before_and_while_it_comes(self):
        got, most = self.page(), way.files_in.MOST
        self.assertIn(" 413 ", self.first(self.raw(got["link"], self.HEAD % (most * 2))))
        body = self.form(("file", b"a.txt", b"a" * (most + 1)))
        r = self.http.post(got["link"], content=iter([body[i:i + 1024 * 1024] for i in range(0, len(body), 1024 * 1024)]), headers={"Content-Type": "multipart/form-data; boundary=B"})
        self.assertEqual(413, r.status_code)
        self.nothing({"say": ""})
        self.assertEqual(200, self.send(got["link"]).status_code, "a file that did not arrive spends nothing")

    def test_a_form_that_is_not_one_file(self):
        for n, parts in enumerate(((("file", b"a.txt", b"x"), ("file", b"b.txt", b"y")), (("file", b"a.txt", b"x"), ("other", None, b"y")), (("place", None, b"Home"),),
                                   (("other", b"a.txt", b"x"),), (("file", None, b"x"),), (("file", b"", b""),), (("file", b"a.txt", b""),))):
            with self.subTest(n):
                self.assertIn(" 400 ", self.by_hand(self.page()["link"], self.form(*parts)))
                self.nothing({"say": ""})
                self.links.start(self.served.url, lambda: True)
        got = self.page()
        for kind in ("application/octet-stream", "multipart/form-data", "multipart/form-data; boundary=" + "B" * 300):
            self.assertEqual(400, self.http.post(got["link"], content=b"x" * 100, headers={"Content-Type": kind}).status_code)

    def test_odd_names(self):
        for given in (b"a\r\nX: y.txt", b"C:\\\\tmp\\\\a.txt", b"\xff\xfe.txt", b"a\\\"b.txt"):
            with self.subTest(given):
                self.by_hand(self.page()["link"], self.form(("file", given, b"words")))
                for name in os.listdir(str(self.thread)):
                    self.assertNotRegex(name, r"[\\/:\"\r\n]")
                self.links.start(self.served.url, lambda: True)

    def test_a_false_length(self):
        body = self.form(("file", b"a.txt", b"words"))
        got = self.page()
        self.assertNotIn(" 200 ", self.by_hand(got["link"], body[:-6]))
        with unittest.mock.patch.object(mod("file_pages"), "IDLE", 1):
            self.assertNotIn(" 200 ", self.by_hand(got["link"], body, len(body) + 50))
        self.nothing({"say": ""})

    def test_one_that_stops_half_way_leaves_nothing_and_can_be_sent_again(self):
        got = self.page()
        s, _ = self.half(got["link"])
        self.dead(self.send(got["link"]), "a second one at the same time")
        s.close()
        self.nothing({"say": ""})
        self.wait_for(lambda: self.http.get(got["link"]).status_code == 200, "the link is lost")
        self.assertEqual(200, self.send(got["link"]).status_code)

    def test_a_mac_that_is_busy_does_not_spend_the_link(self):
        got, files = self.page(), sys.modules["garrick_remote_tools.files"]
        with unittest.mock.patch.object(files, "PATIENCE", 0.05), unittest.mock.patch.object(files, "AT_ONCE", threading.BoundedSemaphore(1)):
            with files.AT_ONCE:
                for _ in range(7):
                    r = self.send(got["link"])
                    self.assertEqual(503, r.status_code)
                    self.assertIn("The page still works", r.text)
                    self.assertIn("Your file", r.text)
        self.assertEqual("waiting", self.call(self.srv, "status", {"operation_id": got["operation_id"]}, self.h)["state"])
        self.assertEqual([], self.standing())
        self.assertIn("The file was saved", self.send(got["link"]).text)

    def test_a_fault_after_the_link_is_spent_ends_the_record(self):
        files_in = sys.modules["garrick_remote_tools.files_in"]
        for of, fault, say in (("a fault", RuntimeError("x"), "could not be written"), ("a full disk", OSError(28, "x"), "The disk is full")):
            with self.subTest(of):
                got = self.page()
                with unittest.mock.patch.object(files_in, "started", unittest.mock.Mock(side_effect=fault)):
                    r = self.send(got["link"])
                self.assertEqual(400, r.status_code)
                self.assertIn(say, r.text)
                out = self.receipt(got)
                self.assertEqual("refused", out["state"])
                self.nothing(out, say)

    def test_a_part_with_very_many_headers(self):
        url = self.page()["link"]
        head = b"--B\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.txt\"\r\n%s\r\nwords\r\n--B--\r\n"
        self.assertIn(" 400 ", self.by_hand(url, head % b"".join(b"X-%d: %s\r\n" % (n, b"a" * 900) for n in range(40))))
        self.assertIn(" 400 ", self.by_hand(url, head % (b"X: a\r\n" * 17)))
        self.assertIn(" 200 ", self.by_hand(url, head % (b"X: a\r\n" * 15)))

    def test_two_at_once_are_one_file(self):
        got, codes = self.page(), []
        ts = [threading.Thread(target=lambda: codes.append(httpx2.post(got["link"], files={"file": ("a.txt", b"x" * 2000000)}, timeout=60).status_code)) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual([200, 404, 404, 404], sorted(codes))
        self.assertEqual(1, len(list(self.thread.glob("a*.txt"))))

    def test_what_the_owner_turns_off_while_it_comes_counts(self):
        s, left = self.half(self.page()["link"])
        mod("switches").put(self.gid, "files", False)
        s.sendall(left)
        self.assertIn(" 404 ", self.first(self.rest(s)))
        self.nothing({"say": ""})

    def test_a_page_that_ended_is_told_to_the_chat(self):
        got = self.page()
        self.now.now += 601
        self.wait_for(lambda: "ended" in self.receipt(got)["say"], "the chat hears nothing")

    def test_what_a_crash_left_goes_at_the_start(self):
        m = sys.modules["garrick_remote_tools.files_in"]
        got = self.page()
        m.standing(got["operation_id"]).write_bytes(b"half a file")
        m.standing("f" * 16).write_bytes(b"of nobody")
        m.clear_left_over()
        self.assertEqual([], self.standing())
        self.assertIn("ended", self.receipt(got)["say"])

    def test_it_is_a_private_file(self):
        self.half(self.page()["link"])
        for path in self.standing():
            self.assertEqual(0, os.stat(path).st_mode & 0o077, path)


class InABrowser(Pages):
    """The two pages under their own strict policy, in the headless shell of tools/render.py. It skips where there is none, as test_browser does."""

    def setUp(self):
        super().setUp()
        import test_browser as shell
        tool = shell.render_tool()
        try:
            exe = tool.find_browser()
        except tool.NoBrowser as e:
            self.skipTest("no headless shell: %s" % str(e).splitlines()[0])
        self.browser = shell.Browser(tool, exe)
        self.addCleanup(self.browser.close)

    def says(self, words):
        self.wait_for(lambda: words in (self.browser.run("document.body ? document.body.innerText : ''") or ""), "the page never says: " + words, 60)

    def test_a_person_sends_a_file(self):
        b, got, mine = self.browser, self.page(), Path(self._tmp.name) / "From the phone.xlsx"
        mine.write_bytes(self.book)
        b.go(got["link"])
        root = b.cdp.call("DOM.getDocument", {}, b.session)["root"]["nodeId"]
        box = b.cdp.call("DOM.querySelector", {"nodeId": root, "selector": "input[type=file]"}, b.session)["nodeId"]
        b.cdp.call("DOM.setFileInputFiles", {"files": [str(mine)], "nodeId": box}, b.session)
        b.run("document.querySelector('button').click();1")
        self.says("The file was saved")
        self.assertEqual(self.book, (self.thread / "From the phone.xlsx").read_bytes())

    def test_a_person_gets_a_file(self):
        b, got = self.browser, self.out()
        folder = Path(self._tmp.name) / "downloads"
        folder.mkdir()
        b.cdp.call("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(folder)})
        b.go(got["link"])
        self.says("A file for you")
        b.run("document.querySelector('button').click();1")
        self.wait_for(lambda: any(p.suffix == ".xlsx" and p.read_bytes() == self.book for p in folder.iterdir()), "nothing was downloaded", 60)


class WhatAConnectionSees(Pages):
    def tools(self, reader=False, on=True, writes=True):
        before, names = set(self.store.peek()["grants"]), set()

        async def go():
            client, _ = sdk_client(self.served, self.root, mod("settings_actions"), Memory(), writes=writes, reader=reader)
            async with client:
                gid = next(g for g in self.store.peek()["grants"] if g not in before)
                if on:
                    self.assertTrue(mod("switches").put(gid, "files", True))
                names.update(t.name for t in (await client.list_tools()).tools)
        asyncio.run(go())
        self.assertIn("list_files", names)
        return names & {"save_file", "upload_link", "file_link"}

    def test_the_tools_are_listed_only_where_files_are_on(self):
        self.assertEqual(set(), self.tools(on=False))
        self.assertEqual({"save_file", "upload_link", "file_link"}, self.tools())

    def test_one_that_only_reads_gets_only_what_gives_a_file(self):
        self.assertEqual({"file_link"}, self.tools(reader=True, writes=False))
        self.assertEqual({"file_link"}, self.tools(writes=False))                  # let in to read, with no kind of its own: it can write nothing either

    def test_the_list_and_the_read_say_that_a_file_can_be_had_only_where_files_are_on(self):
        fid = self.id_of(QUOTE)
        self.assertIn("file_link", self.list()["text"])
        self.assertIn("file_link", self.open(fid)["text"])
        mod("switches").put(self.gid, "files", False)
        self.assertNotIn("file_link", self.list()["text"])
        self.assertNotIn("file_link", self.open(fid)["text"])


if __name__ == "__main__":
    unittest.main()
