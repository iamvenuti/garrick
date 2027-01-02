"""The release notice and the one-step update: System/tools/release.py, the
helpers in garrick_lib.py, `check.py --version` and the status page's line.

    python3 -m unittest discover -s tests

No test reaches the network: urllib's urlopen is replaced by a fake that
records each request and answers from the test.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

from fixtures import build_workspace, write  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
STATUS = REPO / "extras" / "status" / "status.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = load("garrick_release", TOOLS / "release.py")
status = load("garrick_status_for_release", STATUS)

CHANGELOG = "# Changelog\n\n## [Unreleased]\n\n## [0.15.2] - 2026-10-10\n\nNotes.\n\n## [0.15.1] - 2026-10-09\n"


import fake_cmux  # noqa: E402
import page_source  # noqa: E402

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)


def setUpModule():
    fake_cmux.start()          # the page asks cmux which sessions are open: it gets a fake, never an installed one


def tearDownModule():
    fake_cmux.stop()


class Reply:
    def __init__(self, data):
        self.data = data

    def read(self, n=-1):
        return self.data if n < 0 else self.data[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeNet:
    """Stands in for urllib.request.urlopen: answers by URL, records requests."""

    def __init__(self, answers=None, fail=None):
        self.answers = answers or {}
        self.fail = fail
        self.requests = []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        if self.fail:
            raise self.fail
        for prefix, data in self.answers.items():
            if req.full_url.startswith(prefix):
                return Reply(data)
        raise urllib.error.URLError("no answer for %s" % req.full_url)


def latest(tag="v0.16.0"):
    return json.dumps({"tag_name": tag, "html_url": "https://github.com/iamvenuti/garrick/releases/tag/" + tag,
                       "published_at": "2026-11-02T10:00:00Z", "body": "notes"}).encode()


class ReleaseCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.root = build_workspace(self.base / "Workspace")
        tools = self.root / "System" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        for name in ("garrick_lib.py", "check.py", "release.py"):
            shutil.copy(TOOLS / name, tools / name)
        write(self.root / "System" / "garrick-changelog.md", CHANGELOG)
        self.lib = load("garrick_lib_for_release", tools / "garrick_lib.py")
        agents = mock.patch.object(status, "launch_agents", lambda: self.base / "LaunchAgents")
        agents.start()
        self.addCleanup(agents.stop)
        self.addCleanup(self._tmp.cleanup)

    def setting(self, on=True, **more):
        write(self.root / "System" / "garrick-settings.json", json.dumps(dict({"release-notice": on}, **more)))

    def cache(self, latest_tag="v0.16.0", asked=None, repository="iamvenuti/garrick", **more):
        asked = asked or dt.datetime.now()
        data = dict({"repository": repository, "asked": asked.isoformat(timespec="seconds"), "latest": latest_tag,
                     "url": "https://github.com/iamvenuti/garrick/releases/tag/" + latest_tag}, **more)
        write(self.root / "System" / "generated" / "garrick-release.json", json.dumps(data))

    def read_cache(self):
        return json.loads((self.root / "System" / "generated" / "garrick-release.json").read_text())

    def net(self, **kw):
        fake = FakeNet(**kw)
        patch = mock.patch.object(release.urllib.request, "urlopen", fake)
        patch.start()
        self.addCleanup(patch.stop)
        return fake

    def run_release(self, *args):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            code = release.main(["--root", str(self.root)] + list(args))
        return code, out.getvalue()

    def page(self):
        """What the app shows of the release: no build draws a page since 0.98.0 (P7j), and the line is garrick_lib's."""
        with mock.patch.dict(os.environ, self.home()):
            return self.lib.say_newer_release(self.root)

    def home(self):
        """An empty home: the settings that name a band are the test's own, never this machine's."""
        (self.base / "home").mkdir(exist_ok=True)
        return {**os.environ, "HOME": str(self.base / "home")}

    def version(self):
        r = subprocess.run([sys.executable, str(self.root / "System" / "tools" / "check.py"), "--root", str(self.root),
                            "--version"], capture_output=True, text=True, env=self.home())
        self.assertEqual(0, r.returncode, r.stderr)
        return r.stdout


class TestTheSetting(ReleaseCase):
    def test_off_by_default_asks_nothing_and_shows_nothing(self):
        fake = self.net(answers={"https://api.github.com": latest()})
        self.assertFalse(self.lib.release_notice_on(self.root))
        self.assertEqual((0, ""), self.run_release("latest", "--background"))
        self.assertEqual([], fake.requests)
        self.assertFalse((self.root / "System" / "generated" / "garrick-release.json").exists())
        # an answer kept from before, with the notice switched off, was the page's to hide; the app reads notice_on (0.98.0, P7j)

    def test_only_true_switches_it_on(self):
        for value in ("yes", 1, "true", None):
            self.setting(value)
            self.assertFalse(self.lib.release_notice_on(self.root), value)
        self.setting(True)
        self.assertTrue(self.lib.release_notice_on(self.root))

    def test_a_fork_names_its_own_repository(self):
        self.setting(True, **{"release-repository": "birch-co/garrick"})
        self.assertEqual("birch-co/garrick", self.lib.release_repository(self.root))
        fake = self.net(answers={"https://api.github.com/repos/birch-co/garrick/releases/latest": latest()})
        self.run_release("latest", "--background")
        self.assertEqual(1, len(fake.requests))
        self.setting(True, **{"release-repository": "../../elsewhere"})
        self.assertEqual("iamvenuti/garrick", self.lib.release_repository(self.root))


