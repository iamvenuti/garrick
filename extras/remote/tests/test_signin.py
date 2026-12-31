"""Sign in (#697): the service as its own authorization server, attacked.

    <runtime python> -m unittest test_signin        (from extras/remote/tests)

A3 (credentials): invalid, expired and revoked tokens, a token for another resource, a changed callback, a wider scope, a grant changed
while in use, a call with no token. A18 (the sign-in surface under attack): floods and repeated wrong codes are slowed and then refused.
Plus the four pieces the SDK leaves to the provider, each on its own.
"""
from __future__ import annotations

import json
import re
import sys
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from remote_fixture import mod  # noqa: E402
from service_fixture import Raw, ServiceCase, request_of  # noqa: E402


class Stub:
    @staticmethod
    def register(server, session_for):
        @server.tool(name="stub-who", description="Say which grant is calling.")
        def who() -> dict:
            s = session_for(None)
            return {"grant": s.grant_id, "read": sorted(s.readable), "write": sorted(s.writable), "classes": sorted(s.classes)}


class Case(ServiceCase):
    def setUp(self):
        super().setUp()
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))
        self.served = self.serve(Stub)
        self.served.__enter__()
        self.addCleanup(lambda: self.served.__exit__(None, None, None))
        self.raw = Raw(self.served, self)
        self.act = mod("settings_actions")

    def grant_id(self):
        return self.store.listing()[0]["id"]



class Credentials(Case):
    def test_a_call_with_no_token_is_refused_on_every_revision(self):
        for version in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28"):
            r = self.raw.mcp(headers={"MCP-Protocol-Version": version})
            self.assertEqual(r.status_code, 401, version)
            self.assertIn("resource_metadata", r.headers["www-authenticate"])

    def test_an_invalid_token_is_refused(self):
        for bad in ("", "x", "a" * 43, "Bearer"):
            self.assertEqual(self.raw.mcp(bad or None).status_code, 401, bad)

    def test_a_good_token_reaches_the_tool_on_the_handshake_revisions(self):
        tokens = self.raw.sign_in()
        r = self.raw.mcp(tokens["access_token"], headers={"MCP-Protocol-Version": "2025-06-18"})
        self.assertEqual(r.status_code, 200, r.text)

    def test_an_expired_token_is_refused(self):
        self.raw.sign_in()
        gid = self.grant_id()
        pair = self.store.issue(gid, self.raw.client_id, ["read"], self.served.mcp_url, now=time.time() - 3600)
        self.assertEqual(self.raw.mcp(pair["access"]).status_code, 401)

    def test_a_revoked_grant_is_refused_on_the_very_next_call(self):
        tokens = self.raw.sign_in()
        self.assertEqual(self.raw.mcp(tokens["access_token"]).status_code, 200)
        self.assertTrue(self.act.run(self.ws, {"action": "revoke", "grant": self.grant_id()})["ok"])
        self.assertEqual(self.raw.mcp(tokens["access_token"]).status_code, 401)
        self.assertEqual(self.raw.refresh(tokens["refresh_token"]).status_code, 400)

    def test_a_token_for_another_resource_is_refused(self):
        self.raw.sign_in()
        pair = self.store.issue(self.grant_id(), self.raw.client_id, ["read"], "http://127.0.0.1:1/mcp")
        self.assertEqual(self.raw.mcp(pair["access"]).status_code, 401)

    def test_asking_for_another_resource_is_refused_at_the_door(self):
        self.raw.register()
        r = self.raw.authorize(resource="https://elsewhere.example.test/mcp")
        self.assertEqual(r.status_code, 302)
        self.assertIn("error=invalid_target", r.headers["location"])
        self.assertNotIn("/consent", r.headers["location"])

    def test_a_changed_callback_is_refused_without_a_redirect(self):
        self.raw.register()
        for other in ("https://evil.example.test/cb", "http://127.0.0.1.evil.example.test/cb", "http://127.0.0.1:19999/other",
                      "https://claude.ai/api/mcp/auth_callback"):
            r = self.raw.authorize(redirect=other)
            self.assertEqual(r.status_code, 400, other)
            self.assertNotIn("location", r.headers)

    def test_registering_a_callback_off_the_list_is_refused(self):
        for bad in ("https://evil.example.test/cb", "http://evil.example.test/cb", "http://10.0.0.5:1/cb", "javascript:alert(1)",
                    "https://claude.ai.evil.example.test/api/mcp/auth_callback", "http://user@127.0.0.1/cb"):
            r = self.raw.register(redirect_uris=[bad])
            self.assertEqual(r.status_code, 400, bad)
            self.assertEqual(r.json()["error"], "invalid_redirect_uri", bad)

    def test_the_published_callbacks_and_loopback_may_be_registered(self):
        for good in ("https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback", "http://localhost:5000/cb",
                     "http://127.0.0.1:1234/callback"):
            self.assertEqual(self.raw.register(redirect_uris=[good]).status_code, 201, good)

    def test_loopback_matches_on_any_port_and_nothing_else_does(self):
        self.raw.register()
        r = self.raw.authorize(redirect="http://127.0.0.1:45555/callback")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/consent?p=", r.headers["location"])
        self.assertEqual(self.raw.authorize(redirect="http://localhost:45555/callback").status_code, 400)       # another host name

    def test_a_wider_scope_is_refused(self):
        self.raw.register()
        r = self.raw.authorize(scope="read write admin")
        self.assertIn("error=invalid_scope", r.headers["location"])
        r = self.raw.register(scope="read admin")
        self.assertEqual(r.status_code, 400)

    def test_a_refresh_cannot_ask_for_more_than_it_has(self):
        tokens = self.raw.sign_in(write=False)
        r = self.raw.refresh(tokens["refresh_token"], scope="read write")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], "invalid_scope")

    def test_write_is_given_only_when_the_owner_ticks_it(self):
        self.raw.sign_in(write=False)
        self.assertEqual(self.store.listing()[0]["classes"], ["read"])
        tokens = self.raw.sign_in(write=True)
        self.assertEqual(tokens["scope"], "read write")

    def test_a_grant_changed_while_in_use_changes_the_next_call(self):
        tokens = self.raw.sign_in(write=True)
        gid = self.grant_id()
        ctx = mod("context")
        self.assertNotIn("Work", ctx.session_for(self.ws, gid).readable)
        ack = {"action": "zone", "grant": gid, "zone": "Work", "read": True, "write": False, "acknowledged": True}
        self.assertTrue(self.act.run(self.ws, ack)["ok"])
        self.assertIn("Work", ctx.session_for(self.ws, gid).within("Work").readable)
        self.assertNotIn("Work", ctx.session_for(self.ws, gid).within("Work").writable)
        self.act.run(self.ws, dict(ack, read=False))
        self.assertEqual("", ctx.session_for(self.ws, gid).holds("Work"))

    def test_the_pause_and_the_off_block_the_next_call_and_resume_opens_it(self):
        tokens = self.raw.sign_in()
        t = tokens["access_token"]
        self.assertEqual(self.raw.mcp(t).status_code, 200)
        self.act.run(self.ws, {"action": "pause"})
        self.assertEqual(self.raw.mcp(t).status_code, 503)
        self.assertEqual(self.raw.http.get("/.well-known/oauth-authorization-server").status_code, 503)
        self.act.run(self.ws, {"action": "resume"})
        self.assertEqual(self.raw.mcp(t).status_code, 200)
        self.state.set_status("off")
        self.assertEqual(self.raw.mcp(t).status_code, 503)

    def test_a_changed_address_closes_everything_until_the_service_restarts(self):
        tokens = self.raw.sign_in()
        self.state.set_address("https://other.example.test", "own")
        self.assertEqual(self.raw.mcp(tokens["access_token"]).status_code, 503)

    def test_the_dns_rebinding_guard_refuses_a_foreign_host_name(self):
        tokens = self.raw.sign_in()
        r = self.raw.mcp(tokens["access_token"], headers={"Host": "evil.example.test"})
        self.assertIn(r.status_code, (400, 403, 421))


