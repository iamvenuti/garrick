"""One manifest per extra (#872): the schema, the seven manifests, and how the loader reads and evaluates them.

    cd tests && python3 -m unittest test_extra_manifest

Every folder under extras/ holds an extra.json the schema in template/System/tools/extra_manifest.py accepts. A secret is named with
where it is kept, never given. What leaves the machine points at an existing notice where there is one, and no manifest repeats a
notice's words. A check that runs a command runs a script in the extra's own folder, with this Python, no shell and a time limit; one
that needs the network is not run unless asked. Reads only: every test works in a temporary folder with a home of its own.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
EXTRAS = REPO / "extras"
LOADER = REPO / "template" / "System" / "tools" / "extra_manifest.py"
SEVEN = ("cmux", "fetch", "hooks", "jobs", "mods", "remote", "status")
RUN = 6     # a run of this many words of a notice, found in a manifest, is a restatement


def loader():
    spec = importlib.util.spec_from_file_location("extra_manifest_under_test", LOADER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def raw(name):
    return json.loads((EXTRAS / name / "extra.json").read_text(encoding="utf-8"))


def words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def runs(text, n=RUN):
    w = words(text)
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def good():
    """A small manifest the schema accepts, for the unit tests to spoil."""
    return {"schema": 1, "name": "remote", "title": "Remote", "summary": "A service.", "page": "docs/extras/remote-access.md",
            "requires": {"extras": [], "tools": []}, "secrets": [], "installed": [{"kind": "file", "path": "System/remote/service.py"}],
            "health_checks": [], "setup_time": "Ten minutes", "cost": "Nothing", "leaves_machine": {"nothing": True}}


class EveryExtraHasAManifest(unittest.TestCase):
    def test_each_of_the_seven_folders_holds_a_manifest(self):
        folders = sorted(p.name for p in EXTRAS.iterdir() if p.is_dir())
        self.assertEqual(folders, list(SEVEN), "a new extra needs its manifest and a place in this test")
        for name in SEVEN:
            self.assertTrue((EXTRAS / name / "extra.json").is_file(), "extras/%s has no extra.json" % name)

    def test_the_schema_accepts_each_and_the_set(self):
        m = loader()
        self.assertEqual(sorted(m.KNOWN), sorted(SEVEN))
        found = m.repo_manifests(REPO)
        self.assertEqual(sorted(found), sorted(SEVEN))
        for name, (path, manifest, wrong) in found.items():
            self.assertEqual(wrong, [], "%s: %s" % (path, wrong))
            self.assertEqual(manifest["name"], name)
        self.assertEqual(m.problems_all({n: v[1] for n, v in found.items()}), [])

    def test_setup_order_puts_each_extra_after_what_it_requires(self):
        m = loader()
        manifests = {n: v[1] for n, v in m.repo_manifests(REPO).items()}
        order = m.ordered(manifests)
        self.assertEqual(sorted(order), sorted(SEVEN))
        for name in order:
            for need in manifests[name]["requires"]["extras"]:
                self.assertLess(order.index(need), order.index(name), "%s comes before %s, which it requires" % (name, need))

    def test_the_workspace_places_are_the_installers(self):
        spec = importlib.util.spec_from_file_location("install_for_manifest", REPO / "install.py")
        inst = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inst)
        theirs = {name: places[0][1] for name, _, places in inst.EXTRAS}
        self.assertEqual(loader().WORKSPACE_PLACES, theirs)
        self.assertEqual(loader().KEPT_RELEASE, inst.KEPT_RELEASE)


class LeavesTheMachine(unittest.TestCase):
    def test_the_remote_extra_points_at_its_notice_and_its_manifest(self):
        routes = raw("remote")["leaves_machine"]["routes"]
        pointers = [p for r in routes for p in r.get("notice", [])]
        self.assertIn("extras/remote/notice.md", pointers)
        self.assertIn("extras/remote/manifest.json", pointers)
        self.assertFalse(any("what" in r for r in routes), "the remote extra says in its own words what its notice says")

    def test_no_manifest_repeats_a_notice(self):
        m = loader()
        notices = {"extras/remote/notice.md", "extras/remote/notice-second.md", "extras/remote/notice-reader.md", "extras/fetch/telegram_receiver.py#EXPOSURE"}
        for name in SEVEN:
            for r in raw(name).get("leaves_machine", {}).get("routes", []):
                notices |= set(r.get("notice", []))
        shingles = set()
        for p in sorted(notices):
            text = m.notice_text(REPO, p) if p.endswith(("#EXPOSURE", ".md")) else None
            if p.endswith(".md") or "#" in p:
                self.assertIsNotNone(text, "%s does not resolve" % p)
                shingles |= runs(text)
        self.assertTrue(shingles)
        for name in SEVEN:
            text = (EXTRAS / name / "extra.json").read_text(encoding="utf-8")
            hits = sorted(runs(" ".join(str(v) for v in _strings(json.loads(text)))) & shingles)
            self.assertEqual(hits, [], "extras/%s/extra.json repeats a notice: %s" % (name, hits[:3]))

    def test_a_manifest_that_copies_the_notice_is_caught(self):
        m = loader()
        copied = runs(m.notice_text(REPO, "extras/remote/notice.md"))
        said = "A connected assistant can see it. " + m.notice_text(REPO, "extras/remote/notice.md").split(". ")[1]
        self.assertTrue(runs(said) & copied)

    def test_a_route_with_a_notice_takes_no_words_of_its_own(self):
        m = loader()
        x = good()
        x["leaves_machine"] = {"routes": [{"to": "a connected assistant", "notice": ["extras/remote/notice.md"], "what": "Your notes."}]}
        self.assertTrue(any("one of what and notice" in p for p in m.problems(x, repo=REPO)))
        x["leaves_machine"] = {"routes": [{"to": "a connected assistant", "notice": ["extras/remote/nothing-here.md"]}]}
        self.assertTrue(any("not there" in p for p in m.problems(x, repo=REPO)))
        x["leaves_machine"] = {"routes": [{"to": "a connected assistant", "notice": ["../outside.md"]}]}
        self.assertTrue(any("not a file under" in p for p in m.problems(x, repo=REPO)))

    def test_every_notice_pointer_resolves(self):
        m = loader()
        for name in SEVEN:
            for r in raw(name).get("leaves_machine", {}).get("routes", []):
                for p in r.get("notice", []):
                    self.assertIsNotNone(m.notice_text(REPO, p), "%s: %s does not resolve" % (name, p))


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


class Secrets(unittest.TestCase):
    def test_each_secret_is_named_with_where_it_is_kept(self):
        for name in SEVEN:
            for s in raw(name)["secrets"]:
                self.assertEqual(set(s), {"name", "kept"}, name)

    def test_a_value_is_refused(self):
        m = loader()
        x = good()
        x["secrets"] = [{"name": "The bot token", "kept": "the Keychain", "value": "x"}]
        self.assertTrue(any("never given" in p for p in m.problems(x)))
        x["secrets"] = [{"name": "The bot token", "kept": "the Keychain"}]
        self.assertEqual(m.problems(x), [])
        x["secrets"] = [{"name": "The bot token", "kept": "the Keychain, 8641975320:AAHk3t9QwErTyUiOpAsDfGhJkLzXcVbNm"}]
        self.assertTrue(any("looks like a secret" in p for p in m.problems(x)))
        x = good()
        x["summary"] = "Signs in with sk-ant-api03-Zq8vT2mN4bW7xY1cR5dF9gH3jK6lP0sA."
        self.assertTrue(any("looks like a secret" in p for p in m.problems(x)))


class Checks(unittest.TestCase):
    def setUp(self):
        self.m = loader()
        self.tmp = Path(tempfile.mkdtemp(prefix="extra-manifest-"))
        self.ws = self.tmp / "ws"
        self.home = self.tmp / "home"
        (self.ws / "System" / "remote").mkdir(parents=True)
        self.home.mkdir()
        self.extra = self.ws / "System" / "remote"
        (self.extra / "service.py").write_text("print('ok')\n", encoding="utf-8")
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def runner(self, out="ok", code=0):
        def run(args, timeout):
            self.calls.append((args, timeout))
            return subprocess.CompletedProcess(args, code, out + "\n", "")
        return run

    def cmd(self, **over):
        c = {"kind": "command", "argv": ["{python}", "{extra}/service.py", "--workspace", "{workspace}", "--check"], "expect": "ok",
             "timeout": 10, "what": "the service would start"}
        c.update(over)
        return c

    def test_a_command_is_a_script_in_the_extras_folder_run_by_this_python_with_no_shell(self):
        x = good()
        for argv, said in ((["/bin/sh", "-c", "echo ok"], "runs '/bin/sh'"), (["{python}", "/tmp/x.py"], "inside the extra's own folder"),
                           (["{python}", "{extra}/../jobs/job.py"], "inside the extra's own folder"),
                           (["{python}", "{extra}/service.py", "{home}"], "the only name"),
                           ("{python} {extra}/service.py", "no argv list")):
            x["health_checks"] = [self.cmd(argv=argv)]
            self.assertTrue(any(said in p for p in self.m.problems(x)), (argv, self.m.problems(x)))
        for t in (0, 11, 600, "5", True):
            x["health_checks"] = [self.cmd(timeout=t)]
            self.assertTrue(any("timeout" in p for p in self.m.problems(x)), t)
        x["health_checks"] = [self.cmd()]
        self.assertEqual(self.m.problems(x), [])

    def test_a_command_runs_as_a_list_with_its_time_limit_and_only_when_asked(self):
        cx = self.m.Context(self.ws, self.home, run=False, runner=self.runner())
        self.assertIsNone(self.m.check_result(self.cmd(), self.extra, cx))
        self.assertEqual(self.calls, [])
        cx = self.m.Context(self.ws, self.home, run=True, runner=self.runner())
        self.assertTrue(self.m.check_result(self.cmd(timeout=7), self.extra, cx))
        (args, timeout), = self.calls
        self.assertEqual(args, [sys.executable, str(self.extra / "service.py"), "--workspace", str(self.ws), "--check"])
        self.assertEqual(timeout, 7)
        cx = self.m.Context(self.ws, self.home, run=True, runner=self.runner("Remote access is off."))
        self.assertFalse(self.m.check_result(self.cmd(), self.extra, cx))

    def test_the_default_runner_stops_at_the_time_limit(self):
        slow = self.extra / "slow.py"
        slow.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
        cx = self.m.Context(self.ws, self.home, run=True)
        import time
        t0 = time.monotonic()
        self.assertFalse(self.m.check_result(self.cmd(argv=["{python}", "{extra}/slow.py"], timeout=1), self.extra, cx))
        self.assertLess(time.monotonic() - t0, 10)

    def test_a_script_that_leads_out_of_the_folder_never_runs(self):
        outside = self.tmp / "elsewhere.py"
        outside.write_text("print('ok')\n", encoding="utf-8")
        (self.extra / "link.py").symlink_to(outside)
        cx = self.m.Context(self.ws, self.home, run=True, runner=self.runner())
        self.assertFalse(self.m.check_result(self.cmd(argv=["{python}", "{extra}/link.py"]), self.extra, cx))
        self.assertEqual(self.calls, [])

    def test_the_network_is_not_asked_by_default(self):
        x = good()
        x["health_checks"] = [{"kind": "http", "url": "https://example.com/health", "what": "the site answers"}]
        self.assertTrue(any("this Mac's own" in p for p in self.m.problems(x)))
        c = {"kind": "http", "url": "http://127.0.0.1:9/health", "what": "the service answers"}
        x["health_checks"] = [c]
        self.assertEqual(self.m.problems(x), [])
        cx = self.m.Context(self.ws, self.home, run=True, network=False, runner=self.runner())
        self.assertIsNone(self.m.check_result(c, self.extra, cx))
        from unittest import mock
        import os
        env = {k: v for k, v in os.environ.items() if k != "GARRICK_EXTRAS_NETWORK"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(self.m.Context(self.ws, self.home, run=True).network)
        with mock.patch.dict(os.environ, {"GARRICK_EXTRAS_NETWORK": "1"}):
            self.assertTrue(self.m.Context(self.ws, self.home, run=True).network)

    def serve(self, answer):
        """A server on this Mac's own address that answers each request with `answer(path)`: (status, headers). Its requests listed."""
        import http.server
        import threading
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                status, headers = answer(self.path)
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1], seen

    def test_a_loopback_check_follows_no_redirect(self):
        port, seen = self.serve(lambda path: (302, {"Location": "/ok"}) if path == "/health" else (200, {}))
        cx = self.m.Context(self.ws, self.home, run=True, network=True, runner=self.runner())
        c = {"kind": "http", "url": "http://127.0.0.1:%d/health" % port, "what": "the service answers"}
        from unittest import mock
        import os
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "no_proxy", "all_proxy")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertFalse(self.m.check_result(c, self.extra, cx))
        self.assertEqual(seen, ["/health"], "the redirect was followed")
        self.assertTrue(self.m.check_result(dict(c, expect=302), self.extra, cx))

    def test_a_loopback_check_takes_no_proxy_from_the_environment(self):
        port, seen = self.serve(lambda path: (200, {}))
        proxy, through = self.serve(lambda path: (200, {}))
        cx = self.m.Context(self.ws, self.home, run=True, network=True, runner=self.runner())
        c = {"kind": "http", "url": "http://127.0.0.1:%d/health" % port, "what": "the service answers"}
        from unittest import mock
        import os
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("no_proxy",)}
        env.update(http_proxy="http://127.0.0.1:%d" % proxy, HTTP_PROXY="http://127.0.0.1:%d" % proxy)
        import urllib.request
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(urllib.request, "_opener", None):   # no opener kept from before
            self.assertTrue(self.m.check_result(c, self.extra, cx))
        self.assertEqual(through, [], "the check went through the proxy the environment names")
        self.assertEqual(seen, ["/health"])

    def test_a_check_of_a_host_that_is_not_loopback_never_connects(self):
        import socket
        from unittest import mock
        calls = []

        def connect(address, *a, **k):
            calls.append(address)
            raise OSError("no network in a test")
        cx = self.m.Context(self.ws, self.home, run=True, network=True, runner=self.runner())
        with mock.patch.object(socket, "create_connection", connect), mock.patch.object(socket, "getaddrinfo",
                                                                                      lambda *a, **k: calls.append(a) or []):
            for url in ("http://192.0.2.1/health", "https://127.0.0.1/health", "http://localhost.example.com/health",
                        "http://127.0.0.1@192.0.2.1/health"):
                self.assertFalse(self.m.check_result({"kind": "http", "url": url, "what": "x"}, self.extra, cx), url)
        self.assertEqual(calls, [], "a check that is not of this Mac's own address reached for the network")

    def test_no_shipped_manifest_asks_the_network(self):
        for name in SEVEN:
            self.assertNotIn('"http"', (EXTRAS / name / "extra.json").read_text(encoding="utf-8"), name)

    def test_files_and_settings_read_inside_the_workspace_and_the_home_only(self):
        x = good()
        for bad in ("/etc/passwd", "../x", "System/../../x", "~root/x", "~/../x"):
            x["installed"] = [{"kind": "file", "path": bad}]
            self.assertTrue(self.m.problems(x), bad)
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"env": {"CLAUDE_CODE_PLUGIN_DIRS": "/a/garrick-band"}}),
                                                            encoding="utf-8")
        cx = self.m.Context(self.ws, self.home)
        on = {"kind": "setting", "file": "~/.claude/settings.json", "key": "env.CLAUDE_CODE_PLUGIN_DIRS", "contains": "garrick-band"}
        self.assertTrue(self.m.check_result(on, self.extra, cx))
        self.assertFalse(self.m.check_result(dict(on, contains="other"), self.extra, cx))
        self.assertTrue(self.m.check_result({"kind": "file", "path": "System/remote/service.py"}, self.extra, cx))

    def test_evaluate_asks_health_only_of_an_extra_that_is_installed_and_on(self):
        man = raw("remote")
        path = self.extra / "extra.json"
        cx = self.m.Context(self.ws, self.home, run=True, runner=self.runner())
        r = self.m.evaluate(man, path, cx)
        self.assertEqual((r["installed"], r["on"], r["healthy"]), (True, False, None))
        self.assertEqual(self.calls, [])
        state = self.home / "Library" / "Application Support" / "Garrick" / "remote"
        state.mkdir(parents=True)
        (state / "settings.json").write_text(json.dumps({"status": "on"}), encoding="utf-8")
        r = self.m.evaluate(man, path, cx)
        self.assertEqual((r["installed"], r["on"]), (True, True))
        self.assertEqual(r["failed"], ["the service is loaded"])      # the fake launchctl answers "ok", which names no label
        self.assertFalse(r["healthy"])


