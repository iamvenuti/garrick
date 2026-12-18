"""A sign-in whose consent post is refused leaves the waiting list (#827, the rest).

    <runtime python> -m unittest test_consent_leaves

A post refused for its origin, or locked by the flood ceiling, closes the request it names: Settings no longer lists it, and its code (if one was
made) is gone. A wrong code keeps the request waiting, until the fifth try, so the code can be typed again. Each refusal is posted to the real
handler on a real store in a fake state folder; the answer and the waiting list are both read.
"""
from __future__ import annotations

import asyncio
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import RemoteCase, mod  # noqa: E402

ISSUER = "https://maple.example.test"


class Request:
    def __init__(self, pid, code="123456", origin=None):
        self.headers = {} if origin is None else {"origin": origin}
        self._form = {"p": pid, "code": code, "read": "1"}

    async def form(self):
        return self._form


class Broken(Request):
    async def form(self):
        raise ValueError("a body that does not read")


class Leaves(RemoteCase):
    def setUp(self):
        super().setUp()
        self.logged = []
        self.show, self.answer = mod("consent").routes(None, self.store, time.time, ISSUER, self.logged.append)

    def start(self, name="Acme phone"):
        return self.store.put_pending({"name": name})

    def post(self, request):
        self.reply = asyncio.run(self.answer(request))
        return self.reply.status_code

    def waiting(self):
        return [r["name"] for r in self.store.waiting_requests()]

    def flood(self):
        with self.store.txn(time.time()) as db:
            db["consent"]["locked_until"] = time.time() + 900

    def test_a_post_refused_for_its_origin_closes_its_request(self):
        for origin, reason in (("null", "origin-null"), ("https://other.example.test", "origin-foreign"), (ISSUER + ":8443", "origin-foreign")):
            with self.subTest(origin=origin):
                self.logged.clear()
                pid = self.start("Birch tablet")
                self.assertIn("Birch tablet", self.waiting())
                self.assertEqual(403, self.post(Request(pid, origin=origin)))
                self.assertEqual([reason], self.logged)
                self.assertNotIn("Birch tablet", self.waiting())
                self.assertIsNone(self.store.get_pending(pid))

    def test_a_post_that_is_locked_closes_its_request(self):
        pid = self.start()
        self.flood()
        self.assertEqual(429, self.post(Request(pid)))
        self.assertEqual(["locked"], self.logged)
        self.assertEqual([], self.waiting())
        self.assertIsNone(self.store.get_pending(pid))
        said = bytes(self.reply.body).decode("utf-8")
        self.assertIn("This sign-in is closed", said)                                # L1: the page says what happened to the request, not that it can be tried again
        self.assertIn("Start again from your assistant", said)
        self.assertNotIn("Try again later", said)
        self.assertNotIn("takes a code again", said)
        self.assertNotIn("wrong codes", said)                                        # N2: no code need have been typed on this request, so the page names no cause

    def test_a_refusal_closes_only_the_request_it_names_and_the_code_made_for_it(self):
        mine, other = self.start("Acme phone"), self.start("Birch tablet")
        rid = self.store.get_pending(mine)["rid"]
        self.assertIsNotNone(self.store.make_pairing_code(request=rid))
        self.assertEqual(403, self.post(Request(mine, origin="null")))
        self.assertEqual(["Birch tablet"], self.waiting())
        self.assertIsNotNone(self.store.get_pending(other))
        self.assertEqual({}, self.store.peek()["pairing"])                          # the code made for the closed request goes with it

    def test_a_flood_with_a_code_made_for_the_request_is_not_locked_and_keeps_it(self):
        pid = self.start()
        self.assertIsNotNone(self.store.make_pairing_code(request=self.store.get_pending(pid)["rid"]))
        self.flood()
        self.assertEqual(400, self.post(Request(pid, code="000000")))               # a wrong code: the form again, and the request waits
        self.assertEqual(["Acme phone"], self.waiting())

    def test_a_wrong_code_keeps_the_request_waiting_until_the_fifth_try(self):
        pid = self.start()
        self.assertIsNotNone(self.store.make_pairing_code(request=self.store.get_pending(pid)["rid"]))
        for n in range(1, 5):
            self.assertEqual(400, self.post(Request(pid, code="%06d" % n)), n)       # the form, to type the code again
            self.assertEqual(["Acme phone"], self.waiting(), n)
        self.assertEqual(429, self.post(Request(pid, code="000005")))                 # the fifth closes it
        self.assertEqual([], self.waiting())
        self.assertEqual(["wrong-code"] * 4 + ["closed"], self.logged)

    def test_a_post_that_names_no_waiting_request_closes_nothing(self):
        keep = self.start("Acme phone")
        for request in (Request("no-such-request", origin="null"), Request("", origin="null"), Request("no-such-request"), Broken(keep, origin="null")):
            self.post(request)
        self.assertEqual(["Acme phone"], self.waiting())
        self.assertIsNotNone(self.store.get_pending(keep))

    def test_a_post_that_passes_every_check_still_finishes(self):
        class Provider:
            def finish(self, pid, classes, kind, label):
                return "https://assistant.example.test/callback"
        show, answer = mod("consent").routes(Provider(), self.store, time.time, ISSUER, self.logged.append)
        pid = self.start()
        rid = self.store.get_pending(pid)["rid"]
        code, _ = self.store.make_pairing_code(request=rid)
        self.assertEqual(302, asyncio.run(answer(Request(pid, code=code, origin=ISSUER))).status_code)
        self.assertEqual([], self.logged)


if __name__ == "__main__":
    unittest.main()