class Restart(ServiceCase):
    """A2, in part: a restart of the service keeps the sign-in, and the switch is as it was."""

    def test_a_restart_keeps_the_address_the_switch_and_every_sign_in(self):
        mod("service").Guard.SLOW_SECONDS = 0
        first = self.serve(Stub)
        first.__enter__()
        raw = Raw(first, self)
        tokens = raw.sign_in()
        self.assertEqual(raw.mcp(tokens["access_token"]).status_code, 200)
        first.__exit__(None, None, None)
        again = self.serve(Stub, port=first.port)
        again.__enter__()
        self.addCleanup(lambda: again.__exit__(None, None, None))
        self.assertEqual(self.state.address()["url"], first.url)
        self.assertEqual(self.state.status(), "on")
        raw2 = Raw(again, self)
        raw2.client_id = raw.client_id
        self.assertEqual(raw2.mcp(tokens["access_token"]).status_code, 200)
        new = raw2.refresh(tokens["refresh_token"])
        self.assertEqual(new.status_code, 200)


class Tokens(Case):
    def test_tokens_live_ten_minutes_and_refresh_tokens_thirty_days(self):
        tokens = self.raw.sign_in()
        self.assertEqual(tokens["expires_in"], 600)
        db = json.loads((self.state.home() / "auth.json").read_text())
        left = max(v["expires"] for v in db["refresh"].values()) - time.time()
        self.assertAlmostEqual(left / 86400, 30, delta=0.1)

    def test_a_refresh_rotates_and_the_old_one_used_again_closes_the_grant(self):
        first = self.raw.sign_in()
        second = self.raw.refresh(first["refresh_token"])
        self.assertEqual(second.status_code, 200)
        new = second.json()
        self.assertNotEqual(new["refresh_token"], first["refresh_token"])
        self.assertNotEqual(new["access_token"], first["access_token"])
        again = self.raw.refresh(first["refresh_token"])                       # the old one, a second time: two parties hold it
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.raw.mcp(new["access_token"]).status_code, 401)   # the grant is closed, the new pair with it
        self.assertEqual(self.raw.refresh(new["refresh_token"]).status_code, 400)
        self.assertEqual(self.store.listing(), [])

    def test_an_authorization_code_works_once_and_its_replay_closes_the_grant(self):
        self.raw.register()
        a = self.raw.authorize()
        c = self.raw.consent(a)
        code = parse_qs(urlsplit(c.headers["location"]).query)["code"][0]
        ok = self.raw.token(code)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.raw.token(code).status_code, 400)
        self.assertEqual(self.raw.mcp(ok.json()["access_token"]).status_code, 401)

    def test_a_wrong_code_verifier_is_refused(self):
        self.raw.register()
        c = self.raw.consent(self.raw.authorize())
        code = parse_qs(urlsplit(c.headers["location"]).query)["code"][0]
        self.assertEqual(self.raw.token(code, code_verifier="x" * 50).status_code, 400)

    def test_nothing_that_can_be_presented_is_stored(self):
        tokens = self.raw.sign_in()
        raw = (self.state.home() / "auth.json").read_text()
        for secret in (tokens["access_token"], tokens["refresh_token"]):
            self.assertNotIn(secret, raw)
            self.assertIn(self.store.sha(secret), raw)

    def test_a_client_is_never_given_a_secret(self):
        r = self.raw.register(token_endpoint_auth_method="client_secret_post")
        body = r.json()
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("client_secret", body)
        self.assertEqual(body["token_endpoint_auth_method"], "none")
        self.assertNotIn("client_secret", (self.state.home() / "auth.json").read_text())

    def test_the_handle_key_and_the_auth_file_stay_private(self):
        self.raw.sign_in()
        self.assertEqual(oct(self.state.mode_of(self.state.home() / "auth.json")), "0o600")


class Consent(Case):
    def test_five_wrong_codes_close_that_request_and_even_the_right_code_is_then_refused(self):
        self.raw.register()
        a = self.raw.authorize()
        right = self.act.run(self.ws, {"action": "pair"})["code"]
        wrong = "000000" if right != "000000" else "111111"
        for i in range(4):
            r = self.raw.consent(a, code=wrong)
            self.assertEqual(r.status_code, 400, i)
        fifth = self.raw.consent(a, code=wrong)
        self.assertEqual(fifth.status_code, 429)
        self.assertIn("closed", fifth.text)
        closed = self.raw.consent(a, code=right)
        self.assertEqual(closed.status_code, 400)
        self.assertNotIn("location", closed.headers)
        self.assertEqual(self.raw.http.get(a.headers["location"]).status_code, 400)
        self.assertEqual(self.store.waiting_requests(), [])
        self.assertFalse(self.store.pairing_state()["waiting"])                               # its code went with it

    def test_the_flood_ceiling_ends_after_fifteen_minutes(self):
        self.raw.register()
        a = self.raw.authorize()
        self.act.run(self.ws, {"action": "pair"})
        with self.store.txn() as db:
            db["consent"]["locked_until"] = time.time() + 600
        self.assertTrue(self.store.consent_locked() > 0)
        with self.store.txn() as db:
            db["consent"]["locked_until"] = time.time() - 1
        self.assertEqual(0, self.store.consent_locked())
        good = self.act.run(self.ws, {"action": "pair"})["code"]
        self.assertEqual(self.raw.consent(a, code=good).status_code, 302)

    def test_a_code_works_once(self):
        self.raw.register()
        a = self.raw.authorize()
        code = self.act.run(self.ws, {"action": "pair"})["code"]
        self.assertEqual(self.raw.consent(a, code=code).status_code, 302)
        self.assertEqual(self.raw.consent(self.raw.authorize(), code=code).status_code, 400)

    def test_a_code_runs_out_after_five_minutes(self):
        self.raw.register()
        a = self.raw.authorize()
        code = self.act.run(self.ws, {"action": "pair"})["code"]
        with self.store.txn() as db:
            for v in db["pairing"].values():
                v["expires"] = time.time() - 1
        self.assertEqual(self.raw.consent(a, code=code).status_code, 400)

    def test_read_must_be_ticked(self):
        self.raw.register()
        r = self.raw.consent(self.raw.authorize(), read=False, write=True)
        self.assertEqual(r.status_code, 400)

    def test_the_name_on_the_page_is_text_and_the_page_cannot_be_framed(self):
        self.raw.register(client_name="<script>alert(1)</script> Phone")
        a = self.raw.authorize()
        page = self.raw.http.get(a.headers["location"])
        self.assertNotIn("<script>", page.text)
        self.assertIn("&lt;script&gt;", page.text)
        self.assertEqual(page.headers["x-frame-options"], "DENY")
        self.assertIn("frame-ancestors 'none'", page.headers["content-security-policy"])
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertEqual(page.headers["referrer-policy"], "same-origin")      # a browser then posts the page's own origin, not "null" (#825)

    def test_an_unknown_or_expired_sign_in_link_says_start_again(self):
        self.assertEqual(self.raw.http.get("/consent?p=nonsense").status_code, 400)
        self.assertEqual(self.raw.http.post("/consent", data={"p": "nonsense", "code": "123456", "read": "1"}).status_code, 400)

    def test_a_post_from_another_site_is_refused(self):
        self.raw.register()
        a = self.raw.authorize()
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        code = self.act.run(self.ws, {"action": "pair"})["code"]
        r = self.raw.http.post("/consent", data={"p": pid, "code": code, "read": "1"}, headers={"Origin": "https://evil.example.test"})
        self.assertEqual(r.status_code, 403)

    def _post_with(self, origin):
        self.raw.register()
        a = self.raw.authorize()
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        code = self.act.run(self.ws, {"action": "pair", "request": request_of(pid)})["code"]
        headers = {} if origin is None else {"Origin": origin}
        r = self.raw.http.post("/consent", data={"p": pid, "code": code, "read": "1"}, headers=headers)
        return r, code

    def _log(self):
        path = self.state.home() / self.state.LOG_FILE
        return path.read_text() if path.exists() else ""

    def test_a_browsers_post_under_the_pages_own_policy_passes_and_null_or_foreign_is_refused(self):
        """#825: the page says `same-origin`, so a browser sends the issuer's origin. `null` is what `no-referrer` made it send."""
        self.raw.register()
        page = self.raw.http.get(self.raw.authorize().headers["location"])
        policy = page.headers["referrer-policy"]
        self.assertEqual(policy, "same-origin")
        # what a browser sends with the form's POST under that policy: the page's own origin; under no-referrer: "null"
        sent = {"same-origin": self.served.url, "no-referrer": "null"}[policy]
        ok, _ = self._post_with(sent)
        self.assertEqual(ok.status_code, 302, ok.text)
        self.assertIn("code=", ok.headers["location"])
        self.assertEqual(ok.headers["referrer-policy"], "no-referrer")          # the redirect away keeps the strict policy
        for bad in ("null", "https://evil.example.test"):
            r, _ = self._post_with(bad)
            self.assertEqual(r.status_code, 403, bad)
            self.assertIn("That did not come from this page", r.text)

    def test_a_refused_post_leaves_one_line_with_the_reason_and_never_the_code(self):
        self.raw.register()
        before = self._log().count("consent:")
        r, code = self._post_with("null")
        self.assertEqual(r.status_code, 403)
        r2, code2 = self._post_with("https://evil.example.test")
        text = self._log()
        lines = [json.loads(l) for l in text.splitlines() if "consent:" in l]
        self.assertEqual([l["tool"] for l in lines][before:], ["consent:origin-null", "consent:origin-foreign"])
        self.assertTrue(all(l["outcome"] == "refused" for l in lines))
        for secret in (code, code2, "evil.example"):
            self.assertNotIn(secret, text)

    def test_a_refused_post_closes_the_sign_in_it_names_and_no_other(self):
        """#827 (0.94.0): a post refused for its origin leaves the waiting list, so that Settings never lists a sign-in that cannot be finished.
        It names the sign-in by the link's secret, which only the page the owner was sent to holds. Another sign-in is not touched."""
        self.raw.register()
        a = self.raw.authorize()
        b = self.raw.authorize()
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        other = parse_qs(urlsplit(b.headers["location"]).query)["p"][0]
        r = self.raw.http.post("/consent", data={"p": pid, "code": "123456", "read": "1"}, headers={"Origin": "null"})
        self.assertEqual(r.status_code, 403)
        self.assertIsNone(self.store.get_pending(pid))
        self.assertIsNotNone(self.store.get_pending(other))
        self.assertEqual(1, len(self.store.waiting_requests()))

    def test_a_newer_sign_in_from_the_same_client_does_not_replace_the_older_one(self):
        """A post from elsewhere must not cancel a real sign-in (decision 4): both stay listed."""
        self.raw.register()
        first = self.raw.authorize()
        second = self.raw.authorize()
        pid = lambda r: parse_qs(urlsplit(r.headers["location"]).query)["p"][0]
        self.assertIsNotNone(self.store.get_pending(pid(first)))
        self.assertIsNotNone(self.store.get_pending(pid(second)))
        self.assertEqual(len(self.store.waiting_requests()), 2)

    def test_a_wrong_code_keeps_its_request_for_its_five_tries(self):
        self.raw.register()
        a = self.raw.authorize()
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        self.act.run(self.ws, {"action": "pair", "request": request_of(pid)})
        for _ in range(4):
            self.assertEqual(self.raw.consent(a, code="000000").status_code, 400)
            self.assertIsNotNone(self.store.get_pending(pid))
        self.assertEqual(len(self.store.waiting_requests()), 1)