class TestAsking(ReleaseCase):
    def test_on_and_due_asks_once_with_nothing_but_a_user_agent(self):
        self.setting()
        fake = self.net(answers={"https://api.github.com": latest()})
        self.assertEqual((0, ""), self.run_release("latest", "--background"))
        self.assertEqual(1, len(fake.requests))
        req = fake.requests[0]
        self.assertEqual("https://api.github.com/repos/iamvenuti/garrick/releases/latest", req.full_url)
        self.assertEqual("GET", req.get_method())
        self.assertIsNone(req.data)
        self.assertEqual({"User-agent": "Garrick/0.15.2", "Accept": "application/vnd.github+json"}, dict(req.header_items()))
        cache = self.read_cache()
        self.assertEqual("v0.16.0", cache["latest"])
        self.assertNotIn("failed", cache)
        self.run_release("latest", "--background")      # asked a moment ago: not again
        self.assertEqual(1, len(fake.requests))

    def test_an_answer_within_a_day_is_not_asked_again(self):
        self.setting()
        self.cache(asked=dt.datetime.now() - dt.timedelta(hours=20))
        fake = self.net(answers={"https://api.github.com": latest("v0.17.0")})
        self.run_release("latest", "--background")
        self.run_release("latest")                       # by hand, too, within the day
        self.assertEqual([], fake.requests)
        self.cache(asked=dt.datetime.now() - dt.timedelta(hours=25))
        self.run_release("latest", "--background")
        self.assertEqual(1, len(fake.requests))
        self.assertEqual("v0.17.0", self.read_cache()["latest"])

    def test_now_asks_whatever_the_cache_says(self):
        self.cache()
        fake = self.net(answers={"https://api.github.com": latest("v0.16.1")})
        code, out = self.run_release("latest", "--now")
        self.assertEqual(1, len(fake.requests))
        self.assertIn("Garrick 0.16.1 is out; this workspace runs 0.15.2.", out)

    def test_a_network_failure_is_silent_and_keeps_the_last_answer(self):
        self.setting()
        self.cache(latest_tag="v0.15.2", asked=dt.datetime.now() - dt.timedelta(days=3))
        fake = self.net(fail=urllib.error.URLError("offline"))
        self.assertEqual((0, ""), self.run_release("latest", "--background"))
        self.assertEqual(1, len(fake.requests))
        cache = self.read_cache()
        self.assertEqual("v0.15.2", cache["latest"])
        self.assertIn("offline", cache["failed"])
        self.assertNotRegex(self.page(), r"Garrick \d[\d.]* is out")
        self.run_release("latest", "--background")         # and not asked again the same day
        self.assertEqual(1, len(fake.requests))

    def test_a_garbled_answer_is_a_failure_too(self):
        self.setting()
        self.net(answers={"https://api.github.com": b"<html>rate limited</html>"})
        self.assertEqual((0, ""), self.run_release("latest", "--background"))
        self.assertIn("failed", self.read_cache())
        self.assertEqual("", self.lib.say_newer_release(self.root))


class TestWhereItShows(ReleaseCase):
    def test_a_newer_release_shows_on_the_page_and_in_version(self):
        self.setting()
        self.cache("v0.16.0")
        self.assertIn("Garrick 0.16.0 is out; this workspace runs 0.15.2. To update: "
                      "python3 System/tools/release.py update", self.page())
        out = self.version()
        self.assertIn("Garrick 0.16.0 is out; this workspace runs 0.15.2.", out)
        self.assertIn("python3 System/tools/release.py update", out)

    def test_the_same_or_an_older_release_shows_nothing(self):
        self.setting()
        for tag in ("v0.15.2", "v0.15.1", "v0.15.2-rc1"):
            self.cache(tag)
            self.assertNotRegex(self.page(), r"Garrick \d[\d.]* is out", tag)
            self.assertNotIn("is out", self.version(), tag)

    def test_a_workspace_ahead_on_main_is_not_told_of_the_release_it_has(self):
        self.setting()
        write(self.root / "System" / "garrick-changelog.md",
              CHANGELOG.replace("## [Unreleased]\n", "## [Unreleased]\n\n### Added\n\n- Something new.\n"))
        self.cache("v0.15.2")
        self.assertEqual("", self.lib.say_newer_release(self.root))

    def test_an_answer_about_another_repository_is_ignored(self):
        self.setting()
        self.cache("v0.16.0", repository="birch-co/garrick")
        self.assertIsNone(self.lib.newer_release(self.root))
        self.assertTrue(self.lib.release_due(self.root))

    def test_version_never_asks(self):
        self.setting()
        for tool in ("check.py", "garrick_lib.py"):
            text = (TOOLS / tool).read_text()
            for word in ("urllib.request", "urlopen", "http.client", "socket"):
                self.assertNotIn(word, text, tool)
        self.assertNotIn("is out", self.version())


def archive(files, top="garrick-0.16.0", links=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(top + "/", "")
        for name, (text, mode) in files.items():
            info = zipfile.ZipInfo(top + "/" + name)
            info.external_attr = (stat.S_IFREG | mode) << 16
            z.writestr(info, text)
        for name in links:
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "/etc/passwd")
    return buf.getvalue()


# A stand-in Garrick: its install.py records how it was run, where the test can read it.
FAKE_INSTALL = """import json, os, sys
open(os.environ["GARRICK_TEST_RECORD"], "w").write(json.dumps({"argv": sys.argv[1:], "here": os.path.dirname(os.path.abspath(__file__))}))
"""


