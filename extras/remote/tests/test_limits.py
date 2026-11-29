"""Limits and a trail for each connection (#736, gate A18).

    <runtime python> -m unittest test_limits        (from extras/remote/tests)

Calls a minute and records read a day for each connection, with the sentence an assistant can say aloud, served again after the window
(the clock is injected). A body limit on the tool endpoint, refused before the body is parsed. A read leaves a log line with its zone and the
opaque id of the record, and none of its text. The limits are settings at the Mac. The sign-in limits of test_signin still hold, and many
small requests do not pass the new ones.
"""
from __future__ import annotations

import json
import re
import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tools_support as support  # noqa: E402
from remote_fixture import RemoteCase, mod  # noqa: E402
from service_fixture import Raw, ServiceCase  # noqa: E402


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class TheBudget(unittest.TestCase):
    def setUp(self):
        self.limits = mod("limits")
        self.clock = Clock()
        self.small = {"calls_per_minute": 5, "records_per_day": 20, "body_kb": 16}
        self.budget = self.limits.Budget(lambda: dict(self.small), self.clock)

    def test_calls_over_the_limit_are_refused_with_a_sentence_to_say_aloud_and_served_again_after_the_window(self):
        for _ in range(5):
            self.assertIsNone(self.budget.call("g-a"))
        code, say, wait = self.budget.call("g-a")
        self.assertEqual("slow_down", code)
        self.assertEqual(self.limits.CALLS_SAY, say)
        self.assertTrue(1 <= wait <= 61)
        for banned in ("/", "\\", "429", "429", "Retry", "{", "}"):
            self.assertNotIn(banned, say)
        self.assertLessEqual(len(say.split(".")), 3)
        self.clock.now += 30
        self.assertIsNotNone(self.budget.call("g-a"))            # half the window: still refused
        self.clock.now += 31
        self.assertIsNone(self.budget.call("g-a"))               # the window has moved on
        self.assertIsNone(self.budget.call("g-a"))

    def test_each_connection_has_its_own_count(self):
        for _ in range(5):
            self.budget.call("g-a")
        self.assertIsNotNone(self.budget.call("g-a"))
        self.assertIsNone(self.budget.call("g-b"))

    def test_a_reservation_is_taken_at_the_check_and_given_back_when_the_call_failed(self):                  # X2
        for _ in range(20):
            self.assertIsNone(self.budget.reading("g-a"))                       # nothing else counts: the check counts
        self.assertIsNotNone(self.budget.reading("g-a"))
        self.budget.give_back("g-a")
        self.assertIsNone(self.budget.reading("g-a"))
        self.assertIsNotNone(self.budget.reading("g-a"))

    def test_records_over_the_limit_are_refused_for_the_day_and_served_again_after_it(self):
        for _ in range(20):
            self.assertIsNone(self.budget.reading("g-a"))
        code, say, wait = self.budget.reading("g-a")
        self.assertEqual("daily_limit", code)
        self.assertEqual(self.limits.RECORDS_SAY, say)
        self.assertIn("raise the limit at the Mac", say)
        self.clock.now += 86000
        self.assertIsNotNone(self.budget.reading("g-a"))
        self.clock.now += 500
        self.assertIsNone(self.budget.reading("g-a"))

    def test_many_small_requests_count_as_many(self):
        refused = sum(1 for _ in range(100) if self.budget.call("g-a"))
        self.assertEqual(95, refused)

    def test_a_changed_limit_takes_effect_at_the_next_call(self):
        for _ in range(5):
            self.budget.call("g-a")
        self.assertIsNotNone(self.budget.call("g-a"))
        self.small["calls_per_minute"] = 50
        self.assertIsNone(self.budget.call("g-a"))

    def test_a_limit_out_of_bounds_or_not_a_number_is_the_default(self):
        got = self.limits.clean_limits({"calls_per_minute": 0, "records_per_day": "many", "body_kb": True})
        self.assertEqual(self.limits.DEFAULTS, got)
        self.assertEqual(5, self.limits.clean_limits({"calls_per_minute": 5})["calls_per_minute"])
        self.assertEqual(self.limits.DEFAULTS["calls_per_minute"], self.limits.clean_limits({"calls_per_minute": 100000})["calls_per_minute"])

    def test_the_table_stays_bounded(self):
        for i in range(self.limits.MAX_CALLERS + 50):
            self.budget.call("g-%d" % i)
        self.assertLessEqual(len(self.budget.calls), self.limits.MAX_CALLERS)

    def test_the_defaults_are_far_above_a_voice_session(self):
        self.assertGreaterEqual(self.limits.CALLS_PER_MINUTE, 30)
        self.assertGreaterEqual(self.limits.RECORDS_PER_DAY, 300)