class Found(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="extra-found-"))
        self.ws, self.home = self.tmp / "ws", self.tmp / "home"
        self.m = loader()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, folder, name):
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(EXTRAS / name / "extra.json", folder / "extra.json")

    def test_the_workspace_copy_then_the_kept_release_and_nowhere_else(self):
        self.put(self.ws / "System" / "status", "status")
        kept = self.home / "Library" / "Application Support" / "Garrick" / "garrick" / "extras"
        self.put(kept / "status", "status")
        self.put(kept / "hooks", "hooks")
        self.put(self.ws / "System" / "evil", "remote")         # not a place an extra lives: never found
        self.put(kept / "mods", "hooks")                         # a manifest whose name is not its folder's
        got = self.m.found(self.ws, self.home)
        self.assertEqual(sorted(got), ["hooks", "status"])
        self.assertEqual(got["status"][0], self.ws / "System" / "status" / "extra.json")
        self.assertEqual(got["hooks"][0], kept / "hooks" / "extra.json")

    def test_a_manifest_the_schema_refuses_is_not_found(self):
        folder = self.ws / "System" / "remote"
        folder.mkdir(parents=True)
        bad = raw("remote")
        bad["health_checks"] = [{"kind": "command", "argv": ["/bin/sh", "-c", "true"], "timeout": 1, "what": "x"}]
        (folder / "extra.json").write_text(json.dumps(bad), encoding="utf-8")
        self.assertEqual(self.m.found(self.ws, self.home), {})


