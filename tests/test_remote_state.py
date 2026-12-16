"""Remote access (preview): the switch, its state folder, the host check and the actions of Settings (#695).

    cd tests && python3 -m unittest test_remote_state

Standard library only. The fake home, the fake state folder and a fake launchctl stand in for this Mac.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extras" / "remote" / "tests"))

from remote_fixture import RemoteCase, mod  # noqa: E402


class Case(RemoteCase):
    def setUp(self):
        super().setUp()
        self.act = mod("settings_actions")
        self.la = mod("launchagent")
        self.calls = []
        fake = self.home / "launchctl"
        mark = self.home / "launchctl.loaded"             # what launchd has loaded: bootstrap sets it, bootout clears it, print reads it
        fake.write_text("#!/bin/sh\necho \"$@\" >> %s\ncase \"$1\" in\n  print) [ -f %s ] && { echo \"\tstate = running\"; echo \"\tpath = $(cat %s)\"; exit 0; }; exit 113;;\n"
                        "  bootstrap) echo \"$3\" > %s; exit 0;;\n  bootout) rm -f %s; exit 0;;\nesac\nexit 0\n"
                        % (self.home / "launchctl.log", mark, mark, mark, mark), encoding="utf-8")
        fake.chmod(0o755)
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(fake)

    def run_act(self, action, **kw):
        return self.act.run(self.ws, dict(kw, action=action))

    def make_runtime_ready(self):
        runtime = self.state.runtime_dir()
        (runtime / "python" / "bin").mkdir(parents=True)
        (runtime / "python" / "bin" / "python3").write_text("#!/bin/sh\n", encoding="utf-8")
        (runtime / "ready.json").write_text('{"ok": true, "lock": "%s"}' % self.state.lock_hash(), encoding="utf-8")

    def launchctl_log(self):
        p = self.home / "launchctl.log"
        return p.read_text() if p.exists() else ""


class StateFolder(Case):
    def test_the_state_folder_is_private_and_outside_the_workspace(self):
        self.state.set_status("on")
        folder = self.state.home()
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((folder / "settings.json").stat().st_mode), 0o600)
        self.assertNotIn(str(self.ws), str(folder))

    def test_default_folder_is_application_support_under_home(self):
        del os.environ["GARRICK_REMOTE_HOME"]
        self.assertEqual(self.state.home(), self.home / "Library" / "Application Support" / "Garrick" / "remote")

    def test_a_missing_or_broken_file_reads_as_off(self):
        self.assertEqual(self.state.status(), "off")
        self.state.ensure_home()
        (self.state.home() / "settings.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(self.state.status(), "off")
        (self.state.home() / "settings.json").write_text('{"status": "sure"}', encoding="utf-8")
        self.assertEqual(self.state.status(), "off")

    def test_secret_files_are_0600(self):
        code, _ = self.store.make_pairing_code()
        self.store.handle_key()
        for name in ("auth.json", "handle.key", "auth.lock"):
            self.assertEqual(stat.S_IMODE((self.state.home() / name).stat().st_mode), 0o600, name)

    def test_the_default_port_and_loopback(self):
        self.assertEqual(self.state.port(), 8781)
        self.assertEqual(self.state.LOOPBACK, "127.0.0.1")


class HostCheck(Case):
    def test_a_roaming_computer_cannot_turn_it_on(self):
        self.role("roaming")
        out = self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertFalse(out["ok"])
        self.assertIn("roaming", out["say"])
        self.assertEqual(self.state.status(), "off")
        self.assertFalse(self.la.written())
        self.assertEqual(self.spawned, [])

    def test_solo_and_server_may(self):
        for role in ("solo", "server"):
            self.role(role)
            self.assertEqual(self.state.host_refusal(self.ws), "", role)
            self.assertTrue(self.state.view(self.ws)["can_enable"])

    def test_a_computer_with_no_role_file_is_solo(self):
        self.assertEqual(self.state.role(self.ws), "solo")

    def test_a_workspace_that_cannot_say_its_role_is_refused(self):
        os.unlink(str(self.ws / "System" / "tools"))
        self.assertEqual(self.state.role(self.ws), "roaming")
        self.assertNotEqual(self.state.host_refusal(self.ws), "")

    def test_resume_on_a_roaming_computer_is_refused(self):
        self.turn_on()
        self.run_act("pause")
        self.role("roaming")
        out = self.run_act("resume")
        self.assertFalse(out["ok"])
        self.assertEqual(self.state.status(), "paused")

    def test_not_installed_changes_nothing(self):
        os.unlink(str(self.ws / "System" / "remote"))
        out = self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertFalse(out["ok"])
        self.assertEqual(self.state.status(), "off")
        self.assertEqual(self.state.view(self.ws)["installed"], False)


class Actions(Case):
    def test_enable_with_an_address_of_your_own_starts_the_setup_when_the_software_is_missing(self):
        out = self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.state.status(), "on")
        self.assertEqual(self.state.address()["url"], "https://home.example.test")
        self.assertEqual(len(self.spawned), 1)
        self.assertIn("setup_runtime.py", " ".join(self.spawned[0][0]))
        self.assertFalse(self.la.written())                                  # nothing starts before the software is there

    def test_enable_with_the_software_ready_loads_the_agent(self):
        self.make_runtime_ready()
        out = self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertTrue(out["ok"], out)
        self.assertTrue(self.la.written())
        self.assertIn("bootstrap", self.launchctl_log())
        self.assertEqual(self.spawned, [])

    def test_a_runtime_made_from_an_older_lock_is_set_up_again(self):
        self.make_runtime_ready()
        (self.state.runtime_dir() / "ready.json").write_text('{"ok": true, "lock": "an-older-lock"}', encoding="utf-8")
        self.assertFalse(self.state.runtime_current())
        self.assertFalse({s["key"]: s["done"] for s in self.state.view(self.ws)["steps"]}["software"])
        out = self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertTrue(out["ok"])
        self.assertEqual(len(self.spawned), 1)
        self.assertFalse(self.la.written())

    def test_resume_sets_up_the_software_first_when_it_is_missing_or_older(self):
        self.make_runtime_ready()
        self.turn_on()
        self.run_act("pause")
        (self.state.runtime_dir() / "ready.json").write_text('{"ok": true, "lock": "an-older-lock"}', encoding="utf-8")
        out = self.run_act("resume")
        self.assertTrue(out["ok"])
        self.assertEqual(self.state.status(), "on")
        self.assertEqual(len(self.spawned), 1)
        self.assertFalse(self.la.written())                                  # the service starts when the setup is done
        self.assertIn("Setting up the service software first", out["say"])

    def test_resume_with_current_software_starts_the_agent(self):
        self.make_runtime_ready()
        self.turn_on()
        self.run_act("pause")
        self.assertTrue(self.run_act("resume")["ok"])
        self.assertEqual(self.spawned, [])
        self.assertTrue(self.la.written())

    def test_a_pairing_code_needs_an_address(self):
        self.state.set_status("on")
        out = self.run_act("pair")
        self.assertFalse(out["ok"])
        self.assertIn("address", out["say"])
        self.assertFalse(self.store.pairing_state()["waiting"])

    def test_enable_never_runs_the_setup_twice_at_once(self):
        self.run_act("enable", adapter="own", address="https://home.example.test")
        self.state.write_json("setup.json", {"state": "running", "say": "x"})
        self.run_act("enable", adapter="own", address="https://home.example.test")
        self.assertEqual(len(self.spawned), 1)

    def test_a_bad_address_changes_nothing(self):
        for bad in ("http://home.example.test", "https://192.168.0.5", "https://localhost", "https://user:pw@home.example.test",
                    "https://home.example.test/path", "home.example.test", "https://nodots"):
            out = self.run_act("enable", adapter="own", address=bad)
            self.assertFalse(out["ok"], bad)
            self.assertEqual(self.state.status(), "off", bad)
            self.assertEqual(self.state.address()["url"], "", bad)

    def test_pause_closes_at_once_and_resume_opens(self):
        self.make_runtime_ready()
        self.turn_on()
        self.assertTrue(self.run_act("pause")["ok"])
        self.assertEqual(self.state.status(), "paused")
        self.assertFalse(self.run_act("pair")["ok"])                        # no code while paused
        self.assertTrue(self.run_act("resume")["ok"])
        self.assertEqual(self.state.status(), "on")

    def test_a_second_resume_or_pause_answers_as_a_success_and_changes_nothing(self):
        """R7: a second press says where things stand, not in red, and touches neither the state nor the agent."""
        self.make_runtime_ready()
        self.turn_on()
        before = self.launchctl_log()
        out = self.run_act("resume")
        self.assertEqual({"ok": True, "say": "Remote access is already on."}, out)
        self.assertEqual(self.state.status(), "on")
        self.assertEqual(before, self.launchctl_log())                     # no restart of a service that runs
        self.assertTrue(self.run_act("pause")["ok"])
        before = self.launchctl_log()
        out = self.run_act("pause")
        self.assertEqual({"ok": True, "say": "Remote access is already paused."}, out)
        self.assertEqual(self.state.status(), "paused")
        self.assertEqual(before, self.launchctl_log())

    def test_resume_and_pause_when_off_are_still_refused(self):
        for action in ("resume", "pause"):
            out = self.run_act(action)
            self.assertFalse(out["ok"], action)
            self.assertEqual(self.state.status(), "off", action)

    def test_off_removes_the_agent_stops_the_relay_and_clears_the_code(self):
        self.make_runtime_ready()
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        self.assertTrue(self.run_act("pair")["ok"])
        self.la.plist_path().parent.mkdir(parents=True, exist_ok=True)
        self.la.plist_path().write_text("x")
        self.assertTrue(self.run_act("off")["ok"])
        self.assertEqual(self.state.status(), "off")
        self.assertFalse(self.la.written())
        self.assertFalse(self.store.pairing_state()["waiting"])
        self.assertIn("bootout", self.launchctl_log())

    def test_turn_off_says_when_what_starts_the_service_was_not_all_taken_back(self):
        """L1's rest: remove() answers False when the app's registration could not be taken back (any refusal but macOS 12's
        `unavailable`, which has nothing to take back) or the start-up file could not be removed. Turn off says so, and is still off."""
        self.make_runtime_ready()
        self.turn_on()
        with mock.patch.object(self.la, "remove", return_value=False):
            out = self.run_act("off")
        self.assertTrue(out["ok"])
        self.assertEqual(self.state.status(), "off")
        self.assertIn("could not all be taken back", out["say"])
        self.assertIn("Login Items", out["say"])
        self.turn_on()
        with mock.patch.object(self.la, "remove", return_value=True):
            self.assertNotIn("taken back", self.run_act("off")["say"])

    def test_pair_gives_a_six_digit_code_and_keeps_only_its_hash(self):
        self.turn_on()
        self.store.put_pending({"client": "c1", "name": "Maple phone"})
        out = self.run_act("pair")
        self.assertTrue(out["ok"])
        self.assertRegex(out["code"], r"^\d{6}$")
        self.assertEqual(out["seconds"], 300)
        self.assertNotIn(out["code"], out["say"])
        raw = (self.state.home() / "auth.json").read_text()
        self.assertNotIn(out["code"], raw)
        self.assertIn(self.store.sha(out["code"]), raw)

    def test_pair_needs_remote_access_on(self):
        self.assertFalse(self.run_act("pair")["ok"])

    def test_an_unknown_action_is_refused(self):
        self.assertFalse(self.run_act("wipe")["ok"])
        self.assertFalse(self.act.run(self.ws, "enable")["ok"])

    def test_actions_never_raise(self):
        with mock.patch.object(self.state, "set_status", side_effect=OSError("disk")):
            self.assertFalse(self.run_act("pause")["ok"])


class InstallPath(Case):
    """The way remote access gets into a workspace: copy extras/remote to System/remote, then update.py keeps it current."""

    def test_a_copied_folder_is_an_installed_extra_that_update_keeps_current(self):
        import importlib.util
        repo = Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(repo))
        spec = importlib.util.spec_from_file_location("garrick_update_for_remote", str(repo / "update.py"))
        upd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(upd)
        root = Path(self._tmp.name) / "fresh"
        (root / "System").mkdir(parents=True)
        self.assertNotIn("remote", upd.installed_extras(root))
        import shutil
        shutil.copytree(str(repo / "extras" / "remote"), str(root / "System" / "remote"), ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(str(root / "System" / "remote" / "tests"))
        self.assertIn("remote", upd.installed_extras(root))
        shipped = upd.extras_shipped(["remote"])
        self.assertIn("System/remote/service.py", shipped)
        self.assertIn("System/remote/requirements.lock", shipped)
        self.assertEqual([p for p in shipped if "/tests/" in p], [])
        self.assertEqual(upd.extra_place("extras/remote/state.py"), "System/remote/state.py")
        self.assertIsNone(upd.extra_place("extras/remote/tests/test_e2e.py"))


class LaunchAgent(Case):
    def test_the_plist_starts_at_login_and_restarts_only_after_a_crash(self):
        py, svc = Path("/x/python3"), Path("/x/service.py")
        data = self.la.make_plist(self.ws, py, svc, self.home / "logs")
        self.assertTrue(data["RunAtLoad"])
        self.assertEqual(data["KeepAlive"], {"SuccessfulExit": False})
        self.assertEqual(data["ProgramArguments"][:2], [str(py), str(svc)])

    def test_the_plist_names_garrick_app_so_macos_shows_the_service_under_it(self):
        """#848: the Login Items entry and the notice say Garrick, not python3. The key names the installed app's bundle
        identifier; a scratch app's is not it."""
        data = self.la.make_plist(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        self.assertEqual(["local.garrick.status"], data["AssociatedBundleIdentifiers"])
        written = self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        self.assertTrue(written["ok"])
        import plistlib
        on_disk = plistlib.loads(self.la.plist_path().read_bytes())
        self.assertEqual(["local.garrick.status"], on_disk["AssociatedBundleIdentifiers"])
        self.assertNotIn("scratch", repr(on_disk["AssociatedBundleIdentifiers"]))

    def test_install_writes_under_the_fake_home_and_calls_the_fake_launchctl(self):
        res = self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        self.assertTrue(res["ok"])
        self.assertTrue(str(self.la.plist_path()).startswith(str(self.home)))
        self.assertTrue(self.la.plist_path().is_file())
        self.assertIn("bootstrap", self.launchctl_log())

    def test_remove_unloads_and_deletes(self):
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        self.assertTrue(self.la.remove())
        self.assertFalse(self.la.plist_path().exists())


class View(Case):
    def test_the_steps_follow_the_state(self):
        self.make_runtime_ready()
        v = self.state.view(self.ws)
        done = {s["key"]: s["done"] for s in v["steps"]}
        self.assertEqual(done, {"on": False, "software": True, "address": False, "service": False, "assistant": False})
        self.turn_on()
        self.assertTrue({s["key"]: s["done"] for s in self.state.view(self.ws)["steps"]}["address"])
        self.assertEqual(v["label"], "Preview")

    def service_step(self):
        return {s["key"]: s for s in self.state.view(self.ws)["steps"]}["service"]

    def test_the_service_step_is_done_only_when_the_job_is_loaded(self):
        self.assertTrue(self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")["ok"])
        step = self.service_step()
        self.assertTrue(step["done"])
        self.assertNotIn("note", step)

    def started_at(self, when):
        """The service log's `service started` line, at `when` (epoch seconds)."""
        self.state.ensure_home()
        line = json.dumps({"t": dt.datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds"), "tool": "service", "grant": "-",
                           "outcome": "started", "ms": 0})
        (self.state.home() / self.state.LOG_FILE).write_text(line + "\n", encoding="utf-8")

    def test_a_running_service_older_than_the_files_says_to_pause_and_resume(self):
        """#825: an update copies new files and leaves a running service on the old code."""
        self.state.set_status("on")
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        newest = max(p.stat().st_mtime for p in (self.ws / "System" / "remote").resolve().rglob("*.py") if "tests" not in p.parts)
        self.started_at(newest - 3600)
        step = self.service_step()
        self.assertTrue(step["done"])
        self.assertEqual(step["note"], "The service runs the software from before the update. Choose Pause, then Resume.")
        self.started_at(newest + 3600)                                                  # started after the files: no note
        self.assertNotIn("note", self.service_step())

    def test_with_no_start_line_or_an_unreadable_one_there_is_no_staleness_note(self):
        self.state.set_status("on")
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        self.assertNotIn("note", self.service_step())                                   # no log
        self.state.ensure_home()
        (self.state.home() / self.state.LOG_FILE).write_text("not json\n" + json.dumps({"t": "yesterday", "tool": "service", "outcome": "started"}) + "\n")
        self.assertNotIn("note", self.service_step())                                   # unsure: no note

    def test_a_file_with_no_job_behind_it_is_not_done_and_says_so(self):
        self.state.set_status("on")
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        (self.home / "launchctl.loaded").unlink()                                   # launchd lost the job; the file stays
        self.assertTrue(self.la.written())
        step = self.service_step()
        self.assertFalse(step["done"])
        self.assertEqual(step["note"], "The service is not running. Turn remote access off and on again.")

    def test_a_loaded_job_that_is_not_running_is_not_done_and_says_so(self):
        self.state.set_status("on")
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        (self.home / "launchctl.log").unlink()
        script = (self.home / "launchctl").read_text()
        (self.home / "launchctl").write_text(script.replace("state = running", "state = not running"), encoding="utf-8")
        step = self.service_step()
        self.assertFalse(step["done"])
        self.assertEqual(step["note"], "The service is not running. Turn remote access off and on again.")

    def test_a_paused_service_has_no_note(self):
        self.state.set_status("on")
        self.la.install(self.ws, Path("/x/python3"), Path("/x/service.py"), self.home / "logs")
        (self.home / "launchctl.loaded").unlink()
        self.state.set_status("paused")
        step = self.service_step()
        self.assertFalse(step["done"])
        self.assertNotIn("note", step)

    def test_no_file_and_no_job_is_not_done_and_has_no_note(self):
        step = self.service_step()
        self.assertFalse(step["done"])
        self.assertNotIn("note", step)

    def test_a_launchctl_that_cannot_be_run_is_not_done(self):
        os.environ["GARRICK_REMOTE_LAUNCHCTL"] = str(self.home / "no-launchctl-here")
        self.la.plist_path().parent.mkdir(parents=True)
        self.la.plist_path().write_text("x", encoding="utf-8")
        self.state.set_status("on")
        self.assertFalse(self.service_step()["done"])
        self.assertIn("note", self.service_step())

    def test_the_view_holds_no_secret(self):
        self.turn_on()
        code, _ = self.store.make_pairing_code()
        gid = self.store.create_grant("c1", "Phone", ["read"])
        self.store.issue(gid, "c1", ["read"], "https://home.example.test/mcp")
        text = repr(self.state.view(self.ws))
        self.assertNotIn(code, text)
        self.assertNotIn("sha", text.lower().replace("shared", ""))
        self.assertEqual(self.state.view(self.ws)["grants"][0]["name"], "Phone")


if __name__ == "__main__":
    unittest.main()