class TheLimitsAreSettingsAtTheMac(RemoteCase):
    def test_they_have_defaults_and_the_owner_changes_them_in_the_settings_the_service_keeps(self):
        st, lim = mod("state"), mod("limits")
        self.assertEqual(lim.DEFAULTS, st.limits())
        self.turn_on()
        st.set_limits({"calls_per_minute": 30, "records_per_day": 200, "body_kb": 64})
        self.assertEqual({"calls_per_minute": 30, "records_per_day": 200, "body_kb": 64}, st.limits())
        st.set_limits({"records_per_day": 300})                                       # the others stay as they were
        self.assertEqual({"calls_per_minute": 30, "records_per_day": 300, "body_kb": 64}, st.limits())
        self.assertEqual("on", st.status())                                           # the switch and the address are kept
        self.assertTrue(st.address()["url"])
        self.assertEqual(0o600, st.mode_of(st.home() / st.SETTINGS_FILE))

    def test_a_value_out_of_bounds_changes_nothing_and_says_the_bounds(self):
        st = mod("state")
        self.turn_on()
        with self.assertRaises(ValueError) as caught:
            st.set_limits({"calls_per_minute": 1})
        self.assertIn("between 5 and 600", str(caught.exception))
        self.assertEqual(mod("limits").DEFAULTS, st.limits())

    def test_a_file_edited_by_hand_to_nonsense_reads_as_the_defaults(self):
        st = mod("state")
        st.write_json(st.SETTINGS_FILE, {"status": "on", "limits": {"calls_per_minute": "lots", "records_per_day": -4, "body_kb": 10 ** 9}})
        self.assertEqual(mod("limits").DEFAULTS, st.limits())

    def test_the_view_for_settings_carries_them(self):
        self.turn_on()
        self.assertEqual(mod("limits").DEFAULTS, mod("state").view(self.ws)["limits"])


