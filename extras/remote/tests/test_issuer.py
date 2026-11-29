"""The sign-in names its issuer (#730, RFC 9207): the redirect after the consent page and every error sent to the client's redirect address
carry `iss`, equal to the metadata's `issuer` character for character, and the metadata says the service sends it.

    <runtime python> -m unittest test_issuer        (from extras/remote/tests)

The service runs on 127.0.0.1 with the fixture workspace. The last tests drive the SDK's own OAuth client (`mcp.client.auth`), which checks
the issuer itself when the metadata says it is sent.
"""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import mod  # noqa: E402
from service_fixture import Memory, Raw, ServiceCase, sdk_client  # noqa: E402

META = "/.well-known/oauth-authorization-server"


def query(location):
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


class Stub:
    @staticmethod
    def register(server, session_for):
        @server.tool(name="stub-who", description="Say which grant is calling.")
        def who() -> dict:
            return {"grant": session_for(None).grant_id}


class Case(ServiceCase):
    def setUp(self):
        super().setUp()
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))
        self.served = self.serve(Stub)
        self.served.__enter__()
        self.addCleanup(lambda: self.served.__exit__(None, None, None))
        self.raw = Raw(self.served, self)

    def issuer(self):
        return self.raw.http.get(META).json()["issuer"]


class TheMetadata(Case):
    def test_it_says_the_service_sends_the_issuer(self):
        self.assertIs(True, self.raw.http.get(META).json()["authorization_response_iss_parameter_supported"])

    def test_the_issuer_is_the_one_the_service_signs_for(self):
        self.assertEqual(self.served.url + "/", self.issuer())
        self.assertEqual(self.issuer(), self.served.built.provider.iss)


class TheRedirectAfterConsent(Case):
    def test_it_carries_the_code_the_state_and_the_issuer(self):
        self.raw.register()
        done = self.raw.consent(self.raw.authorize())
        self.assertEqual(302, done.status_code)
        got = query(done.headers["location"])
        self.assertEqual({"code", "state", "iss"}, set(got))
        self.assertEqual("st1", got["state"])
        self.assertEqual(self.issuer(), got["iss"])                      # character for character, trailing slash and all

    def test_a_redirect_with_a_query_of_its_own_keeps_it_and_adds_the_issuer_once(self):
        self.raw.redirect = "http://127.0.0.1:19999/callback?app=1"
        self.raw.register()
        done = self.raw.consent(self.raw.authorize())
        got = query(done.headers["location"])
        self.assertEqual("1", got["app"])
        self.assertEqual(self.issuer(), got["iss"])
        self.assertEqual(1, done.headers["location"].count("iss="))

    def test_a_registered_redirect_that_holds_an_iss_of_its_own_gets_the_servers_and_only_that(self):    # X4
        self.raw.redirect = "http://127.0.0.1:19997/callback?iss=https%3A%2F%2Fother.example"
        self.raw.register()
        done = self.raw.consent(self.raw.authorize())
        where = done.headers["location"]
        self.assertEqual(1, where.count("iss="), where)
        self.assertEqual(self.issuer(), query(where)["iss"])
        self.assertNotIn("other.example", where)

    def test_a_change_of_address_changes_the_metadata_and_the_answers_together(self):
        first = self.issuer()
        second = self.serve()
        with second:
            raw = Raw(second, self)
            raw.register()
            got = query(raw.consent(raw.authorize()).headers["location"])
            self.assertEqual(raw.http.get(META).json()["issuer"], got["iss"])
            self.assertNotEqual(first, got["iss"])


