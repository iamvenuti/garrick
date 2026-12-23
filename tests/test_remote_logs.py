"""Remote access (preview): the call log's reason for an error line (#850).

    cd tests && python3 -m unittest test_remote_logs

Standard library only. A fake home and a fake state folder stand in for this Mac; no service runs and no network is reached.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "extras" / "remote" / "tests"))

from remote_fixture import EXTRA, RemoteCase, mod  # noqa: E402

SERVICE = HERE.parent / "extras" / "remote" / "service.py"


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def error_result(text):
    """A tool result that says it is an error, as the SDK hands it on: content blocks with a text."""
    return Obj(is_error=True, content=[Obj(type="text", text=text)])


class TheReason(RemoteCase):
    def lines(self):
        path = self.state.home() / self.state.LOG_FILE
        return [json.loads(l) for l in path.read_text().splitlines()]

    def test_each_reason_of_the_list_is_written_and_read_back(self):
        logs = mod("logs")
        for reason in logs.REASONS:
            logs.write("search", "g-0123456789ab", "error", 4, reason=reason)
        got = [l for l in self.lines() if l["outcome"] == "error"]
        self.assertEqual(list(logs.REASONS), [l["reason"] for l in got])
        for l in got:
            self.assertEqual({"grant", "ms", "outcome", "reason", "t", "tool"}, set(l))
        self.assertEqual(19, len(logs.REASONS))                       # a new reason is a new test line, on purpose

    def test_a_reason_that_is_not_on_the_list_is_written_as_internal(self):
        logs = mod("logs")
        for said in ("Dana said the price holds", "/Users/dana/Zones/Work/notes.md", "ABCD-1234", "", None, 5, "Bad_Request"):
            logs.write("read", "g-0123456789ab", "error", 4, reason=said)
        self.assertEqual({"internal"}, {l["reason"] for l in self.lines()})
        self.assertNotIn("Dana", (self.state.home() / self.state.LOG_FILE).read_text())

    def test_an_error_line_with_no_reason_says_internal_and_no_other_outcome_has_one(self):
        logs = mod("logs")
        logs.write("search", "g-0123456789ab", "error", 4)
        for outcome in ("ok", "refused", "denied", "started", "stopped", "limited"):
            logs.write("search", "g-0123456789ab", outcome, 4, reason="cancelled")
        got = self.lines()
        self.assertEqual("internal", got[0]["reason"])
        self.assertTrue(all("reason" not in l for l in got[1:]), got)

    def test_a_refusal_is_logged_under_its_code_by_a_fixed_table_and_nothing_else_of_it(self):
        logs = mod("logs")
        table = {"not_signed_in": "not_signed_in", "read_only": "read_only", "needs_confirmation": "needs_confirmation",
                 "not_confirmed": "not_confirmed", "new_context_required": "new_context", "start_new_chat": "stale_handle",
                 "call_places_first": "no_handle", "failed": "internal", "not_available": "refused", "made_up_code": "refused"}
        table.update((code, code) for code in ("sessions_off", "not_this_mac", "bad_name", "too_many", "no_claude", "needs_the_mac", "not_started", "no_session"))      # #952
        for code, reason in table.items():
            said = json.dumps({"error": code, "say": "Dana said the price holds. Call 0171 555 0100."})
            self.assertEqual(reason, logs.reason_of_result(error_result(said)), code)
        for reason in table.values():
            self.assertIn(reason, logs.REASONS)

    def test_the_docs_list_every_reason(self):
        text = (EXTRA.parents[1] / "docs" / "extras" / "remote-access.md").read_text(encoding="utf-8")
        listed = text[text.index("one more word, its reason"):text.index("`bad_request` means")]
        self.assertEqual([], [r for r in mod("logs").REASONS if "`%s`" % r not in listed])

    def test_a_code_that_is_text_never_becomes_a_reason(self):
        logs = mod("logs")
        said = json.dumps({"error": "Dana said the price holds", "say": "x"})
        self.assertEqual("refused", logs.reason_of_result(error_result(said)))
        self.assertEqual("internal", logs.reason_of_result(error_result(json.dumps({"error": {"a": 1}}))))

    def test_a_result_with_no_code_a_bad_input_or_nothing_readable(self):
        logs = mod("logs")
        # R2 (L2): a tool's own answer with no code is a refusal; words are never read for a reason, the framework's own included: the
        # service gives `bad_request` from the validation error's kind, before the words are made (`reason_of_exception`).
        self.assertEqual("refused", logs.reason_of_result(error_result(json.dumps({"text": "No such place."}))))
        self.assertEqual("internal", logs.reason_of_result(error_result("1 validation error for call[search]\n  words missing")))
        self.assertEqual("internal", logs.reason_of_result(error_result("Error executing tool search: validation of the ledger failed")))
        self.assertEqual("internal", logs.reason_of_result(error_result("Error executing tool search: boom for Dana")))
        self.assertEqual("internal", logs.reason_of_result(error_result("[1, 2]")))
        self.assertEqual("internal", logs.reason_of_result(Obj(is_error=True, content=[])))
        self.assertEqual("internal", logs.reason_of_result(Obj(is_error=True)))
        self.assertEqual("internal", logs.reason_of_result({"isError": True}))
        as_dict = {"isError": True, "content": [{"type": "text", "text": json.dumps({"error": "read_only", "say": "x"})}]}
        self.assertEqual("read_only", logs.reason_of_result(as_dict))

    def test_an_exception_is_classified_by_its_kind_and_never_by_its_message(self):
        logs = mod("logs")
        import asyncio

        class ValidationError(Exception):
            pass

        class ToolError(Exception):
            pass

        def wrapped(cause):
            exc = ToolError("Error executing tool search: Dana")
            exc.__cause__ = cause
            return exc

        # R2 (L2): only the framework's validation error, by name, blames the caller; a dropped call is `cancelled`; the rest is Garrick's own.
        self.assertEqual("bad_request", logs.reason_of_exception(wrapped(ValidationError("Dana"))))
        self.assertEqual("bad_request", logs.reason_of_exception(ValidationError("Dana")))
        self.assertEqual("cancelled", logs.reason_of_exception(asyncio.CancelledError()))
        for exc in (TimeoutError("Dana"), asyncio.TimeoutError(), ValueError("Dana"), TypeError("Dana"), KeyError("Dana"), RuntimeError("Dana"),
                    OSError("/Users/dana"), wrapped(KeyError("Dana")), wrapped(None), ToolError("1 validation error for Dana")):
            self.assertEqual("internal", logs.reason_of_exception(exc), repr(exc))
        self.assertIn("cancelled", logs.REASONS)
        self.assertNotIn("timeout", logs.REASONS)                    # nothing writes it any more: a drop is `cancelled`, a slow fault `internal`

    def test_a_validation_error_raised_in_garricks_own_tool_code_is_internal(self):
        """L3: the framework's argument check runs before the tool's function. A validation error raised inside Garrick's own tool code (a
        model of its own data that does not fit) is Garrick's fault, not the caller's, so it is `internal` even wrapped as the framework
        wraps it; one raised by the framework itself stays `bad_request`."""
        logs = mod("logs")

        class ValidationError(Exception):
            pass

        class ToolError(Exception):
            pass

        own = {"ValidationError": ValidationError}
        tool_file = SERVICE.parent / "tools" / "a_tool_of_garricks.py"            # never written: the name the frame carries
        exec(compile("def tool():\n    raise ValidationError('Dana')\n", str(tool_file), "exec"), own)

        def framework(check_first):
            try:
                if check_first:
                    raise ValidationError("words missing for Dana")            # the argument check, in the framework's own frame
                own["tool"]()
            except ValidationError as cause:
                raise ToolError("Error executing tool search: Dana") from cause

        for check_first, want in ((True, "bad_request"), (False, "internal")):
            try:
                framework(check_first)
            except ToolError as exc:
                self.assertEqual(want, logs.reason_of_exception(exc), check_first)
        try:
            own["tool"]()
        except ValidationError as exc:                                          # caught unwrapped, as the service's hook may see it
            self.assertEqual("internal", logs.reason_of_exception(exc))

    def test_the_service_logs_the_reason_of_every_failed_call(self):
        """The middleware that writes the line gives it the reason; the rest of the line is as it was."""
        text = SERVICE.read_text(encoding="utf-8")
        body = re.search(r"async def log_calls.*?server\.middleware\.append\(log_calls\)", text, re.S).group(0)
        self.assertIn("logs.reason_of_result(result)", body)
        self.assertIn("logs.reason_of_exception(exc)", body)
        self.assertIn("reason=reason)", body)
        self.assertNotIn("str(exc)", body)
        self.assertNotIn("repr(exc)", body)
        self.assertIn('flag.get("raised")', body)
        hook = re.search(r"framework_call = server\.call_tool.*?server\.call_tool = call_tool", text, re.S).group(0)    # R2: the kind, where it is still an exception
        self.assertIn('flag["raised"] = logs.reason_of_exception(exc)', hook)
        self.assertNotIn("str(exc)", hook)


if __name__ == "__main__":
    unittest.main()