class OnTheEndpoint(ServiceCase):
    class Tools:
        @staticmethod
        def register(server, session_for):
            @server.tool(name="places", description="A stand-in.")
            def places() -> dict:
                session_for(None)
                return {"text": "ok"}

            @server.tool(name="read", description="A stand-in read.")
            def read(id: str = "") -> dict:
                session_for(None)
                return {"text": "RECORD TEXT SECRET"}

            @server.tool(name="search", description="A stand-in search.")
            def search(words: str = "") -> dict:
                session_for(None)
                return {"text": "0 records returned."}

            @server.tool(name="owed", description="A stand-in owed.")
            def owed() -> dict:
                session_for(None)
                return {"text": "0 items."}

            @server.tool(name="thread_state", description="A stand-in thread that fails.")
            def thread_state(place: str = "") -> dict:
                session_for(None)
                raise ValueError("no such thread")

    def setUp(self):
        super().setUp()
        self.clock = Clock(time.time())                          # the sign-in codes are made at the real time, so the clock starts there
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))
        mod("state").set_limits({"calls_per_minute": 5, "records_per_day": 20, "body_kb": 16})
        self.served = self.serve(self.Tools, clock=self.clock)
        self.served.__enter__()
        self.addCleanup(lambda: self.served.__exit__(None, None, None))
        self.raw = Raw(self.served, self)
        self.token = self.raw.sign_in()["access_token"]

    def call(self, name="places", **args):
        body = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": args}}
        r = self.raw.mcp(self.token, body=body)
        self.assertEqual(200, r.status_code, r.text)
        return r.json()["result"]

    def test_a_client_over_the_call_limit_is_refused_with_the_spoken_sentence_and_served_again_after_the_window(self):
        for _ in range(5):
            self.assertFalse(self.call().get("isError"))
        made = self.call()
        self.assertTrue(made["isError"])
        said = json.loads(made["content"][0]["text"])
        self.assertEqual("slow_down", said["error"])
        self.assertEqual(mod("limits").CALLS_SAY, said["say"])
        self.clock.now += 61
        self.assertFalse(self.call().get("isError"))

    def test_the_refusal_is_in_the_log_as_limited_and_the_tool_never_ran(self):
        for _ in range(6):
            self.call()
        lines = [json.loads(l) for l in (mod("state").home() / mod("state").LOG_FILE).read_text().splitlines()]
        self.assertEqual(1, sum(1 for l in lines if l["tool"] == "places" and l["outcome"] == "limited"))
        self.assertEqual(5, sum(1 for l in lines if l["tool"] == "places" and l["outcome"] == "ok"))
        self.assertEqual(6, sum(1 for l in lines if l["tool"] == "places"))                                # C2: one line for each call, none doubled

    def test_many_small_requests_do_not_get_past_it(self):
        made = [self.call().get("isError", False) for _ in range(60)]
        self.assertEqual(55, sum(made))

    def test_the_limit_is_for_each_connection(self):
        for _ in range(6):
            self.call()
        other = Raw(self.served, self, redirect="http://127.0.0.1:19998/callback")
        second = other.sign_in()["access_token"]
        r = other.mcp(second, body={"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "places", "arguments": {}}})
        self.assertFalse(r.json()["result"].get("isError"))

    def test_records_over_the_daily_limit_are_refused_and_only_a_read_counts(self):
        for _ in range(20):
            self.clock.now += 20                                # the minute window is not the one under test
            self.assertFalse(self.call("read", id="0123456789ab~r1-0001").get("isError"))
        self.clock.now += 20
        made = self.call("read", id="0123456789ab~r1-0001")
        self.assertTrue(made["isError"])
        said = json.loads(made["content"][0]["text"])
        self.assertEqual("daily_limit", said["error"])
        self.assertEqual(mod("limits").RECORDS_SAY, said["say"])
        self.assertFalse(self.call("places").get("isError"))   # a call that reads no record is not stopped by the day's count
        # served again after the day: TheBudget holds that with the clock moved a day, which the ten minutes of an access token cannot

    def test_a_body_over_the_limit_is_refused_before_it_is_parsed(self):
        big = b'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"pad":"' + b"x" * (17 * 1024) + b'"}}'
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json", "Authorization": "Bearer " + self.token}
        r = self.raw.http.post("/mcp", content=big, headers=h)
        self.assertEqual(413, r.status_code)
        self.assertEqual({"error": "too_large"}, r.json())
        self.assertEqual(200, self.raw.mcp(self.token).status_code)                       # a normal body still goes through

    def test_a_chunked_body_with_no_length_over_the_limit_is_refused_too(self):
        def chunks():
            for _ in range(40):
                yield b"x" * 1024
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json", "Authorization": "Bearer " + self.token}
        r = self.raw.http.post("/mcp", content=chunks(), headers=h)
        self.assertEqual(413, r.status_code)

    def test_a_body_is_refused_before_the_token_is_looked_at(self):
        big = b"x" * (17 * 1024)
        r = self.raw.http.post("/mcp", content=big, headers={"Content-Type": "application/json"})
        self.assertEqual(413, r.status_code)

    def test_a_search_and_an_owed_call_count_as_records_too(self):                                         # X1
        for name in ("search", "owed"):
            self.assertIn(name, mod("limits").READ_TOOLS)
        for _ in range(20):
            self.clock.now += 20
            self.assertFalse(self.call("search", words="x").get("isError"))
        self.clock.now += 20
        self.assertEqual("daily_limit", json.loads(self.call("owed")["content"][0]["text"])["error"])
        self.assertEqual("daily_limit", json.loads(self.call("search", words="x")["content"][0]["text"])["error"])

    def test_a_call_that_answers_with_an_error_gives_its_record_back(self):                                   # X2
        mod("state").set_limits({"calls_per_minute": 600})
        for _ in range(30):
            self.clock.now += 1
            self.assertTrue(self.call("thread_state", place="boom")["isError"])
        for _ in range(20):
            self.clock.now += 1
            self.assertFalse(self.call("read", id="0123456789ab~r1-0001").get("isError"))

    def test_the_default_body_limit_is_large_enough_for_the_longest_wrap(self):
        lim = mod("limits")
        longest = 6000 + 6 * 2000 + 6000 + 300 + 20 * 200 + 200                       # the words wrap_verb lets through
        self.assertGreater(lim.BODY_KB * 1024, 2 * longest)


class AtOnce(ServiceCase):
    """X2: reads that arrive together cannot all pass a check that nothing has counted yet."""

    class Tools:
        @staticmethod
        def register(server, session_for):
            import anyio

            @server.tool(name="read", description="A slow stand-in read.")
            async def read(id: str = "") -> dict:
                session_for(None)
                await anyio.sleep(0.4)
                return {"text": "RECORD"}

    def test_a_hundred_reads_at_once_get_no_more_than_the_days_records(self):
        import asyncio
        import httpx2
        mod("state").set_limits({"calls_per_minute": 600, "records_per_day": 20, "body_kb": 16})
        mod("service").Guard.SLOW_SECONDS = 0
        self.addCleanup(lambda: setattr(mod("service").Guard, "SLOW_SECONDS", 1.5))
        served = self.serve(self.Tools)
        with served:
            raw = Raw(served, self)
            token = raw.sign_in()["access_token"]
            body = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "read", "arguments": {"id": "0123456789ab~r1-0001"}}}
            h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json", "Authorization": "Bearer " + token}

            async def go():
                async with httpx2.AsyncClient(base_url=served.url, timeout=60) as c:
                    return await asyncio.gather(*[c.post("/mcp", json=body, headers=h) for _ in range(100)])
            results = [r.json()["result"] for r in asyncio.run(go())]
        answered = sum(1 for r in results if not r.get("isError"))
        self.assertEqual(20, answered)
        self.assertEqual(80, sum(1 for r in results if r.get("isError")))


