"""The consent page's origin check against an issuer that is a name (#825): the loopback exception is not what lets a post through.

    <runtime python> -m unittest test_consent_origin

Every service test runs on 127.0.0.1, where any loopback origin passes whatever the issuer is. Here the issuer is `https://maple.example.test`,
as it is on a relay or a typed address, and the handler is called with the origin a browser would send.
"""
from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import mod  # noqa: E402

ISSUER = "https://maple.example.test"


class Store:
    def get_pending(self, pid, now=None):
        return None                                    # a post that passes the origin check ends at "this link has run out" (400)


class Request:
    def __init__(self, origin):
        self.headers = {} if origin is None else {"origin": origin}

    async def form(self):
        return {"p": "x", "code": "123456", "read": "1"}


class Origin(unittest.TestCase):
    def post(self, origin, issuer=ISSUER):
        logged = []
        _, answer = mod("consent").routes(None, Store(), lambda: 0.0, issuer, logged.append)
        return asyncio.run(answer(Request(origin))).status_code, logged

    def test_the_issuers_own_origin_passes_even_with_a_slash_or_a_slashed_issuer(self):
        self.assertEqual(self.post(ISSUER)[0], 400)
        self.assertEqual(self.post(ISSUER + "/")[0], 400)
        self.assertEqual(self.post(ISSUER, ISSUER + "/")[0], 400)

    def test_null_another_port_another_name_and_another_scheme_are_refused_with_a_reason(self):
        for bad, reason in (("null", "origin-null"), (ISSUER + ":8443", "origin-foreign"), ("https://other.example.test", "origin-foreign"),
                            ("http://maple.example.test", "origin-foreign"), ("https://maple.example.test.evil.test", "origin-foreign")):
            with self.subTest(origin=bad):
                status, logged = self.post(bad)
                self.assertEqual(status, 403)
                self.assertEqual(logged, [reason])


if __name__ == "__main__":
    unittest.main()