class TestTheDownload(ReleaseCase):
    def setUp(self):
        super().setUp()
        self.record = self.base / "record.json"
        env = mock.patch.dict(os.environ, {"GARRICK_TEST_RECORD": str(self.record)})
        env.start()
        self.addCleanup(env.stop)
        self.zip = archive({"install.py": (FAKE_INSTALL, 0o644), "update.py": ("", 0o644),
                            "extras/status/app/make-app.sh": ("#!/bin/sh\n", 0o755)})

    def test_update_downloads_the_newest_release_and_runs_its_update_report_first(self):
        fake = self.net(answers={"https://api.github.com": latest(),
                                 "https://github.com/iamvenuti/garrick/archive/refs/tags/v0.16.0.zip": self.zip})
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(0, release.update(self.root))
        self.assertEqual(["https://api.github.com/repos/iamvenuti/garrick/releases/latest",
                          "https://github.com/iamvenuti/garrick/archive/refs/tags/v0.16.0.zip"],
                         [r.full_url for r in fake.requests])
        ran = json.loads(self.record.read_text())
        self.assertEqual(["--update", str(self.root)], ran["argv"])          # a report: no --apply
        here = Path(ran["here"])
        self.assertNotIn(self.root, here.parents)
        self.assertFalse(here.exists())                                     # the download is removed afterwards

    def test_apply_and_only_reach_the_update(self):
        self.net(answers={"https://github.com/iamvenuti/garrick/archive/refs/tags/v0.15.9.zip": self.zip})
        with mock.patch("sys.stdout", io.StringIO()):
            release.update(self.root, tag="v0.15.9", apply=True, only="System/tools/check.py")
        self.assertEqual(["--update", str(self.root), "--apply", "--only", "System/tools/check.py"],
                         json.loads(self.record.read_text())["argv"])

    def test_clean_reaches_the_update_even_on_the_release_the_workspace_runs(self):
        self.net(answers={"https://api.github.com": latest("v0.15.2"),
                          "https://github.com/iamvenuti/garrick/archive/refs/tags/v0.15.2.zip": self.zip})
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(0, release.main(["--root", str(self.root), "update", "--apply", "--clean", "people"]))
        self.assertEqual(["--update", str(self.root), "--apply", "--clean", "people"],
                         json.loads(self.record.read_text())["argv"])

    def test_refresh_hooks_reaches_the_update_even_on_the_release_the_workspace_runs(self):
        """#680: the kept hooks refresh is accepted with a flag, so an assistant's session can pass the user's yes."""
        self.net(answers={"https://api.github.com": latest("v0.15.2"),
                          "https://github.com/iamvenuti/garrick/archive/refs/tags/v0.15.2.zip": self.zip})
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(0, release.main(["--root", str(self.root), "update", "--apply", "--refresh-hooks"]))
        self.assertEqual(["--update", str(self.root), "--apply", "--refresh-hooks"],
                         json.loads(self.record.read_text())["argv"])

    def test_the_release_already_installed_is_up_to_date(self):
        self.net(answers={"https://api.github.com": latest("v0.15.2")})
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(0, release.main(["--root", str(self.root), "update", "--apply", "--yes"]))
        self.assertIn("Up to date", out.getvalue())
        self.assertFalse(self.record.exists())

    def test_the_updates_message_names_a_command_that_exists(self):
        text = (REPO / "update_walls.py").read_text(encoding="utf-8")
        self.assertIn("python3 System/tools/release.py update --apply --yes", text)
        help_text = io.StringIO()
        with mock.patch("sys.stdout", help_text), self.assertRaises(SystemExit):
            release.main(["--root", str(self.root), "update", "--help"])
        self.assertIn("--yes", help_text.getvalue())

    def test_split_reaches_the_update_even_on_the_release_the_workspace_runs(self):
        self.net(answers={"https://api.github.com": latest("v0.15.2"),
                          "https://github.com/iamvenuti/garrick/archive/refs/tags/v0.15.2.zip": self.zip})
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(0, release.main(["--root", str(self.root), "update", "--split"]))
        self.assertEqual(["--update", str(self.root), "--split"], json.loads(self.record.read_text())["argv"])

    def test_the_release_the_workspace_runs_is_not_downloaded_again(self):
        fake = self.net(answers={"https://api.github.com": latest("v0.15.2")})
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(0, release.update(self.root))
        self.assertIn("Up to date", out.getvalue())
        self.assertEqual(1, len(fake.requests))                             # the question, no download
        self.assertFalse(self.record.exists())

    def test_an_older_release_is_refused(self):
        fake = self.net()
        with self.assertRaises(release.ReleaseError) as caught:
            release.update(self.root, tag="v0.15.1")
        self.assertIn("would take it back", str(caught.exception))
        write(self.root / "System" / "garrick-changelog.md",
              CHANGELOG.replace("## [Unreleased]\n", "## [Unreleased]\n\n### Added\n\n- Something new.\n"))
        with self.assertRaises(release.ReleaseError):
            release.update(self.root, tag="v0.15.2")                         # main after 0.15.2: 0.15.2 is older
        self.assertEqual([], fake.requests)

    def test_a_bad_tag_is_refused_before_anything_is_fetched(self):
        fake = self.net()
        with self.assertRaises(release.ReleaseError):
            release.update(self.root, tag="main; rm -rf ~")
        self.assertEqual([], fake.requests)

    def test_a_failed_question_stops_the_update(self):
        self.net(fail=urllib.error.URLError("offline"))
        code = None
        err = io.StringIO()
        with mock.patch("sys.stderr", err), mock.patch("sys.stdout", io.StringIO()):
            code = release.main(["--root", str(self.root), "update"])
        self.assertEqual(1, code)
        self.assertIn("could not be asked", err.getvalue())
        self.assertFalse(self.record.exists())

    def test_a_python_without_certificates_downloads_through_curl_and_says_so(self):
        import ssl
        self.net(fail=urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate")))
        calls = []

        def curl(cmd, **kw):
            calls.append(cmd)
            url = cmd[-1]
            out = latest() if "api.github.com" in url else self.zip
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr=b"")

        real = subprocess.run
        with mock.patch.object(release.subprocess, "run",
                               side_effect=lambda cmd, **kw: curl(cmd, **kw) if "curl" in str(cmd[0]) else real(cmd, **kw)), \
                mock.patch.object(release.shutil, "which", return_value="/usr/bin/curl"):
            out = io.StringIO()
            with mock.patch("sys.stdout", out):
                self.assertEqual(0, release.update(self.root))
        self.assertEqual(2, len(calls))
        self.assertIn("-fsSL", calls[1])
        self.assertIn("User-Agent: Garrick/0.15.2", calls[1])
        self.assertIn("no certificates, so curl fetched", out.getvalue())
        self.assertEqual(["--update", str(self.root)], json.loads(self.record.read_text())["argv"])

    def test_without_certificates_or_curl_it_says_what_to_do(self):
        import ssl
        self.net(fail=urllib.error.URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate")))
        err = io.StringIO()
        with mock.patch.object(release.shutil, "which", return_value=None), \
                mock.patch("sys.stderr", err), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(1, release.main(["--root", str(self.root), "update", "--tag", "v0.16.0"]))
        self.assertIn("/usr/bin/python3", err.getvalue())
        self.assertIn("Install Certificates.command", err.getvalue())

    def test_unpack_keeps_modes_and_refuses_paths_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = release.unpack(self.zip, Path(tmp))
            self.assertEqual("garrick-0.16.0", top.name)
            self.assertTrue(os.access(top / "extras" / "status" / "app" / "make-app.sh", os.X_OK))
        for bad in (archive({"install.py": ("", 0o644)}, top="garrick/../.."),
                    archive({"install.py": ("", 0o644), "update.py": ("", 0o644)}, links=("garrick-0.16.0/x",)),
                    archive({"README.md": ("", 0o644)}),
                    b"not a zip"):
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(release.ReleaseError):
                release.unpack(bad, Path(tmp))


JOBS = REPO / "extras" / "jobs"
PAGE_ACTION = REPO / "extras" / "status" / "page_action.py"


class TestTheCadence(ReleaseCase):
    """#410: `release-notice-every` is 1 or 7 days, and a missing key is one."""

    def asked(self, days):
        self.cache(asked=dt.datetime.now() - dt.timedelta(days=days))

    def test_a_missing_or_odd_key_means_one_day(self):
        for more in ({}, {"release-notice-every": 3}, {"release-notice-every": "7"}, {"release-notice-every": True},
                     {"release-notice-every": None}):
            self.setting(**more)
            self.assertEqual(dt.timedelta(days=1), self.lib.release_every(self.root), more)

    def test_daily_asks_after_a_day_and_weekly_after_seven(self):
        self.setting()
        self.asked(0.5)
        self.assertFalse(self.lib.release_due(self.root))
        self.asked(2)
        self.assertTrue(self.lib.release_due(self.root))                  # no key: the day it always was
        self.setting(**{"release-notice-every": 7})
        self.asked(2)
        self.assertFalse(self.lib.release_due(self.root))
        self.asked(6.5)
        self.assertFalse(self.lib.release_due(self.root))
        self.asked(7.5)
        self.assertTrue(self.lib.release_due(self.root))
        self.setting(False, **{"release-notice-every": 7})
        self.assertFalse(self.lib.release_due(self.root))                 # off is off, whatever the cadence

    def test_the_two_keys_are_kept_choices(self):
        self.assertIn("release-notice", self.lib.PREFERENCES)
        self.assertIn("release-notice-every", self.lib.PREFERENCES)
        self.lib.save_preferences(self.root, {"release-notice": True, "release-notice-every": 7})
        self.assertEqual(7, self.lib.read_settings(self.root)["release-notice-every"])
        self.assertTrue(self.lib.release_notice_on(self.root))


class TestWhatMayBeUpdated(ReleaseCase):
    """Only a workspace whose release is older than the newest, by semantic comparison, may be updated."""

    def state(self, tag, **more):
        self.cache(tag, **more)
        return release.state(self.root)

    def test_older_is_updatable(self):
        st = self.state("v0.16.0")
        self.assertTrue(st["update"] and st["newer"])
        self.assertEqual(("0.15.2", "0.16.0", "v0.16.0"), (st["running"], st["latest"], st["tag"]))

    def test_semantic_not_textual(self):
        write(self.root / "System" / "garrick-changelog.md", CHANGELOG.replace("0.15.2", "0.9.0"))
        self.assertTrue(self.state("v0.10.0")["update"])                 # 0.10.0 is newer than 0.9.0
        write(self.root / "System" / "garrick-changelog.md", CHANGELOG.replace("0.15.2", "0.10.0"))
        self.assertFalse(self.state("v0.9.0")["update"])

    def test_the_same_newer_or_a_pre_release_of_it_is_not(self):
        write(self.root / "System" / "garrick-changelog.md", CHANGELOG.replace("0.15.2", "0.17.0"))
        for tag in ("v0.17.0", "v0.16.0", "v0.17.0-rc1"):
            st = self.state(tag)
            self.assertFalse(st["update"], tag)
            self.assertIn("is the newest release, and this workspace runs 0.17.0", st["why"], tag)

    def test_a_running_version_that_cannot_be_read_fails_closed(self):
        write(self.root / "System" / "garrick-changelog.md", "# Changelog\n\n## [Unreleased]\n")
        st = self.state("v0.16.0")
        self.assertFalse(st["update"])
        self.assertIn("does not record", st["why"])
        (self.root / "System" / "garrick-changelog.md").unlink()
        self.assertFalse(release.state(self.root)["update"])

    def test_a_failed_or_missing_answer_is_not_updated(self):
        self.assertFalse(self.state("v0.16.0", failed="offline")["update"])
        self.assertTrue(self.state("v0.16.0", failed="offline")["failed"])
        (self.root / "System" / "generated" / "garrick-release.json").unlink()
        st = release.state(self.root)
        self.assertFalse(st["update"])
        self.assertTrue(st["failed"])

    def test_another_repositorys_answer_is_not(self):
        self.assertFalse(self.state("v0.16.0", repository="birch-co/garrick")["update"])

    def test_latest_json_prints_the_comparison(self):
        self.net(answers={"https://api.github.com": latest("v0.16.0")})
        code, out = self.run_release("latest", "--now", "--json")
        self.assertEqual(0, code)
        found = json.loads(out)
        self.assertTrue(found["update"])
        self.assertEqual("0.15.2", found["running"])


class TestTheReleaseNotice(ReleaseCase):
    """#410: `release` is sent once for each tag, by the background check alone."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(TOOLS))
        self.addCleanup(sys.path.remove, str(TOOLS))
        import notifications
        self.n = notifications
        self.sent = []
        patch = mock.patch.object(notifications, "send", side_effect=lambda *a, **k: self.sent.append((a, k)) or True)
        patch.start()
        self.addCleanup(patch.stop)

    def background(self, tag):
        self.setting()
        kept = {"notified": self.read_cache()["notified"]} if "notified" in (self.read_cache() if (
            self.root / "System" / "generated" / "garrick-release.json").exists() else {}) else {}
        self.cache(tag, asked=dt.datetime.now() - dt.timedelta(days=3), **kept)
        self.net(answers={"https://api.github.com": latest(tag)})
        self.assertEqual((0, ""), self.run_release("latest", "--background"))

    def test_the_event_is_known_and_held_at_night(self):
        self.assertIn("release", self.n.EVENT_NAMES)
        self.assertEqual("hold", self.n.QUIET["release"])
        self.assertIn(("release", "a newer Garrick is out"), self.n.TELL)

    def test_one_notice_for_one_release(self):
        self.background("v0.16.0")
        self.assertEqual(1, len(self.sent))
        (event, title, message), kw = self.sent[0]
        self.assertEqual(("release", "A newer Garrick is out", "Garrick 0.16.0 is out; this workspace runs 0.15.2"),
                         (event, title, message))
        self.assertEqual("v0.16.0", self.read_cache()["notified"])
        self.background("v0.16.0")                                         # the next check of the same release
        self.assertEqual(1, len(self.sent))
        self.background("v0.17.0")                                         # a newer one is news again
        self.assertEqual(2, len(self.sent))

    def test_a_notice_that_could_not_go_is_tried_again(self):
        self.n.send.side_effect = lambda *a, **k: False                   # the event is off
        self.background("v0.16.0")
        self.assertNotIn("notified", self.read_cache())
        self.n.send.side_effect = lambda *a, **k: True
        self.background("v0.16.0")
        self.assertEqual("v0.16.0", self.read_cache()["notified"])

    def test_nothing_newer_sends_nothing(self):
        self.background("v0.15.2")
        self.assertEqual([], self.sent)

    def test_the_background_check_never_updates(self):
        with mock.patch.object(release, "update", side_effect=AssertionError("a scheduled check updated")), \
                mock.patch.object(release, "fetch_with_curl", side_effect=AssertionError("downloaded")):
            self.background("v0.16.0")
        self.assertEqual(1, len(self.sent))


class TestNoScheduledPathUpdates(unittest.TestCase):
    """#410: only a click, or a request to the assistant, runs downloaded code."""

    def test_nothing_under_the_jobs_calls_release_update(self):
        for path in sorted(JOBS.rglob("*")):
            if not path.is_file() or path.suffix not in (".py", ".plist", ".sh", ".json", ""):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"release(?:\.py)?\b", text):
                near = text[m.start():m.start() + 160]
                self.assertNotRegex(near, r"[\"' ]update[\"' ]", "%s runs release.py update: %s" % (path.name, near))
            self.assertNotIn("--apply", text.replace("--apply-", "") if "release.py" in text else "", path.name)

    def test_the_nightly_job_runs_latest_background_and_nothing_else_of_release_py(self):
        text = (JOBS / "nightly.py").read_text(encoding="utf-8")
        self.assertIn('"latest", "--background"', text)
        calls = re.findall(r"RELEASE_TOOL|release\.py", text)
        self.assertTrue(calls)
        self.assertNotRegex(text, r"RELEASE_TOOL[^\n]*update")
        self.assertNotIn("update --apply", text)

    def test_the_launchd_templates_run_no_update(self):
        for plist in sorted((JOBS / "launchd").glob("*.plist")):
            text = plist.read_text(encoding="utf-8")
            self.assertNotIn("release.py", text, plist.name)

    def test_the_page_build_asks_and_never_updates(self):
        # the release duty asks (duties.py since 0.93.1; status.py's own copy went with the page, 0.98.0)
        text = (REPO / "extras" / "status" / "duties.py").read_text(encoding="utf-8")
        start = text.index("def release_check(")
        body = text[start:text.index("\ndef ", start + 1)]
        self.assertIn('"latest", "--background"', body)
        self.assertNotIn("update", body.replace("updat", "", 0).split('"""', 2)[2])

    def test_only_the_buttons_verb_runs_release_py_update(self):
        main, text = PAGE_ACTION.read_text(encoding="utf-8"), page_source.read(only="page_updates.py")
        self.assertNotIn("release_run", main)
        users = [m.start() for m in re.finditer(r'release_run\(ws, "update"', text)]
        self.assertEqual(4, len(users))                                     # the plan and the apply, Update the band (#898) and Update the hooks (#955), all here
        band = text[text.index("def band_update("):text.index("def hooks_refresh(")]
        self.assertEqual(1, band.count('release_run(ws, "update"'))         # the band's own run: only ever with --band, and from one caller
        self.assertIn('"--tag", "v" + running, "--band", "--apply"', band)
        self.assertEqual(1, len(re.findall(r"return band_update\(ws, req\.get\(\"auto\"\) is True\)", main + text)))
        hooks = text[text.index("def hooks_refresh("):text.index("def band_detail(")]
        self.assertIn('release_run(ws, "update", "--tag", "v" + running, "--hooks", "--apply"', hooks)      # and the hooks' own: only ever with --hooks
        self.assertEqual(1, len(re.findall(r"return hooks_refresh\(ws\)", main + text)))
        self.assertIn("band-update", load("garrick_page_action_for_release_source", PAGE_ACTION).PAGE_ONLY)
        start, end = text.index("def plan_of("), len(text)      # the plan's own helper, then release_update, the last of its file
        self.assertTrue(all(start < at < end for at in users))
        self.assertEqual(1, len(re.findall(r"release_update\(ws, req\.get\(\"held\"\)\)", main + text)))   # one caller: act()
        self.assertIn('if not state.get("update")', text[start:end])        # the guard, before any download


