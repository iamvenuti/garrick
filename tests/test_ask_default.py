"""Ask on a default install (#1042): the installer and the update put agent.py and its deny list
beside the app's files, and where Ask cannot run it calls nothing and says why. Offline: no model
is called, and the assistant is test_ask's stand-in.
"""

from __future__ import annotations

import importlib.util
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install started here reaches this Mac's home
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from shared_install import SharedInstall  # noqa: E402
from test_ask import FAKE_CLAUDE  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
APP = REPO / "extras" / "status" / "app"
PLACED = ("agent.py", "headless-settings.json")


def environment(base, jobs=None):
    env = dict(os.environ, HOME=str(base / "home"), GARRICK_JOBS_DIR=str(jobs or base / "jobs"), GARRICK_NO_OUTSIDE="1",
               GARRICK_INSTALL_NO_PAGE="1", GIT_CONFIG_GLOBAL=str(base / "home" / ".gitconfig"), PYTHONDONTWRITEBYTECODE="1")
    for k in ("GARRICK_HARNESS", "GARRICK_CMUX"):
        env.pop(k, None)
    return env


def make(base):
    (base / "home").mkdir()
    # git's own housekeeping, left running after an install, would repack the shared master behind the hash.
    (base / "home" / ".gitconfig").write_text("[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
    (base / "cfg.json").write_text(json.dumps({"owner": {"name": "Sam Rivera", "description": "Consulting"},
                                               "zones": [{"name": "Work"}, {"name": "Personal"}]}))
    subprocess.run([sys.executable, str(REPO / "install.py"), "--config", str(base / "cfg.json"), "--target", str(base / "ws")],
                   env=environment(base), check=True, capture_output=True, text=True)


SHARED = SharedInstall(make)


def setUpModule():
    SHARED.make()


def tearDownModule():
    SHARED.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.base = SHARED.copy()
        self.addCleanup(SHARED.release)
        self.ws = self.base / "ws"
        self.status = self.ws / "System" / "status"
        self.jobs = Path(tempfile.mkdtemp(prefix="g")).resolve()          # short: the Ask server's socket sits in it
        self.addCleanup(shutil.rmtree, str(self.jobs), True)
        self.env = environment(self.base, self.jobs)
        self.ran = self.base / "ran"
        (self.base / "bin").mkdir()
        self.claude = self.base / "bin" / "claude"
        self.env.update(GARRICK_CLAUDE=str(self.claude), FAKE_ARGS=str(self.ran),
                        FAKE_ANSWERS=str(self.base / "answers.json"))
        (self.base / "answers.json").write_text(json.dumps(["Nothing is open yet."] * 4))
        self.addCleanup(self.ask, "stop")

    def install_assistant(self):
        self.claude.write_text(FAKE_CLAUDE)
        self.claude.chmod(self.claude.stat().st_mode | stat.S_IXUSR)

    def ask(self, op, *words):
        args = [op] + (["--", " ".join(words)] if words else [])
        r = subprocess.run([sys.executable, str(self.status / "ask.py"), "--workspace", str(self.ws), "--json"] + args,
                           env=self.env, cwd=str(self.ws), capture_output=True, text=True, timeout=120)
        lines = r.stdout.strip().splitlines()
        self.assertTrue(lines, r.stderr)
        return json.loads(lines[-1])

    def nothing_called(self, sentence):
        for op in ("keep", "warm"):
            self.assertEqual(sentence, self.ask(op)["say"], op)
        self.assertEqual(sentence, self.ask("ask", "what", "is", "open")["say"])
        self.assertFalse(Path(str(self.ran)).exists(), "the assistant was run")
        self.assertFalse((self.jobs / "ledger.jsonl").exists())
        self.assertEqual([], list(self.jobs.glob("ask-*.sock")))


def sentences():
    spec = importlib.util.spec_from_file_location("garrick_ask_default", REPO / "extras" / "status" / "ask.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestPlaced(Case):
    def test_the_two_files_are_the_jobs_extras_and_the_jobs_extra_is_not_installed(self):
        for name in PLACED:
            self.assertEqual((REPO / "extras" / "jobs" / name).read_bytes(), (self.status / name).read_bytes(), name)
        self.assertFalse((self.ws / "System" / "jobs").exists())
        listed = subprocess.run(["git", "-C", str(self.ws), "ls-files", "System/status"], capture_output=True, text=True).stdout
        for name in PLACED:
            self.assertIn("System/status/" + name, listed)

    def test_an_update_puts_them_where_an_earlier_release_had_none(self):
        stamp = self.ws / "System" / "garrick-version.json"
        data = json.loads(stamp.read_text())
        for name in PLACED:
            (self.status / name).unlink()
            del data["files"]["System/status/" + name]
        stamp.write_text(json.dumps(data))
        for args in (["add", "-A"], ["-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "as before"]):
            subprocess.run(["git", "-C", str(self.ws)] + args, env=self.env, check=True)
        r = subprocess.run([sys.executable, str(REPO / "install.py"), "--update", str(self.ws), "--apply"],
                           env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        for name in PLACED:
            self.assertEqual((REPO / "extras" / "jobs" / name).read_bytes(), (self.status / name).read_bytes(), name)
        self.assertFalse((self.ws / "System" / "jobs").exists())


class TestAsk(Case):
    def test_a_question_is_answered_with_no_extra_installed(self):
        self.install_assistant()
        self.assertEqual("Nothing is open yet.", self.ask("ask", "what", "is", "open")["say"])
        ledger = [json.loads(x) for x in (self.jobs / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(["ask"], [e["job"] for e in ledger])
        argv = json.loads(Path(str(self.ran)).read_text())
        self.assertEqual(str(self.status / "headless-settings.json"), argv[argv.index("--settings") + 1])

    def test_no_assistant_calls_nothing_until_one_is_installed(self):
        why = sentences().NO_ASSISTANT % "Claude Code"
        self.nothing_called(why)
        self.install_assistant()
        self.assertEqual("Nothing is open yet.", self.ask("ask", "what", "is", "open")["say"])

    def test_missing_files_call_nothing(self):
        self.install_assistant()
        (self.status / "agent.py").unlink()
        self.nothing_called(sentences().NO_FILES)

    def test_without_the_deny_list_nothing_is_called(self):
        self.install_assistant()
        profile = self.status / "headless-settings.json"
        short = json.loads(profile.read_text())
        short["permissions"]["deny"].remove("Bash(git push:*)")
        for text in (None, "{ not json", "{}", json.dumps(short)):
            with self.subTest(text=(text or "missing")[:20]):
                if text is None:
                    profile.unlink()
                else:
                    profile.write_text(text)
                self.nothing_called(sentences().NO_LIST)

    def test_switched_off_stays_off(self):
        (self.ws / "System" / "garrick-settings.json").write_text(json.dumps({"ask": False}))
        self.install_assistant()
        self.assertIn("off", self.ask("keep")["say"].lower())
        self.assertFalse(Path(str(self.ran)).exists())

    def test_the_jobs_extra_added_later_is_used_with_the_same_ledger(self):
        self.install_assistant()
        self.ask("ask", "what", "is", "open")
        self.ask("stop")
        shutil.copytree(REPO / "extras" / "jobs", self.ws / "System" / "jobs")
        self.ask("ask", "what", "is", "open")
        argv = json.loads(Path(str(self.ran)).read_text())
        self.assertEqual(str(self.ws / "System" / "jobs" / "headless-settings.json"), argv[argv.index("--settings") + 1])
        ledger = [json.loads(x) for x in (self.jobs / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(["ask", "ask"], [e["job"] for e in ledger])


class TestTheAppSaysTheSame(unittest.TestCase):
    def test_the_apps_list_and_sentences_are_ask_pys_and_agent_pys(self):
        swift = (APP / "AppAskSupport.swift").read_text(encoding="utf-8")
        spec = importlib.util.spec_from_file_location("garrick_agent_default", REPO / "extras" / "jobs" / "agent.py")
        agent = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent)
        held = swift.split("let askCoreDeny = [", 1)[1].split("\n]", 1)[0]
        self.assertEqual(list(agent.CORE_DENY), re.findall(r'"([^"]+)"', held))
        ask = sentences()
        for words in (ask.NO_FILES, ask.NO_LIST, ask.NO_ASSISTANT.split(" %s ", 1)[1]):
            self.assertIn(words, swift)

    def test_the_app_calls_and_holds_nothing_where_ask_cannot_run(self):
        swift = "".join(p.read_text(encoding="utf-8") for p in APP.glob("App*.swift"))
        self.assertIn('func askTick() -> String? { askReady() ? "keep" : (askKept ? "stop" : nil) }', swift)
        self.assertIn("let wanted = askReady() && !checking && !recording ? askSpec() : nil", swift)


if __name__ == "__main__":
    unittest.main()
