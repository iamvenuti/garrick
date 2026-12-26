"""One Telegram message for a session that waits while nobody is at the Mac (#966): telegram_delivery.py's `away`, how
agents_working.py starts it, and the choice in Settings. The bot is a fake on this computer; no message leaves it."""
import datetime as dt
import importlib.util
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
STATUS = REPO / "extras" / "status"
TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(STATUS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fake_cmux  # noqa: E402
import telegram_delivery as td  # noqa: E402
from fixtures import build_workspace, write  # noqa: E402

CHAT = 4242
TOKEN = "123:SECRET"
LINK = "https://iamvenuti.github.io/garrick/voice/"
NOON = dt.datetime(2026, 10, 14, 12, 0).timestamp()
LOCKED, IDLE, HERE = (0.0, True), (301.0, False), (12.0, False)


MAC_NOTICE = 1 if sys.platform == "darwin" else 0            # what osascript is asked for one wait: nothing on another system


def setUpModule():
    fake_cmux.start()


def tearDownModule():
    fake_cmux.stop()


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def senders(folder):
    """The processes that still name `folder`: the message goes out in one of its own, which writes its record there."""
    r = subprocess.run(["ps", "-A", "-o", "args="], capture_output=True, text=True, errors="replace", check=True)
    return [line for line in r.stdout.splitlines() if folder in line]


def clean_away(tmp):
    """Remove the test's folder, once the process that sends has ended: the test may have seen what it needs while it still runs."""
    folder, until = str(Path(tmp.name).resolve()), time.time() + 30
    while senders(folder):
        if time.time() > until:
            raise AssertionError("still running after 30 seconds: %s" % senders(folder))
        time.sleep(0.1)
    tmp.cleanup()


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeBot:
    """The Bot API on localhost: it counts what it was asked and answers `code`."""

    def __init__(self):
        self.sent, self.code, self.hang = [], 200, 0
        bot = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                bot.sent.append(dict(body, method=self.path.rsplit("/", 1)[-1]))
                time.sleep(bot.hang)
                data = json.dumps({"ok": bot.code == 200, "error_code": bot.code, "result": {"message_id": len(bot.sent)}}).encode()
                try:
                    self.send_response(bot.code)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass
        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(clean_away, tmp)
        self.base = Path(tmp.name).resolve()
        self.ws = self.base / "Workspace"
        build_workspace(self.ws)
        self.bot = FakeBot()
        self.addCleanup(self.bot.close)
        self.config = self.base / "telegram.json"
        self.pair()
        p = mock.patch.dict(os.environ, {"GARRICK_TELEGRAM_CONFIG": str(self.config)})
        p.start()
        self.addCleanup(p.stop)
        self.save(phone=True)

    def pair(self, **more):
        write(self.config, json.dumps(dict({"workspace": str(self.ws), "chat_id": CHAT, "api_base": self.bot.url}, **more)))

    def save(self, **notices):
        write(self.ws / "System" / "garrick-settings.json", json.dumps({"notifications": notices}))

    def row(self, sid="s1", ago=120, **more):
        return dict({"id": sid, "agent": "claude", "folder": str(self.ws / "Zones" / "Work" / "Acme Review" / "Threads" / "Pricing"),
                     "thread": "Acme Review, Pricing", "state": "waiting", "waiting_for": "a question", "since": iso(NOON - ago),
                     "where": "cmux"}, **more)

    def away(self, *rows, seen=LOCKED, now=NOON, token=TOKEN, env=None):
        return td.away(list(rows), self.ws, now=now, seen=lambda: seen, token=lambda: token, env=env if env is not None else {})

    def record(self):
        return json.loads((self.ws / "System" / "generated" / "notifications" / "away.json").read_text())


class TestTheRule(Case):
    def test_locked_or_five_minutes_idle_sends_one_message_to_the_paired_chat(self):
        for n, seen in enumerate((LOCKED, IDLE), 1):
            with self.subTest(seen=seen):
                self.assertEqual("sent", self.away(self.row("s%d" % n), seen=seen, now=NOON + n * 3600))
                self.assertEqual(n, len(self.bot.sent))
        self.assertEqual({CHAT}, {m["chat_id"] for m in self.bot.sent})
        self.assertEqual("Waiting on you: Acme Review, Pricing, for a question.\n\nTalk to Claude: " + LINK, self.bot.sent[0]["text"])

    def test_back_or_never_away_sends_nothing(self):
        for seen in (HERE, (299.9, False)):
            self.assertEqual("here", self.away(self.row(), seen=seen))
        self.assertEqual([], self.bot.sent)
        self.assertEqual("sent", self.away(self.row(), seen=IDLE))              # still open once the user has gone

    def test_what_cannot_be_read_sends_nothing(self):
        self.assertEqual("here", self.away(self.row(), seen=None))
        self.assertEqual("nothing new", self.away(self.row(since="soon")))
        self.assertEqual([], self.bot.sent)

    def test_a_record_that_is_there_and_does_not_read_sends_nothing(self):
        self.assertEqual("sent", self.away(self.row()))
        path = self.ws / "System" / "generated" / "notifications" / "away.json"
        for n, broken in enumerate((b"{broken", b"[]", b"null", b"", b"\xff\xfe"), 1):
            with self.subTest(broken=broken):
                path.write_bytes(broken)
                self.assertEqual("no record", self.away(self.row(), now=NOON + n * 1200))
                self.assertEqual((1, broken), (len(self.bot.sent), path.read_bytes()))

    def test_an_answered_wait_sends_nothing_and_one_just_begun_is_left_a_minute(self):
        self.assertEqual("nothing new", self.away(self.row(state="working"), self.row("s2", state="idle")))
        self.assertEqual("nothing new", self.away(self.row(ago=20)))
        self.assertEqual([], self.bot.sent)

    def test_off_unpaired_quiet_or_not_the_users_own_sends_nothing_and_reads_nothing(self):
        reads = []
        look = lambda: reads.append(1) or LOCKED
        go = lambda env=None, now=NOON: td.away([self.row()], self.ws, now=now, seen=look, token=lambda: reads.append(2) or TOKEN, env=env or {})
        self.assertEqual("quiet", go(now=dt.datetime(2026, 10, 14, 23, 0).timestamp()))
        self.assertEqual("not here", go({"GARRICK_HEADLESS": "1"}))
        self.assertEqual("not here", go({"GARRICK_BACKGROUND": "1"}))
        self.assertEqual("not here", go({"GARRICK_NOTIFY_CMD": "/bin/true"}))
        for bad in ({"chat_id": 0}, {"chat_id": -100123}, {"chat_id": True}, {"chat_id": "4242"}, {"workspace": str(self.base / "Other")}, {"workspace": ""}):
            with self.subTest(bad=bad):
                self.pair(**bad)
                self.assertEqual("not paired", go())
        self.config.unlink()
        self.assertEqual("not paired", go())
        self.pair()
        for off in ({}, {"phone": False}, {"phone": "yes"}, {"phone": 1}, {"phone": True, "tell": {"needs-you": False}}):
            with self.subTest(off=off):
                self.save(**off)
                self.assertEqual("off", go())
        self.assertEqual(([], []), (reads, self.bot.sent))

    def test_quiet_hours_over_a_wait_still_open_is_told(self):
        late = dt.datetime(2026, 10, 14, 23, 0).timestamp()
        row = self.row(since=iso(late - 600))
        self.assertEqual("quiet", self.away(row, now=late))
        self.assertEqual("sent", self.away(row, now=late + 8 * 3600 + 60))


class TestOnce(Case):
    def test_one_wait_is_told_once_also_after_a_restart_or_a_blink(self):
        self.assertEqual("sent", self.away(self.row()))
        for later in (60, 3600, 86000):
            self.assertEqual("nothing new", self.away(self.row(), now=NOON + later))
        self.assertEqual("nothing new", self.away(now=NOON + 7200))                 # the row is gone for one minute, and back
        self.assertEqual("nothing new", self.away(self.row(), now=NOON + 7260))
        fresh = _load("garrick_delivery_after_restart", STATUS / "telegram_delivery.py")
        self.assertEqual("nothing new", fresh.away([self.row()], self.ws, now=NOON + 7300, seen=lambda: LOCKED, token=lambda: TOKEN, env={}))
        self.assertEqual(1, len(self.bot.sent))

    def test_a_later_wait_of_the_same_session_is_told(self):
        self.away(self.row())
        self.assertEqual("sent", self.away(self.row(since=iso(NOON + 3000)), now=NOON + 3600))

    def test_a_crash_between_the_record_and_the_send_loses_the_message_and_never_repeats_it(self):
        def die():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            td.away([self.row()], self.ws, now=NOON, seen=lambda: LOCKED, token=die, env={})
        self.assertEqual(["sending"], [v["state"] for v in self.record().values()])
        for later in (60, 1800, 7200):
            self.assertEqual("nothing new", self.away(self.row(), now=NOON + later))
        self.assertEqual([], self.bot.sent)

    def test_a_record_that_cannot_be_written_sends_nothing(self):
        lib = td.notices(self.ws)
        with mock.patch.object(lib, "_write_json", side_effect=OSError), mock.patch.object(td, "notices", return_value=lib):
            self.assertEqual("no record", self.away(self.row()))
        self.assertEqual([], self.bot.sent)

    def test_a_minute_that_overlaps_the_one_before_sends_nothing(self):
        import fcntl
        folder = self.ws / "System" / "generated" / "notifications"
        folder.mkdir(parents=True, exist_ok=True)
        with open(str(folder / "away.lock"), "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertEqual("busy", self.away(self.row()))
        self.assertEqual("sent", self.away(self.row()))

    def test_several_waits_are_one_message_and_the_next_ones_wait_a_quarter_of_an_hour(self):
        rows = [self.row("s%d" % n, ago=600 - n, thread="Acme Review, Part %d" % n) for n in range(5)]
        self.assertEqual("sent", self.away(*rows))
        said = self.bot.sent[0]["text"]
        self.assertIn("5 sessions are waiting on you:\n- Acme Review, Part 0, for a question\n", said)
        self.assertIn("- and 2 more\n", said)
        self.assertNotIn("Part 3", said)
        late = [self.row("n1", ago=-60), self.row("n2", ago=-400)]
        self.assertEqual("too soon", self.away(*(rows + late), now=NOON + 600))
        self.assertEqual("sent", self.away(*(rows + late), now=NOON + 901))
        self.assertEqual(2, len(self.bot.sent))
        self.assertIn("2 sessions", self.bot.sent[1]["text"])


class TestAFailedSend(Case):
    def test_a_refusal_is_tried_three_times_and_no_more(self):
        self.bot.code = 403
        self.assertEqual(["unsent"] * 3 + ["nothing new"] * 3, [self.away(self.row(), now=NOON + 60 * n) for n in range(6)])
        self.assertEqual(3, len(self.bot.sent))

    def test_no_token_and_no_network_are_bounded_too(self):
        self.assertEqual(["unsent"] * 3 + ["nothing new"], [self.away(self.row(), now=NOON + 60 * n, token=None) for n in range(4)])
        self.pair(api_base="http://127.0.0.1:9")
        self.assertEqual(["unsent"] * 3 + ["nothing new"], [self.away(self.row("s2"), now=NOON + 60 * n) for n in range(4)])

    def test_one_that_may_have_gone_is_never_sent_again(self):
        self.bot.code = 500
        self.assertEqual("uncertain", self.away(self.row()))
        self.bot.code = 200
        self.assertEqual("nothing new", self.away(self.row(), now=NOON + 3600))
        self.assertEqual(1, len(self.bot.sent))

    def test_the_token_is_in_no_record_and_no_answer(self):
        self.bot.code = 500
        said = self.away(self.row())
        for f in (self.ws / "System" / "generated").rglob("*"):
            if f.is_file():
                self.assertNotIn(TOKEN, f.read_text())
        self.assertNotIn(TOKEN, said)


class TestWhatItSays(Case):
    def test_it_names_what_the_macs_notice_names_and_never_free_text(self):
        secret = "Should we tell Birch & Co about the discount?"
        self.away(self.row(waiting_for=secret, message=secret, question=secret))
        self.assertNotIn("Birch", self.bot.sent[0]["text"])
        self.assertIn("Acme Review, Pricing, for an answer.", self.bot.sent[0]["text"])

    def test_a_session_outside_the_workspace_is_not_named(self):
        self.away(self.row(folder="/elsewhere/Birch merger", thread="Birch merger"))
        self.assertIn("A session outside your workspace, for a question.", self.bot.sent[0]["text"])
        self.assertNotIn("Birch", self.bot.sent[0]["text"])

    def test_the_link_is_the_one_constant_with_nothing_added(self):
        self.assertEqual(LINK, td.VOICE_LINK)
        self.away(self.row("s1"), self.row("s2"))
        self.assertTrue(self.bot.sent[0]["text"].endswith(LINK))
        self.assertEqual(1, self.bot.sent[0]["text"].count("http"))


class TestPresence(unittest.TestCase):
    """What the IO registry says, from a stand-in for ioreg."""

    def read(self, idle='      "HIDIdleTime" = 301000000000\n', root=None, code=0):
        root = {"IOConsoleLocked": False, "IOConsoleUsers": [{"kCGSSessionUserIDKey": os.getuid()}]} if root is None else root
        raw = root if isinstance(root, bytes) else plistlib.dumps(root)

        def run(args, **kw):
            text = "HIDIdleTime" in args
            return subprocess.CompletedProcess(args, code, idle if text else raw, "" if text else b"")
        with mock.patch.object(td.subprocess, "run", run):
            return td.presence()

    def test_both_are_read(self):
        self.assertEqual((301.0, False), self.read())
        self.assertEqual((301.0, True), self.read(root={"IOConsoleLocked": True}))
        self.assertEqual((301.0, True), self.read(root={"IOConsoleLocked": False, "IOConsoleUsers": [
            {"kCGSSessionUserIDKey": os.getuid(), "CGSSessionScreenIsLocked": True}]}))
        self.assertEqual((2.0, False), self.read(idle='"HIDIdleTime" = 900000000000\n"HIDIdleTime" = 2000000000\n'))   # the least of several

    def test_either_one_missing_reads_as_none(self):
        for more in ({"idle": ""}, {"root": {"IOConsoleUsers": []}}, {"root": {"IOConsoleLocked": "no"}}, {"root": b"not a plist"},
                     {"root": b"<?xml version='1.0'?><plist><dict>"}, {"code": 1}):
            with self.subTest(more=more):
                self.assertIsNone(self.read(**more))
        with mock.patch.object(td.subprocess, "run", side_effect=OSError):
            self.assertIsNone(td.presence())


class TestOnceAMinute(Case):
    """agents_working.py as the app runs it, with stand-ins for ioreg, security and osascript first on PATH."""

    def setUp(self):
        super().setUp()
        self.home = self.base / "home"
        write(self.home / ".claude" / "projects" / "-x" / "s1.jsonl", "\n".join(json.dumps(r) for r in (
            {"type": "user", "cwd": self.row()["folder"], "message": {"content": "go"}},
            {"type": "assistant", "timestamp": iso(time.time() - 300),
             "message": {"content": [{"type": "tool_use", "id": "t", "name": "AskUserQuestion", "input": {}}]}})) + "\n")
        for tool in ("notifications.py", "garrick_lib.py"):
            write(self.ws / "System" / "tools" / tool, (TOOLS / tool).read_text(encoding="utf-8"))
        self.bin = self.base / "bin"
        self.locked(True)
        self.tool("security", 'echo security >> "%s/asked"; echo %s' % (self.base, TOKEN))
        self.tool("osascript", 'echo notice >> "%s/notices"' % self.base)

    def tool(self, name, body):
        write(self.bin / name, "#!/bin/sh\n%s\n" % body)
        os.chmod(str(self.bin / name), 0o755)

    def locked(self, on):
        self.tool("ioreg", 'case "$*" in *HIDIdleTime*) echo \'"HIDIdleTime" = 1000000\';; *) cat <<X\n%s\nX\n;; esac'
                  % plistlib.dumps({"IOConsoleLocked": on}).decode())

    def minute(self):
        env = dict(os.environ, GARRICK_HOME=str(self.home), PATH="%s:%s" % (self.bin, os.environ["PATH"]))
        for k in ("GARRICK_HEADLESS", "GARRICK_BACKGROUND", "GARRICK_NOTIFY", "GARRICK_NOTIFY_CMD", "GARRICK_WORKSPACE"):
            env.pop(k, None)
        began = time.time()
        subprocess.run([sys.executable, str(STATUS / "agents_working.py"), "--json", "--workspace", str(self.ws), "--notify"],
                       env=env, capture_output=True, timeout=60)
        return time.time() - began

    def settle(self, n, wait=8):
        end = time.time() + wait
        while time.time() < end and len(self.bot.sent) < n:
            time.sleep(0.05)
        return len(self.bot.sent)

    def notices(self):
        f = self.base / "notices"
        return len(f.read_text().split()) if f.exists() else 0

    def awake(self, **more):
        self.save(quiet={"on": False}, **more)

    def test_a_wait_with_the_mac_locked_sends_one_message_and_the_macs_notice_goes_as_before(self):
        self.awake(phone=True)
        self.minute()
        self.assertEqual(1, self.settle(1))
        self.minute()
        time.sleep(1)
        self.assertEqual((1, MAC_NOTICE), (len(self.bot.sent), self.notices()))

    def test_with_the_choice_off_nothing_is_asked_of_the_bot_or_the_keychain(self):
        self.awake()
        self.minute()
        time.sleep(1.5)
        self.assertEqual((0, MAC_NOTICE), (len(self.bot.sent), self.notices()))
        self.assertFalse((self.base / "asked").exists())

    def test_at_the_mac_no_message(self):
        self.awake(phone=True)
        self.locked(False)
        self.minute()
        time.sleep(1.5)
        self.assertEqual((0, MAC_NOTICE), (len(self.bot.sent), self.notices()))

    def test_a_bot_that_does_not_answer_holds_nothing(self):
        self.awake(phone=True)
        self.bot.hang = 6
        took = self.minute()
        self.assertLess(took, 5)
        self.assertEqual((1, MAC_NOTICE), (self.settle(1), self.notices()))


class TestTheChoice(Case):
    def setUp(self):
        super().setUp()
        self.pa = _load("garrick_page_action_phone", STATUS / "page_action.py")
        self.view = _load("garrick_view_settings_phone", TOOLS / "view_settings.py")
        self.save()

    def choose(self, on, via="page", **more):
        return self.pa.perform(self.ws, dict({"verb": "channel-answers", "channel": "telegram", "away": on}, **more),
                               self.pa.ops_lib(self.ws), via=via)[0]

    def kept(self):
        return json.loads((self.ws / "System" / "garrick-settings.json").read_text()).get("notifications", {})

    def test_off_by_default_on_and_off_again_and_the_document_says_so(self):
        doc = lambda: self.view.notifications(self.ws, {}, STATUS)
        self.assertEqual((False, True), (doc()["settings"]["phone"], doc()["phone_paired"]))
        out = self.choose(True)
        self.assertTrue(out["ok"], out)
        self.assertIs(True, self.kept()["phone"])
        self.assertTrue(doc()["settings"]["phone"])
        self.assertNotIn(str(CHAT), json.dumps(doc()))
        self.assertTrue(self.choose(False)["ok"])
        self.assertIs(False, self.kept()["phone"])

    def test_not_paired_cannot_be_turned_on_and_can_be_turned_off(self):
        self.assertTrue(self.choose(True)["ok"])
        self.config.unlink()
        self.assertFalse(self.view.notifications(self.ws, {}, STATUS)["phone_paired"])
        self.assertTrue(self.choose(False)["ok"])
        out = self.choose(True)
        self.assertFalse(out["ok"])
        self.assertIn("No Telegram chat is paired", out["say"])
        self.assertIs(False, self.kept()["phone"])

    def test_nobody_but_the_app_may_turn_it_on(self):
        for via in ("ask", "session", "remote", "outbox"):
            with self.subTest(via=via):
                self.assertFalse(self.choose(True, via=via)["ok"])
                self.assertFalse(self.pa.perform(self.ws, {"verb": "settings", "notifications": {"tell": {}, "phone": True}},
                                                 self.pa.ops_lib(self.ws), via=via)[0]["ok"])
        self.assertNotIn("phone", self.kept())

    def test_what_is_no_choice_is_refused(self):
        for bad in ({"away": "yes"}, {"away": None}, {"away": 1}, {"away": True, "channel": "ask"}, {"away": True, "answers": "fuller"}):
            with self.subTest(bad=bad):
                self.assertFalse(self.choose(True, **bad)["ok"])
        self.assertNotIn("phone", self.kept())

    def test_saving_the_other_notices_keeps_it(self):
        self.choose(True)
        self.assertTrue(self.pa.perform(self.ws, {"verb": "settings", "notifications": {"tell": {"finished": False}, "after": 4, "quiet": {"on": True}}},
                                        self.pa.ops_lib(self.ws), via="page")[0]["ok"])
        self.assertIs(True, self.kept()["phone"])
        self.assertEqual(4, self.kept()["after"])
        self.choose(False)
        self.assertEqual(4, self.kept()["after"])


if __name__ == "__main__":
    unittest.main()
