"""#830: a role change refused while remote access is on or paused says its own sentence, as the line a person sees.

    cd tests && python3 -m unittest test_role_refusal

The reply the helper prints (`page_action.py --via page`, `main()` run as the app runs it) carries a plain row whose band is the
refusal's sentence, so the app's toast says it and not "This did not finish." Nothing is written: this computer's role file is
as it was, and the service switch is as it was. The extra is a fixture in a temporary folder, with a fake HOME.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True

import test_page_action as tpa  # noqa: E402
from test_remote_settings import Case  # noqa: E402

SENTENCE = "Turn remote access off first. A laptop copy cannot serve it."


class TestTheRoleRefusal(Case):
    def run_main(self, request):
        """The reply `main()` prints for a request from the page's own route (the app is the parent there; a test says so)."""
        out = io.StringIO()
        with mock.patch.object(tpa.pa, "page_route", return_value=True), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(request))), \
                contextlib.redirect_stdout(out):
            tpa.pa.main(["--workspace", str(self.root), "--via", "page"])
        return json.loads(out.getvalue())

    def test_the_reply_carries_a_plain_row_that_is_the_sentence(self):
        self.install()
        self.turn_on()
        self.role("server", name="mini")
        role_file = self.home / ".config" / "garrick" / "machine.json"
        before = role_file.read_text()
        for state in ("on", "paused"):
            self.state.set_status(state)
            out = self.run_main({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
            self.assertFalse(out["ok"], out)
            self.assertEqual(SENTENCE, out["say"])
            self.assertEqual(SENTENCE, out["plain"]["say"], out)                # the line the app's toast says
            self.assertEqual(SENTENCE, out["plain"]["band"], out)
            self.assertNotEqual("This did not finish.", out["plain"]["band"])
            self.assertEqual("role-remote", out["plain"]["code"])
            self.assertEqual(before, role_file.read_text())                      # nothing was written
            self.assertEqual(state, self.state.settings()["status"])             # the service switch is as it was
            self.assertEqual(state, out["remote_view"]["status"])                # the panel still comes back

    def test_a_role_change_that_is_allowed_has_no_plain_row(self):
        self.install()
        self.turn_on()
        self.role("server", name="mini")
        self.state.set_status("off")
        out = self.run_main({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        self.assertTrue(out["ok"], out)
        self.assertNotIn("plain", out)

    def test_a_second_read_of_the_view_that_fails_still_gives_the_sentence(self):
        """L5: the view is read twice (to see the status, then for the reply). When the second read gives none, the refusal has no reply of its own and the
        sentence still comes back, not a crash row."""
        self.install()
        self.turn_on()
        self.role("server", name="mini")
        self.state.set_status("on")
        real = tpa.pa.remote_view
        calls = []

        def view(ws, mod=None):
            calls.append(1)
            return real(ws, mod) if len(calls) == 1 else None
        with mock.patch.object(tpa.pa, "remote_view", side_effect=view):
            out = self.run_main({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        self.assertFalse(out["ok"], out)
        self.assertEqual(SENTENCE, out["say"])
        self.assertEqual(SENTENCE, out["plain"]["band"], out)
        self.assertEqual("role-remote", out["plain"]["code"])


if __name__ == "__main__":
    unittest.main()