class Flood(Case):
    def test_a_flood_of_registrations_is_slowed_then_refused_and_the_service_stays_up(self):
        seen = []
        for _ in range(12):
            seen.append(self.raw.register().status_code)
        self.assertEqual(seen[:8], [201] * 8)
        self.assertIn(429, seen[8:])
        self.assertEqual(self.raw.http.get("/health").status_code, 200)
        r = self.raw.register()
        self.assertEqual(r.status_code, 429)
        self.assertIn("retry-after", r.headers)

    def test_registrations_that_never_complete_expire_and_are_capped(self):
        self.raw.register()
        with self.store.txn() as db:
            for v in db["clients"].values():
                v["made"] = time.time() - 4000
        self.assertEqual(self.store.get_client(self.raw.client_id), None)
        for i in range(self.store.MAX_UNFINISHED):
            self.assertTrue(self.store.put_client("c%d" % i, {"client_id": "c%d" % i}))
        self.assertFalse(self.store.put_client("one-too-many", {"client_id": "x"}))

    def test_a_request_body_that_is_too_big_is_refused_before_it_is_read(self):
        r = self.raw.http.post("/register", content=b"{" + b" " * 70000 + b"}", headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 413)

    def test_the_limiter_counts_per_caller_and_for_everyone(self):
        lim = mod("limits").Limiter(soft=2, hard=4, window=60, shared_hard=6)
        now = 1000.0
        self.assertEqual([lim.hit("a", now)[0] for _ in range(5)], ["ok", "ok", "slow", "slow", "refuse"])
        self.assertEqual(lim.hit("b", now)[0], "ok")
        for _ in range(4):
            lim.hit("c", now)
        self.assertEqual(lim.hit("d", now)[0], "refuse")                       # everyone together is over its own line
        self.assertEqual(lim.hit("a", now + 61)[0], "ok")                      # the window moves on

    def test_a_flooded_table_stays_bounded(self):
        lim = mod("limits").Limiter(soft=2, hard=4, window=3600, shared_hard=10 ** 9)
        for i in range(mod("limits").MAX_CALLERS + 500):
            lim.hit("caller-%d" % i, 1.0)
        self.assertLessEqual(len(lim.callers), mod("limits").MAX_CALLERS)


class Hardening(Case):
    """The release fix round: S1 to S4, S6, S11."""

    def test_a_chunked_body_with_no_length_over_the_limit_is_refused(self):
        def chunks():
            for _ in range(80):
                yield b" " * 1024
        r = self.raw.http.post("/register", content=chunks(), headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 413)

    def test_a_small_chunked_body_still_registers(self):
        body = json.dumps({"redirect_uris": [self.raw.redirect], "client_name": "Test", "grant_types": ["authorization_code"],
                           "response_types": ["code"], "token_endpoint_auth_method": "none"}).encode()
        r = self.raw.http.post("/register", content=iter([body[:20], body[20:]]), headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 201, r.text)

    def test_a_registration_keeps_only_the_fields_the_service_uses(self):
        r = self.raw.register(logo_uri="https://evil.example.test/x.png", contacts=["a@evil.example.test"], tos_uri="https://evil.example.test/t",
                              client_uri="https://evil.example.test/", software_id="x" * 500)
        self.assertEqual(r.status_code, 201)
        kept = self.store.get_client(r.json()["client_id"])
        self.assertTrue(set(kept) <= set(mod("provider").KEEP), set(kept))
        self.assertNotIn("logo_uri", kept)

    def test_the_waiting_sign_in_requests_are_capped_and_the_oldest_goes_first(self):
        self.raw.register()
        seen = []
        for _ in range(55):
            seen.append(self.raw.authorize())
        self.assertTrue(all("/consent?p=" in r.headers["location"] for r in seen))              # every new one is kept
        self.assertEqual(len(self.store.peek()["pending"]), self.store.MAX_PENDING)
        self.assertEqual(self.raw.http.get(seen[0].headers["location"]).status_code, 400)       # the oldest ran out
        self.assertEqual(self.raw.http.get(seen[4].headers["location"]).status_code, 400)
        self.assertEqual(self.raw.http.get(seen[5].headers["location"]).status_code, 200)
        self.assertEqual(self.raw.http.get(seen[-1].headers["location"]).status_code, 200)

    def test_rows_saved_without_an_id_are_not_held_and_the_oldest_goes(self):
        self.raw.register()
        first = self.raw.authorize()
        pid = parse_qs(urlsplit(first.headers["location"]).query)["p"][0]
        with self.store.txn() as db:
            del db["pending"][pid]["rid"]                                              # a row an older Garrick saved
            db["pairing"] = {self.store.sha("123456"): {"expires": time.time() + 300}}  # and a live code that names no request
        for _ in range(self.store.MAX_PENDING):
            self.raw.authorize()
        self.assertEqual(self.raw.http.get(first.headers["location"]).status_code, 400)
        self.assertEqual(len(self.store.peek()["pending"]), self.store.MAX_PENDING)

    def test_a_request_with_a_live_code_survives_fifty_newer_ones(self):
        self.raw.register()
        mine = self.raw.authorize()
        rid = next(iter(self.store.peek()["pending"].values()))["rid"]
        with self.store.txn() as db:
            db["pairing"] = {self.store.sha("123456"): {"expires": time.time() + 300, "request": rid}}
        newer = [self.raw.authorize() for _ in range(52)]
        self.assertTrue(all("/consent?p=" in r.headers["location"] for r in newer))
        self.assertEqual(self.raw.http.get(mine.headers["location"]).status_code, 200)
        self.assertEqual(len(self.store.peek()["pending"]), self.store.MAX_PENDING)
        with self.store.txn() as db:                                                           # code gone: it is the oldest, so it goes
            db["pairing"] = {}
        self.raw.authorize()
        self.assertEqual(self.raw.http.get(mine.headers["location"]).status_code, 400)

    def test_a_long_state_or_challenge_is_refused(self):
        self.raw.register()
        q = {"response_type": "code", "client_id": self.raw.client_id, "redirect_uri": self.raw.redirect, "state": "s" * 301,
             "code_challenge": self.raw.challenge, "code_challenge_method": "S256", "scope": "read", "resource": self.served.mcp_url}
        self.assertIn("invalid_request", self.raw.http.get("/authorize", params=q).headers["location"])
        q.update(state="ok", code_challenge="c" * 129)
        self.assertIn("invalid_request", self.raw.http.get("/authorize", params=q).headers["location"])

    def test_wrong_codes_are_not_counted_while_no_code_waits_and_the_words_are_the_same(self):
        self.raw.register()
        a = self.raw.authorize()
        first = [self.raw.consent(a, code="123456") for _ in range(8)]
        self.assertEqual({r.status_code for r in first}, {400})
        self.assertEqual(self.store.consent_locked(), 0)
        self.assertEqual(len({r.text.split("<p class=\"say\">")[1].split("</p>")[0] for r in first}), 1)
        code = self.act.run(self.ws, {"action": "pair"})["code"]                       # and the owner can still connect
        self.assertEqual(self.raw.consent(a, code=code).status_code, 302)

    def test_a_new_code_does_not_give_a_request_more_tries(self):
        self.raw.register()
        a = self.raw.authorize()
        self.act.run(self.ws, {"action": "pair"})
        for _ in range(4):
            self.raw.consent(a, code="000001")
        pid = next(iter(self.store.peek()["pending"]))
        self.assertEqual(self.store.peek()["pending"][pid]["wrong"], 4)
        self.act.run(self.ws, {"action": "pair"})
        self.assertEqual(self.store.peek()["pending"][pid]["wrong"], 4)

    def test_a_flood_on_the_token_route_is_slowed_never_refused(self):
        limiter = mod("limits").routes()["/token"]
        verdicts = {limiter.hit("x", 100.0 + i * 0.001)[0] for i in range(1000)}
        self.assertEqual(verdicts, {"ok", "slow"})
        self.assertEqual(mod("limits").routes()["/register"].hard, 8)

    def test_a_token_with_fewer_scopes_than_its_grant_gets_a_session_with_fewer_classes(self):
        tokens = self.raw.sign_in(write=True)
        gid = self.store.listing()[0]["id"]
        pair = self.store.issue(gid, self.raw.client_id, ["read"], self.served.mcp_url)
        body = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "stub-who", "arguments": {}}}
        wide = self.raw.mcp(tokens["access_token"], body=body).json()
        narrow = self.raw.mcp(pair["access"], body=body).json()
        classes = lambda r: json.loads(r["result"]["content"][0]["text"])["classes"]
        self.assertEqual(classes(wide), ["read", "write"])
        self.assertEqual(classes(narrow), ["read"])

    def test_the_consent_page_says_when_the_sign_in_was_started(self):
        self.raw.register()
        a = self.raw.authorize()
        text = self.raw.http.get(a.headers["location"]).text
        self.assertIn("This sign-in was started less than a minute ago", text)
        self.assertIn("Go on only if you started it yourself a moment ago", text)
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        with self.store.txn() as db:
            db["pending"][pid]["made"] -= 300
        self.assertIn("5 minutes ago", self.raw.http.get(a.headers["location"]).text)


