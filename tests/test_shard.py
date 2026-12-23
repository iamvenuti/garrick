"""Tests for shard.py, which splits the suite into the shards CI runs side by side.

    python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import shard

WORKFLOW = shard.HERE.parent / ".github" / "workflows" / "tests.yml"
RERUN = WORKFLOW.with_name("rerun.yml")


# C3 (0.105.0, #954): where a macOS job runs. The check on the runner is the barrier, not this expression.
MAC_RUNS_ON = ("vars.MAC_RUNNER != '' && ((github.event_name == 'push' && github.ref == 'refs/heads/main') || "
               "(github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository "
               "&& startsWith(github.head_ref, 'release-'))) && vars.MAC_RUNNER || 'macos-latest'")
WORKFLOWS = WORKFLOW.parent
CI_RUNNER = shard.HERE.parent / "tools" / "ci-runner"
UV_PIN = re.compile(r"uses: astral-sh/setup-uv@[0-9a-f]{40} # v\d+")


def jobs_of(workflow):
    """{job id: its text} of a workflow, without a YAML library."""
    body = workflow.read_text().split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([\w-]+):\n", body)
    return dict(zip(parts[1::2], parts[2::2]))


def mac_jobs():
    """{(file, job id): text} of every job that can run on a Mac."""
    return {(w.name, name): text for w in sorted(WORKFLOWS.glob("*.yml")) for name, text in jobs_of(w).items()
            if re.search(r"(?m)^\s*(?:runs-on|runner):.*macos", text)}


def discovered():
    """The modules unittest discover itself finds in tests/, by name."""
    names = set()

    def walk(suite):
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                walk(test)
            else:
                names.add(type(test).__module__)

    walk(unittest.TestLoader().discover(str(shard.HERE)))
    return names


class EveryModuleOnce(unittest.TestCase):
    def test_the_module_list_is_what_discover_runs(self):
        found = discovered()
        found.discard("unittest.loader")  # a module discover could not import shows up as this
        self.assertEqual(found - set(shard.modules()), set(),
                         "discover runs modules the shards never would")
        # A module with no test in it is listed and runs as nothing: harmless.
        self.assertIn("test_shard", shard.modules())

    def test_every_module_lands_in_exactly_one_shard(self):
        names = shard.modules()
        times = shard.load_times()
        for count in (1, 2, 3, 4, 6):
            shards = shard.plan(names, times, count)
            self.assertEqual(len(shards), count)
            dealt = [n for s in shards for n in s]
            self.assertEqual(sorted(dealt), names, f"{count} shards: a module is missing or runs twice")
            self.assertEqual([shard.shard(f"{k}/{count}") for k in range(1, count + 1)], shards)

    def test_the_workflow_runs_every_shard_the_script_deals(self):
        text = WORKFLOW.read_text()
        listed = re.search(r"shard: \[([\d, ]+)\]", text)
        self.assertIsNotNone(listed, "tests.yml has no shard matrix")
        numbers = [int(n) for n in listed.group(1).split(",")]
        call = re.search(r"tests/shard\.py \$\{\{ matrix\.shard \}\}/(\d+) --os linux", text)
        self.assertIsNotNone(call, "tests.yml does not run tests/shard.py per Linux shard")
        self.assertEqual(numbers, list(range(1, int(call.group(1)) + 1)))
        mac = re.findall(r"tests/shard\.py (\d+)/(\d+) --os macos", text)
        self.assertEqual(mac, [("1", "1")], "tests.yml runs the macOS modules in one shard")

    def test_the_linux_shards_and_the_macos_list_cover_every_module_exactly_once(self):
        # C2 (0.104.0, #943): what the two kinds of job run, as tests.yml calls them.
        count = int(re.search(r"matrix\.shard \}\}/(\d+) --os linux", WORKFLOW.read_text()).group(1))
        linux = [n for k in range(1, count + 1) for n in shard.shard(f"{k}/{count}", os="linux")]
        mac = shard.shard("1/1", os="macos")
        self.assertEqual(sorted(linux + mac), shard.modules(), "a module is missing or runs twice")
        self.assertEqual(set(mac), shard.MACOS_ONLY)

    def test_the_full_run_has_eight_linux_jobs_and_one_macos_job_for_each_python(self):
        linux = jobs_of(WORKFLOW)["test"]
        self.assertIn('python: ["system", "3.13"]', linux)
        self.assertIn("shard: [1, 2, 3, 4]", linux)
        self.assertIn("runner: [ubuntu-24.04]", linux)
        self.assertNotIn("macos", linux.split("steps:")[0].split("strategy:")[1])
        mac = jobs_of(WORKFLOW)["mac"]
        self.assertIn('python: ["system", "3.13"]', mac)
        self.assertIn("macOS, Python ${{ matrix.python }}, macOS modules", mac)

    def test_a_branch_run_splits_the_touched_modules_the_same_way(self):
        # C4 (0.105.0, #954): one Linux job; a module that needs a Mac is not run on the branch.
        jobs = shard.branch_matrix(["test_shard", "test_update"])["include"]
        self.assertEqual([(j["runner"], j["modules"]) for j in jobs], [("ubuntu-24.04", "test_shard")])
        only_mac = shard.branch_matrix(["test_update"])["include"]
        self.assertEqual([(j["os"], j["modules"]) for j in only_mac], [("linux", "")])
        self.assertIsNone(shard.branch_matrix([]))

    def test_a_module_with_no_time_still_runs_in_the_lightest_shard(self):
        times = {"test_slow": 300.0, "test_mid": 200.0, "test_quick": 50.0}
        names = sorted([*times, "test_new"])
        shards = shard.plan(names, times, 3)
        self.assertEqual(shards, [["test_slow"], ["test_mid"], ["test_new", "test_quick"]])

    def test_several_new_modules_spread_out(self):
        shards = shard.plan(["test_a", "test_b", "test_c", "test_d"], {}, 2)
        self.assertEqual(shards, [["test_a", "test_c"], ["test_b", "test_d"]])

    def test_a_time_for_a_module_gone_from_disk_is_ignored(self):
        shards = shard.plan(["test_a"], {"test_gone": 900.0}, 2)
        self.assertEqual(shards, [["test_a"], []])

    def test_shards_are_balanced_by_time(self):
        times = {"test_a": 9.0, "test_b": 8.0, "test_c": 4.0, "test_d": 4.0, "test_e": 1.0}
        shards = shard.plan(sorted(times), times, 2)
        loads = [sum(times[n] for n in s) for s in shards]
        self.assertEqual(sorted(loads), [13.0, 13.0])

    def test_a_module_with_no_time_starts_first_and_counts_as_the_median(self):
        # S1 (0.97.0): a module with no recorded time is the one most likely to be slow and
        # new, so it starts first in its shard, not last after every timed one.
        times = {"test_slow": 300.0, "test_mid": 200.0, "test_quick": 50.0}
        self.assertEqual(shard.order(["test_quick", "test_new", "test_slow", "test_mid"], times),
                         ["test_new", "test_slow", "test_mid", "test_quick"])
        self.assertEqual(shard.untimed(["test_quick", "test_new", "test_other"], times), ["test_new", "test_other"])
        # Dealt, it weighs the median of the timed modules (200 here), not nothing.
        shards = shard.plan(["test_slow", "test_mid", "test_new"], {"test_slow": 300.0, "test_mid": 200.0}, 2)
        self.assertEqual(shards, [["test_slow"], ["test_mid", "test_new"]])
        # Run with --jobs, it is the first module the shard starts.
        started = []
        with mock.patch.object(shard.subprocess, "run",
                               side_effect=lambda cmd, **kw: started.append(cmd[-1]) or
                               mock.Mock(returncode=0, stdout="")), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            shard.run_parallel(["test_quick", "test_slow", "test_new"], 1, times)
        self.assertEqual(started, ["test_new", "test_slow", "test_quick"])
        self.assertIn("1 module has no recorded time", out.getvalue())

    def test_every_module_on_disk_has_a_recorded_time(self):
        # S1 (0.97.0): the file is merged from a full CI run; a module added since is
        # dealt at the median and starts first, but the file is refreshed at each release.
        missing = shard.untimed(shard.modules(), shard.load_times())
        self.assertLessEqual(len(missing), 15, f"refresh tests/shard-times.json: {missing}")

    def test_a_shard_is_written_k_of_n(self):
        for bad in ("0/4", "5/4", "2", "two/four"):
            with self.assertRaises(SystemExit):
                with mock.patch("sys.stderr"):
                    shard.main([bad])


class Touched(unittest.TestCase):
    """A branch pull request runs the modules its files touch; anything unknown runs all."""

    def test_every_module_is_reachable_from_the_map_or_the_full_suite_rule(self):
        names = shard.modules()
        stems = {p.stem for p in shard.HERE.parent.rglob("*.py")
                 if "tests" not in p.relative_to(shard.HERE.parent).parts and ".git" not in p.parts}
        reached = set(shard.FULL_ONLY)
        for mods in shard.TOUCH_MAP.values():
            reached.update(mods)
        for n in names:
            if any(n == f"test_{s}" or n.startswith(f"test_{s}_") for s in stems):
                reached.add(n)
        self.assertEqual([n for n in names if n not in reached], [],
                         "add the module to TOUCH_MAP, or to FULL_ONLY if only the full suite should run it")
        listed = set(shard.FULL_ONLY)
        for mods in shard.TOUCH_MAP.values():
            listed.update(mods)
        self.assertEqual(sorted(listed - set(names)), [], "the map names a module that is not there")

    def test_the_questions_panel_alone_runs_its_mapped_modules(self):
        got = shard.touched(["extras/status/questions_panel.py"])
        self.assertIn("test_questions_panel", got)
        self.assertIn("test_decisions", got)
        self.assertLess(len(got), len(shard.modules()) // 2)

    def test_these_run_the_full_suite(self):
        for path in (".github/workflows/tests.yml", "tests/fixtures.py",
                     "template/System/tools/garrick_lib.py", "no/such/file.txt"):
            self.assertIsNone(shard.touched([path]), path)
        self.assertIsNone(shard.touched(["extras/status/questions_panel.py", "unknown.bin"]))

    def test_the_app_cases_run_the_test_of_their_build_cache_option(self):
        # L2 (0.97.0): --swift-cache is tested in test_status_finder, beside make-app.sh's cache.
        self.assertIn("test_status_finder", shard.touched(["tools/app_check.py"]))

    def test_a_changed_test_module_runs_itself(self):
        self.assertEqual(shard.touched(["tests/test_shard.py"]), ["test_shard"])

    def test_a_source_file_runs_the_modules_named_for_it(self):
        self.assertIn("test_check", shard.touched(["template/System/tools/check.py"]))

    def test_the_workflow_plans_by_branch_name(self):
        text = WORKFLOW.read_text()
        self.assertIn('"${HEAD_REF#release-}"', text)
        self.assertIn("name: Tests", text)


class MacOnly(unittest.TestCase):
    """C2: a module that needs a Mac is on MACOS_ONLY, or it would skip or fail on the Linux shards."""

    def source(self, name):
        return (shard.HERE / f"{name}.py").read_text(encoding="utf-8")

    def test_the_lists_name_modules_that_are_there_and_no_module_twice(self):
        names = set(shard.modules())
        self.assertEqual(sorted((shard.MACOS_ONLY | shard.RUNS_ON_LINUX) - names), [])
        self.assertEqual(sorted(shard.MACOS_ONLY & shard.RUNS_ON_LINUX), [])

    def test_a_module_that_names_the_mac_is_placed(self):
        unplaced = [n for n in shard.modules() if n not in shard.MACOS_ONLY | shard.RUNS_ON_LINUX
                    and shard.MAC_SIGNS.search(self.source(n))]
        self.assertEqual(unplaced, [], "add each to MACOS_ONLY, or to RUNS_ON_LINUX if a Linux run "
                                       "has the same tests and no more skipped")

    def test_a_module_that_needs_the_mac_runs_nowhere_else(self):
        # test_shard names the patterns themselves, so it is left out.
        needs = [n for n in shard.modules() if n != "test_shard" and shard.NEEDS_MAC.search(self.source(n))]
        self.assertIn("test_app_actions", needs)
        self.assertEqual(sorted(set(needs) - shard.MACOS_ONLY), [])

    def test_the_signs_catch_what_they_are_for(self):
        for text in ('@unittest.skipUnless(sys.platform == "darwin", "x")', 'shutil.which("xcrun")',
                     'subprocess.run(["launchctl", "list"])'):
            self.assertTrue(shard.NEEDS_MAC.search(text), text)
        for text in ("import AppKit", 'run(["sw_vers"])', "from app_check import cases", "make-app.sh"):
            self.assertTrue(shard.MAC_SIGNS.search(text), text)


class Rerun(unittest.TestCase):
    LOST = "The job was not acquired by Runner of type hosted even after multiple attempts"

    def job(self, conclusion, message=""):
        return {"id": 1, "conclusion": conclusion, "message": message}

    def test_only_lost_runners_rerun(self):
        jobs = [self.job("success"), self.job("failure", self.LOST), self.job("failure", self.LOST)]
        self.assertTrue(shard.should_rerun(jobs, 1))

    def test_a_test_failure_among_them_stops_it(self):
        jobs = [self.job("failure", self.LOST), self.job("failure", "Process completed with exit code 1.")]
        self.assertFalse(shard.should_rerun(jobs, 1))

    def test_a_cancelled_lost_runner_reruns_on_attempts_one_to_three_only(self):
        # GitHub ends a job that never got a runner "cancelled", with no step (#943).
        jobs = [self.job("success"), self.job("cancelled", self.LOST), self.job("failure", self.LOST)]
        self.assertEqual([shard.should_rerun(jobs, n) for n in (1, 2, 3, 4)], [True, True, True, False])

    def test_a_real_failure_beside_a_lost_runner_never_reruns(self):
        lost = self.job("cancelled", self.LOST)
        real = self.job("failure", "Process completed with exit code 1.")
        for n in (1, 2, 3):
            self.assertTrue(shard.should_rerun([lost], n), n)
            self.assertFalse(shard.should_rerun([lost, real], n), n)

    def test_a_job_that_ran_steps_is_no_lost_runner(self):
        # A problem matcher can turn a test's own output into an annotation with the words in it.
        ran = dict(self.job("failure", self.LOST), steps=[{"name": "Run the shard"}])
        self.assertTrue(shard.should_rerun([dict(ran, steps=[])], 2))
        self.assertFalse(shard.should_rerun([ran], 2))

    def test_a_job_cancelled_by_a_newer_push_is_no_lost_runner(self):
        note = "Canceling since a higher priority waiting request for tests-1 exists"
        self.assertTrue(shard.should_rerun([self.job("cancelled", self.LOST)], 2))
        self.assertFalse(shard.should_rerun([self.job("cancelled", note)], 2))
        self.assertFalse(shard.should_rerun([self.job("cancelled", self.LOST + " " + note)], 2))
        self.assertFalse(shard.should_rerun([self.job("cancelled", self.LOST), self.job("cancelled", note)], 2))
        self.assertFalse(shard.should_rerun([self.job("cancelled")], 2))

    def test_no_failed_job_reruns_nothing(self):
        self.assertFalse(shard.should_rerun([self.job("success")], 1))

    def test_the_command_line_answers_by_exit_code(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        f = tmp / "jobs.json"
        f.write_text('[{"conclusion": "failure", "message": "%s"}]' % self.LOST)
        self.assertEqual(shard.main(["--should-rerun", str(f), "1"]), 0)
        self.assertEqual(shard.main(["--should-rerun", str(f), "4"]), 1)


class MacRunner(unittest.TestCase):
    """C3: the release's macOS jobs run on the Mac's own runner when MAC_RUNNER says so."""

    def test_every_macos_job_uses_the_one_expression(self):
        jobs = mac_jobs()
        self.assertEqual(sorted(jobs), [("acceptance.yml", "acceptance"), ("tests.yml", "mac"),
                                        ("tests.yml", "remote"), ("wall-diff.yml", "diff")])
        for key, text in jobs.items():
            line = re.search(r"(?m)^    runs-on: (.*)$", text).group(1)
            self.assertIn(MAC_RUNS_ON, line, key)
        for w in sorted(WORKFLOWS.glob("*.yml")):
            code = "\n".join(l for l in w.read_text().splitlines() if not l.lstrip().startswith("#"))
            self.assertNotIn("macos-latest", code.replace(MAC_RUNS_ON, ""), w.name)

    def test_each_macos_job_makes_what_the_mac_s_runner_lacks(self):
        for key, text in mac_jobs().items():
            self.assertIn("if: runner.environment == 'self-hosted'\n        run: bash tools/ci-runner/job-env.sh", text, key)
            # setup-python cannot install there, and no job may use sudo.
            for step in re.split(r"(?m)^      - ", text):
                if "actions/setup-python" in step:
                    self.assertRegex(step, r"runner\.environment != 'self-hosted'|runner\.os == 'Linux'", key)
                if "sudo " in step:
                    self.assertIn("runner.os == 'Linux'", step, key)
                if "astral-sh/setup-uv" in step:
                    self.assertRegex(step, UV_PIN)
                    self.assertIn("runner.environment == 'self-hosted'", step, key)
        for key, version in (("mac", "3.13"), ("remote", "3.12")):
            text = jobs_of(WORKFLOW)[key]
            self.assertRegex(text, UV_PIN, key)
            self.assertIn("bash tools/ci-runner/python-from-uv.sh %s\n" % version, text, key)


class JobCheck(unittest.TestCase):
    """The check the runner starts before every job (tools/ci-runner/job-check.sh), on sample events."""

    REPO = "iamvenuti/garrick"

    def check(self, name, event):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        path = tmp / "event.json"
        if event is not None:
            path.write_text(event if isinstance(event, str) else json.dumps(event))
        env = dict(os.environ, GITHUB_EVENT_NAME=name, GITHUB_EVENT_PATH=str(path))
        return subprocess.run(["bash", str(CI_RUNNER / "job-check.sh")], env=env, capture_output=True, text=True).returncode

    def pull(self, ref, head=REPO):
        return {"repository": {"full_name": self.REPO},
                "pull_request": {"head": {"ref": ref, "repo": {"full_name": head} if head else None}}}

    def push(self, ref):
        return {"repository": {"full_name": self.REPO}, "ref": ref}

    def test_it_lets_the_two_release_events_through(self):
        self.assertEqual(self.check("pull_request", self.pull("release-0.105.0")), 0)
        self.assertEqual(self.check("push", self.push("refs/heads/main")), 0)

    def test_it_refuses_everything_else(self):
        other = dict(self.push("refs/heads/main"), repository={"full_name": "someone/fork"})
        for name, event in (("pull_request", self.pull("release-x", head="someone/fork")),
                            ("pull_request", self.pull("release-x", head=None)),
                            ("pull_request", self.pull("ci-01050")),
                            ("pull_request", self.pull("Release-x")),
                            ("pull_request_target", self.pull("release-x")),
                            ("workflow_dispatch", {"repository": {"full_name": self.REPO}, "ref": "refs/heads/main"}),
                            ("push", self.push("refs/heads/release-x")),
                            ("push", self.push("refs/tags/v1")),
                            ("push", other),
                            ("push", "not json"),
                            ("push", ""),
                            ("push", {}),
                            ("push", None)):
            self.assertEqual(self.check(name, event), 1, (name, event))

    def test_the_setup_installs_this_check(self):
        setup = (CI_RUNNER / "runner-setup.sh").read_text()
        self.assertIn('HERE=$(cd "$(dirname "$0")" && pwd)', setup)
        self.assertIn('install -o root -g wheel -m 755 "$HERE/job-check.sh" "$HOOKS/job-check.sh"', setup)
        self.assertIn('ACTIONS_RUNNER_HOOK_JOB_STARTED=%s', setup)
        self.assertIn('"$HOOKS/job-check.sh" "$HOOKS/job-done.sh"', setup)
        # The public copy names no account or home folder of the maintainer's.
        self.assertNotIn("/Users/marco", setup)


class JobEnvironment(unittest.TestCase):
    """What a job on the Mac's own runner makes for itself, run with stand-ins for Apple's tools."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.temp = self.tmp / "temp"
        self.temp.mkdir()
        self.sdks = self.tmp / "SDKs"
        for name in ("MacOSX26.5.sdk", "MacOSX27.3.sdk"):
            (self.sdks / name).mkdir(parents=True)
        os.symlink("MacOSX26.5.sdk", self.sdks / "MacOSX26.sdk")
        self.tool("getconf", "echo %s/darwin/" % self.tmp)

    def tool(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n%s\n" % body)
        path.chmod(0o755)

    def run_script(self, script, *args, **env):
        self.env_file, self.path_file = self.tmp / "env", self.tmp / "path"
        base = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"], RUNNER_TEMP=str(self.temp),
                    GITHUB_ENV=str(self.env_file), GITHUB_PATH=str(self.path_file), CI_SDKS_DIR=str(self.sdks), **env)
        base.pop("SDKROOT", None)
        done = subprocess.run(["bash", str(CI_RUNNER / script), *args], env=base, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def named(self):
        return dict(line.split("=", 1) for line in self.env_file.read_text().splitlines())

    def test_it_names_a_git_identity_a_locale_and_folders_under_the_job_s_temp(self):
        self.tool("xcrun", "exit 0")
        self.run_script("job-env.sh")
        env = self.named()
        self.assertEqual(env["GIT_CONFIG_SYSTEM"], str(self.temp / "gitconfig-system"))
        for key, want in (("user.name", "CI"), ("user.email", "ci@example.invalid"), ("init.defaultBranch", "main")):
            got = subprocess.run(["git", "config", "--file", env["GIT_CONFIG_SYSTEM"], key],
                                 capture_output=True, text=True).stdout.strip()
            self.assertEqual(got, want, key)
        self.assertEqual(env["TMPDIR"], str(self.tmp) + "/darwin/")
        self.assertEqual(env["LANG"], "en_US.UTF-8")
        for key in ("PIP_CACHE_DIR", "UV_PYTHON_INSTALL_DIR"):
            self.assertTrue(env[key].startswith(str(self.temp)), key)
        self.assertNotIn("SDKROOT", env)          # the default SDK builds: nothing is named

    def test_an_sdk_that_cannot_build_swiftui_gives_way_to_the_newest_that_can(self):
        # Compiles only with an SDKROOT that is 26.5; --find succeeds.
        self.tool("xcrun", 'case "$1" in --find) exit 0;; esac\ncase "$SDKROOT" in */MacOSX26.5.sdk) exit 0;; esac\nexit 1')
        self.run_script("job-env.sh")
        self.assertEqual(self.named()["SDKROOT"], str(self.sdks / "MacOSX26.5.sdk"))

    def test_no_compiler_names_no_sdk_and_does_not_fail(self):
        self.tool("xcrun", "exit 1")
        self.run_script("job-env.sh")
        self.assertNotIn("SDKROOT", self.named())

    def test_python_from_uv_puts_that_interpreter_first_on_the_path(self):
        # A stand-in uv that "installs" an interpreter which answers 3.13 and has no plain `python` name.
        made = self.temp / "uv-python" / "bin"
        self.tool("uv", 'case "$2" in install) mkdir -p %s; printf "#!/bin/sh\\necho 3.13\\n" > %s/python3.13; chmod +x %s/python3.13;; '
                        'find) echo %s/python3.13;; esac' % (made, made, made, made))
        self.run_script("python-from-uv.sh", "3.13", UV_PYTHON_INSTALL_DIR=str(self.temp / "uv-python"))
        self.assertEqual(self.path_file.read_text().strip(), str(made))
        self.assertTrue((made / "python").exists())


def run_step(job, name, **env):
    """The shell of the step with this id or name in tests.yml, as Actions would run it (bash -e)."""
    step = next(s for s in re.split(r"(?m)^      - ", jobs_of(WORKFLOW)[job]) if s.startswith(name))
    script = step.split("        run: |\n", 1)[1]
    script = "\n".join(l[10:] for l in script.splitlines())
    for key, value in env.pop("expressions", {}).items():
        script = script.replace("${{ %s }}" % key, value)
    return subprocess.run(["bash", "-e", "-c", script], env=dict(os.environ, **env), capture_output=True, text=True)


class BranchHasNoMac(unittest.TestCase):
    """C4: a branch pull request runs no macOS job, and says what it left for the release pull request."""

    def plan(self, event, head_ref, picked="test_shard"):
        """The plan job's outputs, with stand-ins for shard.py's answers."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        stub = tmp / "python3"
        stub.write_text('#!/bin/sh\ncase "$2" in\n--touched-from) echo "%s";;\n'
                        '--branch-matrix) echo \'{"include":[1]}\';;\n--left-for-release) echo left-note;;\nesac\n' % picked)
        stub.chmod(0o755)
        done = run_step("plan", "id: pick", EVENT=event, HEAD_REF=head_ref, BASE_SHA="a", HEAD_SHA="b",
                        PATH=str(tmp) + os.pathsep + os.environ["PATH"],
                        GITHUB_OUTPUT=str(tmp / "out"), GITHUB_STEP_SUMMARY=str(tmp / "summary"))
        self.assertEqual(done.returncode, 0, done.stderr)
        out = dict(l.split("=", 1) for l in (tmp / "out").read_text().splitlines())
        self.assertIn("mac", out, "the plan does not say whether this run takes a Mac")
        summary = (tmp / "summary").read_text() if (tmp / "summary").exists() else ""
        return out["full"], out["mac"], summary.strip()

    def test_only_the_release_events_and_a_manual_run_take_a_mac(self):
        self.assertEqual(self.plan("pull_request", "release-0.105.0"), ("true", "true", ""))
        self.assertEqual(self.plan("push", ""), ("true", "true", ""))
        self.assertEqual(self.plan("workflow_dispatch", ""), ("true", "true", ""))
        self.assertEqual(self.plan("pull_request", "ci-01050"), ("false", "false", "left-note"))
        # --touched answers ALL (this change touches .github/): the Linux shards, and still no Mac.
        self.assertEqual(self.plan("pull_request", "ci-01050", picked="ALL"), ("true", "false", "left-note"))

    def test_every_macos_job_waits_for_the_plan_to_ask_for_a_mac(self):
        for name in ("mac", "remote"):
            self.assertIn(name, jobs_of(WORKFLOW))
            condition = re.search(r"(?m)^    if: (.*)$", jobs_of(WORKFLOW)[name]).group(1)
            self.assertIn("needs.plan.outputs.mac == 'true'", condition, name)
        self.assertNotIn("macos", jobs_of(WORKFLOW)["branch"])
        self.assertIn("needs: [plan, branch, test, mac, remote]", jobs_of(WORKFLOW)["tests"])

    def test_wall_diff_and_acceptance_take_no_mac_on_a_branch(self):
        branch = "github.event_name == 'pull_request' && !startsWith(github.head_ref, 'release-') && 'ubuntu-24.04' || "
        line = re.search(r"(?m)^    runs-on: (.*)$", jobs_of(WORKFLOWS / "wall-diff.yml")["diff"]).group(1)
        self.assertTrue(line.startswith("${{ " + branch), line)
        self.assertIn("startsWith(github.head_ref, 'release-')",
                      re.search(r"(?m)^    if: (.*)$", jobs_of(WORKFLOWS / "acceptance.yml")["acceptance"]).group(1))

    def test_the_summary_names_what_a_branch_leaves(self):
        names = shard.modules()
        only = shard.left_for_release(["tests/test_app_actions.py"], names)
        self.assertIn("macOS modules: test_app_actions", only)
        self.assertNotIn("Swift", only)
        app = shard.left_for_release(["extras/status/app/AppHead.swift"], names)
        self.assertIn("the Swift type-check", app)
        self.assertIn("the remote access extra's job", shard.left_for_release(["extras/remote/state.py"], names))
        every = shard.left_for_release([".github/workflows/tests.yml"], names)
        for module in shard.MACOS_ONLY:
            self.assertIn(module, every)
        self.assertNotIn("Swift", every)
        self.assertEqual(shard.left_for_release(["tests/test_shard.py"], names), "Nothing this branch touches needs a Mac.")

    def test_a_branch_touching_only_a_mac_module_ends_green(self):
        done = run_step("tests", "name: Everything that ran passed", expressions={
            "needs.plan.result": "success", "needs.branch.result": "success", "needs.test.result": "skipped",
            "needs.mac.result": "skipped", "needs.remote.result": "skipped"})
        self.assertEqual(done.returncode, 0, done.stdout)
        done = run_step("tests", "name: Everything that ran passed", expressions={
            "needs.plan.result": "success", "needs.branch.result": "skipped", "needs.test.result": "success",
            "needs.mac.result": "failure", "needs.remote.result": "skipped"})
        self.assertEqual(done.returncode, 1, done.stdout)


class Watch(unittest.TestCase):
    """The watcher of rerun.yml, against a scripted GitHub."""

    def github(self, attempts, conclusion="failure"):
        """attempts: the jobs of attempt 1, 2, ...; the run is completed at each."""
        self.reruns = []

        def api(*args):
            if args[0] == "run":
                self.reruns.append(args[2])
                return ""
            path = args[1]
            number = min(len(self.reruns), len(attempts) - 1)
            if "/runs?" in path and "/tests.yml/" not in path:
                return json.dumps({"workflow_runs": []})       # only Tests started for this commit
            if "/runs?" in path:
                run = {"id": 7, "status": "completed", "conclusion": conclusion, "run_attempt": len(self.reruns) + 1}
                return json.dumps({"workflow_runs": [run]})
            if path.endswith("/jobs?per_page=100"):
                return json.dumps({"jobs": [{"id": i, "name": "shard", "conclusion": c, "steps": []}
                                            for i, (c, _) in enumerate(attempts[number])]})
            job = int(path.split("/check-runs/")[1].split("/")[0])
            return json.dumps([{"message": attempts[number][job][1]}])
        return api

    def watch(self, api):
        return shard.watch("o/r", "abc", "pull_request", api=api, sleep=lambda s: None, polls=20, say=lambda s: None)

    def test_a_lost_runner_is_rerun_three_times_and_no_more(self):
        lost = [("cancelled", Rerun.LOST)]
        self.assertEqual(self.watch(self.github([lost])), 0)
        self.assertEqual(self.reruns, ["7"] * 3)

    def test_a_real_failure_on_the_second_attempt_stops_it(self):
        lost = [("cancelled", Rerun.LOST)]
        real = [("cancelled", Rerun.LOST), ("failure", "Process completed with exit code 1.")]
        self.watch(self.github([lost, real]))
        self.assertEqual(self.reruns, ["7"])

    def test_a_cancelled_run_is_never_rerun(self):
        self.watch(self.github([[("cancelled", Rerun.LOST)]], conclusion="cancelled"))
        self.assertEqual(self.reruns, [])

    def test_a_github_that_does_not_answer_gives_up_without_a_rerun(self):
        def down(*args):
            raise subprocess.CalledProcessError(1, "gh")
        self.assertEqual(self.watch(down), 1)

    def test_a_refused_rerun_ends_the_watch_after_one_poll(self):
        # A fork's pull request has a token that only reads: the rerun is refused (403).
        answers = self.github([[("cancelled", Rerun.LOST)]])
        polls = []

        def api(*args):
            if args[0] == "run":
                raise subprocess.CalledProcessError(1, "gh")
            if "/runs?" in args[1]:
                polls.append(args[1])
            return answers(*args)
        self.assertEqual(self.watch(api), 1)
        self.assertEqual(len(polls), 1)

    def test_the_rerun_workflow_watches_from_outside_the_run(self):
        # A job of the run itself cannot rerun it: GitHub refuses while the run is going (#943).
        self.assertNotIn("gh run rerun", WORKFLOW.read_text())
        text = RERUN.read_text()
        self.assertIn("tests/shard.py --watch-rerun", text)
        self.assertIn("actions: write", text)
        self.assertIn("cancel-in-progress", text)


class WatchThreeWorkflows(unittest.TestCase):
    """C5 (0.105.0, #954): one watcher follows Tests, Acceptance and Wall diff of the commit."""

    FILES = ("tests.yml", "acceptance.yml", "wall-diff.yml")
    REAL = ("failure", "Process completed with exit code 1.")
    LOST = ("cancelled", Rerun.LOST)

    def github(self, runs, steps=()):
        """runs: {workflow file: [(job conclusion, message) of attempt 1, 2, ...]}; a file not in it never started."""
        self.reruns, self.polled = [], []
        ids = {f: str(10 + i) for i, f in enumerate(self.FILES)}

        def api(*args):
            if args[0] == "run":
                self.reruns.append(args[2])
                return ""
            path = args[1]
            if "/runs?" in path:
                name = path.split("/workflows/")[1].split("/")[0]
                self.polled.append(name)
                if name not in runs:
                    return json.dumps({"workflow_runs": []})
                done = self.reruns.count(ids[name])
                jobs = runs[name]
                last = jobs[min(done, len(jobs) - 1)][0]
                return json.dumps({"workflow_runs": [{"id": int(ids[name]), "status": "completed", "run_attempt": done + 1,
                                                      "conclusion": "success" if last == "success" else "failure"}]})
            if "/jobs?" in path:
                run = path.split("/runs/")[1].split("/")[0]
                name = next(f for f in ids if ids[f] == run)
                done = self.reruns.count(run)
                conclusion, _ = runs[name][min(done, len(runs[name]) - 1)]
                return json.dumps({"jobs": [{"id": int(run) * 100 + done, "name": "Run", "conclusion": conclusion,
                                             "steps": list(steps)}]})
            job = int(path.split("/check-runs/")[1].split("/")[0])
            run, done = str(job // 100), job % 100
            name = next(f for f in ids if ids[f] == run)
            return json.dumps([{"message": runs[name][min(done, len(runs[name]) - 1)][1]}])
        return api

    def watch(self, api, polls=50):
        return shard.watch("o/r", "abc", "pull_request", api=api, sleep=lambda s: None, polls=polls, say=lambda s: None)

    def test_a_lost_runner_in_acceptance_or_wall_diff_is_rerun(self):
        for name, run_id in (("acceptance.yml", "11"), ("wall-diff.yml", "12")):
            api = self.github({"tests.yml": [("success", "")], name: [self.LOST, ("success", "")]})
            self.assertEqual(self.watch(api), 0, name)
            self.assertEqual(self.reruns, [run_id], name)

    def test_each_run_has_its_three_reruns_and_no_more(self):
        self.assertEqual(self.watch(self.github({f: [self.LOST] for f in self.FILES})), 0)
        self.assertEqual(sorted(self.reruns), ["10"] * 3 + ["11"] * 3 + ["12"] * 3)

    def test_a_workflow_that_did_not_start_is_not_waited_for_for_ever(self):
        api = self.github({"tests.yml": [("success", "")]})
        self.assertEqual(self.watch(api, polls=330), 0)
        self.assertLess(self.polled.count("wall-diff.yml"), 20)
        self.assertEqual(self.reruns, [])

    def test_a_real_failure_in_one_leaves_the_others_watched(self):
        api = self.github({"tests.yml": [self.REAL], "acceptance.yml": [self.LOST, ("success", "")]})
        self.watch(api)
        self.assertEqual(self.reruns, ["11"])

    def test_a_job_the_runner_s_check_refused_is_never_rerun(self):
        # The job ran the hook as a step and failed: it is no lost runner, in any of the three.
        refused = {f: [("failure", "Process completed with exit code 1.")] for f in self.FILES}
        self.watch(self.github(refused, steps=[{"name": "Set up runner"}]))
        self.assertEqual(self.reruns, [])

    def test_the_rerun_workflow_names_the_three_runs(self):
        self.assertEqual(shard.WATCHED, self.FILES)
        for name in self.FILES:
            self.assertTrue((WORKFLOW.parent / name).is_file(), name)


class Parallel(unittest.TestCase):
    """CI runs a shard with --jobs: a failure in any module must fail the shard."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        test = "import unittest\n\nclass T(unittest.TestCase):\n    def test_it(self):\n        {}\n"
        (self.dir / "test_fake_pass.py").write_text(test.format("pass"))
        (self.dir / "test_fake_fail.py").write_text(test.format("self.fail('meant to')"))
        path = os.pathsep.join(filter(None, [str(self.dir), os.environ.get("PYTHONPATH")]))
        patcher = mock.patch.dict(os.environ, {"PYTHONPATH": path})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_parallel(self, names):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ok = shard.run_parallel(names, 2, {})
        return ok, out.getvalue()

    def test_a_failing_module_fails_the_shard(self):
        ok, out = self.run_parallel(["test_fake_pass", "test_fake_fail"])
        self.assertFalse(ok)
        self.assertIn("FAILED: test_fake_fail", out)
        self.assertIn("meant to", out)
        self.assertIn("Ran 2 tests in 2 modules", out)

    def test_a_module_that_does_not_load_fails_the_shard(self):
        ok, out = self.run_parallel(["test_fake_pass", "test_fake_missing"])
        self.assertFalse(ok)
        self.assertIn("FAILED: test_fake_missing", out)

    def test_passing_modules_pass(self):
        ok, out = self.run_parallel(["test_fake_pass"])
        self.assertTrue(ok)
        self.assertIn("shard-time test_fake_pass ", out)


class MergeTimes(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.times = self.dir / "shard-times.json"
        self.times.write_text('{"test_a": 5.0, "test_b": 7.0, "test_gone": 3.0}\n')

    def test_the_longest_time_a_log_shows_wins_and_the_rest_are_kept(self):
        one = self.dir / "one.log"
        two = self.dir / "two.log"
        # As GitHub writes a job's log: job, step and a timestamp before each line.
        one.write_text("macOS, Python system\tRun\t2026-11-01T10:00:00Z shard-time test_a 40.2\n")
        two.write_text("shard-time test_a 12.0\nshard-time test_c 1.5\n")
        seen = shard.merge_times([one, two], path=self.times, names=["test_a", "test_b", "test_c"])
        self.assertEqual(seen, {"test_a": 40.2, "test_c": 1.5})
        self.assertEqual(shard.load_times(self.times), {"test_a": 40.2, "test_b": 7.0, "test_c": 1.5})


if __name__ == "__main__":
    unittest.main()


class WallChecksAndGate(unittest.TestCase):
    """The release review's two findings on the CI rules (0.59.0)."""

    def test_a_change_to_the_wall_check_runs_the_wall_modules(self):
        names = shard.modules()
        got = shard.touched(["template/System/tools/check.py"], names)
        for m in ("test_zones", "test_walls_cases", "test_decide", "test_staged_paths"):
            if m in names:
                self.assertIn(m, got)

    def test_the_walls_cases_table_runs_its_test(self):
        if "test_walls_cases" in shard.modules():
            self.assertIn("test_walls_cases", shard.touched(["tests/walls/cases.md"]))

    def test_a_failed_gate_does_not_stop_the_rerun_of_a_lost_runner(self):
        jobs = [{"name": "macOS, Python 3.13, shard 2", "conclusion": "failure",
                 "message": "The job was not acquired by Runner of type hosted even after multiple attempts"},
                {"name": "Tests", "conclusion": "failure", "message": "Process completed with exit code 1."},
                {"name": "Plan", "conclusion": "success", "message": ""}]
        self.assertTrue(shard.should_rerun(jobs, 1))

    def test_a_test_failure_beside_the_gate_is_still_never_rerun(self):
        jobs = [{"name": "macOS, Python 3.13, shard 2", "conclusion": "failure", "message": "Process completed with exit code 1."},
                {"name": "Tests", "conclusion": "failure", "message": "Process completed with exit code 1."}]
        self.assertFalse(shard.should_rerun(jobs, 1))

    def test_only_the_gate_failing_is_no_reason_to_rerun(self):
        self.assertFalse(shard.should_rerun([{"name": "Tests", "conclusion": "failure", "message": "x"}], 1))