class TheReadTrail(support.ToolsCase):
    """A read, through the real tools, hands the service's log its zone and the id it was asked for, and nothing of the record. A thread
    state and a search hand it the zones they asked (X3)."""

    def test_a_read_a_thread_state_and_a_search_report_their_zones_and_the_line_holds_no_text(self):
        import asyncio
        from mcp.server.mcpserver import MCPServer
        from tools import register
        got = []
        server = MCPServer("t")
        session = self.session(readable=("Work", "Knowledge", "docs"))
        register(server, lambda ctx: session, on_read=lambda grant, tool, zone, record, ms: got.append((grant, tool, zone, record, ms)))
        call = lambda name, **a: json.loads(asyncio.run(server.call_tool(name, a)).content[0].text)
        handle = call("places")["handle"]
        found = call("search", words="pallet", handle=handle)
        self.assertEqual([("grant-one", "search", "Work", "")], [g[:4] for g in got])
        tag = re.search(r"\[([0-9a-f]{12}~[^\]]+)\]", found["text"]).group(1)
        record = call("read", id=tag, handle=found["handle"])
        self.assertIn("forty a unit", record["text"] + found["text"])
        self.assertEqual(("grant-one", "read", "Work", tag), got[1][:4])
        line = json.loads(mod("logs").line("read", "g-0123456789ab", "ok", got[1][4], zone=got[1][2], record=got[1][3]))
        self.assertEqual(("Work", tag), (line["zone"], line["record"]))
        for text in ("forty a unit", "Dana", "pallet"):
            self.assertNotIn(text, json.dumps(line))
        call("read", id="r1-abcd", handle=record["handle"])                       # a refusal reads nothing
        self.assertEqual(2, len(got))
        call("thread_state", place="Pricing", handle=record["handle"])
        self.assertEqual(("grant-one", "thread_state", "Work", ""), got[2][:4])
        self.assertEqual(3, len(got))
        call("owed", handle=record["handle"])
        self.assertEqual(("grant-one", "owed", "Work", ""), got[3][:4])
        self.assertEqual("-", json.loads(mod("logs").line("thread_state", "g-0123456789ab", "ok", 1, zone="Work", record=""))["record"])


class TheTrail(ServiceCase):
    """A read leaves a log line with its zone and the id of the record, and never its text."""

    def test_the_line_has_the_zone_and_the_id_and_nothing_of_the_record(self):
        logs = mod("logs")
        logs.write("read", "g-0123456789ab", "ok", 4, zone="Work", record="0123456789ab~r1-0001")
        text = (mod("state").home() / mod("state").LOG_FILE).read_text()
        got = json.loads(text.splitlines()[-1])
        self.assertEqual(("Work", "0123456789ab~r1-0001"), (got["zone"], got["record"]))
        self.assertEqual({"grant", "ms", "outcome", "record", "t", "tool", "zone"}, set(got))

    def test_a_zone_or_an_id_that_is_text_is_replaced_by_a_dash(self):
        line = json.loads(mod("logs").line("read", "g-0123456789ab", "ok", 4, zone="Dana said the price holds\nfor now",
                                           record="Dana said the pallet price holds"))
        self.assertEqual(("-", "-"), (line["zone"], line["record"]))


if __name__ == "__main__":
    unittest.main()