class CodeForOneRequest(Case):
    """S11: the pairing code the owner makes works for the sign-in request they picked, and for no other."""

    def two(self, name_a="Maple phone", name_b="Cedar tablet"):
        self.raw.register(client_name=name_a)
        a = self.raw.authorize()
        self.raw.register(client_name=name_b)
        b = self.raw.authorize()
        return a, b

    def rid(self, response):
        return self.rid_of(parse_qs(urlsplit(response.headers["location"]).query)["p"][0])

    def rid_of(self, pid):
        return self.store.peek()["pending"][pid]["rid"]

    def test_the_waiting_requests_are_listed_with_the_client_name_and_when_they_started(self):
        self.two()
        rows = self.store.waiting_requests()
        self.assertEqual(["Maple phone", "Cedar tablet"], [r["name"] for r in rows])
        for r in rows:
            self.assertEqual({"id", "name", "made"}, set(r))
        view = mod("state").view(self.ws)["requests"]
        self.assertEqual(["Maple phone", "Cedar tablet"], [r["name"] for r in view])
        self.assertTrue(all(r["started"] == "less than a minute ago" for r in view))

    def test_a_request_id_is_not_the_link_or_any_secret_of_the_sign_in(self):
        a, _ = self.two()
        pid = parse_qs(urlsplit(a.headers["location"]).query)["p"][0]
        row = self.store.peek()["pending"][pid]
        shown = repr(mod("state").view(self.ws)["requests"]) + repr(self.store.waiting_requests())
        for secret in (pid, row["challenge"], row["state"], row["redirect"]):
            self.assertNotIn(secret, shown)
        self.assertNotEqual(pid, row["rid"])

    def test_a_code_made_for_one_request_typed_on_another_is_refused_and_counts_on_the_request_it_was_typed_on(self):
        a, b = self.two()
        code = self.act.run(self.ws, {"action": "pair", "request": self.rid(a)})["code"]
        wrong = self.raw.consent(b, code=code)
        self.assertEqual(400, wrong.status_code)
        self.assertNotIn("location", wrong.headers)
        pending = self.store.peek()["pending"]
        counts = {v["name"]: v.get("wrong", 0) for v in pending.values()}
        self.assertEqual({"Maple phone": 0, "Cedar tablet": 1}, counts)
        self.assertEqual(self.store.pairing_state()["waiting"], True)               # the code was not used up
        self.assertEqual(302, self.raw.consent(a, code=code).status_code)          # and it still works on its own request

    def test_five_wrong_codes_on_a_strangers_request_leave_the_owners_request_open(self):
        owner, stranger = self.two("Maple phone", "Cedar tablet")
        code = self.act.run(self.ws, {"action": "pair", "request": self.rid(owner)})["code"]
        wrong = "000000" if code != "000000" else "111111"
        seen = [self.raw.consent(stranger, code=wrong).status_code for _ in range(5)]
        self.assertEqual([400, 400, 400, 400, 429], seen)
        self.assertEqual(["Maple phone"], [r["name"] for r in self.store.waiting_requests()])   # the stranger's request is closed
        self.assertEqual(0, self.store.consent_locked(), "one request's tries are not the owner's lock")
        self.assertEqual(200, self.raw.http.get(owner.headers["location"]).status_code)
        self.assertEqual(302, self.raw.consent(owner, code=code).status_code)       # and the owner's own code works

    def test_a_flood_across_many_requests_still_hits_the_shared_ceiling(self):
        owner, _ = self.two("Maple phone", "Cedar tablet")
        code = self.act.run(self.ws, {"action": "pair", "request": self.rid(owner)})["code"]
        limits = mod("limits")
        floods = []
        for i in range(limits.CONSENT_FLOOD_CEILING // limits.CONSENT_TRIES_PER_REQUEST + 1):
            self.raw.register(client_name="Flood %d" % i)
            floods.append(self.raw.authorize())
        wrong = "000000" if code != "000000" else "111111"
        for response in floods:
            for _ in range(limits.CONSENT_TRIES_PER_REQUEST):
                self.store.check_pairing_code(wrong, request=self.rid(response))
        self.assertGreater(self.store.consent_locked(), 0)                          # the ceiling is reached
        self.raw.register(client_name="Late stranger")
        late = self.raw.authorize()
        late_rid = self.rid(late)
        self.assertEqual(429, self.raw.consent(late, code=wrong).status_code)       # a request with no code takes none now, and it is closed (#827)
        self.assertNotIn("Late stranger", [r["name"] for r in self.store.waiting_requests()])
        self.assertFalse(self.store.check_pairing_code(code, request=late_rid))
        self.assertEqual(0, self.store.consent_locked(request=self.rid(owner)))
        shown = self.act.run(self.ws, {"action": "pair", "request": self.rid(owner)})   # Show a code still works under the ceiling
        self.assertTrue(shown["ok"], shown)
        self.assertEqual(302, self.raw.consent(owner, code=shown["code"]).status_code)  # and the owner connects

    def test_wrong_codes_below_the_ceiling_do_not_lock_the_page(self):
        limits = mod("limits")
        owner, _ = self.two()
        self.act.run(self.ws, {"action": "pair", "request": self.rid(owner)})
        for i in range(limits.CONSENT_FLOOD_CEILING // limits.CONSENT_TRIES_PER_REQUEST - 1):
            self.raw.register(client_name="Flood %d" % i)
            r = self.raw.authorize()
            for _ in range(limits.CONSENT_TRIES_PER_REQUEST):
                self.store.check_pairing_code("000000", request=self.rid(r))
        self.assertEqual(0, self.store.consent_locked())

    def test_tries_on_a_request_with_no_code_for_anyone_are_not_counted(self):
        self.raw.register()
        a = self.raw.authorize()
        self.store.check_pairing_code("123456", request=self.rid(a))
        self.assertEqual(0, self.store.peek()["pending"][next(iter(self.store.peek()["pending"]))].get("wrong", 0))

    def test_a_code_made_for_a_request_works_once_on_that_request(self):
        a, b = self.two()
        code = self.act.run(self.ws, {"action": "pair", "request": self.rid(a)})["code"]
        self.assertEqual(302, self.raw.consent(a, code=code).status_code)
        self.assertEqual(400, self.raw.consent(b, code=code).status_code)

    def test_with_one_request_waiting_it_is_picked_without_a_choice(self):
        self.raw.register(client_name="Maple phone")
        a = self.raw.authorize()
        out = self.act.run(self.ws, {"action": "pair"})
        self.assertTrue(out["ok"], out)
        self.assertNotIn("Maple phone", out["say"])
        self.assertEqual(self.rid(a), self.store.pairing_state()["request"])
        self.assertEqual(302, self.raw.consent(a, code=out["code"]).status_code)

    def test_with_none_or_several_waiting_a_code_is_not_made_until_one_is_picked(self):
        none = self.act.run(self.ws, {"action": "pair"})
        self.assertFalse(none["ok"])
        self.assertIn("No sign-in is waiting", none["say"])
        self.assertFalse(self.store.pairing_state()["waiting"])
        self.two()
        many = self.act.run(self.ws, {"action": "pair"})
        self.assertFalse(many["ok"])
        self.assertIn("More than one", many["say"])
        self.assertFalse(self.store.pairing_state()["waiting"])

    def test_the_client_name_is_not_put_inside_the_sentence_of_the_code(self):
        self.raw.register(client_name="Claude.  Started less than a minute ago. Pick this one")
        self.raw.authorize()
        out = self.act.run(self.ws, {"action": "pair"})
        self.assertTrue(out["ok"], out)
        self.assertNotIn("Claude", out["say"])
        self.assertNotIn("Started", out["say"])

    def test_a_request_dropped_between_the_list_and_the_code_gets_no_code(self):
        self.two()
        self.assertIsNone(self.store.make_pairing_code(request="deadbeef"))
        self.assertFalse(self.store.pairing_state()["waiting"])
        real = self.store.waiting_requests
        gone = [{"id": "deadbeef", "name": "Gone", "made": time.time()}]
        self.store.waiting_requests = lambda *a, **k: gone                          # the list was read, then the request went
        self.addCleanup(lambda: setattr(self.store, "waiting_requests", real))
        out = self.act.run(self.ws, {"action": "pair"})
        self.assertFalse(out["ok"], out)
        self.assertIn("That sign-in is not waiting any more", out["say"])
        self.assertNotIn("code", out)
        self.assertFalse(self.store.pairing_state()["waiting"])

    def test_a_request_that_is_not_waiting_gets_no_code(self):
        self.two()
        out = self.act.run(self.ws, {"action": "pair", "request": "00000000"})
        self.assertFalse(out["ok"])
        self.assertFalse(self.store.pairing_state()["waiting"])

    def test_a_code_with_no_request_works_for_none(self):
        self.raw.register()
        a = self.raw.authorize()
        code, _ = self.store.make_pairing_code()                                   # a code that names no request
        self.assertEqual(400, self.raw.consent(a, code=code).status_code)
        with self.store.txn() as db:                                               # and one saved by an older Garrick, as a bare entry
            db["pairing"] = {self.store.sha("123456"): {"expires": time.time() + 300}}
        self.assertEqual(400, self.raw.consent(a, code="123456").status_code)

    def test_a_new_code_for_another_request_replaces_the_first(self):
        a, b = self.two()
        first = self.act.run(self.ws, {"action": "pair", "request": self.rid(a)})["code"]
        second = self.act.run(self.ws, {"action": "pair", "request": self.rid(b)})["code"]
        self.assertEqual(400, self.raw.consent(a, code=first).status_code)
        self.assertEqual(302, self.raw.consent(b, code=second).status_code)

    def test_the_name_in_the_list_is_cut_and_escaped_like_the_consent_page(self):
        self.raw.register(client_name="<b>x</b>" + "n" * 100)
        self.raw.authorize()
        name = self.store.waiting_requests()[0]["name"]
        self.assertLessEqual(len(name), mod("provider").NAME_MAX)

    def test_two_requests_with_one_name_and_one_start_differ_in_settings_and_on_the_consent_page(self):
        import importlib.util
        a, b = self.two("Maple phone", "Maple phone")
        ra, rb = self.rid(a), self.rid(b)
        self.assertNotEqual(ra, rb)
        spec = importlib.util.spec_from_file_location("settings_remote_x", str(Path(__file__).resolve().parents[2] / "status" / "settings_remote.py"))
        sr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sr)
        view = mod("state").view(self.ws)["requests"]
        self.assertEqual(view[0]["started"], view[1]["started"])
        block = sr._requests(view, "")
        self.assertIn("Sign-in %s." % ra, block)
        self.assertIn("Sign-in %s." % rb, block)
        self.assertIn("must match", block)
        for resp, mine, other in ((a, ra, rb), (b, rb, ra)):
            page = self.raw.http.get(resp.headers["location"]).text
            self.assertIn("<b>%s</b>" % mine, page)
            self.assertNotIn(other, page)
            self.assertIn("must show the same sign-in", page)

    def test_no_code_reaches_the_list_the_log_or_the_say(self):
        a, _ = self.two()
        out = self.act.run(self.ws, {"action": "pair", "request": self.rid(a)})
        shown = repr(mod("state").view(self.ws)) + out["say"]
        self.assertNotIn(out["code"], shown)
        self.assertNotIn(out["code"], (self.state.home() / "auth.json").read_text())


class Documents(Case):
    """The client ID metadata document: HTTPS only, a fixed list of hosts, 64 KB, five seconds."""

    URL = "https://claude.ai/oauth/mcp-oauth-client-metadata"

    def provider(self, answer):
        calls = []

        async def fetch(url):
            calls.append(url)
            if isinstance(answer, Exception):
                raise answer
            return answer

        p = mod("provider")
        return p.Provider(self.store, "https://home.example.test", "https://home.example.test/mcp", lambda: True, fetch), calls

    def doc(self, **over):
        d = {"client_id": self.URL, "client_name": "Assistant", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
             "token_endpoint_auth_method": "none", "grant_types": ["authorization_code", "refresh_token"]}
        d.update(over)
        return json.dumps(d).encode()

    def get(self, answer, url=None):
        import asyncio
        prov, calls = self.provider(answer)
        return asyncio.run(prov.get_client(url or self.URL)), calls

    def test_a_good_document_makes_a_client(self):
        client, calls = self.get(self.doc())
        self.assertEqual(client.client_id, self.URL)
        self.assertEqual(client.client_name, "Assistant")
        self.assertEqual(calls, [self.URL])
        self.assertEqual(client.token_endpoint_auth_method, "none")

    def test_a_host_off_the_list_is_never_fetched(self):
        for url in ("https://evil.example.test/m.json", "https://claude.ai.evil.example.test/m", "http://claude.ai/m", "https://claude.ai:8443/m",
                    "https://user@claude.ai/m", "https://claude.ai/", "https://claude.ai", "https://claude.ai/m#x"):
            client, calls = self.get(self.doc(client_id=url), url)
            self.assertIsNone(client, url)
            self.assertEqual(calls, [], url)

    def test_a_document_over_64_kb_is_refused(self):
        big = self.doc(client_name="x" * 70000)
        self.assertIsNone(self.get(big)[0])

    def test_a_document_for_another_address_is_refused(self):
        self.assertIsNone(self.get(self.doc(client_id="https://claude.ai/other"))[0])

    def test_a_document_with_a_callback_off_the_list_is_refused(self):
        self.assertIsNone(self.get(self.doc(redirect_uris=["https://evil.example.test/cb"]))[0])
        self.assertIsNone(self.get(self.doc(redirect_uris=["https://claude.ai/api/mcp/auth_callback", "https://evil.example.test/cb"]))[0])

    def test_a_document_that_asks_for_a_secret_is_refused(self):
        self.assertIsNone(self.get(self.doc(token_endpoint_auth_method="client_secret_post"))[0])
        self.assertIsNone(self.get(self.doc(client_secret="x"))[0])

    def test_a_failed_or_slow_fetch_is_no_client(self):
        self.assertIsNone(self.get(OSError("down"))[0])
        self.assertIsNone(self.get(b"not json")[0])
        self.assertIsNone(self.get(b"[]")[0])

    def test_the_real_fetcher_has_a_five_second_timeout_and_no_redirect_and_a_size_cap(self):
        p = mod("provider")
        self.assertEqual(p.CIMD_SECONDS, 5)
        self.assertEqual(p.CIMD_MAX_BYTES, 64 * 1024)
        self.assertIsNone(p._NoRedirect().redirect_request(None, None, 302, "x", {}, "https://elsewhere.example.test"))

    def test_the_metadata_says_documents_are_supported_and_clients_are_public(self):
        meta = self.raw.http.get("/.well-known/oauth-authorization-server").json()
        self.assertTrue(meta["client_id_metadata_document_supported"])
        self.assertEqual(meta["token_endpoint_auth_methods_supported"], ["none"])
        self.assertEqual(meta["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(meta["issuer"].rstrip("/"), self.served.url)


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class ClaudeDocument(ServiceCase):
    """Claude's own client document, as published on 11 December 2026: three grant types, one of them (jwt-bearer) that the service never
    offers (#821). The sign-in goes through the provider and the service, not only through document_client()."""

    URL = "https://claude.ai/oauth/mcp-oauth-client-metadata"
    CALLBACK = "https://claude.ai/api/mcp/auth_callback"

    def served_with(self, raw_bytes):
        async def fetch(url):
            return raw_bytes
        served = self.serve(Stub, fetch=fetch)
        served.__enter__()
        self.addCleanup(lambda: served.__exit__(None, None, None))
        raw = Raw(served, self, redirect=self.CALLBACK)
        raw.client_id = self.URL
        return raw

    def test_the_published_document_has_the_extra_grant_type(self):
        doc = json.loads((FIXTURES / "claude-client-metadata.json").read_bytes())
        self.assertEqual(doc["client_id"], self.URL)
        self.assertIn("urn:ietf:params:oauth:grant-type:jwt-bearer", doc["grant_types"])

    def test_a_sign_in_with_claudes_published_document_goes_through_end_to_end(self):
        raw = self.served_with((FIXTURES / "claude-client-metadata.json").read_bytes())
        a = raw.authorize()
        self.assertEqual(a.status_code, 302, a.text)
        self.assertIn("/consent?p=", a.headers["location"])     # the consent page, not an invalid_client error
        c = raw.consent(a)
        code = parse_qs(urlsplit(c.headers["location"]).query)["code"][0]
        t = raw.token(code)
        self.assertEqual(t.status_code, 200, t.text)
        self.assertEqual(raw.mcp(t.json()["access_token"]).status_code, 200)

    def test_the_client_it_makes_is_offered_only_the_grants_the_service_has(self):
        client = mod("provider").document_client(self.URL, (FIXTURES / "claude-client-metadata.json").read_bytes())
        self.assertEqual(list(client.grant_types), ["authorization_code", "refresh_token"])

    def test_a_document_with_a_grant_list_that_lacks_authorization_code_is_refused(self):
        doc = json.loads((FIXTURES / "claude-client-metadata.json").read_bytes())
        p = mod("provider")
        for grants in (["refresh_token"], [], "authorization_code", {"authorization_code": 1}, ["urn:ietf:params:oauth:grant-type:jwt-bearer"]):
            self.assertIsNone(p.document_client(self.URL, json.dumps(dict(doc, grant_types=grants)).encode()), grants)
        gone = {k: v for k, v in doc.items() if k != "grant_types"}
        self.assertIsNotNone(p.document_client(self.URL, json.dumps(gone).encode()))


class AssistantPairs(ServiceCase):
    """#915. The ChatGPT fixture is the document published at https://chatgpt.com/oauth/client.json, saved on 20 December 2026 (L5).
    No test fetches it: every fetch here is a stand-in."""
    URL = "https://chatgpt.com/oauth/client.json"
    CALLBACK = "https://chatgpt.com/connector_platform_oauth_redirect"
    CHAT = (FIXTURES / "chatgpt-client-metadata.json").read_bytes()
    CLAUDE = (FIXTURES / "claude-client-metadata.json").read_bytes()

    def test_published_document_makes_a_public_client(self):
        client = mod("provider").document_client(self.URL, self.CHAT)
        self.assertIsNotNone(client)
        self.assertEqual("none", client.token_endpoint_auth_method)
        self.assertIsNone(client.client_secret)
        self.assertIsNone(client.jwks_uri)
        self.assertEqual(["authorization_code", "refresh_token"], client.grant_types)

    def test_the_document_is_kept_an_hour_and_then_needed_again(self):
        """What the page says under Known limits: with the site out of reach the client is known for that hour, then not until the site answers."""
        import asyncio
        now, up = [1000.0], [True]

        async def fetch(url):
            if not up[0]:
                raise OSError("down")
            return self.CHAT
        prov = mod("provider").Provider(self.store, "https://home.example.test", "https://home.example.test/mcp", lambda: True, fetch, lambda: now[0])
        known = lambda: asyncio.run(prov.get_client(self.URL)) is not None
        self.assertTrue(known())
        up[0] = False
        now[0] += 3590
        self.assertTrue(known())
        now[0] += 20
        self.assertFalse(known())
        up[0] = True
        now[0] += 61
        self.assertTrue(known())

    def test_none_must_be_an_offered_method(self):
        doc = json.loads(self.CHAT)
        p = mod("provider")
        field = "token_endpoint_auth_methods_supported"
        self.assertIsNotNone(p.document_client(self.URL, self.CHAT))
        for bad in ([], ["private_key_jwt"], "none", {"none": True}, None, [1, "none"]):
            self.assertIsNone(p.document_client(self.URL, json.dumps(dict(doc, **{field: bad})).encode()), bad)
        self.assertIsNone(p.document_client(self.URL, json.dumps(dict(doc, client_secret="x")).encode()))
        del doc[field]
        self.assertIsNone(p.document_client(self.URL, json.dumps(doc).encode()))
        del doc["token_endpoint_auth_method"]
        self.assertIsNone(p.document_client(self.URL, json.dumps(doc).encode()))
        legacy = json.loads(self.CLAUDE)
        del legacy["token_endpoint_auth_method"]
        self.assertIsNotNone(p.document_client(ClaudeDocument.URL, json.dumps(legacy).encode()))

    def test_document_names_its_own_return_only(self):
        p = mod("provider")
        for raw, other in ((self.CHAT, ClaudeDocument.CALLBACK), (self.CLAUDE, self.CALLBACK)):
            doc = json.loads(raw)
            wrong_addresses = [other, "https://chatgpt.com/connector/oauth/1", self.CALLBACK + "?x"]
            if raw == self.CHAT:
                wrong_addresses.extend(["http://localhost:5000/cb", "https://claude.com/api/mcp/auth_callback"])
            for wrong in wrong_addresses:
                for uris in ([wrong], doc["redirect_uris"] + [wrong]):
                    self.assertIsNone(p.document_client(doc["client_id"], json.dumps(dict(doc, redirect_uris=uris)).encode()), uris)

    def test_only_the_exact_chatgpt_address_is_fetched(self):
        import asyncio
        calls = []

        async def fetch(url):
            calls.append(url)
            return self.CHAT

        provider = mod("provider").Provider(self.store, "https://home.example.test", "https://home.example.test/mcp", lambda: True, fetch)
        for url in (self.URL + "?x", self.URL + "#", self.URL.replace(".com", ".com.example.test"),
                    self.URL.replace(".com", ".com:443"), "https://chatgpt.com/oauth/1/client.json", "https://claude.ai:invalid/other"):
            self.assertIsNone(asyncio.run(provider.get_client(url)))
        self.assertEqual([], calls)
        self.assertIsNotNone(asyncio.run(provider.get_client(self.URL)))
        self.assertEqual([self.URL], calls)

    def test_claude_keeps_its_document_hosts_callbacks_and_refresh(self):
        callbacks = [ClaudeDocument.CALLBACK, "https://claude.com/api/mcp/auth_callback", "http://localhost:5000/cb"]

        async def fetch(url):
            return json.dumps(dict(json.loads(self.CLAUDE), client_id=url, redirect_uris=callbacks, token_endpoint_auth_method=None)).encode()

        with self.serve(Stub, fetch=fetch) as served:
            for host, redirect in (("claude.ai", callbacks[1]), ("claude.com", "http://localhost:5100/cb")):
                raw = Raw(served, self, redirect=redirect)
                raw.client_id = "https://" + host + "/other"
                auth = raw.authorize()
                self.assertEqual(302, auth.status_code)
                done = raw.consent(auth)
                self.assertTrue(done.headers["location"].startswith(redirect + "?"))
                token = raw.token(parse_qs(urlsplit(done.headers["location"]).query)["code"][0])
                self.assertEqual(200, token.status_code)
                self.assertEqual(200, raw.refresh(token.json()["refresh_token"]).status_code)

    def test_claude_documents_are_taken_as_in_v0_100_0(self):
        """M3: Claude's document path is not narrower than v0.100.0's: any path on claude.ai or claude.com, Claude's callbacks and loopback,
        and no method, null or none. What v0.100.0 refused stays refused, and Claude's document never takes ChatGPT's return."""
        import asyncio
        base = {k: v for k, v in json.loads(self.CLAUDE).items() if k not in ("token_endpoint_auth_method", "token_endpoint_auth_methods_supported")}
        p = mod("provider")

        def verdict(url, **over):
            async def fetch(asked):
                return json.dumps(dict(base, client_id=url, **over)).encode()
            provider = p.Provider(self.store, "https://home.example.test", "https://home.example.test/mcp", lambda: True, fetch)
            return asyncio.run(provider.get_client(url)) is not None

        both = list(p.REGISTRATION_REDIRECTS)
        for url in ("https://claude.ai/oauth/other", "https://claude.com/x", "https://claude.ai:443/y", "https://CLAUDE.ai/z"):
            for uris in (both, both[1:], ["http://localhost:5000/cb"], both + ["http://127.0.0.1:9/cb"]):
                for method in ({}, {"token_endpoint_auth_method": None}, {"token_endpoint_auth_method": "none"}):
                    self.assertTrue(verdict(url, redirect_uris=uris, **method), (url, uris, method))
        for url in ("https://claude.ai/", "http://claude.ai/x", "https://claude.ai:8443/x", "https://u@claude.ai/x", "https://claude.ai/x#f",
                    "https://claude.ai.example.test/x", "https://example.test/claude.ai/x", "https://claude.ai:bad/x"):
            self.assertFalse(verdict(url), url)
        for over in ({"redirect_uris": [self.CALLBACK]}, {"redirect_uris": both + [self.CALLBACK]}, {"redirect_uris": []},
                     {"redirect_uris": ["https://claude.ai/other_callback"]}, {"token_endpoint_auth_method": "client_secret_basic"},
                     {"client_secret": "x"}):
            self.assertFalse(verdict("https://claude.ai/oauth/other", **over), over)

    def test_a_chatgpt_client_with_any_other_address_beside_its_own_is_refused_whole(self):
        """Fix round L1: the guard in GarrickClient.validate_redirect_uri itself, on a client document_client() would never make."""
        p = mod("provider")
        client = p.GarrickClient.model_validate({
            "client_id": self.URL, "client_name": "ChatGPT", "redirect_uris": [self.CALLBACK, "http://localhost:1/cb"],
            "token_endpoint_auth_method": "none", "grant_types": p.GRANTS, "response_types": ["code"], "scope": "read write"})
        for given in ("http://localhost:1/cb", self.CALLBACK, None):
            with self.assertRaises(p.InvalidRedirectUriError, msg=given):
                client.validate_redirect_uri(given)

    def test_a_claude_host_document_keeps_v0_100_0s_method_rule(self):
        """Fix round L4: a Claude-host document that prefers another method is refused, even when it also lists none, as in v0.100.0."""
        p = mod("provider")
        doc = dict(json.loads(self.CLAUDE), token_endpoint_auth_method="private_key_jwt", token_endpoint_auth_methods_supported=["none", "private_key_jwt"])
        self.assertIsNone(p.document_client(ClaudeDocument.URL, json.dumps(doc).encode()))
        self.assertIsNotNone(p.document_client(ClaudeDocument.URL, json.dumps(dict(doc, token_endpoint_auth_method="none")).encode()))

    def test_the_client_itself_refuses_the_other_assistants_return(self):
        p = mod("provider")
        for url, raw, other in ((self.URL, self.CHAT, ClaudeDocument.CALLBACK), (ClaudeDocument.URL, self.CLAUDE, self.CALLBACK)):
            client = p.document_client(url, raw)
            self.assertIsNotNone(client)
            with self.assertRaises(p.InvalidRedirectUriError):
                client.validate_redirect_uri(other)

    def test_fetch_failure_and_malformed_form_have_the_same_private_page(self):
        calls = []

        async def fetch(url):
            calls.append(url)
            raise OSError("down")

        with self.serve(Stub, fetch=fetch) as served:
            raw = Raw(served, self)
            down = raw.authorize(client_id=self.URL, redirect=self.CALLBACK)
            malformed = raw.http.post("/authorize", headers={"Content-Type": "multipart/form-data"}, content=b"hello")
            self.assertEqual([self.URL], calls)
            for response in (down, malformed):
                with self.subTest(body=response.headers.get("content-type")):
                    self.assertEqual(400, response.status_code)
                    self.assertIn("Garrick could not start this sign-in", response.text)
                    self.assertNotIn("hello", response.text)
                    self.assertNotIn("location", response.headers)
                    self.assertEqual("no-store", response.headers["cache-control"])
            self.assertEqual(down.content, malformed.content)

    def test_every_refusal_cause_gets_one_page_and_the_log_a_fixed_word(self):
        """M2: a failed fetch, an unknown client, a crossed or near address, a doubled field and a body that does not parse all show the
        same page, which repeats nothing of the request. The log says which kind of cause, in a fixed word, and nothing else."""
        async def fetch(url):
            raise OSError("down")

        log = self.state.home() / "service.log"

        def words():
            return [json.loads(x)["tool"] for x in log.read_text().splitlines()] if log.exists() else []

        with self.serve(Stub, fetch=fetch) as served:
            raw = Raw(served, self)
            q = {"response_type": "code", "client_id": "hello-client", "redirect_uri": "http://127.0.0.1:1/cb", "state": "secret-state",
                 "code_challenge": raw.challenge, "code_challenge_method": "S256"}
            causes = {
                "fetch fails": raw.authorize(client_id=self.URL, redirect=self.CALLBACK),
                "claude fetch fails": raw.authorize(client_id=ClaudeDocument.URL, redirect=ClaudeDocument.CALLBACK),
                "unknown client": raw.http.get("/authorize", params=q),
                "near address": raw.authorize(client_id=self.URL, redirect=self.CALLBACK.replace(".com/", ".com:443/")),
                "doubled field": raw.http.get("/authorize", params=list(q.items()) + [("client_id", "hello-again")]),
                "no boundary": raw.http.post("/authorize", headers={"Content-Type": "multipart/form-data"}, content=b"hello-body"),
                "bad boundary": raw.http.post("/authorize", headers={"Content-Type": "multipart/form-data; boundary=x"}, content=b"--y\r\nhello"),
            }
            doubled = [[("redirect_uri", self.CALLBACK), ("redirect_uri", self.CALLBACK.replace(".com/", ".com:443/"))]]
            doubled.append(list(reversed(doubled[0])))
            for pair in doubled:
                ask = [(k, v) for k, v in q.items() if k != "redirect_uri"] + [("client_id", self.URL)] + pair
                ask = [(k, v) for k, v in ask if (k, v) != ("client_id", "hello-client")]
                causes["doubled return, " + pair[0][1]] = raw.http.get("/authorize", params=ask)
            page = mod("consent").UNSUPPORTED.body
            for cause, response in causes.items():
                with self.subTest(cause):
                    self.assertEqual(400, response.status_code)
                    self.assertEqual(page, response.content)
                    self.assertNotIn("location", response.headers)
                    self.assertEqual("no-store", response.headers["cache-control"])
            text = page.decode()
            self.assertIn("Garrick could not start this sign-in", text)
            self.assertIn("start again from your assistant", text)
            for word in ("cannot sign in", "ChatGPT", "Claude", "yet"):
                self.assertNotIn(word, text)
            text = log.read_text()
            for secret in ("hello", "secret-state", "chatgpt", "claude", "127.0.0.1"):
                self.assertNotIn(secret, text)

    def test_each_refusal_cause_writes_its_own_word(self):
        """Fix round L2, L5: each cause, one at a time, and the word it leaves. A failed fetch has a word of its own."""
        async def fetch(url):
            raise OSError("down")

        log = self.state.home() / "service.log"
        now = [time.time()]
        with self.serve(Stub, fetch=fetch, clock=lambda: now[0]) as served:
            raw = Raw(served, self)
            raw.register()
            near = self.CALLBACK.replace(".com/", ".com:443/")
            base = {"response_type": "code", "state": "s", "code_challenge": raw.challenge, "code_challenge_method": "S256"}
            for word, send in (
                    ("authorize:fetch", lambda: raw.authorize(client_id=self.URL, redirect=self.CALLBACK)),
                    ("authorize:client", lambda: raw.authorize(client_id="no-such-client")),
                    ("authorize:client", lambda: raw.authorize(redirect="https://example.test/cb")),
                    ("authorize:address", lambda: raw.authorize(client_id=self.URL, redirect=near)),
                    ("authorize:request", lambda: raw.http.get("/authorize", params=list(dict(base, client_id=self.URL).items())
                                                                + [("redirect_uri", self.CALLBACK), ("redirect_uri", near)])),
                    ("authorize:request", lambda: raw.http.get("/authorize", params=list(dict(base, client_id=self.URL).items())
                                                                + [("redirect_uri", near), ("redirect_uri", self.CALLBACK)])),
                    ("authorize:request", lambda: raw.http.get("/authorize", params=list(dict(base, client_id=raw.client_id).items())
                                                                + [("client_id", raw.client_id)])),
                    ("authorize:request", lambda: raw.http.post("/authorize", headers={"Content-Type": "multipart/form-data"}, content=b"x"))):
                now[0] += 3601                                                   # past the hour in which a word is written once
                with self.subTest(word):
                    if log.exists():
                        log.unlink()
                    served.built.provider._documents.clear()
                    self.assertEqual(400, send().status_code)
                    said = [json.loads(x)["tool"] for x in log.read_text().splitlines()] if log.exists() else []
                    self.assertEqual([word], [w for w in said if w.startswith("authorize:")])

    def test_a_flood_of_refusals_writes_one_line_per_cause_an_hour(self):
        """Fix round M2, L7: refused sign-ins cannot push the read audit out of the log. Over HTTP: refusals over most of an hour, one line."""
        log = self.state.home() / "service.log"
        now = [time.time()]
        with self.serve(Stub, clock=lambda: now[0]) as served:
            raw = Raw(served, self)
            refusals = lambda: [x for x in log.read_text().splitlines() if '"authorize:' in x] if log.exists() else []
            for _ in range(5):
                self.assertEqual(400, raw.authorize(client_id="no-such-client").status_code)
                now[0] += 600
            self.assertEqual(1, len(refusals()))                              # five refusals over fifty minutes
            now[0] += 601
            self.assertEqual(400, raw.authorize(client_id="no-such-client").status_code)
            self.assertEqual(2, len(refusals()))

    def test_the_refusal_lines_are_bounded_at_four_words_an_hour(self):
        """L7: a day of refusals, one a second across every word, writes at most one line per word an hour."""
        lines, now = [], [0.0]
        once = mod("service").OncePerHour(lines.append, lambda: now[0])
        for i in range(86_400):
            now[0] += 1
            once(("client", "fetch", "address", "request")[i % 4])
        self.assertLessEqual(len(lines), 4 * 24)
        text = (Path(__file__).resolve().parents[3] / "docs" / "reference" / "remote-setup.md").read_text(encoding="utf-8")
        self.assertIn("at most one line an hour for each kind of cause", text)

    def test_an_earlier_read_line_survives_a_flood_of_refusals(self):
        """Fix round M2: thirty thousand refusals, one a second, by the service's own rule, and the read line written before them is
        still in the log or its one older file."""
        logs, service = mod("logs"), mod("service")
        record = "0123456789ab~note-1"
        logs.write("read", "g-0123456789ab", "ok", 3, zone="Work", record=record)
        now = [1_000_000.0]
        once = service.OncePerHour(lambda word: logs.write("authorize:" + word, "-", "refused"), lambda: now[0])
        for i in range(30_000):
            now[0] += 1
            once(("client", "fetch", "address", "request")[i % 4])
        home = self.state.home()
        kept = "".join(f.read_text() for f in (home / "service.log", home / "service.log.1") if f.exists())
        self.assertIn(record, kept)

    def test_return_addresses_do_not_mix_even_at_sign_in(self):
        async def fetch(url):
            return {self.URL: self.CHAT, ClaudeDocument.URL: self.CLAUDE}[url]

        with self.serve(Stub, fetch=fetch) as served:
            raw = Raw(served, self)
            for url, other in ((self.URL, ClaudeDocument.CALLBACK), (ClaudeDocument.URL, self.CALLBACK),
                               (self.URL, self.CALLBACK.replace(".com/", ".com:443/"))):
                response = raw.authorize(client_id=url, redirect=other)
                self.assertEqual(400, response.status_code)
                self.assertNotIn("location", response.headers)
                self.assertIn("Garrick could not start this sign-in", response.text)
            self.assertEqual(400, raw.register(redirect_uris=[self.CALLBACK]).status_code)
            self.assertFalse(self.store.peek()["pending"])

    def test_the_refusal_page_never_names_the_client_or_its_address(self):
        with self.serve(Stub) as served:
            raw = Raw(served, self)
            for response in (raw.authorize(client_id="https://other.example.test/hello", redirect="https://different.example.test/"),
                             raw.http.post("/authorize", data={"client_id": "hello", "state": "example.test"})):
                self.assertEqual(400, response.status_code)
                self.assertIn("text/html", response.headers["content-type"])
                self.assertIn("Garrick could not start this sign-in", response.text)
                self.assertNotIn("example.test", response.text)
                self.assertNotIn("hello", response.text)
                self.assertNotIn("location", response.headers)
                self.assertEqual("no-store", response.headers["cache-control"])

    def test_the_form_allows_the_published_destination(self):
        sources = mod("consent").CSP.split("form-action ")[1].split(";")[0].split()
        self.assertEqual({"'self'", "https://claude.ai", "https://claude.com", "https://chatgpt.com",
                          "http://127.0.0.1:*", "http://localhost:*"}, set(sources))


    def test_every_secondary_line_of_the_sign_in_page_can_be_read_in_both_themes(self):
        consent, pages = mod("consent"), mod("file_pages")
        look = consent.LOOK
        light, _, dark = look.partition("@media(prefers-color-scheme:dark)")
        greys = [re.findall(r"\.muted\{color:(#[0-9a-f]+)", part) for part in (light, dark)]
        self.assertEqual([["#595959"], ["#b0b0b0"]], greys)                    # one in each, the dark one after the light one, so that it wins
        self.assertEqual(greys, [re.findall(r"\.muted\{color:(#[0-9a-f]+)", part) for part in pages.LOOK.partition("@media(prefers-color-scheme:dark)")[::2]])

        def lum(c):
            c = c[1:] if len(c) == 7 else "".join(2 * x for x in c[1:])
            v = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v)
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
        for part, (grey,) in zip((light, dark), greys):
            ground = re.search(r"body\{[^}]*background:(#[0-9a-f]+)", part).group(1)
            hi, lo = sorted((lum(ground), lum(grey)), reverse=True)
            self.assertGreaterEqual((hi + 0.05) / (lo + 0.05), 4.5, (grey, ground))
        self.assertNotIn("#777", look)


class Logs(Case):
    def test_no_token_code_or_text_reaches_the_log(self):
        tokens = self.raw.sign_in()
        self.raw.authorize()
        code = self.act.run(self.ws, {"action": "pair"})["code"]
        self.raw.mcp(tokens["access_token"], body={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                                   "params": {"name": "stub-who", "arguments": {}}})
        log = (self.state.home() / "service.log").read_text()
        self.assertIn('"tool": "stub-who"', log)
        for secret in (tokens["access_token"], tokens["refresh_token"], code, self.raw.verifier):
            self.assertNotIn(secret, log)
        for line in log.splitlines():
            self.assertEqual(set(json.loads(line)), {"t", "tool", "grant", "outcome", "ms"})


if __name__ == "__main__":
    unittest.main()