class TwoConnectionsNeverReadAlike(Case):
    """X5: a name a live grant holds already, in the form a mark carries, gets a number."""

    def names(self):
        return sorted(g["name"] for g in self.store.listing())

    def test_a_second_and_third_sign_in_with_one_name_are_numbered(self):
        self.raw.sign_in()
        for port in (19996, 19995):
            Raw(self.served, self, redirect="http://127.0.0.1:%d/callback" % port).sign_in()
        self.assertEqual(["Test phone", "Test phone 2", "Test phone 3"], self.names())

    def test_a_name_that_only_differs_in_case_or_after_thirty_characters_is_numbered_too(self):
        long = "A very long name for a phone, one"
        raw = Raw(self.served, self)
        raw.register(client_name=long)
        raw.consent(raw.authorize())
        again = Raw(self.served, self, redirect="http://127.0.0.1:19996/callback")
        again.register(client_name=long.upper()[:30] + " other end")
        again.consent(again.authorize())
        got = self.names()
        self.assertEqual(2, len(got))
        self.assertNotEqual(got[0][:30].casefold(), got[1][:30].casefold())
        self.assertTrue(got[1].endswith(" 2") or got[0].endswith(" 2"), got)

    def test_a_name_that_is_cut_at_thirty_characters_and_ends_on_a_space_reads_like_the_shorter_one(self):    # N3
        provider = mod("provider")
        self.assertEqual(provider.mark_form("x" * 29 + " more"), provider.mark_form("x" * 29))
        self.assertEqual("Test phone", provider.free_name("Test phone", []))
        self.assertEqual("x" * 25 + " 2", provider.free_name("x" * 29 + " more", ["x" * 29]))

    def test_a_revoked_grants_name_is_free_again(self):
        self.raw.sign_in()
        self.store.revoke(self.store.listing()[0]["id"])
        Raw(self.served, self, redirect="http://127.0.0.1:19996/callback").sign_in()
        self.assertEqual(["Test phone"], self.names())


class AnErrorAtTheClientsRedirect(Case):
    def test_a_scope_the_client_may_not_have_comes_back_with_the_issuer(self):
        self.raw.register()
        r = self.raw.authorize(scope="read admin")
        self.assertEqual(302, r.status_code)
        got = query(r.headers["location"])
        self.assertEqual("invalid_scope", got["error"])
        self.assertEqual("st1", got["state"])
        self.assertEqual(self.issuer(), got["iss"])

    def test_an_address_that_is_not_this_servers_comes_back_with_the_issuer(self):
        self.raw.register()
        r = self.raw.authorize(resource="https://other.example/mcp")
        got = query(r.headers["location"])
        self.assertEqual("invalid_target", got["error"])
        self.assertEqual(self.issuer(), got["iss"])

    def test_the_sign_in_redirect_to_the_consent_page_is_not_given_one(self):
        self.raw.register()
        r = self.raw.authorize()
        self.assertTrue(urlsplit(r.headers["location"]).path.endswith("/consent"))
        self.assertNotIn("iss", query(r.headers["location"]))

    def test_an_error_that_goes_to_no_redirect_address_names_no_issuer(self):
        r = self.raw.http.get("/authorize", params={"response_type": "code", "client_id": "nobody"})
        self.assertEqual(400, r.status_code)
        self.assertNotIn("iss", r.headers.get("location", ""))
        self.raw.register()
        r = self.raw.authorize(redirect="http://127.0.0.1:19999/elsewhere")
        self.assertEqual(400, r.status_code)                             # a redirect address that is not the client's is never redirected to
        self.assertNotIn("location", r.headers)


class TheSdksOwnClient(Case):
    def sign_in(self, mode):
        act = mod("settings_actions")
        storage = Memory()
        client, result = sdk_client(self.served, self.ws, act, storage, writes=False, mode=mode)

        async def go():
            async with client:
                return {t.name for t in (await client.list_tools()).tools}, await client.call_tool("stub-who", {})

        names, called = asyncio.run(go())
        return storage, result, names, called

    def check(self, mode):
        storage, result, names, called = self.sign_in(mode)
        self.assertIsNotNone(storage.tokens)
        self.assertEqual({"stub-who"}, names)
        self.assertFalse(getattr(called, "is_error", False))
        self.assertEqual(self.store.listing()[0]["id"], json.loads(called.content[0].text)["grant"])
        self.assertEqual(self.issuer(), query(result["location"])["iss"])    # what the redirect carried, and the client then checked

    def test_it_signs_in_and_calls_a_tool_with_the_issuer_in_the_redirect_on_the_handshake_revisions(self):
        self.check("legacy")

    def test_it_signs_in_and_calls_a_tool_with_the_issuer_in_the_redirect_on_2026_07_28(self):
        self.check("2026-07-28")


if __name__ == "__main__":
    unittest.main()