class TestTheNightlyCheck(ReleaseCase):
    """The nightly job's release step: the tool's own due-check decides; it is called once and passes `latest --background`."""

    def setUp(self):
        super().setUp()
        self.nightly = load("garrick_nightly_for_release", JOBS / "nightly.py")

    def test_it_runs_the_background_check_and_nothing_more(self):
        seen = []

        def fake(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(self.nightly.subprocess, "run", fake):
            self.assertEqual(0, self.nightly.release_check(self.root))
        self.assertEqual(1, len(seen))
        self.assertEqual(["latest", "--background"], seen[0][-2:])
        self.assertNotIn("update", seen[0])
        self.assertEqual(str(self.root / "System" / "tools" / "release.py"), seen[0][1])

    def test_without_the_tool_it_is_skipped(self):
        (self.root / "System" / "tools" / "release.py").unlink()
        self.assertIsNone(self.nightly.release_check(self.root))

    def test_a_failure_is_silent(self):
        with mock.patch.object(self.nightly.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertIsNone(self.nightly.release_check(self.root))

    def test_it_asks_when_due_and_not_otherwise(self):
        """The real tool, with the network replaced: off asks nothing; on with no key asks after a day;
        weekly asks after seven."""
        fake = self.net(answers={"https://api.github.com": latest("v0.16.0")})
        for on, key, days, asks in ((False, {}, 9, 0), (True, {}, 0.5, 0), (True, {}, 2, 1),
                                    (True, {"release-notice-every": 7}, 3, 0), (True, {"release-notice-every": 7}, 8, 1)):
            del fake.requests[:]
            self.setting(on, **key)
            self.cache(asked=dt.datetime.now() - dt.timedelta(days=days))
            release.main(["--root", str(self.root), "latest", "--background"])
            self.assertEqual(asks, len(fake.requests), (on, key, days))


class TestTheButtonsVerbs(ReleaseCase):
    """page_action.py's `release-check` and `release-update`."""

    def setUp(self):
        super().setUp()
        self.pa = load("garrick_page_action_for_release", PAGE_ACTION)
        self.calls = []

    def runner(self, answers):
        def run(ws, *args, timeout):
            self.calls.append(args)
            for key, (code, out, err) in answers.items():
                if all(k in args for k in key):
                    return subprocess.CompletedProcess(args, code, out, err)
            raise AssertionError("unexpected release.py call: %r" % (args,))
        return page_source.replace(self.pa, "release_run", run)

    def state(self, **more):
        base = {"running": "0.15.2", "latest": "0.16.0", "tag": "v0.16.0", "url": "https://github.com/x/y/releases/tag/v0.16.0",
                "asked": "2026-11-07T10:00:00", "failed": "", "newer": True, "update": True}
        return json.dumps(dict(base, **more))

    def test_check_says_the_newest_release_when_there_is_nothing_newer(self):
        out = self.state(running="0.16.0", newer=False, update=False, why="Garrick 0.16.0 is the newest release, and this workspace runs 0.16.0")
        with self.runner({("latest", "--now", "--json"): (0, out, "")}):
            reply = self.pa.act(self.root, {"verb": "release-check"})
        self.assertEqual("current", reply["release"]["state"])
        self.assertIn("Garrick 0.16.0 is the newest release", reply["say"])
        self.assertEqual([("latest", "--now", "--json")], self.calls)          # asked once, changed nothing

    def test_check_with_a_newer_release_only_asks(self):
        with self.runner({("latest", "--now", "--json"): (0, self.state(), "")}):
            reply = self.pa.act(self.root, {"verb": "release-check"})
        self.assertEqual("newer", reply["release"]["state"])
        self.assertEqual([("latest", "--now", "--json")], self.calls)

    def test_a_failed_question_is_one_line_and_changes_nothing(self):
        out = self.state(failed="offline", newer=False, update=False)
        with self.runner({("latest", "--now", "--json"): (0, out, "")}):
            reply = self.pa.act(self.root, {"verb": "release-check"})
        self.assertEqual("failed", reply["release"]["state"])
        self.assertIn("Could not ask GitHub (offline). Nothing was changed.", reply["say"])

    def test_update_refuses_when_the_running_release_is_not_older(self):
        for more in ({"running": "0.16.0", "newer": False, "update": False,
                      "why": "Garrick 0.16.0 is the newest release, and this workspace runs 0.16.0"},
                     {"running": "", "update": False, "newer": False, "why": "this workspace does not record which release it runs"},
                     {"failed": "offline", "update": False, "newer": False}):
            del self.calls[:]
            with self.runner({("latest", "--json"): (0, self.state(**more), "")}):
                reply = self.pa.act(self.root, {"verb": "release-update"})
            self.assertNotEqual("updated", reply["release"]["state"], more)
            self.assertEqual([("latest", "--json")], self.calls, more)          # nothing was downloaded

    def test_update_applies_and_reports_in_the_updates_words(self):
        plan = json.dumps({"actions": {"split": ["System/rules.md"], "replace": [], "add": [], "merge": []}})
        applied = json.dumps({"done": {"replace": ["a.md", "b.md"], "add": ["c.md"], "restore": [], "merge": ["System/x.md"]},
                              "skipped": [["System/y.md", "it has changes not committed; commit or discard them, then run again"]],
                              "commits": ["abc123 in the workspace"], "problems": [], "stamped": True, "unstamped": "",
                              "then": ["The zone guard runs from a copy outside the workspace"]})
        with self.runner({("latest", "--json"): (0, self.state(), ""),
                          ("update", "--apply"): (0, applied, ""),
                          ("update", "--tag", "v0.16.0", "--json"): (0, plan, "")}):
            reply = self.pa.act(self.root, {"verb": "release-update"})
        r = reply["release"]
        self.assertEqual("updated", r["state"])
        self.assertEqual("Updated to 0.16.0 from 0.15.2.", reply["say"])
        self.assertEqual((3 - 1, 1), (r["replaced"], r["added"]))
        self.assertEqual(["System/x.md"], r["new"])
        self.assertEqual(["System/rules.md"], r["split"])
        self.assertEqual("System/y.md", r["skipped"][0][0])
        self.assertEqual(["The zone guard runs from a copy outside the workspace"], r["then"])
        self.assertTrue(r["url"].startswith("https://github.com/"))
        self.assertIn("--apply", self.calls[-1])

    def updated(self, result, code=0, plan=None):
        with self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--apply"): (code, result if isinstance(result, str) else json.dumps(result), ""),
                          ("update", "--json"): (0, json.dumps(plan or {"actions": {"split": []}}), "")}):
            return self.pa.act(self.root, {"verb": "release-update"})["release"]

    DONE = {"done": {"replace": ["System/tools/a.py"], "add": [], "restore": [], "merge": []}, "skipped": [], "commits": ["abc123 in the workspace"],
            "problems": [], "unstamped": "", "then": ["Rebuilt Garrick.app: /Users/dana/Applications/Garrick.app."]}

    def test_the_first_words_of_an_update_are_its_own_short_ones(self):
        """#955: the line and what there is to do come from the update; the counts, the steps and the full sentence stay beside them, for Details."""
        r = self.updated(dict(self.DONE, short={"line": "Garrick is now 0.16.0.", "needs": [], "good": True, "finished": True}))
        self.assertEqual(("updated", "Garrick is now 0.16.0.", []), (r["state"], r["line"], r["needs"]))
        self.assertEqual("Updated to 0.16.0 from 0.15.2.", r["was"])
        self.assertEqual((1, self.DONE["then"], self.DONE["commits"]), (r["replaced"], r["then"], r["commits"]))
        needs = [{"say": "The guard hooks are from an older Garrick.", "act": "hooks-refresh", "word": "Say so."},
                 {"say": "Do this.", "act": "a-newer-button", "word": "Say that."}, {"say": "Quit Garrick and open it again.", "act": "restart", "word": ""}]
        r = self.updated(dict(self.DONE, short={"line": "Garrick is now 0.16.0.", "needs": needs}))
        self.assertEqual([{"say": "The guard hooks are from an older Garrick.", "act": "hooks-refresh"}, {"say": "Do this. Say that.", "act": ""},
                          {"say": "Quit Garrick and open it again.", "act": "restart"}], r["needs"])

    def test_an_update_that_did_not_finish_is_not_said_to_be_one_that_did(self):
        line = "The update did not finish."
        r = self.updated(dict(self.DONE, short={"line": line, "needs": [{"say": "Finish the merge.", "act": ""}], "good": False, "finished": False}), code=1)
        self.assertEqual((line, "%s It was going from 0.15.2 to 0.16.0." % line), (r["line"], r["was"]))

    def test_what_an_update_merged_and_what_waits_are_in_the_details(self):
        """#956: each merge with what Garrick changed and the commit that takes it back; each `.new` left, with its reason."""
        done = dict(self.DONE, done=dict(self.DONE["done"], merge=["b.md"], merged=["a.md"]), merged={"a.md": "1 line added"},
                    waits={"b.md": "you and Garrick changed the same lines"}, merge_commits=["def456 in the workspace"],
                    short={"line": "Garrick is now 0.16.0.", "needs": []})
        r = self.updated(done)
        self.assertEqual(([["a.md", "1 line added"]], [["b.md", "you and Garrick changed the same lines"]], ["def456 in the workspace"], ["b.md"]),
                         (r["merged"], r["waits"], r["undo"], r["new"]))
        self.assertEqual(([], []), (self.updated(self.DONE)["merged"], self.updated(self.DONE)["waits"]))       # an older update has neither

    def test_an_update_with_no_short_report_or_one_that_does_not_read_is_never_all_good(self):
        for short in (None, {}, {"line": "x"}, {"line": "x", "needs": "none"}, {"line": "x", "needs": [{}]}, {"line": 3, "needs": []}, []):
            with self.subTest(short):
                r = self.updated(self.DONE if short is None else dict(self.DONE, short=short))
                self.assertTrue(r["needs"], r)

    def test_no_path_is_in_the_first_words_of_an_update_that_did_not_go_through(self):
        short = {"line": "The update did not finish.", "needs": [{"say": "Ask your assistant.", "act": "", "word": ""}]}
        stopped = [self.updated(dict(self.DONE, short=short, problems=["System/a.md: error"]), 1), self.updated(dict(self.DONE, short=short, unstamped="/x/y refused")),
                   self.updated("Traceback: /Users/dana/x.py", 1), self.updated({"installed": False, "message": "Zones/Work ...", "walls": {}})]
        with self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--json"): (1, "", "No space at /Users/dana/x\n")}):
            stopped.append(self.pa.act(self.root, {"verb": "release-update"})["release"])
        self.assertEqual(["stopped", "stopped", "stopped", "waits", "failed"], [r["state"] for r in stopped])
        for r in stopped:
            with self.subTest(r["was"]):
                self.assertTrue(r["needs"])
                for line in [r["line"]] + [n["say"] for n in r["needs"]]:
                    self.assertNotRegex(line, r"/|\.py|\.md|--|git ")

    def hooks_answer(self, run, state=None):
        with self.runner({("latest", "--json"): (0, self.state(**(state or {})), ""), ("update", "--hooks"): run}):
            return self.pa.perform(self.root, {"verb": "hooks-refresh"}, via="page")[0]

    def test_update_the_hooks_runs_the_updates_own_step_and_the_request_names_nothing(self):
        done = (0, json.dumps({"applied": True, "then": ["Kept hooks: ~/kept/extras/hooks now holds this Garrick's read_guard.py."], "needs": []}), "")
        reply = self.hooks_answer(done)
        self.assertEqual((True, "The guard hooks are up to date."), (reply["ok"], reply["say"]))
        self.assertIn("~/kept/extras/hooks", reply["detail"])
        self.assertEqual(("update", "--tag", "v0.15.2", "--hooks", "--apply", "--json"), self.calls[-1])
        for more in ({"path": "/tmp/x"}, {"folder": "/tmp/x"}, {"tag": "v0.16.0"}):
            del self.calls[:]
            with self.subTest(more), self.assertRaises(self.pa.Refused):
                self.pa.act(self.root, dict(more, verb="hooks-refresh"))
            self.assertEqual([], self.calls)

    def test_update_the_hooks_says_yes_only_when_no_guard_is_left_that_differs(self):
        left = {"then": ["The kept hooks at ~/kept were left as they are."], "needs": [{"say": "x", "act": "", "word": ""}]}
        for run in ((0, json.dumps(left), ""), (0, json.dumps({"then": []}), ""), (0, "not json", ""), (1, "", "The download failed: offline.\n")):
            with self.subTest(run):
                out = self.pa.with_plain(self.hooks_answer(run), {"verb": "hooks-refresh"}, None)
                self.assertFalse(out["ok"])
                self.assertEqual("hooks-refresh", out["plain"]["code"])
                self.assertNotIn("/", out["plain"]["band"])
        self.assertFalse(self.hooks_answer((0, "{}", ""), {"running": ""})["ok"])

    def test_update_the_hooks_is_the_apps_own_button(self):
        with self.runner({}):
            for via in ("ask", "session", "remote", "outbox"):
                with self.subTest(via):
                    self.assertFalse(self.pa.perform(self.root, {"verb": "hooks-refresh"}, via=via)[0]["ok"])
        self.assertEqual([], self.calls)

    def test_an_update_the_check_stops_keeps_the_stamp_and_says_how_to_undo(self):
        plan = json.dumps({"actions": {"split": []}})
        applied = json.dumps({"done": {"replace": ["a.md"], "add": [], "restore": [], "merge": []}, "skipped": [], "commits": [],
                              "problems": ["System/a.md: error"], "stamped": False, "unstamped": "", "then": []})
        with self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--apply"): (1, applied, ""),
                          ("update", "--json"): (0, plan, "")}):
            reply = self.pa.act(self.root, {"verb": "release-update"})
        self.assertEqual("stopped", reply["release"]["state"])
        self.assertIn("version stamp is not moved", reply["say"])
        self.assertIn("git revert of its commits in each repository, the newest first", reply["say"])      # a merge is a second commit (U9)

    def test_a_plan_that_fails_starts_nothing(self):
        with self.runner({("latest", "--json"): (0, self.state(), ""),
                          ("update", "--json"): (1, "", "The download failed: offline.\n")}):
            reply = self.pa.act(self.root, {"verb": "release-update"})
        self.assertEqual("failed", reply["release"]["state"])
        self.assertFalse(any("--apply" in c for c in self.calls))

    def test_update_the_band_runs_the_bands_steps_of_the_running_release_and_gives_their_answer(self):
        """#898: the request carries nothing, so no path and no release; the reply is one plain sentence, and the step's own words beside it."""
        said = ["The kept Garrick was refreshed.", "To do: The Garrick band runs from a clone."]
        with self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--band"): (0, json.dumps({"applied": True, "then": said}), "")}), \
                page_source.replace(self.pa, "band_state", lambda ws: "current"):
            reply = self.pa.act(self.root, {"verb": "band-update"})
            self.assertEqual(" ".join(said), reply["detail"])
            self.assertEqual("The Garrick band is up to date. New Claude Code sessions show it.", reply["say"])
            self.assertEqual(("update", "--tag", "v0.15.2", "--band", "--apply", "--json"), self.calls[-1])
            for more in ({"path": "/tmp/x"}, {"tag": "v0.16.0"}, {"held": "rest"}):
                del self.calls[:]
                with self.subTest(more), self.assertRaises(self.pa.Refused):
                    self.pa.act(self.root, dict(more, verb="band-update"))
                self.assertEqual([], self.calls)

    def band_home(self, *bands, version="commit: 1234abcd\ndate: 2026-12-19\n"):
        """A home whose assistant settings name `bands`, each in a Garrick folder; version None leaves the folders out, as when one is gone."""
        home = Path(tempfile.mkdtemp(dir=self.root.parent))
        self.addCleanup(shutil.rmtree, home, True)
        dirs = [home / b / "extras" / "mods" / "garrick-band" for b in bands]
        for d in dirs if version is not None else ():
            d.mkdir(parents=True)
            (d.parent.parent.parent / "VERSION").write_text(version, encoding="utf-8")
        (home / ".claude").mkdir()
        (home / ".claude" / "settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": ":".join(map(str, dirs))}}), encoding="utf-8")
        return mock.patch.object(self.pa.Path, "home", lambda: home)

    def band_answer(self, stale, home, run):
        lib = mock.Mock(stale_bands=lambda ws: stale)
        with home, mock.patch.object(self.pa, "prefs", lambda: mock.Mock(lib=lambda ws: lib)), \
                self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--band"): run}):
            return self.pa.perform(self.root, {"verb": "band-update"}, via="page")[0]

    def test_update_the_band_says_up_to_date_only_when_the_band_itself_shows_it(self):
        """The steps end well too when they left a copy alone, or moved it and could not put it back: the band decides, not their words."""
        words = "The Garrick band was not refreshed, and its old copy could not be put back: it is now at /Users/dana/g-1, not at /Users/dana/g."
        run = (0, json.dumps({"then": [words]}), "")
        for name, stale, home, want in (("current", [], self.band_home("g"), "up to date. New"), ("older", ["older"], self.band_home("g"), "left the band as it is"),
                                        ("gone", [], self.band_home("g", version=None), "could not tell"),
                                        ("names no commit", [], self.band_home("g", version="commit: $Format:%h$\n"), "could not tell"),
                                        ("none is named", [], self.band_home(), "could not tell")):
            with self.subTest(name):
                reply = self.band_answer(stale, home, run)
                self.assertTrue(reply["ok"], reply)
                self.assertIn(want, reply["say"])
                self.assertNotIn("/Users", reply["say"])
                self.assertEqual(words, reply["detail"])

    def test_a_changed_copy_is_explained_without_manual_install_instructions(self):
        words = ("The Garrick band at /Users/dana/g was left as it is: its files differ from Garrick 0.93.0, which it says it is. "
                 "Get a newer Garrick: for a download, unpack the release from a folder.")
        run = (0, json.dumps({"then": [words]}), "")
        reply = self.band_answer(["older"], self.band_home("g"), run)
        self.assertIn("left the band as it is", reply["say"])
        self.assertEqual("Some files in /Users/dana/g differ from Garrick 0.93.0. Garrick kept them to protect your changes.", reply["detail"])

    def test_a_run_that_stopped_after_the_band_was_updated_says_it_is_up_to_date(self):
        stopped = (1, "", "The settings could not be written.\n")
        self.assertIn("up to date. New", self.band_answer([], self.band_home("g"), stopped)["say"])
        for stale, home in ((["older"], self.band_home("g")), ([], self.band_home("g", version=None))):
            self.assertEqual("band-update", self.band_answer(stale, home, stopped)["failure"])

    def test_a_band_that_was_not_updated_gets_its_plain_row(self):
        """The line gives a reason a person can act on, and the tool's own words stay in `say`, for the "?"."""
        for err, code, words in (("The download failed: offline.\n", "band-download", "could not download"), ("Traceback\nKeyError: 'x'\n", "band-update", "Press ?")):
            with self.subTest(code), page_source.replace(self.pa, "band_state", lambda ws: "older"), \
                    self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--band"): (1, "", err)}):
                out = self.pa.perform(self.root, {"verb": "band-update"}, via="page")[0]
                out = self.pa.with_plain(out, {"verb": "band-update"}, None)
                self.assertFalse(out["ok"])
                self.assertEqual(code, out["plain"]["code"])
                self.assertIn(words, out["plain"]["band"])
                self.assertNotIn("KeyError", out["plain"]["band"])
                self.assertIn(err.strip().splitlines()[-1].rstrip("."), out["say"])

    def test_update_the_band_says_why_it_did_not(self):
        with page_source.replace(self.pa, "band_state", lambda ws: "older"), \
                self.runner({("latest", "--json"): (0, self.state(), ""), ("update", "--band"): (1, "", "The download failed: offline.\n")}):
            with self.assertRaisesRegex(self.pa.Refused, "the band was not updated: The download failed: offline"):
                self.pa.act(self.root, {"verb": "band-update"})
        with self.runner({("latest", "--json"): (0, self.state(running=""), "")}):
            with self.assertRaisesRegex(self.pa.Refused, "does not record which Garrick it runs"):
                self.pa.act(self.root, {"verb": "band-update"})

    def test_update_the_band_is_the_apps_own_button(self):
        """Ask, a session and a remote assistant are refused, and nothing is started."""
        with self.runner({}):
            for via in ("ask", "session", "remote", "outbox"):
                with self.subTest(via):
                    out = self.pa.perform(self.root, {"verb": "band-update"}, via=via)[0]
                    self.assertFalse(out["ok"], out)
        self.assertEqual([], self.calls)

    def test_settings_keep_the_switch_and_the_cadence(self):
        self.assertEqual("Settings saved", self.pa.act(self.root, {"verb": "settings", "release-notice": True, "release-notice-every": 7}))
        self.assertTrue(self.lib.release_notice_on(self.root))
        self.assertEqual(dt.timedelta(days=7), self.lib.release_every(self.root))
        for bad in ({"release-notice": "yes"}, {"release-notice-every": 3}, {"release-notice-every": True}):
            with self.assertRaises(self.pa.Refused):
                self.pa.act(self.root, dict(bad, verb="settings"))


if __name__ == "__main__":
    unittest.main()
