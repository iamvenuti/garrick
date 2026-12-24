"""The weight of a `save` (#963). test_limits.py tests the limits."""
from __future__ import annotations

import json
import sys
import unittest

sys.dont_write_bytecode = True

import tools_support  # noqa: E402,F401
from remote_fixture import mod  # noqa: E402
from service_fixture import Raw, ServiceCase  # noqa: E402
from test_limits import Clock  # noqa: E402


class AListCountsItsChanges(ServiceCase):
    def test_the_weight_of_a_call(self):
        lim = mod("limits")
        self.assertEqual(1, lim.weight("prepare", {"changes": [{}] * 5}))
        self.assertEqual([1, 4, 10, 10, 1], [lim.weight("save", {"changes": c}) for c in ({}, [{}] * 4, [{}] * 90, "[{}]", [])])
        self.assertEqual(10, lim.weight("save", None))
        from tools import saves
        self.assertEqual(saves.MOST, lim.MOST_CHANGES)

    def test_a_list_over_the_limit_counts_nothing(self):
        lim, clock = mod("limits"), Clock()
        b = lim.Budget(lambda: {"calls_per_minute": 10}, clock)
        self.assertIsNone(b.call("g", 7))
        self.assertEqual("slow_down", b.call("g", 4)[0])
        self.assertIsNone(b.call("g", 3))
        self.assertEqual("slow_down", b.call("g")[0])
        clock.now += 61
        self.assertIsNone(b.call("g", 10))
        few = lim.Budget(lambda: {"calls_per_minute": 5}, clock)
        self.assertEqual(("list_too_long", lim.LIST_SAY, 0), few.call("g", 6))
        self.assertNotIn("list_too_long", mod("logs").REFUSAL_REASON)               # `too_many` is the code of the sessions, and theirs alone
        self.assertIn("too_many", mod("logs").REFUSAL_REASON)
        self.assertIsNone(few.call("g", 5))

    def test_the_seconds_to_wait(self):
        lim, clock = mod("limits"), Clock()
        b = lim.Budget(lambda: {"calls_per_minute": 5}, clock)
        start = clock.now
        for n in range(5):
            clock.now = start + 10 * n
            self.assertIsNone(b.call("g"))
        self.assertEqual(start + 20 + 60 - clock.now + 1, b.call("g", 3)[2])
        clock.now = start + 20 + 61
        self.assertIsNone(b.call("g", 3))

    def test_through_the_service(self):
        class Tools:
            @staticmethod
            def register(server, session_for):
                @server.tool(name="save", description="A stand-in save.")
                async def save(changes: list) -> dict:
                    session_for(None)
                    return {"state": "saved"}
        mod("state").set_limits({"calls_per_minute": 12})
        served = self.serve(Tools)
        with served:
            raw = Raw(served, self)
            token = raw.sign_in()["access_token"]

            def ask(n):
                params = dict(name="save", arguments={"changes": [{"verb": "park"}] * n})
                body = dict(params=params, method="tools/call")
                body.update(id=1, jsonrpc="2.0")
                return raw.mcp(token, body=body).json()["result"]
            self.assertFalse(ask(10).get("isError"))
            self.assertEqual("slow_down", json.loads(ask(3)["content"][0]["text"])["error"])
            self.assertFalse(ask(2).get("isError"))


if __name__ == "__main__":
    unittest.main()