class SetupOffer(unittest.TestCase):
    """The setup skill offers the extras in the order to set them up, with the time and the cost, from the manifests."""

    SKILL = REPO / "template" / "System" / "skills" / "setup" / "SKILL.md"

    def test_the_skill_offers_the_extras_from_their_manifests(self):
        text = self.SKILL.read_text(encoding="utf-8")
        self.assertIn("## The extras offer", text, "the setup skill has no extras offer")
        offer = text.split("## The extras offer", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(offer.split())
        self.assertIn("python3 System/tools/extra_manifest.py list --workspace .", flat)
        self.assertIn("System/garrick-docs/extras/index.md", flat)
        for said in ("requires.extras", "requires.tools", "time and cost", "never ask for its value"):
            self.assertIn(said, flat)
        self.assertIn("*The extras offer*", text.split("## The extras offer", 1)[0], "Set up Garrick never comes to the offer")

    def test_the_list_is_in_setup_order_with_time_and_cost_and_runs_nothing(self):
        tmp = Path(tempfile.mkdtemp(prefix="extra-offer-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        ws, home = tmp / "ws", tmp / "home"
        (ws / "System" / "status").mkdir(parents=True)
        shutil.copy(EXTRAS / "status" / "extra.json", ws / "System" / "status" / "extra.json")
        (ws / "System" / "status" / "live.py").write_text("", encoding="utf-8")
        kept = home / "Library" / "Application Support" / "Garrick" / "garrick" / "extras"
        for name in SEVEN:
            (kept / name).mkdir(parents=True)
            shutil.copy(EXTRAS / name / "extra.json", kept / name / "extra.json")
        fakebin = tmp / "bin"
        fakebin.mkdir()
        said = tmp / "launchctl-called"
        (fakebin / "launchctl").write_text("#!/bin/sh\ntouch %s\n" % said, encoding="utf-8")
        (fakebin / "launchctl").chmod(0o755)
        import os
        env = dict(os.environ, HOME=str(home), PATH="%s:/usr/bin:/bin" % fakebin)
        env.pop("GARRICK_EXTRAS_NETWORK", None)
        done = subprocess.run([sys.executable, str(LOADER), "list", "--workspace", str(ws)], env=env, capture_output=True, text=True,
                              timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)
        names = [r["name"] for r in rows]
        self.assertEqual(sorted(names), sorted(SEVEN))
        for r in rows:
            for need in r["requires"]["extras"]:
                self.assertLess(names.index(need), names.index(r["name"]))
            self.assertTrue(r["setup_time"] and r["cost"] and r["title"] and r["page"])
        by = {r["name"]: r for r in rows}
        self.assertIs(by["status"]["installed"], True)
        self.assertIs(by["remote"]["installed"], False)
        self.assertFalse(said.exists(), "listing the extras asked launchctl")


class Page(unittest.TestCase):
    """The table of docs/extras/index.md, and what each extra's own page says it needs, costs and sends, are generated from the
    manifests by tools/extras_page.py, and fail here when they are out of date."""

    PAGE = REPO / "docs" / "extras" / "index.md"

    def generator(self):
        spec = importlib.util.spec_from_file_location("extras_page_under_test", REPO / "tools" / "extras_page.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_the_pages_are_the_ones_the_manifests_give(self):
        pages = self.generator().pages()
        self.assertEqual({"docs/extras/index.md"} | {raw(n)["page"].partition("#")[0] for n in SEVEN},
                         {p.relative_to(REPO).as_posix() for p in pages})
        for path, text in pages.items():
            self.assertEqual(path.read_text(encoding="utf-8"), text, "%s is out of date: run python3 tools/extras_page.py --write" % path.name)

    def test_each_extras_own_page_says_what_it_needs_costs_keeps_and_sends(self):
        """What docs/extras/every-extra.md held for each extra is on that extra's page (#1066)."""
        for name in SEVEN:
            m = raw(name)
            text = (REPO / m["page"].partition("#")[0]).read_text(encoding="utf-8")
            part = text.split("\n## What it needs, costs and sends\n", 1)[1].split("\n## ", 1)[0]
            with self.subTest(name):
                self.assertIn("**Setup:** %s." % m["setup_time"].rstrip("."), part)
                self.assertIn("**Cost:** %s." % m["cost"].rstrip("."), part)
                for tool in m["requires"]["tools"]:
                    self.assertIn(tool["why"].rstrip("."), part)
                for secret in m["secrets"]:
                    self.assertIn("**Secret:** %s, kept in %s." % (secret["name"], secret["kept"].rstrip(".")), part)
                self.assertEqual(len(m["leaves_machine"].get("routes") or [None]), part.count("**Leaves this Mac:**"))
                for check in m["health_checks"]:
                    self.assertIn(check["what"], part)

    def test_a_page_with_no_place_for_its_part_is_refused(self):
        gen = self.generator()
        with self.assertRaises(SystemExit):
            gen.put("# A page\n\nText.\n", "facts: jobs", "- x")

    def test_the_page_lists_every_extra_with_its_cost_and_what_it_sends_in_setup_order(self):
        text = self.PAGE.read_text(encoding="utf-8")
        table = [l for l in text.splitlines() if l.startswith("| [")]
        self.assertEqual(len(table), len(SEVEN))
        order = []
        for line in table:
            title = line[3:line.index("]")]
            name = next(n for n in SEVEN if raw(n)["title"] == title)
            order.append(name)
            self.assertIn(raw(name)["cost"].replace("|", "\\|"), line)
        for name in order:
            for need in raw(name)["requires"]["extras"]:
                self.assertLess(order.index(need), order.index(name))
        self.assertIn("`extras/remote/notice.md` and `extras/remote/manifest.json`", text)
        self.assertEqual(runs(text) & runs(loader().notice_text(REPO, "extras/remote/notice.md")), set())

    def test_a_changed_manifest_changes_the_page(self):
        gen = self.generator()
        before = "".join(gen.pages().values())
        original = gen.loader

        def changed():
            em = original()
            real = em.repo_manifests

            def manifests(repo):
                out = real(repo)
                path, m, wrong = out["cmux"]
                m = dict(m, cost="Twelve dollars a month")
                out["cmux"] = (path, m, wrong)
                return out
            em.repo_manifests = manifests
            return em
        gen.loader = changed
        after = gen.pages()
        self.assertNotIn("Twelve dollars a month", before)
        self.assertEqual(["cmux.md", "index.md"], sorted(p.name for p, text in after.items() if "Twelve dollars a month" in text))


class SettingsRows(unittest.TestCase):
    """Settings › About's extras rows, as the helper reads them: installed, healthy and what it sends, per extra, running nothing."""

    def setUp(self):
        self.m = loader()
        self.tmp = Path(tempfile.mkdtemp(prefix="extra-rows-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ws, self.home = self.tmp / "ws", self.tmp / "home"
        for name, folder in (("status", "status"), ("remote", "remote"), ("jobs", "jobs")):
            (self.ws / "System" / folder).mkdir(parents=True)
            shutil.copy(EXTRAS / name / "extra.json", self.ws / "System" / folder / "extra.json")
        (self.ws / "System" / "status" / "live.py").write_text("", encoding="utf-8")
        (self.ws / "System" / "remote" / "service.py").write_text("raise SystemExit('ran')\n", encoding="utf-8")
        (self.ws / "System" / "jobs" / "job.py").write_text("", encoding="utf-8")
        (self.ws / "System" / "jobs" / "headless-settings.json").write_text("{}", encoding="utf-8")
        self.home.mkdir()

    def rows(self):
        return {r["name"]: r for r in self.m.settings_rows(self.ws, self.home)}

    def keep(self, findings):
        (self.ws / "System" / "generated").mkdir(parents=True, exist_ok=True)
        (self.ws / "System" / "generated" / "status.check.json").write_text(json.dumps(
            {"workspace": str(self.ws), "at": 1.0, "result": {"findings": findings}}), encoding="utf-8")

    def remote_on(self):
        state = self.home / "Library" / "Application Support" / "Garrick" / "remote"
        state.mkdir(parents=True)
        (state / "settings.json").write_text(json.dumps({"status": "on"}), encoding="utf-8")

    def test_each_row_says_installed_healthy_and_what_it_sends_in_words(self):
        rows = self.rows()
        self.assertEqual(list(rows), ["status", "jobs", "remote"])
        self.assertEqual(rows["status"]["state"], "Not working")             # no app in this home's Applications
        self.assertEqual(rows["status"]["why"], "Garrick checks that the app is built in ~/Applications, and found otherwise. "
                         "Ask your assistant to put it right. The page \u201cEvery extra\u201d in the Guide says where to look.")
        self.assertEqual(rows["remote"]["state"], "Off")
        self.assertEqual(rows["remote"]["sends"], "Sends to a connected assistant: what its notice says.")
        self.assertEqual(rows["jobs"]["state"], "Off")                         # no job's plist in this home's launchd agents folder
        self.assertTrue(rows["jobs"]["sends"].startswith("Sends to the company behind your assistant: an assistant job's prompt"))
        self.assertEqual({n: r["short"] for n, r in rows.items()}, {
            "status": "Ask sends your question and context to the company behind your assistant.",
            "remote": "Sends the work you allow to a connected assistant.",
            "jobs": "Job requests to the company behind your assistant. Files to your online backups."})
        self.assertEqual("Sign-in: your mail server. Chat: Telegram and the company behind your assistant.", self.m.sends_short(raw("fetch")))
        for name in self.m.KNOWN:                                               # one line each, and it names every place the whole one does
            m = raw(name)
            short = self.m.sends_short(m)
            self.assertLessEqual(len(short), 80, name)
            self.assertTrue(all(r["to"] in short for r in self.m.sends(m)), short)
            self.assertEqual(short == "Sends nothing off this Mac.", not self.m.sends(m))
        app = self.home / "Applications" / "Garrick.app" / "Contents"
        app.mkdir(parents=True)
        (app / "Info.plist").write_text("", encoding="utf-8")
        self.assertEqual((self.rows()["status"]["state"], self.rows()["status"]["healthy"]), ("Working", True))
        for r in rows.values():
            self.assertEqual(set(r), {"name", "title", "installed", "on", "healthy", "state", "why", "sends", "short", "page"})

    def agents(self, *labels):
        folder = self.home / "Library" / "LaunchAgents"
        folder.mkdir(parents=True, exist_ok=True)
        for label in labels:
            (folder / (label + ".plist")).write_text("<plist/>", encoding="utf-8")
        return folder

    def fetch(self):
        kept = self.home.joinpath(*self.m.KEPT_RELEASE, "extras", "fetch")
        kept.mkdir(parents=True)
        shutil.copy(EXTRAS / "fetch" / "extra.json", kept / "extra.json")

    def test_scheduled_jobs_say_off_scheduled_not_working_and_not_installed(self):
        folder = self.agents()
        (folder / "garrick.status.plist.retired").write_text("<plist/>", encoding="utf-8")
        (folder / "garrick.mine.plist").write_text("<plist/>", encoding="utf-8")
        r = self.rows()["jobs"]
        self.assertEqual((r["state"], r["on"]), ("Off", False))                # no plist of a job the manifest names
        self.agents("garrick.gr-nightly")
        r = self.rows()["jobs"]
        # N2: the plist is there, which says nothing of whether launchd has loaded it (bootout leaves it): Scheduled, never Working
        self.assertEqual((r["state"], r["on"], r["healthy"]), ("Scheduled", True, None))
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        self.keep([])
        r = self.rows()["jobs"]
        self.assertEqual((r["state"], r["healthy"]), ("Scheduled", None))        # a kept check with no failure does not ask launchd for the jobs
        self.keep([{"check": "extras", "severity": "warning", "path": "System/jobs/extra.json", "message": "x", "ear": "x",
                    "token": "jobs: the settings that stop a scheduled job from sending, sharing or deleting anything are in place"}])
        r = self.rows()["jobs"]
        self.assertEqual((r["state"], r["healthy"]), ("Not working", False))
        (self.ws / "System" / "jobs" / "job.py").unlink()
        self.assertEqual(self.rows()["jobs"]["state"], "Not installed")

    def test_mail_and_telegram_say_not_installed_without_telegram_and_follow_the_check_with_it(self):
        self.fetch()
        r = self.rows()["fetch"]
        self.assertEqual((r["state"], r["installed"]), ("Not installed", False))   # no Telegram config, no receiver's plist
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        config = self.home / ".config" / "garrick"
        config.mkdir(parents=True)
        (config / "telegram.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.rows()["fetch"]["state"], "Not checked yet")       # whether the receiver is loaded is the check's to ask
        self.keep([])
        self.assertEqual((self.rows()["fetch"]["state"], self.rows()["fetch"]["healthy"]), ("Working", True))
        self.keep([{"check": "extras", "severity": "warning", "path": "~/x", "message": "x", "ear": "x",
                    "token": "fetch: the Telegram receiver is loaded"}])
        r = self.rows()["fetch"]
        self.assertEqual((r["state"], r["why"]), ("Not working", "Garrick checks that the Telegram receiver is loaded, and found otherwise." + " " + self.m.PUT_RIGHT))
        (config / "telegram.json").unlink()
        self.agents("garrick.gr-telegram")
        self.keep([])
        r = self.rows()["fetch"]
        self.assertEqual((r["state"], r["installed"]), ("Working", True))        # the receiver's plist alone says it is installed

    def test_a_plist_says_installed_or_on_but_never_healthy(self):
        # N5: mail's one health check is the receiver's launchd label, so a plist that answered health would say Working here
        self.fetch()
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        config = self.home / ".config" / "garrick"
        config.mkdir(parents=True)
        (config / "telegram.json").write_text("{}", encoding="utf-8")
        self.agents("garrick.gr-telegram")
        r = self.rows()["fetch"]
        self.assertEqual((r["state"], r["installed"], r["healthy"]), ("Not checked yet", True, None))   # loaded is the check's to say, never a file's

    def test_what_only_the_check_asks_comes_from_its_kept_result(self):
        self.remote_on()
        self.assertEqual(self.rows()["remote"]["state"], "Installed")           # no setup.md: the check did not read the extras
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        self.assertEqual(self.rows()["remote"]["state"], "Not checked yet")
        self.keep([])
        self.assertEqual((self.rows()["remote"]["state"], self.rows()["remote"]["healthy"]), ("Working", True))
        self.keep([{"check": "extras", "severity": "warning", "path": "System/remote/extra.json", "message": "x", "ear": "x",
                    "token": "remote: the service is loaded"}])
        r = self.rows()["remote"]
        self.assertEqual((r["state"], r["healthy"], r["why"]), ("Not working", False, "Garrick checks that the service is loaded, and found otherwise." + " " + self.m.PUT_RIGHT))

    def test_a_kept_result_of_a_check_that_lacks_its_other_file_says_nothing(self):
        """0.119.0: without check_more.py the check did not read the extras, so finding nothing about one does not make it Working."""
        self.remote_on()
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        self.keep([])
        self.assertEqual("Working", self.rows()["remote"]["state"])
        self.keep([{"check": "updates", "severity": "error", "path": "System/tools/check_more.py", "message": "is missing"}])
        self.assertEqual("Not checked yet", self.rows()["remote"]["state"])
        self.assertIsNone(self.m.kept_failures(self.ws))

    def test_a_kept_result_of_another_workspace_says_nothing(self):
        self.remote_on()
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        (self.ws / "System" / "generated").mkdir(parents=True)
        (self.ws / "System" / "generated" / "status.check.json").write_text(json.dumps(
            {"workspace": "/elsewhere", "at": 1.0, "result": {"findings": [{"check": "extras", "token": "remote: the service is loaded"}]}}),
            encoding="utf-8")
        self.assertEqual(self.rows()["remote"]["state"], "Not checked yet")

    def test_the_rows_run_no_command(self):
        self.remote_on()
        (self.ws / "System" / "setup.md").write_text("", encoding="utf-8")
        calls = []
        real = subprocess.run
        try:
            subprocess.run = lambda *a, **k: calls.append(a) or real(*a, **k)
            self.m.subprocess.run = subprocess.run
            self.rows()
        finally:
            subprocess.run = real
            self.m.subprocess.run = real
        self.assertEqual(calls, [])


class HelperSendsTheRows(unittest.TestCase):
    """live.py's `settings` document carries the rows, as extra_manifest.settings_rows reads them with the helper's own HOME."""

    def test_the_settings_document_holds_the_extras_rows(self):
        sys.path.insert(0, str(HERE))
        import live_case as lc
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ws, home, jobs = lc.workspace(Path(tmp.name))
        (ws / "System" / "remote").mkdir(parents=True, exist_ok=True)
        if (EXTRAS / "remote" / "extra.json").is_file():          # a tree with no manifests still runs to the assertion below
            shutil.copy(EXTRAS / "remote" / "extra.json", ws / "System" / "remote" / "extra.json")
        (ws / "System" / "remote" / "service.py").write_text("", encoding="utf-8")
        h = lc.Helper(ws, home, jobs)
        self.addCleanup(h.stop)
        h.first_docs()
        h.send({"type": "inputs", "draws": ["settings"]})
        body = h.doc("settings")["body"]
        self.assertIn("extras", body, "the settings document has no extras rows")
        self.assertEqual(body["extras"], json.loads(json.dumps(loader().settings_rows(ws, home))))
        self.assertIn("remote", [r["name"] for r in body["extras"]])


    def test_a_new_kept_check_sends_the_rows_again(self):
        sys.path.insert(0, str(HERE))
        import live_case as lc
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ws, home, jobs = lc.workspace(Path(tmp.name))
        (ws / "System" / "remote").mkdir(parents=True, exist_ok=True)
        shutil.copy(EXTRAS / "remote" / "extra.json", ws / "System" / "remote" / "extra.json")
        (ws / "System" / "remote" / "service.py").write_text("", encoding="utf-8")
        (ws / "System" / "setup.md").write_text("", encoding="utf-8")
        state = home / "Library" / "Application Support" / "Garrick" / "remote"
        state.mkdir(parents=True, exist_ok=True)
        (state / "settings.json").write_text(json.dumps({"status": "on"}), encoding="utf-8")
        (ws / "System" / "generated").mkdir(parents=True, exist_ok=True)         # before the helper starts: only the kept result changes
        h = lc.Helper(ws, home, jobs)
        self.addCleanup(h.stop)
        h.first_docs()
        h.send({"type": "inputs", "draws": ["settings"]})
        rows = {r["name"]: r for r in h.doc("settings")["body"]["extras"]}
        self.assertEqual(rows["remote"]["state"], "Not checked yet")
        (ws / "System" / "generated" / "status.check.json").write_text(json.dumps(
            {"workspace": str(ws), "at": 1.0, "result": {"findings": [{"check": "extras", "token": "remote: the service is loaded"}]}}),
            encoding="utf-8")
        got = h.doc("settings", timeout=15.0, pred=lambda body: any(r.get("state") == "Not working" for r in body.get("extras", [])))
        self.assertEqual({r["name"]: r["state"] for r in got["body"]["extras"]}["remote"], "Not working",
                         "the check's kept result changed and Settings' rows did not follow")


if __name__ == "__main__":
    unittest.main()
