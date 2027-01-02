"""Tests for update.py, `install.py --update`.

    python3 -m unittest discover -s tests

Every workspace is a real install in a temporary folder, with HOME and git's
global config pointed at temporary files. An older Garrick is simulated by
rewriting a file and its fingerprint as an older release would have left them;
one test installs the v0.6.0 tag itself, when this clone has it.
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
INSTALL = REPO / "install.py"
EXAMPLE = REPO / "examples" / "acme.json"
sys.path.insert(0, str(REPO))
import update  # noqa: E402

STAMP = "System/garrick-version.json"
OLDER = "0000000"          # the commit an older Garrick's stamp records


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def case_env(base):
    """The environment each test, and the install it starts from, runs in.

    GARRICK_INSTALL_NO_PAGE: the status page is put in place, not built (#208).
    GARRICK_CALLER_BUILDS_PAGE: scaffold.py starts no build of it in the
    background, which would outlive the test and write into its folder (#243)."""
    return dict(os.environ, HOME=str(base / "home"), GIT_CONFIG_GLOBAL=str(base / "gitconfig"),
                GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1", GARRICK_INSTALL_NO_PAGE="1",
                GARRICK_CALLER_BUILDS_PAGE="1")


def install_example(base):
    """A fresh install of the example workspace at base/ws, with a home and git's global config of its own."""
    (base / "home").mkdir()
    (base / "gitconfig").write_text("[user]\n\tname = Test Runner\n\temail = test@example.invalid\n"
                                    "[commit]\n\tgpgsign = false\n[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n")
    r = subprocess.run([sys.executable, str(INSTALL), "--config", str(EXAMPLE), "--target", str(base / "ws")],
                       capture_output=True, text=True, env=case_env(base))
    if r.returncode != 0:
        raise RuntimeError("the shared install failed:\n" + r.stderr)


# T1 (0.97.0): the example is installed once for the module, and each test gets a copy of it of its own, at the
# same path, so that every absolute path the install wrote holds. A test that writes the master fails the module.
sys.path.insert(0, str(REPO / "tests"))
from shared_install import SharedInstall  # noqa: E402

SHARED = SharedInstall(install_example)


def setUpModule():
    SHARED.make()


def tearDownModule():
    SHARED.close()


class _Copy:
    """What a test's self.tmp was: a folder by .name, removed by .cleanup()."""

    def __init__(self, base):
        self.name = str(base)

    def cleanup(self):
        SHARED.release()


class Case(unittest.TestCase):
    """A fresh install of the example workspace for each test: a copy of the module's one install."""

    def setUp(self):
        base = SHARED.copy()
        self.tmp = _Copy(base)
        self.env = case_env(base)
        self.patch = mock.patch.dict(os.environ, self.env)
        self.patch.start()
        self.base = base
        self.root = base / "ws"
        self.assertTrue((self.root / STAMP).is_file())

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    # helpers
    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()

    def stamp(self):
        return json.loads((self.root / STAMP).read_text())

    def set_stamp(self, stamp):
        (self.root / STAMP).write_text(json.dumps(stamp, indent=2) + "\n")
        self.commit(self.root, "stamp")

    def commit(self, repo, message):
        self.git(repo, "add", "-A")
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "--no-verify", "-m", message], capture_output=True)

    def as_if_older(self, path, old_text, user_text=None):
        """Make `path` look as an older Garrick wrote it (`old_text`), and then,
        when given, as the user changed it since (`user_text`)."""
        stamp = self.stamp()
        stamp["commit"] = OLDER
        stamp["files"][path] = sha(old_text)
        (self.root / path).write_text(user_text if user_text is not None else old_text)
        repo = update.repo_of(self.root, path)
        self.commit(repo, "older " + path)
        self.set_stamp(stamp)

    def plan(self):
        return update.plan(self.root)

    def apply(self, **kw):
        return update.apply(self.root, self.plan(), **kw)

    def head(self, repo):
        return self.git(repo, "rev-parse", "HEAD")


class TestWhatGarrickShips(Case):
    def test_shipped_is_exactly_what_the_installer_wrote(self):
        files = self.stamp()["files"]
        new = update.shipped(update.zones_of(self.root, self.stamp()))
        new.update(update.extras_shipped(["status"]))       # and the status page (#208)
        self.assertEqual(sorted(files), sorted(new))
        for path, (data, _) in new.items():
            self.assertEqual(files[path], sha(data), path)

    def test_a_new_workspaces_zone_list_is_the_template_and_an_update_leaves_it(self):
        """#503: a zone's list starts with the template's example line, and an update has nothing to do about it."""
        todo = "Zones/Work/Todo.md"
        template = (REPO / "template" / "System" / "templates" / "zone" / "Todo.md").read_text()
        self.assertEqual(template.replace("{{ZONE}}", "Work"), (self.root / todo).read_text())
        self.assertNotIn(todo, [x for kind in update.KINDS for x in self.plan()["actions"][kind]])

    def test_a_fresh_install_is_up_to_date_and_apply_changes_nothing(self):
        p = self.plan()
        self.assertEqual({k: [] for k in update.KINDS}, p["actions"])
        self.assertIn("Up to date", update.report(p))
        heads = {r: self.head(r) for r in (self.root, self.root / "Zones" / "Work")}
        result = self.apply()
        self.assertFalse(result["stamped"])
        self.assertEqual(heads, {r: self.head(r) for r in heads})


class TestDocs(Case):
    """#133: Garrick's docs ship in System/garrick-docs/, Garrick-owned like the release notes."""
    DOC = "System/garrick-docs/concepts.md"

    def test_an_update_replaces_a_doc_garrick_wrote(self):
        new = (REPO / "docs" / "concepts.md").read_bytes()
        self.as_if_older(self.DOC, "# Concepts, as an older Garrick had them\n")
        self.assertEqual([self.DOC], self.plan()["actions"]["replace"])
        self.apply()
        self.assertEqual(new, (self.root / self.DOC).read_bytes())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))

    def test_a_doc_you_changed_gets_a_new_beside_it(self):
        new = (REPO / "docs" / "concepts.md").read_bytes()
        self.as_if_older(self.DOC, "# Concepts\n", "# Concepts\nmy own line\n")
        self.assertEqual([self.DOC], self.plan()["actions"]["merge"])
        self.apply()
        self.assertEqual("# Concepts\nmy own line\n", (self.root / self.DOC).read_text())
        self.assertEqual(new, (self.root / (self.DOC + ".new")).read_bytes())

    def test_a_workspace_from_before_the_docs_gets_them(self):
        stamp = self.stamp()
        stamp["files"] = {k: v for k, v in stamp["files"].items() if not k.startswith("System/garrick-docs/")}
        shutil.rmtree(self.root / "System" / "garrick-docs")
        self.commit(self.root, "a Garrick from before the docs shipped")
        self.set_stamp(stamp)
        added = [a for a in self.plan()["actions"]["add"] if a.startswith("System/garrick-docs/")]
        self.assertIn(self.DOC, added)
        self.assertIn("System/garrick-docs/assets/status-graph.png", added)        # the images go with the pages
        self.apply()
        self.assertEqual((REPO / "docs" / "concepts.md").read_bytes(), (self.root / self.DOC).read_bytes())

    def test_an_update_across_the_split_app_page_shows_the_new_contents(self):
        """#957: a workspace whose docs are from before the split gets the App's pages and the pointer, and its Guide lists the screens."""
        page = "System/garrick-docs/extras/status-page.md"
        stamp = self.stamp()
        stamp["files"] = {k: v for k, v in stamp["files"].items() if not k.startswith("System/garrick-docs/app/")}
        shutil.rmtree(self.root / "System" / "garrick-docs" / "app", ignore_errors=True)
        self.commit(self.root, "a Garrick from before the App page was split")
        self.set_stamp(stamp)
        self.as_if_older(page, "# The Garrick App in detail\n\nThe whole page, as an older release had it.\n")
        actions = self.plan()["actions"]
        self.assertIn(page, actions["replace"])
        self.assertIn("System/garrick-docs/app/overview.md", actions["add"])
        self.apply()
        self.assertEqual((REPO / "docs" / "extras" / "status-page.md").read_bytes(), (self.root / page).read_bytes())
        spec = importlib.util.spec_from_file_location("guide_after_update", str(REPO / "extras" / "status" / "guide.py"))
        guide = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guide)
        docs = self.root / "System" / "garrick-docs"
        listed = dict(guide.contents(docs, guide.doc_pages(docs)))
        self.assertEqual(["app/%s.md" % n for n in ("overview", "todo", "context", "status", "ask", "explore", "settings", "menu-bar")],
                         listed["The Garrick app"][:8])
        self.assertNotIn("extras/status-page.md", [p for names in listed.values() for p in names])

    def test_install_update_and_the_release_hashes_ship_the_same_docs(self):
        expected = {"System/garrick-docs/" + rel for rel in update.install.docs_files()}
        self.assertIn("System/garrick-docs/assets/status-graph.png", expected)
        self.assertEqual(expected, {p for p in self.stamp()["files"] if p.startswith("System/garrick-docs/")})
        self.assertEqual(expected, {p for p in update.shipped(update.zones_of(self.root, self.stamp()))
                                    if p.startswith("System/garrick-docs/")})
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid",
                       GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.invalid")

            def git(*args):
                subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
                                *args], check=True, capture_output=True, env=env)
            git("init", "-q")
            shutil.copytree(REPO / "docs", repo / "docs")
            git("add", "-A")
            git("commit", "-q", "-m", "docs")
            git("tag", "v9.0.0")
            known = update.release_hashes(repo)["paths"]
        self.assertEqual(expected, {p for p in known if p.startswith("System/garrick-docs/")})
        self.assertNotIn("System/garrick-docs/architecture/overview.html", known)

    def test_older_releases_docs_are_known_where_a_workspace_keeps_them(self):
        known = json.loads(update.RELEASE_HASHES.read_text())["paths"]
        self.assertIn("System/garrick-docs/principles.md", known)
        self.assertFalse([p for p in known if p.startswith("docs/")])


class TestSorting(Case):
    def test_an_untouched_older_file_is_replaced_and_committed(self):
        path = "System/tools/scaffold.py"
        new = (self.root / path).read_bytes()
        self.as_if_older(path, "# an older scaffold\n")
        self.assertEqual([path], self.plan()["actions"]["replace"])
        result = self.apply(today="2026-10-06")
        self.assertEqual([path], result["done"]["replace"])
        self.assertEqual(new, (self.root / path).read_bytes())
        self.assertEqual("Garrick: update to %s, 1 file" % update.install.source_version()["commit"],
                         self.git(self.root, "log", "-2", "--format=%s").splitlines()[1])
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        stamp = self.stamp()
        self.assertEqual(sha(new), stamp["files"][path])
        self.assertEqual("2026-10-06", stamp["updates"][-1]["on"])
        self.assertTrue(result["stamped"])

    def test_a_changed_file_gets_a_new_beside_it(self):
        path = "System/skills/threads/SKILL.md"
        new = (self.root / path).read_bytes()
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        p = self.plan()
        self.assertEqual([path], p["actions"]["merge"])
        head = self.head(self.root)
        self.apply()
        self.assertEqual("older wording\nmy own line\n", (self.root / path).read_text())
        self.assertEqual(new, (self.root / (path + ".new")).read_bytes())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))      # the .new is committed
        self.assertEqual(sha(new), self.stamp()["files"][path])         # offered: Garrick's newest
        subjects = self.git(self.root, "log", "--format=%s", head + "..").splitlines()
        self.assertEqual(2, len(subjects))
        self.assertTrue(subjects[0].startswith("Garrick: version stamp"))
        self.assertTrue(subjects[1].startswith("Garrick: update to"))
        self.assertEqual(path + ".new", self.git(self.root, "show", "--format=", "--name-only", "HEAD~1"))

    def test_a_new_file_survives_a_clean_until_it_is_merged(self):
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        self.apply()
        self.git(self.root, "clean", "-fdq")
        self.assertTrue((self.root / (path + ".new")).is_file())
        self.assertEqual([], [x for k in update.KINDS for x in self.plan()["actions"][k]])

    def test_the_merge_base_is_garricks_version_the_file_last_took_in(self):
        # The skill's recipe: the later of Garrick's last write of the file and the last removal of its .new.
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        self.apply()
        newer = (self.root / (path + ".new")).read_text()
        written = self.git(self.root, "log", "-1", "--format=%H", "-E",
                           "--grep=^Garrick: (workspace created|update to |.+ created$)", "--", path)
        self.assertEqual("", self.git(self.root, "log", "-1", "--format=%H", "--diff-filter=D", "--", path + ".new"))
        self.assertTrue(written)                      # before the merge, the base is Garrick's own write
        (self.root / path).write_text(newer + "my own line\n")
        self.git(self.root, "rm", "-q", path + ".new")
        self.git(self.root, "commit", "-q", "--no-verify", "-m", "Merged Garrick's update into " + path)
        removed = self.git(self.root, "log", "-1", "--format=%H", "--diff-filter=D", "--", path + ".new")
        later = subprocess.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor", written, removed])
        self.assertEqual(0, later.returncode)
        self.assertEqual(newer, self.git(self.root, "show", "%s^:%s.new" % (removed, path)) + "\n")

    def test_a_merged_file_is_not_offered_again(self):
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        self.apply()
        merged = (self.root / (path + ".new")).read_text() + "my own line\n"
        (self.root / path).write_text(merged)
        (self.root / (path + ".new")).unlink()
        self.commit(self.root, "Merged Garrick's update into " + path)
        p = self.plan()
        self.assertEqual([], [x for k in update.KINDS for x in p["actions"][k]])
        self.assertEqual([path], p["kept"])
        head = self.head(self.root)
        self.assertFalse(self.apply()["stamped"])
        self.assertFalse((self.root / (path + ".new")).exists())
        self.assertEqual(head, self.head(self.root))

    def test_a_file_only_you_changed_is_left_and_not_listed(self):
        path = "System/skills/threads/SKILL.md"
        (self.root / path).write_text("mine now\n")
        self.commit(self.root, "mine")
        p = self.plan()
        self.assertEqual([], [x for k in update.KINDS for x in p["actions"][k]])
        self.assertEqual([path], p["kept"])

    def test_rules_you_never_changed_are_replaced(self):
        path = "System/rules.md"
        new = (self.root / path).read_bytes()
        self.as_if_older(path, "# Rules, older\n")
        self.assertEqual([path], self.plan()["actions"]["replace"])
        self.apply()
        self.assertEqual(new, (self.root / path).read_bytes())
        self.assertFalse((self.root / (path + ".new")).exists())

    def test_an_instruction_file_you_changed_is_split_never_given_a_new(self):
        rules, zone = "System/rules.md", "Zones/Work/AGENTS.md"
        self.as_if_older(rules, "# Rules, older\n", "# Rules, older\n- My own rule.\n")
        self.as_if_older(zone, "# Work, older\n", "# Work, older\nMy own route.\n")
        p = self.plan()
        self.assertEqual([rules, zone], p["actions"]["split"])
        self.assertEqual([], p["actions"]["merge"])
        text = update.report(p)
        self.assertIn("System/rules.md: yours goes to System/rules.local.md", text)
        self.assertIn("Zones/Work/AGENTS.md: yours goes to Zones/Work/AGENTS.local.md", text)
        self.assertIn("--split", text)
        self.assertNotIn("Up to date", text)
        self.apply()
        self.assertIn("My own rule", (self.root / rules).read_text())
        self.assertFalse((self.root / (rules + ".new")).exists())
        self.assertFalse((self.root / (zone + ".new")).exists())
        with self.assertRaises(update.UpdateError) as caught:
            self.apply(only=[rules])
        self.assertIn("--split", str(caught.exception))

    def test_an_instruction_file_you_changed_with_nothing_newer_is_still_split(self):
        path = "System/rules.md"
        with (self.root / path).open("a") as f:
            f.write("- My own rule.\n")
        self.commit(self.root, "mine")
        p = self.plan()
        self.assertEqual([path], p["actions"]["split"])
        self.assertEqual([], p["kept"])

    def test_a_local_file_is_never_listed_or_touched(self):
        local = self.root / "System/rules.local.md"
        self.assertNotIn("System/rules.local.md", self.stamp()["files"])
        local.write_text("# Your rules\n\n- Mine.\n")
        (self.root / "AGENTS.local.md").write_text("# Mine\n")
        self.commit(self.root, "mine")
        p = self.plan()
        self.assertEqual([], [x for k in update.KINDS for x in p["actions"][k]])
        self.assertNotIn("System/rules.local.md", p["files"])

    def test_a_filled_in_seed_is_yours_and_an_untouched_one_is_replaced(self):
        work, personal = "Zones/Work/Todo.md", "Zones/Personal/Todo.md"
        self.as_if_older(work, "# Todo, older\n", "# Todo, older\n- [ ] Call Dana\n")
        self.as_if_older(personal, "# Todo, older\n")
        p = self.plan()
        self.assertEqual([work], p["actions"]["yours"])
        self.assertEqual([personal], p["actions"]["replace"])
        self.apply()
        self.assertFalse((self.root / (work + ".new")).exists())
        self.assertIn("Call Dana", (self.root / work).read_text())

    def test_a_file_any_release_shipped_counts_as_garricks(self):
        # A fix copied in by hand: the file matches a release, not the stamp.
        path = "System/tools/scaffold.py"
        stamp = self.stamp()
        stamp["files"][path] = sha("something else\n")
        self.set_stamp(stamp)
        with mock.patch.object(update, "known_hashes", return_value={path: [sha("# from a release\n")]}):
            (self.root / path).write_text("# from a release\n")
            self.commit(self.root, "hand copy")
            self.assertEqual([path], self.plan()["actions"]["replace"])

    def test_new_removed_and_retired(self):
        stamp = self.stamp()
        added = "System/skills/threads/SKILL.md"
        del stamp["files"][added]
        (self.root / added).unlink()
        removed = "Wikis/Knowledge/raw/.gitkeep"
        (self.root / removed).unlink()
        retired = "System/tools/old-helper.py"
        (self.root / retired).write_text("print('old')\n")
        stamp["files"][retired] = sha("print('old')\n")
        self.commit(self.root / "Wikis", "rm")
        self.set_stamp(stamp)
        p = self.plan()
        self.assertEqual([added], p["actions"]["add"])
        self.assertEqual([removed], p["actions"]["restore"])
        self.assertEqual([retired], p["actions"]["retired"])
        result = self.apply()
        self.assertTrue((self.root / added).is_file())
        self.assertFalse((self.root / removed).exists())          # put back only when named
        self.assertTrue((self.root / retired).is_file())          # never deleted
        self.assertNotIn(retired, self.stamp()["files"])
        self.assertTrue(result["stamped"])
        update.apply(self.root, self.plan(), only=[removed])
        self.assertTrue((self.root / removed).is_file())
        self.assertEqual("", self.git(self.root / "Wikis", "status", "--porcelain"))

    def test_a_stamp_without_a_list_still_knows_what_you_removed(self):
        # Installed before 0.4.0: the stamp lists no files, so git history says what was there.
        stamp = self.stamp()
        del stamp["files"]
        stamp["commit"] = OLDER
        self.set_stamp(stamp)
        removed = "System/skills/threads/SKILL.md"
        self.git(self.root, "rm", "-q", removed)
        self.commit(self.root, "not for me")
        p = self.plan()
        self.assertEqual([removed], p["actions"]["restore"])
        self.assertEqual([], p["actions"]["add"])
        self.apply()
        self.assertFalse((self.root / removed).exists())
        self.assertIn(removed, self.stamp()["files"])                # listed now, so it stays removed
        self.assertEqual([removed], self.plan()["actions"]["restore"])

    def test_a_stamp_without_a_list_gets_one_with_every_file_there(self):
        stamp = self.stamp()
        del stamp["files"]
        stamp["commit"] = OLDER
        self.set_stamp(stamp)
        todo = "Zones/Work/Todo.md"
        (self.root / todo).write_text("# Todo, older\n- [ ] Call Dana\n")
        self.commit(self.root / "Zones" / "Work", "my todo")
        self.assertEqual([todo], self.plan()["actions"]["yours"])
        self.apply()
        files = self.stamp()["files"]
        self.assertIn(todo, files)
        self.assertIsNone(files[todo])                   # there, but what Garrick gave it is unknown
        there = update.shipped(update.zones_of(self.root, self.stamp()))
        there.update(update.extras_shipped(["status"]))              # the status page a new workspace has (#208)
        self.assertEqual(sorted(there), sorted(files))
        (self.root / todo).unlink()
        self.commit(self.root / "Zones" / "Work", "no todo for me")
        p = self.plan()
        self.assertEqual([todo], p["actions"]["restore"])
        self.assertEqual([], p["actions"]["add"])

    def test_a_stamp_without_a_list_reads_each_repository_once(self):
        stamp = self.stamp()
        del stamp["files"]
        self.set_stamp(stamp)
        gone = ["System/skills/threads/SKILL.md", "System/tools/scaffold.py", "System/tools/check.py"]
        for path in gone:
            (self.root / path).unlink()
        self.commit(self.root, "gone")
        real, calls, asked = update.git, [], []

        def counting(repo, *args, **kw):
            calls.append(args[0])
            if args[0] == "status":
                asked.append(Path(repo))
            return real(repo, *args, **kw)

        with mock.patch.object(update, "git", counting):
            p = self.plan()
        self.assertEqual(sorted(gone), p["actions"]["restore"])
        self.assertEqual(["log", "ls-files"], [c for c in calls if c != "status"])
        # "status": once for each repository that holds a shipped file, for what an update that stopped left uncommitted; never once a file
        self.assertEqual(len(set(asked)), len(asked), asked)


class TestRetiredState(Case):
    """The interruption stack is gone (#367): an update takes the file it
    kept out of System/generated/, which belongs to the tools, and says so."""

    def stack(self):
        path = self.root / "System" / "generated" / "interrupted.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"stack": [{"zone": "Work", "project": "Acme", "thread": "Pricing",
                                               "file": "Acme/Threads/Pricing/Pricing.md", "at": "2026-10-14T10:40"}]}))
        return path

    def test_an_update_removes_an_old_interrupted_file(self):
        path = self.stack()
        result = self.apply()
        self.assertFalse(path.exists())
        self.assertEqual(["System/generated/interrupted.json"], result["tidied"])
        self.assertIn("Removed System/generated/interrupted.json", update.say_applied(self.plan(), result))

    def test_nothing_to_remove_says_nothing(self):
        result = self.apply()
        self.assertEqual([], result["tidied"])
        self.assertNotIn("Removed", update.say_applied(self.plan(), result))

    def test_a_partial_update_leaves_it_for_the_full_one(self):
        path = self.stack()
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.apply(only=["System/tools/scaffold.py"])
        self.assertTrue(path.exists())

    def test_a_link_in_its_place_is_left_alone(self):
        path = self.root / "System" / "generated" / "interrupted.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        target = self.base / "elsewhere.json"
        target.write_text("{}")
        path.symlink_to(target)
        self.assertEqual([], self.apply()["tidied"])
        self.assertTrue(target.exists())


class TestRetiredPage(Case):
    """No build writes the status page any more (0.98.0, P7j, decision 10): an update takes out the last page a build left, its
    `.settle` file and its `.generation` file, once, and says so in one line. A second update says nothing. The flags file stays:
    `--no-graph` and `--no-cmux` are kept there, and Explore's writer still reads them (M2 of the 0.98.0 review)."""

    PAGE = ("System/generated/status.html", "System/generated/status.html.settle", "System/generated/status.html.generation")
    FLAGS = "System/generated/status.flags.json"

    def page(self):
        for rel in self.PAGE + (self.FLAGS,):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{"args": ["--no-graph"]}\n' if rel.endswith(".json") else "3\n" if rel.endswith(".generation")
                            else "<!DOCTYPE html>\n")

    def test_an_update_removes_the_old_page_once_and_says_so_in_one_line(self):
        self.page()
        result = self.apply()
        for rel in self.PAGE:
            self.assertFalse((self.root / rel).exists(), rel)
        self.assertEqual('{"args": ["--no-graph"]}\n', (self.root / self.FLAGS).read_text(), "the flags a person chose were removed")
        said = [line for line in update.say_applied(self.plan(), result).splitlines() if "status.html" in line]
        self.assertEqual(1, len(said), said)
        self.assertIn("Removed the status page", said[0])
        again = self.apply()
        self.assertNotIn("status page", update.say_applied(self.plan(), again))

    def test_a_page_alone_is_removed_too_and_a_link_is_left(self):
        (self.root / self.PAGE[0]).parent.mkdir(parents=True, exist_ok=True)
        (self.root / self.PAGE[0]).write_text("<!DOCTYPE html>\n")
        target = self.base / "elsewhere.json"
        target.write_text("{}")
        (self.root / self.PAGE[2]).symlink_to(target)
        result = self.apply()
        self.assertFalse((self.root / self.PAGE[0]).exists())
        self.assertTrue((self.root / self.PAGE[2]).is_symlink())
        self.assertIn("Removed the status page", update.say_applied(self.plan(), result))

    def test_a_partial_update_leaves_it_for_the_full_one(self):
        self.page()
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.apply(only=["System/tools/scaffold.py"])
        self.assertTrue((self.root / self.PAGE[0]).exists())


class TestRetiredAppSources(Case):
    """0.98.0 (U1, decision 3): a file under System/status/app/ that this Garrick no longer ships is removed when it is exactly
    as a Garrick release shipped it, by its path and its SHA-256, and the update says so in one line; one with a change stays,
    said as retired. An update before this one took such files out of the stamp's list, so they are found on disk."""

    OLD = {"System/status/app/AppPage.swift": "// the page's web view, as an older release shipped it\n",
           "System/status/app/AppWebView.swift": "// the web view's bridge, as an older release shipped it\n"}

    def setUp(self):
        super().setUp()
        known = update.known_hashes()
        for rel, text in self.OLD.items():
            known[rel] = list(known.get(rel, [])) + [sha(text)]
        patch = mock.patch.object(update, "known_hashes", lambda zones=(): known)
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, changed=()):
        for rel, text in self.OLD.items():
            (self.root / rel).write_text(text + ("// and a line of mine\n" if rel in changed else ""))
        self.commit(self.root, "the app's sources a release before 0.97.0 left")
        self.assertNotIn("System/status/app/AppPage.swift", self.stamp()["files"])     # as an update that retired them left the stamp

    def test_unchanged_retired_app_sources_are_removed_and_said_in_one_line(self):
        self.put()
        result = self.apply()
        for rel in self.OLD:
            self.assertFalse((self.root / rel).exists(), rel)
        self.assertEqual("", self.git(self.root, "status", "--porcelain", "--", "System/status/app"))     # committed
        self.assertEqual(sorted(self.OLD), result["app_gone"])
        said = [line for line in update.say_applied(self.plan(), result).splitlines() if "AppPage.swift" in line]
        self.assertEqual(1, len(said), said)
        self.assertTrue(said[0].startswith("Removed the retired app sources Garrick shipped"), said[0])
        self.assertIn("AppWebView.swift", said[0])
        again = self.apply()
        self.assertEqual([], again["app_gone"])
        self.assertEqual([], self.plan()["actions"]["remove"])

    def test_the_report_names_them_before_anything_is_removed(self):
        self.put()
        p = self.plan()
        self.assertEqual(sorted(self.OLD), p["actions"]["remove"])
        self.assertEqual([], [r for r in p["actions"]["retired"] if r in self.OLD])
        self.assertIn("Remove, 2 app files Garrick no longer ships", update.report(p))
        for rel in self.OLD:
            self.assertTrue((self.root / rel).is_file(), rel)

    def test_a_changed_copy_stays_and_is_said_as_retired(self):
        self.put(changed=("System/status/app/AppPage.swift",))
        result = self.apply()
        self.assertTrue((self.root / "System/status/app/AppPage.swift").is_file())
        self.assertFalse((self.root / "System/status/app/AppWebView.swift").exists())
        p = self.plan()
        self.assertEqual(["System/status/app/AppPage.swift"], [r for r in p["actions"]["retired"] if r in self.OLD])
        self.assertIn("Retired, 1 file Garrick no longer ships. Yours to keep or delete", update.report(p))
        self.assertEqual(["System/status/app/AppWebView.swift"], result["app_gone"])

    def test_an_apply_says_the_changed_copy_it_kept(self):
        """The gate's run with --apply prints no report: the changed copy is said in what was done too."""
        self.put(changed=("System/status/app/AppPage.swift",))
        p = self.plan()
        said = update.say_applied(p, update.apply(self.root, p))
        self.assertIn("Kept System/status/app/AppPage.swift: Retired, yours to keep or delete.", said)

    def test_a_link_and_a_file_no_release_shipped_are_left(self):
        target = self.base / "elsewhere.swift"
        target.write_text(self.OLD["System/status/app/AppPage.swift"])
        (self.root / "System/status/app/AppPage.swift").symlink_to(target)
        (self.root / "System/status/app/Mine.swift").write_text("// my own\n")
        self.commit(self.root, "a link and a file of mine")
        p = self.plan()
        self.assertEqual([], p["actions"]["remove"])
        self.assertIn("System/status/app/AppPage.swift", p["actions"]["retired"])
        self.assertNotIn("System/status/app/Mine.swift", p["actions"]["retired"])
        self.apply()
        self.assertTrue((self.root / "System/status/app/AppPage.swift").is_symlink())
        self.assertTrue(target.is_file())
        self.assertTrue((self.root / "System/status/app/Mine.swift").is_file())

    def test_an_update_of_named_files_leaves_them_for_the_full_one(self):
        self.put()
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.apply(only=["System/tools/scaffold.py"])
        for rel in self.OLD:
            self.assertTrue((self.root / rel).is_file(), rel)

    def test_the_two_sources_0_97_0_retired_are_known_to_this_garrick(self):
        known = json.loads(update.RELEASE_HASHES.read_text(encoding="utf-8"))["paths"]
        for rel in self.OLD:
            self.assertTrue(known.get(rel), rel)
            self.assertNotIn(rel, update.extras_shipped(["status"]))


class TestRetiredFonts(Case):
    """The status page's old fonts folder (#fonts): taken out when it holds only files Garrick shipped, left, and said, when it holds
    anything else."""

    FOLDER = "System/status/fonts"

    def shipped(self):
        """The folder as an earlier release wrote it: every file by name and content from release-hashes.json, on a scratch tree."""
        hashes = update.known_hashes()
        made = []
        for rel, digests in sorted(hashes.items()):
            if not rel.startswith(self.FOLDER + "/"):
                continue
            self.assertTrue(digests)
            made.append(rel)
        self.assertTrue(made, "release-hashes.json lists the fonts Garrick shipped")
        return made

    def put(self, rel, data=b"x"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_a_folder_of_nothing_but_shipped_files_is_removed_and_said(self):
        # a scratch tree whose "shipped" files are given the hashes release-hashes.json lists, by standing in for the lookup
        names = self.shipped()
        blobs = {rel: ("font %s" % rel).encode() for rel in names}
        fake = {rel: [update.digest(blob)] for rel, blob in blobs.items()}
        for rel, blob in blobs.items():
            self.put(rel, blob)
        with mock.patch.object(update, "known_hashes", lambda zones=(): fake):
            gone, left = update.clear_retired_fonts(self.root)
        self.assertEqual(sorted(names), sorted(gone))
        self.assertEqual([], left)
        self.assertFalse((self.root / self.FOLDER).exists())

    def test_a_folder_with_anything_else_in_it_is_left_whole_and_said(self):
        names = self.shipped()
        blobs = {rel: ("font %s" % rel).encode() for rel in names}
        fake = {rel: [update.digest(blob)] for rel, blob in blobs.items()}
        for rel, blob in blobs.items():
            self.put(rel, blob)
        mine = self.put(self.FOLDER + "/Mine.woff2", b"my own font")
        with mock.patch.object(update, "known_hashes", lambda zones=(): fake):
            gone, left = update.clear_retired_fonts(self.root)
        self.assertEqual([], gone)
        self.assertEqual(self.FOLDER, left[0][0])
        self.assertIn("Mine.woff2", left[0][1])
        self.assertTrue(mine.exists())
        self.assertTrue(all((self.root / rel).exists() for rel in names))                  # nothing was removed

    def test_a_shipped_name_with_changed_content_counts_as_the_user_s(self):
        name = self.shipped()[0]
        self.put(name, b"edited by hand")
        gone, left = update.clear_retired_fonts(self.root)
        self.assertEqual([], gone)
        self.assertTrue((self.root / name).exists())
        self.assertEqual(self.FOLDER, left[0][0])

    def test_no_folder_says_nothing_and_a_link_is_left_alone(self):
        self.assertEqual(([], []), update.clear_retired_fonts(self.root))
        target = self.base / "elsewhere"
        target.mkdir()
        (self.root / "System" / "status").mkdir(parents=True, exist_ok=True)
        (self.root / self.FOLDER).symlink_to(target)
        self.assertEqual(([], []), update.clear_retired_fonts(self.root))
        self.assertTrue(target.exists())

    def test_the_update_runs_it_and_the_report_says_which(self):
        names = self.shipped()
        blobs = {rel: ("font %s" % rel).encode() for rel in names}
        fake = {rel: [update.digest(blob)] for rel, blob in blobs.items()}
        for rel, blob in blobs.items():
            self.put(rel, blob)
        real = update.known_hashes
        with mock.patch.object(update, "known_hashes", lambda zones=(): dict(real(zones), **fake)):
            result = self.apply()
        self.assertEqual(sorted(names), sorted(x for x in result["tidied"] if x.startswith(self.FOLDER)))
        said = update.say_applied(self.plan(), result)
        self.assertIn("Removed %s/OFL.txt: the page now carries its font itself" % self.FOLDER, said)
        self.put(self.FOLDER + "/Mine.woff2", b"mine")
        self.assertIn(self.FOLDER, " ".join(p for p, _ in self.apply()["skipped"]))


class TestSafety(Case):
    def test_a_removed_zone_is_not_put_back(self):
        shutil.rmtree(self.root / "Zones" / "Personal")
        p = self.plan()
        self.assertEqual([], [x for k in update.KINDS for x in p["actions"][k] if x.startswith("Zones/Personal/")])
        self.apply()
        self.assertFalse((self.root / "Zones" / "Personal").exists())

    def test_context_is_never_touched(self):
        context = (self.root / "System" / "context.md").read_bytes()
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.apply()
        self.assertEqual(context, (self.root / "System" / "context.md").read_bytes())
        self.assertNotIn("System/context.md", self.stamp()["files"])

    def test_uncommitted_changes_are_skipped_never_committed(self):
        path = "System/tools/scaffold.py"
        self.as_if_older(path, "# older\n")
        stamp = self.stamp()
        (self.root / path).write_text("# older\n")      # same as Garrick's, but staged by another session
        stamp_hash = stamp["files"][path]
        self.git(self.root, "rm", "-q", "--cached", path)
        result = self.apply()
        self.assertEqual([], result["done"]["replace"])
        self.assertIn(path, [p for p, _ in result["skipped"]])
        self.assertEqual("# older\n", (self.root / path).read_text())
        self.assertEqual(stamp_hash, self.stamp()["files"][path])
        self.assertIn(path, self.stamp()["left"])

    def test_the_dry_run_lists_the_shipped_files_with_changes_not_committed_and_no_note(self):
        """The list the update's button reads: the files `apply` would skip, by path and repository."""
        path = "System/tools/scaffold.py"
        self.as_if_older(path, "# older\n")
        self.assertEqual([], update.uncommitted_files(self.root, self.plan()))           # all committed: nothing listed
        self.git(self.root, "rm", "-q", "--cached", path)        # as another session leaves it: the file is there, not committed
        note = self.root / "Zones" / "Work" / "Notes.md"
        note.write_text("a note Garrick does not ship, not committed\n")
        self.assertEqual([{"path": path, "repo": "."}], update.uncommitted_files(self.root, self.plan()))
        result = self.apply()
        self.assertEqual([path], [p for p, _ in result["skipped"]])                      # the same file apply skips

    def test_a_shipped_file_in_a_zone_is_listed_with_its_own_repository(self):
        path = "Zones/Work/AGENTS.md"
        self.as_if_older(path, "# Work, older\n")
        self.git(self.root / "Zones" / "Work", "rm", "-q", "--cached", "AGENTS.md")
        self.assertEqual([{"path": path, "repo": "Zones/Work"}], update.uncommitted_files(self.root, self.plan()))

    def test_never_writes_through_a_link(self):
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older\n")
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        threads = self.root / "System" / "skills" / "threads"
        shutil.move(str(threads), str(elsewhere / "threads"))
        os.symlink(str(elsewhere / "threads"), str(threads))
        result = self.apply()
        self.assertIn(path, [p for p, why in result["skipped"] if "link" in why])
        self.assertEqual("older\n", (elsewhere / "threads" / "SKILL.md").read_text())

    def test_a_refused_commit_puts_the_files_back(self):
        path = "Zones/Work/AGENTS.md"
        self.as_if_older(path, "# Work, older\n")
        hook = self.root / "Zones" / "Work" / ".git" / "hooks" / "commit-msg"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.apply()
        self.assertIn(path, [p for p, why in result["skipped"] if "refused" in why])
        self.assertEqual("# Work, older\n", (self.root / path).read_text())
        self.assertEqual("", self.git(self.root / "Zones" / "Work", "status", "--porcelain"))

    def test_a_refused_commit_removes_the_folders_it_made(self):
        files = update.shipped(update.zones_of(self.root, self.stamp()))
        path = next(x for x in sorted(files) if x.startswith("System/skills/") and x.count("/") == 3
                    and len(list((self.root / x).parent.iterdir())) == 1)
        folder = (self.root / path).parent
        shutil.rmtree(folder)
        stamp = self.stamp()
        del stamp["files"][path]
        self.set_stamp(stamp)
        self.assertEqual([path], self.plan()["actions"]["add"])
        hook = self.root / ".git" / "hooks" / "commit-msg"
        hook.write_text("#!/bin/sh\ngrep -q '^Garrick: update to' \"$1\" && exit 1\nexit 0\n")
        hook.chmod(0o755)
        result = self.apply()
        self.assertIn(path, [p for p, why in result["skipped"] if "refused" in why])
        self.assertFalse(folder.exists())

    def test_a_refused_stamp_is_put_back(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        before = (self.root / STAMP).read_bytes()
        hook = self.root / ".git" / "hooks" / "commit-msg"
        hook.write_text("#!/bin/sh\ngrep -q '^Garrick: version stamp' \"$1\" && exit 1\nexit 0\n")
        hook.chmod(0o755)
        result = self.apply()
        self.assertFalse(result["stamped"])
        self.assertIn("put back", result["unstamped"])
        self.assertEqual(before, (self.root / STAMP).read_bytes())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        self.assertIn("is unchanged", update.say_applied(self.plan(), result))
        hook.unlink()
        self.assertTrue(self.apply()["stamped"])

    def test_a_new_that_cannot_be_written_leaves_nothing_behind(self):
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        real = os.chmod

        def failing(target, mode, *a, **kw):
            if str(target).endswith(".new.garrick-tmp"):
                raise OSError(28, "No space left on device", str(target))
            return real(target, mode, *a, **kw)

        with mock.patch.object(update.os, "chmod", failing):
            result = self.apply()
        self.assertIn(path, [p for p, why in result["skipped"] if "put back" in why])
        self.assertEqual([], result["done"]["merge"])
        self.assertEqual([], [x.name for x in (self.root / path).parent.iterdir() if x.name.startswith("SKILL.md.")])
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))

    def test_an_update_between_copies_with_no_commit_is_recorded(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        stamp = self.stamp()
        stamp["commit"] = "unknown"
        self.set_stamp(stamp)
        copy = {"commit": "unknown", "date": "", "from": "copy"}
        with mock.patch.object(update.install, "source_version", return_value=copy):
            self.assertTrue(self.apply(today="2026-10-06")["stamped"])
            self.assertFalse(self.apply(today="2026-10-06")["stamped"])
        self.assertEqual([{"from": "unknown", "to": "unknown", "on": "2026-10-06", "via": "copy"}],
                         self.stamp()["updates"])

    def test_an_adopted_workspace_stays_adopted(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        stamp = self.stamp()
        stamp["from"] = "adopted"
        self.set_stamp(stamp)
        download = {"commit": "1234567", "date": "2026-10-06", "from": "download"}
        with mock.patch.object(update.install, "source_version", return_value=download):
            self.assertTrue(self.apply(today="2026-10-06")["stamped"])
        stamp = self.stamp()
        self.assertEqual("adopted", stamp["from"])
        self.assertEqual("1234567", stamp["commit"])
        self.assertEqual([{"from": OLDER, "to": "1234567", "on": "2026-10-06", "via": "download"}], stamp["updates"])
        lib = update.install.lib()
        self.assertEqual("Garrick 1234567 of 6 October 2026, from a download. Updated on 6 October 2026 from %s."
                         % OLDER, lib.say_version(stamp))

    def test_an_installed_workspace_takes_how_the_newer_garrick_came(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        stamp = self.stamp()
        stamp["from"] = "clone"
        self.set_stamp(stamp)
        download = {"commit": "1234567", "date": "2026-10-06", "from": "download"}
        with mock.patch.object(update.install, "source_version", return_value=download):
            self.apply(today="2026-10-06")
        self.assertEqual("download", self.stamp()["from"])

    def test_a_write_that_fails_puts_the_others_back(self):
        first, second = "System/tools/scaffold.py", "System/tools/garrick_lib.py"
        self.as_if_older(first, "# older scaffold\n")
        self.as_if_older(second, "# older lib\n")
        real = update.write_bytes

        def failing(path, data, mode):
            if path.name == "garrick_lib.py":
                raise PermissionError(13, "Permission denied", str(path))
            real(path, data, mode)

        head = self.head(self.root)
        with mock.patch.object(update, "write_bytes", failing):
            result = self.apply()
        self.assertEqual([], result["done"]["replace"])
        self.assertEqual({first, second}, {p for p, why in result["skipped"] if "put back" in why})
        self.assertEqual("# older scaffold\n", (self.root / first).read_text())
        self.assertEqual("# older lib\n", (self.root / second).read_text())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        self.assertEqual([], [m for m in self.git(self.root, "log", "--format=%s", head + "..").splitlines()
                              if m.startswith("Garrick: update to")])
        self.assertEqual(sorted([first, second]), self.stamp()["left"])

    def test_a_file_left_behind_does_not_restamp_every_run(self):
        path = "System/tools/scaffold.py"
        self.as_if_older(path, "# older\n")
        self.as_if_older("System/tools/garrick_lib.py", "# older lib\n")
        self.git(self.root, "rm", "-q", "--cached", path)          # another session's change, not committed
        self.assertTrue(self.apply(today="2026-10-06")["stamped"])
        head = self.head(self.root)
        for _ in range(2):
            result = self.apply(today="2026-10-07")
            self.assertIn(path, [p for p, _ in result["skipped"]])
            self.assertFalse(result["stamped"])
        self.assertEqual(head, self.head(self.root))
        source = update.install.source_version()
        self.assertEqual([{"from": OLDER, "to": source["commit"], "on": "2026-10-06", "via": source["from"]}],
                         self.stamp()["updates"])
        self.assertEqual([path], self.stamp()["left"])

    def test_an_older_wall_check_is_refreshed(self):
        hook = self.root / "Zones" / "Work" / ".git" / "hooks" / "pre-commit"
        hook.write_text(hook.read_text().replace("refuse a commit", "refuse, in older words, a commit"))
        p = self.plan()
        self.assertEqual(["Work"], p["hooks"])
        self.apply()
        self.assertEqual(update.install.lib().WALL_HOOK, hook.read_text())
        self.assertEqual([], self.plan()["hooks"])

    def test_someone_elses_hook_is_left_alone(self):
        hook = self.root / "Zones" / "Work" / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho mine\n")
        self.assertEqual([], self.plan()["hooks"])

    def test_a_zone_with_garricks_pre_commit_alone_gets_the_merge_hooks(self):
        hooks = self.root / "Zones" / "Work" / ".git" / "hooks"
        for name in ("pre-merge-commit", "post-merge", "post-rewrite"):          # as 0.63.0 left it
            (hooks / name).unlink(missing_ok=True)
        self.assertEqual(["Work"], self.plan()["hooks"])
        self.apply()
        lib = update.install.lib()
        for name, text in lib.wall_hook_texts().items():
            self.assertEqual(text, (hooks / name).read_text())
            self.assertTrue(os.access(hooks / name, os.X_OK))
        self.assertEqual([], self.plan()["hooks"])

    ALL_HOOKS = ("pre-commit", "pre-merge-commit", "post-merge", "post-rewrite")

    def hooks_of(self, repo):
        return {n: (Path(repo) / ".git" / "hooks" / n) for n in self.ALL_HOOKS}

    def nested_repo(self):
        """A repository inside a Work project, as a product's code is."""
        sys.path.insert(0, str(REPO / "tests"))
        from fixtures import project_hub, write
        project = self.root / "Zones" / "Work" / "Cedar Review"
        write(project / "Cedar Review.md", project_hub("Work", "Cedar Review", "acme"))
        code = project / "Code"
        code.mkdir()
        subprocess.run(["git", "-C", str(code), "init", "-q"], check=True, capture_output=True)
        return code

    def test_a_zone_with_no_wall_check_gets_all_four_hooks(self):
        """#550: a missing hook is installed by the update, not asked about."""
        hooks = self.root / "Zones" / "Work" / ".git" / "hooks"
        for name in self.ALL_HOOKS:
            (hooks / name).unlink(missing_ok=True)
        self.assertEqual([], self.plan()["hooks"])
        result = self.apply()
        self.assertEqual([n for n in self.ALL_HOOKS], [n for n in self.ALL_HOOKS if (hooks / n).is_file() and os.access(hooks / n, os.X_OK)])
        self.assertEqual([], [p for p, _ in result["skipped"] if "hooks" in p])

    def test_the_update_installs_a_missing_hook_in_every_repository(self):
        code = self.nested_repo()
        gone = self.root / "Zones" / "Personal" / ".git" / "hooks" / "post-merge"
        gone.unlink()
        self.apply()
        repos = [self.root / "Zones" / "Work", self.root / "Zones" / "Personal", self.root / "Wikis", code]
        for repo in repos:
            for name, path in self.hooks_of(repo).items():
                self.assertTrue(path.is_file() and os.access(path, os.X_OK), "%s %s" % (repo.name, name))

    def test_a_report_only_run_installs_no_hook(self):
        code = self.nested_repo()
        gone = self.root / "Zones" / "Personal" / ".git" / "hooks" / "post-merge"
        gone.unlink()
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root)], capture_output=True, text=True, env=self.env,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse(gone.exists())
        self.assertEqual([], [n for n, path in self.hooks_of(code).items() if path.exists()])

    def test_a_hook_of_the_users_own_is_left_alone_by_the_install(self):
        hook = self.root / "Zones" / "Personal" / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho mine\n")
        result = self.apply()
        self.assertEqual("#!/bin/sh\necho mine\n", hook.read_text())
        self.assertTrue(any("hooks" in p for p, _ in result["skipped"]), result["skipped"])
        self.assertTrue((self.root / "Zones" / "Work" / ".git" / "hooks" / "pre-commit").is_file())

    def test_a_hook_of_the_users_own_in_a_project_repository_is_said_once_for_that_repository(self):
        code = self.nested_repo()
        self.apply()                                                    # the update installs the four
        (code / ".git" / "hooks" / "post-merge").write_text("#!/bin/sh\necho mine\n")
        result = self.apply()
        said = [(p, w) for p, w in result["skipped"] if "Code" in p]
        self.assertEqual(1, len(said), result["skipped"])
        self.assertEqual("Zones/Work/Cedar Review/Code/.git/hooks", said[0][0])
        self.assertIn("a hook of yours is there, so it is left as it is", said[0][1])
        self.assertIn("post-merge", said[0][1])
        self.assertEqual("#!/bin/sh\necho mine\n", (code / ".git" / "hooks" / "post-merge").read_text())

    def test_a_zone_the_update_said_already_is_not_said_twice(self):
        hooks = self.root / "Zones" / "Work" / ".git" / "hooks"
        (hooks / "post-merge").write_text("#!/bin/sh\necho mine\n")
        result = self.apply()
        self.assertEqual(1, len([p for p, _ in result["skipped"] if "Work" in p and "hooks" in p]), result["skipped"])

    def test_a_failure_of_the_install_is_one_line(self):
        fake = mock.Mock(returncode=1, stdout="", stderr="Work: first line\n  and a second\nPersonal: not a repository\n")
        with mock.patch.object(update.subprocess, "run", return_value=fake):
            got = update.install_missing_hooks(self.root)
        self.assertEqual(1, len(got))
        self.assertEqual("the wall check was not installed there: Work: first line and a second Personal: not a repository", got[0][1])
        self.assertNotIn("\n", got[0][1])

    def test_a_merge_hook_that_is_not_garricks_is_left_alone_and_named(self):
        hooks = self.root / "Zones" / "Work" / ".git" / "hooks"
        (hooks / "post-merge").write_text("#!/bin/sh\necho mine\n")
        (hooks / "pre-merge-commit").unlink(missing_ok=True)
        self.assertEqual(["Work"], self.plan()["hooks"])
        result = self.apply()
        self.assertEqual("#!/bin/sh\necho mine\n", (hooks / "post-merge").read_text())
        self.assertTrue((hooks / "pre-merge-commit").is_file())
        self.assertIn("post-merge", " ".join(p for p, _ in result["skipped"]))
        self.assertEqual([], self.plan()["hooks"])                                # not stale for a hook that is not ours

    def test_a_garrick_merge_hook_that_git_would_not_run_is_refreshed(self):
        hook = self.root / "Zones" / "Work" / ".git" / "hooks" / "post-merge"
        hook.chmod(0o644)
        self.assertEqual(["Work"], self.plan()["hooks"])
        self.apply()
        self.assertTrue(os.access(hook, os.X_OK))
        self.assertEqual([], self.plan()["hooks"])

    def test_a_wiki_with_a_foreign_merge_hook_is_still_reported_under_the_hooks_installed(self):
        hooks = self.root / "Wikis" / ".git" / "hooks"
        (hooks / "post-merge").write_text("#!/bin/sh\necho mine\n")
        (hooks / "pre-merge-commit").unlink(missing_ok=True)
        p = self.plan()
        self.assertEqual("refresh", p["wiki_hook"])
        self.assertIn("the merge hooks", update.report(p))
        result = update.apply(self.root, p)
        self.assertIn("Wikis", result["hooks"])
        self.assertTrue((hooks / "pre-merge-commit").is_file())
        self.assertIn("--changed ORIG_HEAD..HEAD", " ".join(w for _, w in result["skipped"]))

    def wiki_hook(self):
        return self.root / "Wikis" / ".git" / "hooks" / "pre-commit"

    def test_a_workspace_with_no_wiki_hook_gets_one(self):
        self.wiki_hook().unlink(missing_ok=True)                 # as 0.52.0 left it
        p = self.plan()
        self.assertEqual("add", p["wiki_hook"])
        self.assertIn("the wikis get their pre-commit check", update.report(p))
        self.assertFalse(self.wiki_hook().exists())              # the dry run wrote nothing
        p0 = self.plan()
        result = update.apply(self.root, p0)
        self.assertIn("Wikis", result["hooks"])
        said = update.say_applied(p0, result)
        self.assertIn("Added the wall check in: Wikis.", said)
        self.assertNotIn("Refreshed the wall check in: Wikis", said)
        lib = update.install.lib()
        self.assertEqual(lib.wiki_hook_text(self.root), self.wiki_hook().read_text())
        self.assertTrue(os.access(self.wiki_hook(), os.X_OK))
        self.assertEqual("", self.plan()["wiki_hook"])

    def test_a_stale_garrick_wiki_hook_is_refreshed(self):
        self.wiki_hook().write_text(self.wiki_hook().read_text().replace("refuse", "refuse, in older words,", 1))
        self.assertEqual("refresh", self.plan()["wiki_hook"])
        p0 = self.plan()
        result = update.apply(self.root, p0)
        self.assertEqual(update.install.lib().wiki_hook_text(self.root), self.wiki_hook().read_text())
        said = update.say_applied(p0, result)
        self.assertIn("Refreshed the wall check in: Wikis.", said)
        self.assertNotIn("Added the wall check", said)

    def test_a_foreign_wiki_hook_is_left_and_reported(self):
        self.wiki_hook().write_text("#!/bin/sh\necho mine\n")
        p = self.plan()
        self.assertEqual("foreign", p["wiki_hook"])
        self.assertIn("not Garrick's", update.report(p))
        result = self.apply()
        self.assertNotIn("Wikis", result["hooks"])
        self.assertEqual("#!/bin/sh\necho mine\n", self.wiki_hook().read_text())

    def test_running_twice_changes_nothing_the_second_time(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.as_if_older("System/rules.md", "# Rules, older\n")
        self.apply()
        heads = {r: self.head(r) for r in (self.root, self.root / "Wikis", self.root / "Zones" / "Work")}
        result = self.apply()
        self.assertFalse(result["stamped"])
        self.assertEqual(heads, {r: self.head(r) for r in heads})

    def test_unknown_paths_are_refused(self):
        with self.assertRaises(update.UpdateError):
            self.apply(only=["System/nowhere.md"])


class TestAllowRules(Case):
    """The allow rules the installer wrote: Garrick replaces its own entries and
    leaves the rest, in a file whose owner may have edited it or emptied it."""

    SETTINGS = ".claude/settings.json"
    RECORD = "System/garrick-settings.json"
    MINE = "Bash(ls:*)"
    RETIRED = "Bash(python3 System/tools/gone.py:*)"

    def allow(self):
        return json.loads((self.root / self.SETTINGS).read_text())["permissions"]["allow"]

    def recorded(self):
        return json.loads((self.root / self.RECORD).read_text())["allowed-commands"]

    def write_allow(self, rules, record=None, commit=True):
        settings = json.loads((self.root / self.SETTINGS).read_text())
        settings["permissions"]["allow"] = list(rules)
        (self.root / self.SETTINGS).write_text(json.dumps(settings, indent=2) + "\n")
        if record is not None:
            held = json.loads((self.root / self.RECORD).read_text())
            held["allowed-commands"] = list(record)
            (self.root / self.RECORD).write_text(json.dumps(held, indent=2) + "\n")
        if commit:
            self.commit(self.root, "my own settings")

    def test_a_fresh_install_needs_nothing(self):
        p = self.plan()
        self.assertEqual({"add": [], "remove": [], "record": False},
                         {k: v for k, v in p["allowlist"].items() if k != "files" and k != "problem"})
        self.assertNotIn("Allow rules", update.report(p))
        head = self.head(self.root)
        self.assertEqual({"add": [], "remove": [], "record": False}, self.apply()["allowlist"])
        self.assertEqual(head, self.head(self.root))

    def test_what_you_added_stays_what_garrick_dropped_goes_and_what_you_deleted_stays_out(self):
        rules = self.recorded()
        deleted = rules[0]                      # one of Garrick's, taken back by the owner
        self.write_allow([r for r in rules if r != deleted] + [self.RETIRED, self.MINE],
                         record=rules + [self.RETIRED])
        p = self.plan()
        self.assertEqual([], p["allowlist"]["add"])
        self.assertEqual([self.RETIRED], p["allowlist"]["remove"])
        self.assertIn("1 taken out, with --apply", update.report(p))
        result = self.apply()
        allow = self.allow()
        self.assertIn(self.MINE, allow)                 # yours, untouched
        self.assertNotIn(self.RETIRED, allow)           # Garrick's own, no longer written
        self.assertNotIn(deleted, allow)                # taken back, and never put back
        # The record says what Garrick writes now; the order a zone was named in is not meaning.
        self.assertEqual(sorted(rules), sorted(self.recorded()))
        self.assertIn("1 taken out", update.say_applied(p, result))
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        self.assertIn("allow rules", self.git(self.root, "log", "-1", "--format=%s"))
        # And running it again changes nothing.
        self.assertEqual({"add": [], "remove": [], "record": False}, self.apply()["allowlist"])

    def test_a_zone_added_after_the_install_gets_its_rules(self):
        subprocess.run([sys.executable, str(self.root / "System" / "tools" / "scaffold.py"),
                        "zone", "Side Projects", "--holds", "Ventures"], cwd=str(self.root),
                       capture_output=True, text=True, env=self.env, check=True)
        self.commit(self.root, "a zone added")
        self.before_0113()
        p = self.plan()
        self.assertEqual(5 + len(self.DAY), len(p["allowlist"]["add"]))  # five words, in the one spelling a space allows
        self.apply()
        for word in ("status", "diff", "log", "add", "commit"):
            self.assertIn('Bash(git -C "Zones/Side Projects" %s:*)' % word, self.allow())
        self.assertNotIn("Bash(git -C Zones/Side Projects commit:*)", self.allow())

    # #1041: the three commands of a first day, spelled at each depth of folder.
    DAY = ["Bash(python3 %sSystem/tools/%s:*)" % ("../" * depth, command)
           for command in ("wrap.py", "recover.py offer", "recall.py related") for depth in (0, 2, 3, 4, 5)]

    def before_0113(self, drop=()):
        """The workspace as an earlier release left it: its rules without the three commands of a
        first day, `drop` also gone from the record, so never written there."""
        old = [r for r in self.recorded() if r not in self.DAY and r not in drop]
        self.write_allow(old, record=old)
        return old

    def test_an_owner_who_said_yes_gets_the_three_commands(self):
        old = self.before_0113()
        self.assertEqual(sorted(self.DAY), sorted(self.plan()["allowlist"]["add"]))
        self.apply()
        self.assertEqual(sorted(old + self.DAY), sorted(self.allow()))
        self.assertEqual(sorted(old + self.DAY), sorted(self.recorded()))
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))

    def test_the_preview_and_the_short_report_name_the_three_commands(self):
        self.before_0113()
        p = self.plan()
        words = "save where a thread stands, offer work nobody wrapped and name related notes"
        self.assertIn(words, update.report(p).replace("commands that ", "commands that "))
        short = update.short_report(p, self.apply())
        self.assertIn(words, short["line"])
        self.assertTrue(short["good"], short)
        again = self.plan()
        self.assertNotIn(words, update.short_report(again, self.apply())["line"])

    def test_a_workspace_that_skipped_releases_gets_every_new_rule(self):
        old = self.before_0113(drop=["Bash(python3 System/tools/%s:*)" % t for t in ("next_up.py", "briefing.py", "fade.py")]
                               + ["Bash(python3 %sSystem/tools/recall.py %s:*)" % ("../" * d, w)
                                  for d in (0, 2, 3, 4, 5) for w in ("search", "stats", "read")])
        self.apply()
        self.assertIn("Bash(python3 System/tools/next_up.py:*)", self.allow())
        self.assertTrue(set(self.DAY) <= set(self.allow()))
        self.assertTrue(set(old) <= set(self.allow()))

    def nothing_added(self, why):
        before = self.allow()
        p = self.plan()
        self.assertEqual([], p["allowlist"]["add"])
        self.assertIn(why, p["allowlist"]["held"])
        self.assertIn("install.py --allowlist", update.report(p))
        result = self.apply()
        self.assertEqual(before, self.allow())
        self.assertIn("No allow rule was added", update.say_applied(p, result))
        self.assertIn("no rule for them was added", " ".join(n["say"] for n in update.short_report(p, result)["needs"]))
        # Said once: the next update adds nothing and says nothing about it.
        again = self.plan()
        self.assertEqual([], again["allowlist"]["add"])
        self.assertNotIn("held", again["allowlist"])
        self.assertNotIn("No allow rule", update.report(again))
        self.assertEqual(before, self.allow())

    def test_a_rule_the_owner_took_out_means_nothing_is_added(self):
        old = self.before_0113()
        self.write_allow([r for r in old if r != old[3]] + [self.MINE])
        self.nothing_added("taking it back")
        self.assertEqual(sorted(old), sorted(self.recorded()))     # so the next update asks the same

    def test_a_changed_record_means_nothing_is_added(self):
        old = self.before_0113()
        gone = "Bash(python3 System/tools/check.py:*)"
        self.write_allow([r for r in old if r != gone], record=[r for r in old if r != gone])
        self.nothing_added("was changed")
        word = "Bash(git -C Zones/Work commit:*)"
        self.write_allow([r for r in old if r != word], record=[r for r in old if r != word])
        self.assertEqual([], self.plan()["allowlist"]["add"])

    def test_a_record_that_does_not_read_means_nothing_is_added(self):
        self.before_0113()
        (self.root / self.RECORD).write_text("{ not json")
        self.commit(self.root, "broken record")
        before = self.allow()
        p = self.plan()
        self.assertIn("not JSON", p["allowlist"]["problem"])
        self.apply()
        self.assertEqual(before, self.allow())

    def test_settings_with_no_record_are_left_alone(self):
        (self.root / self.RECORD).write_text(json.dumps({"notifications": {"morning": "all"}}) + "\n")
        self.write_allow([r for r in self.allow() if r not in self.DAY])
        self.assertIsNone(self.plan()["allowlist"])
        before = (self.root / self.SETTINGS).read_bytes()
        self.apply()
        self.assertEqual(before, (self.root / self.SETTINGS).read_bytes())

    def test_a_workspace_that_declined_is_never_given_them(self):
        (self.root / self.RECORD).write_text("{}\n")
        self.commit(self.root, "no record")
        self.assertIsNone(self.plan()["allowlist"])
        before = (self.root / self.SETTINGS).read_bytes()
        self.apply()
        self.assertEqual(before, (self.root / self.SETTINGS).read_bytes())

    def test_a_settings_file_you_deleted_is_not_written_again(self):
        (self.root / self.SETTINGS).unlink()
        self.commit(self.root, "taken back")
        self.assertIsNone(self.plan()["allowlist"])
        self.apply()
        self.assertFalse((self.root / self.SETTINGS).exists())

    def test_a_settings_file_that_does_not_read_is_reported_and_left(self):
        (self.root / self.SETTINGS).write_text("{ not json")
        self.commit(self.root, "broken")
        p = self.plan()
        self.assertIn("not JSON Garrick can add to", p["allowlist"]["problem"])
        self.assertIn("is left as it is", update.report(p))
        self.apply()
        self.assertEqual("{ not json", (self.root / self.SETTINGS).read_text())

    def test_never_written_through_a_link(self):
        rules = self.recorded()
        self.write_allow(rules + [self.RETIRED], record=rules + [self.RETIRED])
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "settings.json").write_text((self.root / self.SETTINGS).read_text())
        (self.root / self.SETTINGS).unlink()
        os.symlink(str(elsewhere / "settings.json"), str(self.root / self.SETTINGS))
        result = self.apply()
        self.assertEqual([(self.SETTINGS, "a symbolic link stands on the way to it")], result["skipped"])
        self.assertIn(self.RETIRED, json.loads((elsewhere / "settings.json").read_text())
                      ["permissions"]["allow"])

    def test_changes_not_committed_are_skipped_never_committed(self):
        rules = self.recorded()
        self.write_allow(rules + [self.RETIRED], record=rules + [self.RETIRED])
        self.write_allow(rules + [self.RETIRED, self.MINE], commit=False)
        result = self.apply()
        self.assertEqual([(self.SETTINGS, "it has changes not committed; commit or discard them, "
                                          "then run again")], result["skipped"])
        self.assertIn(self.RETIRED, self.allow())
        self.assertIn("Skipped .claude/settings.json", update.say_applied(self.plan(), result))


class TestCommandLine(Case):
    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), *args],
                              capture_output=True, text=True, env=self.env)

    def test_report_changes_nothing_and_apply_does(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        before = (self.root / "System/tools/scaffold.py").read_text()
        r = self.run_update()
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Replace, 1 file Garrick wrote that you have not changed", r.stdout)
        self.assertIn("  System/tools/scaffold.py", r.stdout)
        self.assertEqual(before, (self.root / "System/tools/scaffold.py").read_text())
        data = json.loads(self.run_update("--json").stdout)
        self.assertEqual(["System/tools/scaffold.py"], data["actions"]["replace"])
        self.assertEqual([], json.loads(self.run_update("--json").stdout)["uncommitted"])      # the key is always there
        self.assertNotIn("Changes not committed", r.stdout)
        r = self.run_update("--apply", "--details")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Updated 1 file.", r.stdout)
        self.assertIn("Committed as", r.stdout)
        self.assertIn("now records", r.stdout)

    def test_refuses_a_folder_that_is_not_a_workspace(self):
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(self.base)],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(1, r.returncode)
        self.assertIn("not a Garrick workspace", r.stderr)
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(REPO)],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(1, r.returncode)

    def test_a_refusal_names_the_folder_to_move(self):
        inner = self.root / "Zones" / "Work" / "garrick"
        inner.mkdir()
        with mock.patch.object(update.install, "REPO", inner), mock.patch.object(update, "REPO", inner):
            with self.assertRaises(update.UpdateError) as caught:
                update.find_workspace(str(self.root))
        self.assertIn("The Garrick this update runs from, %s, is inside the workspace" % inner, str(caught.exception))
        self.assertIn("Unzip the newer Garrick outside it", str(caught.exception))
        with mock.patch.object(update.install, "REPO", self.base), mock.patch.object(update, "REPO", self.base):
            with self.assertRaises(update.UpdateError) as caught:
                update.find_workspace(str(self.root))
        self.assertEqual("%s is the Garrick folder this update runs from, or inside it. "
                         "Name your workspace, such as ~/Garrick." % self.root, str(caught.exception))

    def test_the_check_warns_until_a_new_file_is_merged(self):
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "older wording\nmy own line\n")
        self.run_update("--apply")
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True, env=self.env)
        found = [f for f in json.loads(r.stdout)["findings"] if f["check"] == "updates"]
        self.assertEqual([path + ".new"], [f["path"] for f in found])
        (self.root / (path + ".new")).unlink()
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True, env=self.env)
        self.assertEqual([], [f for f in json.loads(r.stdout)["findings"] if f["check"] == "updates"])

    def test_the_check_finds_a_new_file_the_stamp_does_not_list(self):
        stamp = self.stamp()
        del stamp["files"]
        self.set_stamp(stamp)
        (self.root / "Zones/Work/AGENTS.md.new").write_text("newer\n")
        (self.root / "Zones/Work/notes.new").write_text("mine, with no file beside it\n")
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True, env=self.env)
        found = [f["path"] for f in json.loads(r.stdout)["findings"] if f["check"] == "updates"]
        self.assertEqual(["Zones/Work/AGENTS.md.new"], found)

    def test_the_check_ignores_a_new_file_beside_one_garrick_does_not_ship(self):
        raw = self.root / "Wikis/Meetings/raw"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / "contract.docx").write_text("an attachment\n")
        (raw / "contract.docx.new").write_text("another\n")
        (self.root / "System/rules.md.new").write_text("newer\n")
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True, env=self.env)
        found = [f["path"] for f in json.loads(r.stdout)["findings"] if f["check"] == "updates"]
        self.assertEqual(["System/rules.md.new"], found)

    def test_version_says_it_was_updated(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.run_update("--apply", "--today", "2026-10-06")
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--version"], capture_output=True, text=True, env=self.env)
        self.assertIn("Updated on 6 October 2026 from", r.stdout)


# What a line of the short report may never hold: a path, a file's name, a command or a flag (#955).
A_PATH = re.compile(r"/|\\|~|\$|`|--|\b[\w-]+\.(?:py|md|new|json|app|sh|swift|txt|local)\b|\bSystem\b(?! Settings)|\bZones\b|\bgit\b|[0-9a-f]{7,}")


class TestTheShortReport(Case):
    """#955: an update says "Garrick is now X.", then only what the user has to do, one line each and with no path, or "All good."; the full
    report stays whole, under Details, with --details and in the file it is kept in."""

    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), *args], capture_output=True, text=True, env=self.env,
                              stdin=subprocess.DEVNULL)

    @property
    def now(self):
        return "Garrick is now %s." % update.release_of(REPO)

    def lines(self, said):
        """What was printed up to the line that says how to read the details."""
        return [line for line in said.splitlines() if not line.startswith("To read the details")]

    def test_with_nothing_left_to_do_it_says_all_good_and_nothing_more(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        r = self.run_update("--apply")
        self.assertEqual((0, self.now + "\nAll good.\n"), (r.returncode, r.stdout), r.stderr)

    def test_the_full_report_is_kept_and_read_again_with_details(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        said = self.run_update("--apply", "--details").stdout
        short, full = said.split("\nDetails:\n")
        self.assertEqual(self.now + "\nAll good.\n", short)
        for line in ("Updated 1 file.", "Committed as ", "System/garrick-version.json now records "):
            self.assertIn(line, full)
        head = self.head(self.root)
        self.assertIn(full.strip(), self.run_update("--details").stdout)
        r = subprocess.run([sys.executable, str(self.root / "System/tools/release.py"), "update", "--details"], capture_output=True, text=True, env=self.env)
        self.assertIn(full.strip(), r.stdout)
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))      # kept where no commit takes it
        self.assertEqual(head, self.head(self.root))                            # and reading it changes nothing

    def test_every_line_of_the_full_report_is_kept(self):
        """Decision 7 of the build: nothing of the report as it was is lost; only what is said first changes."""
        path = "System/skills/threads/SKILL.md"
        self.as_if_older(path, "older wording\n", "my own wording\n")
        self.as_if_older("System/rules.md", "# older rules\n", "# my rules\n")
        seen = {}
        real = update.say_applied
        with mock.patch.object(update, "say_applied", lambda p, result: seen.setdefault("full", real(p, result))), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, update.main([str(self.root), "--apply"]))
        kept = (self.root / "System/generated/garrick-update.txt").read_text()
        self.assertIn(path + ".new", seen["full"])
        for line in seen["full"].splitlines():
            self.assertIn(line, kept.splitlines())

    def test_a_file_to_choose_about_is_one_line_with_no_path(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n", "# mine\n")
        said = self.lines(self.run_update("--apply").stdout)
        self.assertEqual([self.now, "- 1 file needs your choice: say \u201cmerge the update\u201d to your assistant."], said)

    def test_a_file_with_changes_not_committed_is_said_and_counted_once(self):
        for path in ("System/tools/scaffold.py", "System/tools/correct.py"):
            self.as_if_older(path, "# older\n", "# committed\n")
        for path in ("System/tools/scaffold.py", "System/tools/correct.py"):
            (self.root / path).write_text("# older\n")
        said = self.lines(self.run_update("--apply").stdout)
        self.assertEqual([self.now, "- 2 files were not updated: they have changes that are not committed. Commit them, then update again."], said)

    def test_an_update_that_was_refused_never_says_all_good(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\necho no\nexit 1\n")
        hook.chmod(0o755)
        r = self.run_update("--apply")
        first = r.stdout.split("\nDetails:\n")[0]
        self.assertEqual("The update did not finish.", first.splitlines()[0])
        self.assertNotIn("All good", r.stdout)
        self.assertIn("the change was refused", first)
        self.assertIn("System/tools/scaffold.py", r.stdout.split("\nDetails:\n")[1])      # the details follow at once

    def test_a_refusal_in_one_zone_alone_did_not_finish(self):
        """The record goes in and a zone's own commit does not: a refusal is enough by itself."""
        self.as_if_older("Zones/Work/.gitignore", "# older\n")
        hook = self.root / "Zones/Work/.git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\n# Garrick wall check\nexit 1\n")
        hook.chmod(0o755)
        p = self.plan()
        self.assertEqual(["Zones/Work/.gitignore"], p["actions"]["replace"])
        result = update.apply(self.root, p)
        self.assertEqual(("", []), (result["unstamped"], result["problems"]))
        short = update.short_report(p, result)
        self.assertEqual((False, False, "The update did not finish."), (short["finished"], short["good"], short["line"]))

    def test_the_words_of_what_is_left(self):
        """Each by its own words: a line that went missing would leave the update saying "All good."."""
        p, result, _ = self.everything()
        says = lambda **more: [n["say"] for n in update.short_report(dict(p, **more), dict(result, skipped=[], problems=[], unstamped="", then=[],
                               done={k: [] for k in ("replace", "add", "restore", "merge")}, allowlist={}))["needs"]]
        nothing = {k: [] for k in update.KINDS}
        self.assertEqual(["1 of Garrick's instruction files has text of yours: say \u201csplit my rules\u201d to your assistant."], says(renames=[]))
        self.assertEqual(["1 scheduled job runs under an old name, and still works. Ask your assistant to give it the new name."], says(actions=nothing))
        self.assertEqual("One more step is left for you. The details say which.", update.UNDECLARED)
        self.assertEqual(update.UNDECLARED, update.to_do("move a file by hand").need)

    def test_an_update_the_app_runs_keeps_its_report_too(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        r = self.run_update("--apply", "--json")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Updated 1 file.", (self.root / "System/generated/garrick-update.txt").read_text())

    def test_a_report_that_could_not_be_kept_is_printed_whole(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        (self.root / "System/generated/garrick-update.txt").mkdir(parents=True)
        said = self.run_update("--apply").stdout
        self.assertIn("\nDetails:\nUpdated 1 file.", said)

    def test_an_update_that_ended_in_an_error_is_the_last_report(self):
        """R3 of the 0.105.0 review: --details never gives the report of the update before it for this one."""
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.run_update("--apply")
        for error in (OSError(28, "No space left on device"), update.UpdateError("Not in the update: x")):
            with self.subTest(error), mock.patch.object(update, "apply", side_effect=error), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(1, update.main([str(self.root), "--apply"]))
                kept = self.run_update("--details").stdout
                self.assertTrue(kept.startswith("The update did not finish."), kept)
                self.assertIn(str(error), kept)
        with mock.patch.object(update, "plan", side_effect=update.UpdateError("a check that changed nothing")), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(1, update.main([str(self.root)]))
        self.assertNotIn("a check that changed nothing", self.run_update("--details").stdout)       # only an update that ran is the last one

    def everything(self):
        """A plan and a result that hold one of every kind of line the full report has."""
        needs = {k: v for k, v in vars(update).items() if k.startswith("NEED_")}
        skipped = [("System/tools/a.py", "it has changes not committed; commit or discard them, then run again"),
                   ("System/tools/b.py", "a symbolic link stands on the way to it"),
                   ("System/tools/c.py", "the commit was refused, so it was put back: git commit failed in /Users/dana/ws: no"),
                   ("System/tools/d.py", "a file is there now"),
                   ("System/skills/threads/SKILL.md", update.WRAP_HELD), ("System/status/x.py", update.VIEW_HELD), ("System/status/y.py", update.WORK_HELD),
                   (update.RULES, "the skills that carry the procedures it points to are not updated yet (System/skills/x/SKILL.md); merge or commit them, then run again"),
                   ("Zones/Work/.git/hooks", "a hook of yours is there, so it is left as it is; add this line to it: python3 /x/check.py"),
                   ("Zones/Work/.git/hooks/post-merge", "not Garrick's, so it is left as it is; add python3 /x/check.py"),
                   ("Wikis/.git/hooks/pre-commit", "the wikis' wall check was not installed: /x/Wikis already has a pre-commit hook; add this line"),
                   ("a repository's hooks", "the wall check was not installed there: Work: /x/Zones/Work" + update.NO_GIT_FOLDER),
                   (update.RETIRED_FONTS, "it holds files Garrick did not ship (System/status/fonts/mine.txt), so the folder was left as it is"),
                   ("System/status/app/Old.swift", "it changed since the report, so it is left as it is")]
        then = [update.said_with("To do: something with %s in /Users/dana/ws/System/x.py." % k, v) for k, v in sorted(needs.items())]
        then += [update.to_do("move /Users/dana/ws/System/y.py by hand"), "Rebuilt Garrick.app: /Users/dana/Applications/Garrick.app."]
        result = {"done": {"replace": ["System/tools/e.py"], "add": ["System/tools/f.py"], "restore": [], "merge": ["System/tools/g.py", "System/tools/h.py"]},
                  "skipped": skipped, "commits": ["1234abc in the workspace"], "hooks": ["Work"], "hooks_added": [], "tidied": [], "page_gone": [],
                  "app_gone": [], "problems": ["System/tools/e.py: broken"], "stamped": False, "unstamped": "the stamp in System/garrick-version.json was refused",
                  "then": then, "allowlist": {"add": [], "remove": [], "record": False, "problem": ".claude/settings.json does not read"}}
        p = {"actions": dict({k: [] for k in update.KINDS}, split=["System/rules.md"]), "to": {}, "renames": [
            {"plist": "/Users/dana/Library/LaunchAgents/garrick.backup.plist", "state": "rename", "job": "backup", "new": "gr-backup", "commands": []}]}
        return p, result, needs

    def test_no_kind_of_line_puts_a_path_outside_the_details(self):
        p, result, needs = self.everything()
        short = update.short_report(p, result)
        self.assertFalse(short["good"])
        said = [short["line"]] + [n["say"] + " " + n["word"] for n in short["needs"]]
        for line in said:
            self.assertIsNone(A_PATH.search(line), line)
            self.assertNotIn("\n", line)
        for text in needs.values():
            self.assertIn(text, " ".join(said))
        self.assertIn(update.UNDECLARED, " ".join(said))
        self.assertEqual(len(said), len(set(said)))

    def test_every_kind_of_failure_is_said_first(self):
        p, result, _ = self.everything()
        clean = dict(result, skipped=[], problems=[], unstamped="", then=[], done={k: [] for k in ("replace", "add", "restore", "merge")},
                     allowlist={"add": ["x"], "remove": [], "record": True, "problem": ""})
        p = dict(p, renames=[], actions={k: [] for k in update.KINDS})
        self.assertTrue(update.short_report(p, clean)["good"])
        for more in ([dict(skipped=[s]) for s in result["skipped"] if s[0] != update.RETIRED_FONTS]
                     + [dict(then=[t]) for t in result["then"] if getattr(t, "need", "")]
                     + [dict(problems=["x"]), dict(unstamped="x"), dict(allowlist=result["allowlist"]), dict(skipped=[("a/new/kind", "a reason nobody placed")])]):
            with self.subTest(more):
                short = update.short_report(p, dict(clean, **more))
                self.assertFalse(short["good"])
                self.assertEqual(1, len(short["needs"]))
        for quiet in (dict(skipped=[s for s in result["skipped"] if s[0] == update.RETIRED_FONTS]), dict(then=[result["then"][-1]])):
            self.assertTrue(update.short_report(p, dict(clean, **quiet))["good"], quiet)

    def worktree(self, where, name="copy", main=None):
        """A git worktree at `where`, of a repository outside the workspace, or at `main`."""
        main = main or self.base / ("main-" + name)
        main.mkdir(parents=True)
        self.git(main, "init", "-q")
        (main / "a.txt").write_text("a\n")
        self.commit(main, "first")
        self.git(main, "worktree", "add", "-q", str(where), "-b", name)
        self.assertTrue((where / ".git").is_file())
        return main

    def project(self):
        """A project of Work's, committed, for a repository to stand in."""
        sys.path.insert(0, str(REPO / "tests"))
        from fixtures import project_hub, write
        project = self.root / "Zones" / "Work" / "Cedar Review"
        write(project / "Cedar Review.md", project_hub("Work", "Cedar Review", "acme"))
        return project

    def skipped(self):
        return [line for line in update.say_applied(self.plan(), self.apply()).splitlines() if line.startswith("Skipped")]

    def refused_walled(self, copy):
        """Whether a commit in `copy` that carries another walled zone's link is refused by the wall check."""
        other = self.root / "Zones/Personal/House/House.md"
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text("---\ntype: project\nzone: Personal\n---\n# House\n")
        (copy / "note.md").write_text("See [[Zones/Personal/House/House]].\n")
        self.git(copy, "add", "-A")
        r = subprocess.run(["git", "-C", str(copy), "commit", "-m", "x"], capture_output=True, text=True, env=self.env)
        return r.returncode != 0

    def test_a_worktree_whose_main_repository_is_in_the_workspace_gets_no_line(self):
        """Its main repository gets the hooks, and they run for a commit from the worktree too: shown by a commit they refuse."""
        project = self.project()
        self.worktree(project / "code-copy", main=project / "code")
        self.assertEqual(self.now + "\nAll good.\n", self.run_update("--apply").stdout)
        self.assertEqual([], self.skipped())
        self.assertTrue(self.refused_walled(project / "code-copy"))

    def test_a_worktree_whose_main_repository_is_outside_is_said(self):
        """U3 of the 0.105.0 review: nothing puts the wall check there, so a commit from the worktree is not checked, and the update says so."""
        copy = self.project() / "code-copy"
        self.worktree(copy)
        (said,) = self.skipped()
        self.assertIn(update.NO_CHECK_COPY + ": Zones/Work/Cedar Review/code-copy.", said)
        self.assertEqual([self.now, "- A copy of a repository has no wall check. Ask your assistant to look at it."],
                         self.lines(self.run_update("--apply").stdout))
        self.assertFalse(self.refused_walled(copy))                      # what the line says is so

    def test_the_worktree_line_is_true_for_a_main_repository_in_the_workspace(self):
        """N3 of the confirmation: one with a commit hook of the user's own runs no wall check, and nothing in the report says it is elsewhere."""
        project = self.project()
        main = self.worktree(project / "code-copy", main=project / "code")
        hook = main / ".git/hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\n# my own lint\nexit 0\n")
        hook.chmod(0o755)
        (said,) = [x for x in self.skipped() if update.NO_CHECK_COPY in x]
        self.assertNotIn("outside", said)
        lines = self.lines(self.run_update("--apply").stdout)
        self.assertIn("- A copy of a repository has no wall check. Ask your assistant to look at it.", lines)
        self.assertNotIn("outside", " ".join(lines))
        self.assertFalse(self.refused_walled(project / "code-copy"))

    def test_a_worktree_is_quiet_only_while_its_hook_really_runs(self):
        """The hook has to be Garrick's, has to run, has to be the one git uses, and has to find this workspace."""
        project = self.project()
        copy, main = project / "code-copy", project / "code"
        self.worktree(copy, main=main)
        self.apply()
        hook = main / ".git/hooks/pre-commit"
        text = hook.read_text()
        self.assertTrue(update.wall_check_runs(self.root, copy))
        hook.chmod(0o644)
        self.assertFalse(update.wall_check_runs(self.root, copy))
        hook.chmod(0o755)
        hook.write_text("#!/bin/sh\nexit 0\n")
        self.assertFalse(update.wall_check_runs(self.root, copy))
        hook.write_text(text)
        self.assertFalse(update.wall_check_runs(self.base / "another", copy))
        self.git(main, "config", "core.hooksPath", str(self.base / "no-hooks"))
        self.assertFalse(update.wall_check_runs(self.root, copy))
        self.git(main, "config", "--unset", "core.hooksPath")
        self.assertTrue(update.wall_check_runs(self.root, copy))

    def test_what_only_looks_like_a_worktree_keeps_its_line(self):
        """Its .git file reads, and what it names does not point back, or has no history beside it."""
        copy = self.project() / "code-copy"
        main = self.worktree(copy)
        self.assertTrue(update.linked_worktree(copy))
        own = main / ".git/worktrees/code-copy"
        back = (own / "gitdir").read_text()
        (own / "gitdir").write_text(str(self.base / "elsewhere" / ".git") + "\n")
        self.assertFalse(update.linked_worktree(copy))
        (own / "gitdir").write_text(back)
        shutil.move(str(main / ".git/objects"), str(self.base / "objects"))
        self.assertFalse(update.linked_worktree(copy))
        (said,) = self.skipped()
        self.assertIn("code-copy" + update.NO_GIT_FOLDER, said)

    def test_a_folder_that_is_broken_and_no_worktree_keeps_its_line(self):
        project = self.project()
        self.worktree(project / "good-copy", "good", main=project / "good")
        main = self.worktree(project / "lost-copy", "lost")
        shutil.rmtree(main)                                              # its main repository is gone: broken, and no longer a worktree in order
        apart = project / "apart"
        apart.mkdir()
        self.git(apart, "init", "-q", "--separate-git-dir", str(self.base / "apart.git"))
        (said,) = self.skipped()
        self.assertIn("lost-copy" + update.NO_GIT_FOLDER, said)
        self.assertIn("apart" + update.NO_GIT_FOLDER, said)
        self.assertNotIn("good-copy", said)
        self.assertIn("The wall check could not be installed everywhere.", self.run_update("--apply").stdout)


class TestACleanMerge(Case):
    """#956: where the user's changes and Garrick's do not touch, the update merges them itself, in a second commit whose name does not start
    with "Garrick:", so the next update still finds which version of Garrick's the file last took in, and still knows the user's lines as
    theirs. Everything else keeps its `.new`. The files here are made up and shipped by a stand-in, so that no test rests on Garrick's own."""

    DOC = "System/skills/threads/SKILL.md"
    BASE = "one\ntwo\nthree\nfour\nfive\nsix\nseven\n"
    MINE = BASE.replace("two\n", "two\nmy own line\n")
    NEW = BASE.replace("six\n", "six, newer\n")
    BOTH = MINE.replace("six\n", "six, newer\n")

    def ship(self, path, text, mode=0o644):
        """This Garrick ships `text` at `path`."""
        if not hasattr(self, "shipping"):
            self.shipping, real = {}, update.shipped
            patch = mock.patch.object(update, "shipped", lambda *a, **kw: dict(real(*a, **kw), **self.shipping))
            patch.start()
            self.addCleanup(patch.stop)
        self.shipping[path] = (text if isinstance(text, bytes) else text.encode("utf-8"), mode)

    def grew(self, path, base, mine, new, mode=0o644, message="Garrick: update to 0ld1234, 1 file"):
        """`path` as an older Garrick wrote it, then as the user changed it, with a newer version in this Garrick."""
        data = lambda t: t if isinstance(t, bytes) else t.encode("utf-8")
        here = self.root / path
        repo = update.repo_of(self.root, path)
        here.parent.mkdir(parents=True, exist_ok=True)
        here.write_bytes(data(base))
        here.chmod(mode)
        self.commit(repo, message)
        here.write_bytes(data(mine))
        self.commit(repo, "my change")
        stamp = self.stamp()
        stamp["commit"] = OLDER
        stamp["files"][path] = hashlib.sha256(data(base)).hexdigest()
        self.set_stamp(stamp)
        self.ship(path, new, mode)

    def text(self, path):
        return (self.root / path).read_text()

    def new(self, path):
        return self.root / (path + ".new")

    def clean(self):
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))

    def waits(self, path, mine, why, **kw):
        """Applied, the file is the user's own still, its `.new` is there, and the details say why."""
        result = self.apply(**kw)
        self.assertEqual([path], result["done"]["merge"], result)
        self.assertEqual({}, result["merged"])
        self.assertIn(why, result["waits"][path])
        self.assertEqual(mine if isinstance(mine, bytes) else mine.encode("utf-8"), (self.root / path).read_bytes())
        self.assertEqual(self.shipping[path][0], self.new(path).read_bytes())
        said = update.say_applied(self.plan(), result)
        self.assertIn("%s waits for you: " % path, said)
        self.assertEqual(["1 file needs your choice: say \u201cmerge the update\u201d to your assistant."], [n["say"] for n in update.short_report(self.plan(), result)["needs"]])
        return result

    def test_two_updates_in_a_row_keep_the_users_line(self):
        """The case #956 has to answer. With the merged file in the update's own commit the second update takes the user's line for Garrick's
        and removes it, with nothing in conflict and nothing said."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.apply()
        self.assertEqual(self.BOTH, self.text(self.DOC))
        later = self.NEW.replace("four\n", "four\nfour and a half\n")
        self.ship(self.DOC, later)
        self.apply()
        self.assertEqual(self.BOTH.replace("four\n", "four\nfour and a half\n"), self.text(self.DOC))
        self.ship(self.DOC, later.replace("seven\n", "seven, newer\n"))
        self.apply()
        self.assertIn("my own line\n", self.text(self.DOC))
        self.assertIn("seven, newer\n", self.text(self.DOC))
        self.assertFalse(self.new(self.DOC).exists())
        self.clean()

    def test_it_is_two_commits_and_a_revert_of_each_gives_back_what_was(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        before = self.git(self.root, "ls-tree", "-r", "HEAD", "--", "System/skills")
        result = self.apply()
        self.assertEqual(([], [self.DOC], []), (result["done"]["merge"], result["done"]["merged"], result["problems"]))
        merge = self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC)
        self.assertEqual("Merged Garrick's update into " + self.DOC, self.git(self.root, "log", "-1", "--format=%s", merge))
        skill = " ".join((REPO / "template/System/skills/update/SKILL.md").read_text().split())
        self.assertIn("`git revert` its commits in each repository, the newest first", skill)                 # U9: one revert is not enough
        self.assertEqual({self.DOC, self.DOC + ".new"}, set(self.git(self.root, "show", "--no-renames", "--format=", "--name-only", merge).splitlines()))
        update_commit = self.git(self.root, "rev-parse", merge + "^")
        self.assertTrue(self.git(self.root, "log", "-1", "--format=%s", update_commit).startswith("Garrick: update to "))
        self.assertEqual(self.NEW.strip(), self.git(self.root, "show", "%s:%s.new" % (update_commit, self.DOC)))
        self.assertEqual(self.MINE.strip(), self.git(self.root, "show", "%s:%s" % (update_commit, self.DOC)))
        self.git(self.root, "revert", "--no-edit", merge)
        self.assertEqual((self.MINE, self.NEW), (self.text(self.DOC), self.new(self.DOC).read_text()))
        self.git(self.root, "revert", "--no-edit", update_commit)
        self.assertEqual(before, self.git(self.root, "ls-tree", "-r", "HEAD", "--", "System/skills"))

    def test_the_report_says_it_under_details_and_the_short_one_is_all_good(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        p = self.plan()
        result = update.apply(self.root, p)
        said = update.say_applied(p, result)
        self.assertIn("Merged your changes in %s with Garrick's: 1 line added and 1 taken out." % self.DOC, said)
        self.assertIn("run git revert on " + result["merge_commits"][0], said)
        self.assertTrue(update.short_report(p, result)["good"])

    def test_the_report_before_it_says_which_files_merge_and_changes_nothing(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        head = self.head(self.root)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            update.main([str(self.root)])
        self.assertIn(self.DOC + "  (nothing overlaps, so the update merges it and leaves no .new)", said.getvalue())
        self.assertEqual((self.MINE, head), (self.text(self.DOC), self.head(self.root)))
        self.clean()

    def test_the_stamp_counts_a_merged_file_as_taken_in(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.apply()
        self.assertEqual(sha(self.NEW), self.stamp()["files"][self.DOC])
        self.assertEqual([], self.plan()["actions"]["merge"])

    def test_a_merge_the_user_took_back_is_never_made_again(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.apply()
        self.git(self.root, "revert", "--no-edit", self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC))
        self.ship(self.DOC, self.NEW.replace("seven\n", "seven, newer\n"))
        self.waits(self.DOC, self.MINE, "taken back")

    def test_an_update_the_user_reverted_is_no_base(self):
        """U2 of the 0.105.0 review, its first run. Garrick writes N1 over an untouched file, the user reverts that commit and then changes the
        file. N2 on the base N1 would give a file that no release shipped: what N2 added, without what N1 did."""
        n1 = self.BASE.replace("two\n", "two\nTWO-HELPER defined here\n")
        n2 = n1.replace("six\n", "six\nthis line needs TWO-HELPER\n")
        for shape in ("then changed", "changed first", "no word of it"):
            with self.subTest(shape):
                self.grew(self.DOC, self.BASE, self.BASE, n1)
                self.assertEqual([self.DOC], self.apply()["done"]["replace"])
                wrote = self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC)
                mine = self.BASE.replace("four\n", "four\nmy own line\n")
                if shape == "changed first":
                    (self.root / self.DOC).write_text(self.text(self.DOC).replace("four\n", "four\nmy own line\n"))
                    self.commit(self.root, "my change")
                if shape == "no word of it":
                    (self.root / self.DOC).write_text(mine)
                    self.commit(self.root, "put back by hand, with my line")
                else:
                    self.git(self.root, "revert", "--no-edit", wrote)
                (self.root / self.DOC).write_text(mine)
                self.commit(self.root, "my change")
                self.ship(self.DOC, n2)
                self.waits(self.DOC, mine, "an earlier update of it was taken back")
                self.tearDown()
                self.setUp()

    def test_a_merge_and_its_update_reverted_in_one_commit_are_no_base(self):
        """Its second run: the `.new` never shows in the history again, so the old merge commit still looks like the last word."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.apply()
        merge = self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC)
        self.git(self.root, "revert", "--no-commit", merge, merge + "^")
        self.commit(self.root, "took the update back")
        self.assertEqual((self.MINE, False), (self.text(self.DOC), self.new(self.DOC).exists()))
        self.ship(self.DOC, self.NEW.replace("four\n", "four\nthis line needs the newer six\n"))
        self.waits(self.DOC, self.MINE, "an earlier update of it was taken back")

    def test_a_new_removed_beside_another_change_was_turned_down(self):
        """Its third run: only a commit with a merge's own name says that the `.new` was taken in."""
        n1 = self.NEW.replace("two\n", "TWO\n")
        self.grew(self.DOC, self.BASE, self.MINE, n1)
        self.waits(self.DOC, self.MINE, "the same lines")
        mine = self.MINE.replace("seven\n", "seven\nmore of mine\n")
        (self.root / self.DOC).write_text(mine)
        self.new(self.DOC).unlink()
        self.commit(self.root, "my notes, and no thanks to that one")
        self.ship(self.DOC, n1.replace("four\n", "four\nuses TWO from the last release\n"))
        self.waits(self.DOC, mine, "turned down")

    def test_a_file_already_merged_is_not_asked_about_again(self):
        """U5: an update that did not record itself offers the same version once more. The file holds it, so it is merged and nothing is written."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        with mock.patch.object(update, "stamp", side_effect=update.UpdateError("refused")):
            self.assertEqual("refused", self.apply()["unstamped"])
        head = self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC, self.DOC + ".new")
        self.assertEqual([self.DOC], self.plan()["actions"]["merge"])
        p = self.plan()
        result = update.apply(self.root, p)
        self.assertEqual(([self.DOC], []), (result["done"]["merged"], result["done"]["merge"]))
        self.assertEqual((self.BOTH, False), (self.text(self.DOC), self.new(self.DOC).exists()))
        self.assertEqual(head, self.git(self.root, "log", "-1", "--format=%H", "--", self.DOC, self.DOC + ".new"))
        self.assertEqual([head[:8] + " in the workspace"], result["merge_commits"])
        self.assertTrue(update.short_report(p, result)["good"])
        self.assertEqual(sha(self.NEW), self.stamp()["files"][self.DOC])

    def test_the_users_own_git_settings_change_nothing(self):
        """U6: with log.follow on, git takes the user's file for the `.new`'s past, and every file waited."""
        for name in ("log.follow", "log.showSignature"):
            self.git(self.root, "config", name, "true")
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.assertEqual([self.DOC], self.apply()["done"]["merged"])
        self.ship(self.DOC, self.NEW.replace("seven\n", "seven, newer\n"))
        self.assertEqual([self.DOC], self.apply()["done"]["merged"])

    def test_whether_a_file_runs_is_a_change_like_any_other(self):
        """U7: Garrick's new mode counts where the user left the old one; a mode the user set stays."""
        path = "System/tools/made-up.sh"
        base = "echo 1\necho 2\necho 3\necho 4\n"
        for was, mine, new, want in ((0o644, 0o644, 0o755, 0o755), (0o755, 0o755, 0o644, 0o644), (0o644, 0o755, 0o644, 0o755), (0o755, 0o644, 0o755, 0o644)):
            with self.subTest([oct(x) for x in (was, mine, new)]):
                self.grew(path, base, "echo mine\n" + base, base.replace("echo 4", "echo four"), mode=was)
                (self.root / path).chmod(mine)
                self.commit(self.root, "its mode")
                self.ship(path, self.shipping[path][0], new)
                self.assertEqual([path], self.apply()["done"]["merged"])
                self.assertEqual(want, (self.root / path).stat().st_mode & 0o777)
                self.assertEqual("100755" if want & 0o100 else "100644", self.git(self.root, "ls-files", "-s", path).split()[0])
                self.tearDown()
                self.setUp()

    def test_a_line_in_a_message_is_not_garricks_commit(self):
        """U8: the subject says who wrote a commit. A line further down is anybody's text, and the file is merged on Garrick's own version."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        mine = self.MINE.replace("four\n", "four, mine\n")
        (self.root / self.DOC).write_text(mine)
        self.commit(self.root, "my edit\n\nGarrick: update to something broke this")
        self.assertEqual([self.DOC], self.apply()["done"]["merged"])
        self.assertEqual(mine.replace("six\n", "six, newer\n"), self.text(self.DOC))

    def test_the_skills_own_recipe_reads_the_subject_too(self):
        """U8, by hand: the skill's first command, run as it is written, names Garrick's commit and not the user's."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        wrote = self.git(self.root, "log", "-1", "--format=%H", "--grep=0ld1234", "--", self.DOC)
        (self.root / self.DOC).write_text(self.MINE + "more\n")
        self.commit(self.root, "my edit\n\nGarrick: update to something broke this")
        skill = (REPO / "template/System/skills/update/SKILL.md").read_text()
        (command,) = [line.strip() for line in skill.splitlines() if line.strip().startswith("git log") and "workspace created" in line]
        r = subprocess.run(["/bin/bash", "-c", command.replace("<file>", self.DOC)], cwd=str(self.root), capture_output=True, text=True, env=self.env)
        self.assertEqual(wrote, r.stdout.split(" ")[0])

    def test_a_change_only_staged_waits(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        (self.root / self.DOC).write_text(self.MINE + "staged\n")
        self.git(self.root, "add", self.DOC)
        (self.root / self.DOC).write_text(self.MINE)
        self.waits(self.DOC, self.MINE, "changes not committed")

    def test_the_app_from_before_says_that_files_were_merged(self):
        """U4: the first update from the 0.104.0 app runs that app's own page_action.py, which has no list of merges. Its report has one plain line."""
        import types
        old = subprocess.run(["git", "-C", str(REPO), "show", "v0.104.0:extras/status/page_action.py"], capture_output=True, text=True)
        if old.returncode:
            self.skipTest("this clone has no v0.104.0 to read")
        views = subprocess.run(["git", "-C", str(REPO), "show", "v0.104.0:extras/status/app/AppSettingsViews.swift"], capture_output=True, text=True).stdout
        self.assertIn('list("then", "Left for you:", names("then"))', views)                     # what that app draws of it
        for count, words in ((1, "1 file: " + self.DOC), (2, "2 files: %s, System/skills/todo/SKILL.md" % self.DOC)):
            with self.subTest(count):
                for path in (self.DOC, "System/skills/todo/SKILL.md")[:count]:
                    self.grew(path, self.BASE, self.MINE, self.NEW)
                p = self.plan()
                result = update.apply(self.root, p)
                result["short"] = short = update.short_report(p, result)
                page = types.ModuleType("old_page_action")
                page.__file__ = str(REPO / "extras/status/page_action.py")
                sys.modules["old_page_action"] = page
                self.addCleanup(sys.modules.pop, "old_page_action", None)
                exec(compile(old.stdout, page.__file__, "exec"), page.__dict__)
                state = {"update": True, "tag": "v0.105.0", "latest": "0.105.0", "running": "0.104.0", "newer": True}
                answers = {False: json.dumps({"actions": {"split": []}, "uncommitted": []}), True: json.dumps(result)}
                with mock.patch.object(page, "release_state", lambda ws: state), \
                        mock.patch.object(page, "release_run", lambda ws, *a, **kw: subprocess.CompletedProcess(a, 0, answers["--apply" in a], "")):
                    said = page.release_update(self.root)["release"]
                (line,) = [x for x in said["then"] if x.startswith("Merged your changes")]
                self.assertEqual("Merged your changes with Garrick's in %s. To take one back, say \u201cwhat did the update merge?\u201d to your assistant."
                                 % words, line)
                self.assertTrue(short["good"], short)                       # the new report says it under Details alone
                self.assertNotIn(line, short["line"] + " ".join(n["say"] for n in short["needs"]))
                full = update.say_applied(p, result)
                self.assertNotIn(line, full)                                 # the Details name each file once, with what was merged
                self.assertIn(self.DOC, full)
                self.tearDown()
                self.setUp()

    def test_an_update_that_merged_nothing_says_no_such_line(self):
        self.as_if_older("System/tools/scaffold.py", "# older\n")
        self.assertEqual([], [x for x in self.apply()["then"] if "Merged" in x])

    def test_an_update_taken_back_by_hand_beside_another_change_is_no_base(self):
        """N1 of the confirmation: a line the file had already, a blank one above all, does not show that the update was kept."""
        base = "one\n\ntwo\n\nthree\nsame\nfour\nsame\n\nfive\n\nsix\n"
        own = lambda text: text.replace("three\n", "three\nmy own line\n")
        cases = {"a paragraph, with its blank line": base.replace("two\n", "two\n\nTWO-HELPER defined here\n"),
                 "one of two equal lines taken out": base.replace("four\nsame\n", "four\n"),
                 "blank lines alone": base.replace("two\n", "two\n\n"),
                 "a line said once more": base.replace("two\n", "two\nsame\n"),
                 "a line changed": base.replace("two\n", "two, newer\n"),
                 "a line taken out": base.replace("two\n", ""),
                 "lines in another order": base.replace("four\nsame\n", "same\nfour\n")}
        for name, n1 in cases.items():
            with self.subTest(name):
                self.assertNotEqual(base, n1)
                self.grew(self.DOC, base, base, n1)
                self.assertEqual([self.DOC], self.apply()["done"]["replace"])
                mine = own(base) + "\nand a note, with a blank line\n"
                (self.root / self.DOC).write_text(mine)
                self.commit(self.root, "took that update back, and a note of mine")
                self.ship(self.DOC, n1.replace("one\n", "one\nthis line needs the last update\n"))
                self.waits(self.DOC, mine, "an earlier update of it was taken back")
                self.tearDown()
                self.setUp()

    def test_an_update_put_back_with_its_lines_reworded_waits(self):
        """The helper is gone and the old line is back in the user's own words: none of the update's lines is there, so it is no base."""
        base = "one\ntwo\nthree\nfour\nfive\n"
        n1 = base.replace("two\n", "two calls HELPER\nHELPER is here\n")
        self.grew(self.DOC, base, base, n1)
        self.apply()
        mine = base.replace("two\n", "two, as I say it\n")
        (self.root / self.DOC).write_text(mine)
        self.commit(self.root, "mine")
        self.ship(self.DOC, n1.replace("five\n", "five needs HELPER\n"))
        self.waits(self.DOC, mine, "taken back")

    def test_an_update_that_was_kept_is_still_a_base(self):
        """The other side of N1: with the update's lines there, or no change since, the next one merges or goes in."""
        base = "one\n\ntwo\n\nthree\nfour\nfive\n"
        for name, n1 in (("a paragraph", base.replace("two\n", "two\n\nTWO\n")), ("a line taken out", base.replace("two\n", ""))):
            with self.subTest(name):
                self.grew(self.DOC, base, base, n1)
                self.apply()
                (self.root / self.DOC).write_text(n1.replace("four\n", "four\nmine\n"))
                self.commit(self.root, "mine")
                self.ship(self.DOC, n1.replace("one\n", "one, newer\n"))
                self.assertEqual([self.DOC], self.apply()["done"]["merged"])
                self.assertEqual(n1.replace("four\n", "four\nmine\n").replace("one\n", "one, newer\n"), self.text(self.DOC))
                self.tearDown()
                self.setUp()

    def test_a_mode_the_user_chose_stays_through_two_merges(self):
        """N2 of the confirmation: after a merge the file has the user's mode, so what Garrick's was is read from the `.new` that merge took in.
        A new mode of Garrick's at the second merge still counts where the user kept the old one."""
        path = "System/tools/made-up.sh"
        base = "echo 1\necho 2\necho 3\necho 4\necho 5\n"
        for garricks, mine, last, want in ((0o644, 0o755, 0o644, 0o755), (0o755, 0o644, 0o755, 0o644), (0o644, 0o644, 0o755, 0o755), (0o755, 0o755, 0o644, 0o644)):
            with self.subTest([oct(x) for x in (garricks, mine, last)]):
                n1 = base.replace("echo 5", "echo five")
                self.grew(path, base, "echo mine\n" + base, n1, mode=garricks)
                (self.root / path).chmod(mine)
                self.commit(self.root, "its mode")
                for text, mode, now in ((n1, garricks, mine), (n1.replace("echo 3", "echo three"), last, want)):
                    self.ship(path, text, mode)
                    self.assertEqual([path], self.apply()["done"]["merged"])
                    self.assertEqual(oct(now), oct((self.root / path).stat().st_mode & 0o777))
                    self.assertEqual("100755" if now & 0o100 else "100644", self.git(self.root, "ls-files", "-s", path).split()[0])
                self.tearDown()
                self.setUp()

    def test_a_version_the_user_turned_down_is_not_slipped_in_later(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW.replace("two\n", "TWO\n"))
        self.waits(self.DOC, self.MINE, "the same lines")
        self.git(self.root, "rm", "-q", self.DOC + ".new")
        self.commit(self.root, "not this one")
        self.ship(self.DOC, self.NEW)
        self.waits(self.DOC, self.MINE, "turned down")

    def test_an_older_new_that_waits_is_merged_with_the_newer_one(self):
        """Both versions' changes come in: the base stays before the `.new` that was never merged."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW.replace("two\n", "TWO\n"))
        self.waits(self.DOC, self.MINE, "the same lines")
        self.ship(self.DOC, self.NEW.replace("seven\n", "seven, newer\n"))
        known = dict(update.known_hashes())
        with mock.patch.object(update, "known_hashes", lambda *a: dict(known, **{self.DOC: [sha(self.BASE)]})):
            self.assertEqual([self.DOC], self.apply()["done"]["merged"])
        self.assertEqual(self.BOTH.replace("seven\n", "seven, newer\n"), self.text(self.DOC))

    def test_two_files_in_two_repositories_are_one_commit_each(self):
        other, zone = "System/skills/todo/SKILL.md", "Zones/Work/Guide.md"
        for path in (self.DOC, other, zone):
            self.grew(path, self.BASE, self.MINE, self.NEW)
        result = self.apply()
        self.assertEqual(sorted([self.DOC, other, zone]), result["done"]["merged"])
        self.assertEqual(2, len(result["merge_commits"]))
        self.assertIn("Merged Garrick's update into 2 files", self.git(self.root, "log", "-4", "--format=%s"))
        self.assertEqual("Merged Garrick's update into Guide.md", self.git(self.root / "Zones/Work", "log", "-1", "--format=%s"))

    def test_the_mode_of_the_file_is_kept(self):
        path = "System/tools/made-up.sh"
        self.grew(path, "#!/bin/bash\necho 1\necho 2\necho 3\necho 4\n", "#!/bin/bash\necho mine\necho 1\necho 2\necho 3\necho 4\n",
                  "#!/bin/bash\necho 1\necho 2\necho 3\necho four\n", mode=0o755)
        self.assertEqual([path], self.apply()["done"]["merged"])
        self.assertEqual(0o755, (self.root / path).stat().st_mode & 0o777)
        self.assertEqual("100755", self.git(self.root, "ls-files", "-s", path).split()[0])

    # ---- stopped halfway

    def stopped(self, at):
        """An update that ends at once where `at` is called, as a power cut would."""
        class Stop(BaseException):
            pass
        real = getattr(update, at)

        def stop(*args, **kw):
            if at != "git" or args[1:2] == ("commit",) and any(str(a).startswith("Merged") for a in args):
                raise Stop()
            return real(*args, **kw)
        with mock.patch.object(update, at, stop), self.assertRaises(Stop):
            self.apply()

    def finished(self):
        result = self.apply()
        self.assertEqual([self.DOC], result["done"]["merged"], result)
        self.assertEqual(self.BOTH, self.text(self.DOC))
        self.assertFalse(self.new(self.DOC).exists())
        self.assertEqual(sha(self.NEW), self.stamp()["files"][self.DOC])
        self.clean()

    def test_one_stopped_between_the_two_commits_is_finished_by_the_next_run(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.stopped("merge_the_clean")
        self.assertEqual((self.MINE, self.NEW), (self.text(self.DOC), self.new(self.DOC).read_text()))
        self.finished()

    def test_one_stopped_with_the_merge_written_and_not_committed_is_finished_too(self):
        for staged in (False, True):
            with self.subTest(staged=staged):
                self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
                self.stopped("git" if staged else "check_errors")
                self.assertEqual((self.BOTH, False), (self.text(self.DOC), self.new(self.DOC).exists()))
                self.finished()
                self.tearDown()
                self.setUp()

    # ---- what is never merged

    def test_lines_both_changed_wait(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW.replace("two\n", "two of Garrick's\n"))
        self.waits(self.DOC, self.MINE, "you and Garrick changed the same lines")

    def test_a_file_with_changes_not_committed_waits(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        mine = self.MINE.replace("three\n", "three, being written\n")
        (self.root / self.DOC).write_text(mine)
        self.waits(self.DOC, mine, "changes not committed")

    def test_a_file_with_no_base_waits(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW, message="copied in by hand")
        stamp = self.stamp()
        stamp["files"][self.DOC] = sha("another version\n")
        self.set_stamp(stamp)
        self.waits(self.DOC, self.MINE, "not in the history")

    @staticmethod
    def programs():
        """{path in a workspace, or "hooks/<name>" for a guard: its source here} of every Python file Garrick ships."""
        places = (("System/status", "extras/status"), ("System/jobs", "extras/jobs"), ("System/skills/desk", "extras/cmux/desk"),
                  ("System/cmux", "extras/cmux"), ("System/remote", "extras/remote"))
        out = {"hooks/" + p.name: p for p in (REPO / "extras/hooks").glob("*.py")}
        placed = {dst: REPO / src for pairs in update.install.BESIDE.values() for src, dst in pairs}      # put beside another extra's files
        for path in list(update.shipped([])) + list(update.extras_shipped(["status", "jobs", "cmux", "remote"])):
            if path.endswith(".py"):
                here = next((REPO / (src + path[len(dst):]) for dst, src in places if path.startswith(dst + "/")), REPO / "template" / path)
                out[path] = placed.get(path, here)
        return out

    @staticmethod
    def loads(source):
        """The names of the Python files a program imports, or names in a call or in a path of its own, as spec_from_file_location is given one."""
        import ast
        names, named = set(), []
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] + ".py" for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0] + ".py")
            elif isinstance(node, ast.Call):
                named += node.args
            elif isinstance(node, ast.Assign) and isinstance(node.value, (ast.Tuple, ast.Constant)):
                named.append(node.value)
        for value in named:
            names |= {c.value.rsplit("/", 1)[-1] for c in ast.walk(value) if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value.endswith(".py")}
        return names

    def test_every_program_the_wall_check_and_the_guards_load_waits(self):
        """U1 of the 0.105.0 review: the list comes from the guards' and check.py's own imports and loads, and from what those load in turn, so a
        new one cannot be forgotten. A file here that the update would merge fails this test."""
        programs = self.programs()
        for path, source in programs.items():
            self.assertTrue(source.is_file(), path)
        by_name = {}
        for path in programs:
            by_name.setdefault(path.rsplit("/", 1)[-1], []).append(path)
        seen = {path: "it is where the walls are read" for path in programs if path.startswith("hooks/") or path == "System/tools/check.py"}
        self.assertEqual(5, len(seen))
        left = list(seen)
        while left:
            path = left.pop()
            for name in sorted(self.loads(programs[path])):
                for more in by_name.get(name, []):
                    if more not in seen:
                        seen[more] = "loaded by " + path
                        left.append(more)
        for path in ("System/tools/garrick_lib.py", "System/tools/recall.py", "System/tools/work.py", "System/tools/view.py", "System/tools/fade.py",
                     "System/skills/intake/intake.py", "System/skills/meetings/ingest.py", "System/status/ask_scope.py"):
            self.assertIn(path, seen)                                   # the walk itself finds what the review found by hand
        self.assertEqual({}, {path: why for path, why in seen.items() if not update.never_merged(path)})

    def test_what_says_who_may_read_what_waits_too(self):
        remote = [path for path in update.extras_shipped(["remote"]) if path.startswith("System/remote/")]
        self.assertGreater(len(remote), 20)
        for path in remote + ["System/jobs/headless-settings.json", "System/hooks/anything.sh", "System/tools/settings_guard.py", "System/tools/a_hook.py",
                              "Zones/Work/AGENTS.md"]:
            self.assertTrue(update.never_merged(path), path)
        for path in (self.DOC, "System/status/app/make-app.sh", "System/jobs/README.md", "System/garrick-docs/updating.md"):
            self.assertFalse(update.never_merged(path), path)

    def test_a_program_the_read_guard_loads_waits(self):
        path = "System/tools/recall.py"
        base = "a = 1\nb = 2\nc = 3\nd = 4\n"
        self.grew(path, base, "mine = 1\n" + base, base + "new = 5\n")
        self.waits(path, "mine = 1\n" + base, "the wall check or a guard can run")

    def test_an_instruction_file_gets_no_new_and_no_merge(self):
        rules = "System/rules.md"
        self.grew(rules, self.BASE, self.MINE, self.NEW)
        result = self.apply()
        self.assertEqual(([], [], [rules]), (result["done"]["merge"], result["done"]["merged"], self.plan()["actions"]["split"]))
        self.assertEqual(self.MINE, self.text(rules))
        self.assertTrue(update.never_merged("Zones/Work/AGENTS.md"))

    def test_a_merge_that_is_clean_and_no_longer_reads_waits(self):
        """Neither side is wrong and nothing overlaps; the two together are."""
        lines = ["1", "2", "3", "4", "5", "6"]
        js = "{\n" + ",\n".join('  "k%s": %s' % (n, n) for n in lines) + "\n}\n"
        twice = (js.replace('"k1": 1,', '"k1": 1,\n  "extra": "mine",'), js.replace('"k5": 5,', '"k5": 5,\n  "extra": "new",'))
        cases = {
            "System/tools/made-up.json": (js,) + twice,
            "System/tools/made-up.sh": ("if true\nthen\n  echo 1\n  echo 2\n  echo 3\nfi\n", "if true\nthen\n  echo mine\n  echo 1\n  echo 2\n  echo 3\nfi\n",
                                        "if true\nthen\n  echo 1\n  echo 2\n  echo 3\nfi\nfi\n"),
        }
        for path, (base, mine, new) in cases.items():
            with self.subTest(path):
                self.grew(path, base, mine, new)
                self.waits(path, mine, "no longer read")
                self.tearDown()
                del self.shipping[path]
                self.setUp()

    def test_what_still_reads_is_told_from_what_does_not(self):
        for path, good, bad in (("a.json", b'{"a": 1}', b'{"a": 1,}'), ("a.json", b"[]", b'{"a": 1, "a": 2}'), ("a.py", b"a = 1\n", b"a = (\n"),
                                ("a.sh", b"echo a\n", b"if true\n"), ("tool", b"#!/usr/bin/env python3\na = 1\n", b"#!/usr/bin/env python3\na = (\n"),
                                ("tool", b"#!/bin/sh\necho a\n", b"#!/bin/sh\nif true\n"), ("a.plist", b"<plist version='1.0'><dict/></plist>", b"<plist><dict>")):
            with self.subTest(path + repr(bad)):
                self.assertEqual((True, False), (update.still_reads(path, good), update.still_reads(path, bad)))
        self.assertTrue(update.still_reads("a.md", b"("))

    def test_a_file_with_conflict_marks_waits(self):
        mine = self.MINE.replace("three\n", "<<<<<<< mine\nthree\n>>>>>>> theirs\n")
        self.grew(self.DOC, self.BASE, mine, self.NEW)
        self.waits(self.DOC, mine, "conflict marks")

    def test_a_file_that_is_not_text_waits(self):
        path = "System/tools/made-up.bin"
        for odd in (b"\xff\xfe", b"\0"):
            with self.subTest(odd):
                base = b"one\ntwo\nthree\nfour\n"
                mine = odd + b"\n" + base
                self.grew(path, base, mine, base + b"five\n")
                self.waits(path, mine, "not a text file")
                self.tearDown()
                self.setUp()

    def test_nothing_is_merged_through_a_symbolic_link(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        p = self.plan()
        away = self.base / "away"
        shutil.move(str(self.root / "System/skills/threads"), str(away))
        (self.root / "System/skills/threads").symlink_to(away)
        self.assertIn("a symbolic link", update.clean_merge(self.root, p, self.DOC))
        result = update.apply(self.root, p)
        self.assertEqual({}, result["merged"])
        self.assertEqual(self.MINE, (away / "SKILL.md").read_text())
        self.assertFalse((away / "SKILL.md.new").exists())

    def test_the_wall_hook_runs_on_the_merge_and_a_refusal_leaves_the_new(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text('#!/bin/sh\n[ -e "%s.new" ] || { echo "the wall check says no"; exit 1; }\n' % (self.root / self.DOC))
        hook.chmod(0o755)
        with mock.patch.object(update, "install_missing_hooks", lambda root: []):
            self.waits(self.DOC, self.MINE, "its merge was refused, so it was put back")
        self.clean()

    def test_an_error_of_the_workspaces_check_in_the_merged_file_leaves_the_new(self):
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        with mock.patch.object(update, "check_errors", lambda root, paths: ["%s: a line" % self.DOC] if self.DOC in paths else []):
            self.waits(self.DOC, self.MINE, "finds an error in the merged file")
        self.clean()

    def test_the_rules_go_with_a_skill_that_is_merged_in_the_same_run(self):
        """The rules wait for the skills that carry their procedures; one merged by the update itself holds them back no longer."""
        self.grew(self.DOC, self.BASE, self.MINE, self.NEW)
        self.as_if_older("System/rules.md", "# older rules\n")
        result = self.apply()
        self.assertEqual([], [path for path, _ in result["skipped"] if path == "System/rules.md"])
        self.assertIn("System/rules.md", result["done"]["replace"])
        self.assertNotEqual("# older rules\n", self.text("System/rules.md"))


class TestZoneWallsStep(Case):
    """Party flags to zone flags (#485): the proposal, the diff of the two rules, an install and a write only on a yes."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(REPO / "tests"))
        import zones_062
        from fixtures import write
        self.zones = zones_062
        self.write = write
        zones_062.build(self.root)
        z = self.root / "Zones"
        write(z / "Work/Northwind/Threads/Pricing/Notes.md",
              "# n\nSee [[260310-acme-kickoff]] and [[Zones/Advisory/AcmeAdv/AcmeAdv]].\n")
        write(z / "Work/Northwind/Threads/Pricing/Hello.md", "# n\nAcme Corp said hello.\n")
        write(z / "Advisory/BirchAdv/Threads/Entry/Notes.md", "# n\nSee [[260310-acme-kickoff]].\n")
        write(z / "Advisory/BirchAdv/Threads/Entry/Two.md", "# n\nAcme Corp negotiated this.\n")
        write(z / "Projects/Venture/Threads/Notes/N.md", "# n\nSee [[260312-emp-sync]]\n")
        self.commit(self.root, "the 0.62 context")
        self.context = self.root / "System" / "context.md"
        self.tools = self.root / "System" / "tools"

    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def stub(self, name, body):
        path = self.base / name
        path.write_text(body)
        return path

    OLD = [("Zones/Advisory/BirchAdv/Threads/Entry/Notes.md", "links [[260310-acme-kickoff]], a meeting with acme; acme is walled and this project does not name it"),
           ("Zones/Advisory/BirchAdv/Threads/Entry/Two.md", "names <acme>, or one of its people; acme is walled and this project does not name it"),
           ("Zones/Work/Northwind/Threads/Pricing/Notes.md", "links [[260310-acme-kickoff]], a meeting with acme; acme is walled and this project does not name it"),
           ("Zones/Work/Northwind/Threads/Pricing/Notes.md", "links [[Zones/Advisory/AcmeAdv/AcmeAdv]], a note of acme; acme is walled and this project does not name it"),
           ("Zones/Work/Northwind/Threads/Pricing/Hello.md", "names <acme>, or one of its people; acme is walled and this project does not name it"),
           ("Zones/Projects/Venture/Threads/Notes/N.md", "links [[260312-emp-sync]], a meeting with emp; emp is walled and this project does not name it")]

    def old_rule(self):
        """A check that answers as 0.62 would on this fixture: the party rule's findings, canned (the installed check is
        the zone rule now, and this Garrick keeps no copy of the old one)."""
        found = [{"severity": "error", "check": "walls", "path": p, "message": m, "fid": "o%d" % i, "token": ""}
                 for i, (p, m) in enumerate(self.OLD)]
        return self.stub("old_check.py", "import json\nprint(json.dumps({'findings': %r}))\n" % (found,))

    def zone_rule(self, extra=""):
        """A check that answers as the zone rule would: the old findings less what stays inside one zone and the names."""
        return self.stub("zone_check.py", (
            "import json, os, runpy\n"
            "d = {'findings': [{'severity': 'error', 'check': 'walls', 'path': p, 'message': m, 'fid': 'o%%d' %% i, 'token': ''}"
            " for i, (p, m) in enumerate(%r)]}\n"
            "d['findings'] = [f for f in d['findings'] if f['path'].startswith(('Zones/Work', 'Zones/Projects')) "
            "and 'names <' not in f['message']]\n%s"
            "print(json.dumps(d))\n" % (self.OLD, extra)))

    def study(self, new_check):
        flags = update.walls_pending(self.root)
        return update.walls_study(self.root, flags, old_check=self.old_rule(), new_check=new_check)

    def test_the_proposal_is_the_zone_flags(self):
        flags = update.walls_pending(self.root)
        self.assertEqual(self.zones.FLAGS, {z: w for z, (w, _) in flags.items()})
        self.assertIn("`emp`", flags["Work"][1])
        self.assertIn("walled party", flags["Advisory"][1])
        lib = update.install.lib()
        self.assertEqual(self.zones.FLAGS, lib.load_context(self.root)["zone_walled"])      # the release reads it the same

    def test_a_zone_holding_walled_parties_is_walled_whatever_its_default(self):
        text = ("## Zones\n\n| Zone | Holds | Party | New parties |\n|---|---|---|---|\n| Clients | Work | | open |\n"
                "| Ventures | Own | | open |\n\n## Parties\n\n| Party | What it is | Zone | Tag | Walled | Domains |\n"
                "|---|---|---|---|---|---|\n| Acme | c | clients | `acme` | yes | |\n| Birch | c | Clients | `birch` | yes | |\n"
                "| Cedar | v | Ventures | `cedar` | no | |\n")
        flags = update.zone_flags(text)
        self.assertEqual({"Clients": True, "Ventures": False}, {z: w for z, (w, _) in flags.items()})
        self.assertIn("holds a walled party, `acme`", flags["Clients"][1])

    def test_the_diff_groups_what_the_zone_rule_releases(self):
        study, text = self.study(self.zone_rule())
        self.assertEqual({"inside": 2, "name": 1, "other": 0}, study["released"])
        self.assertEqual(0, study["newly_refused"])
        self.assertEqual(["Wikis/Meetings/wiki/entities/dana-whitlock.md"], study["mixed_pages"])
        inside = text.index("Inside one zone")
        name = text.index("Name only")
        other = text.index("Other:")
        self.assertTrue(inside < name < other)
        self.assertIn("Zones/Advisory/BirchAdv/Threads/Entry/Notes.md", text[inside:name])
        self.assertIn("Zones/Advisory/BirchAdv/Threads/Entry/Two.md", text[inside:name])
        self.assertIn("Zones/Work/Northwind/Threads/Pricing/Hello.md", text[name:other])
        self.assertNotIn("Pricing/Notes.md", text)                  # a link across two zones stays refused
        self.assertIn("Advisory, Work", text)
        self.assertIn("Work           walled", text)
        self.assertIn("Projects       open", text)

    def test_a_release_across_two_zones_is_other(self):
        drop = ("d['findings'] = [f for f in d['findings'] if 'AcmeAdv' not in f['message']]\n")
        study, text = self.study(self.zone_rule(drop))
        self.assertEqual({"inside": 2, "name": 1, "other": 1}, study["released"])
        self.assertIn("Zones/Work/Northwind/Threads/Pricing/Notes.md", text[text.index("Other:"):])

    def test_a_finding_only_the_zone_rule_has_is_printed_first(self):
        add = ("d['findings'].append({'severity': 'error', 'check': 'walls', 'path': 'Zones/Home/Garden/Garden.md', "
               "'message': 'links [[260310-acme-kickoff]]', 'fid': 'abc123', 'token': ''})\n")
        study, text = self.study(self.zone_rule(add))
        self.assertEqual(1, study["newly_refused"])
        self.assertLess(text.index("NEWLY REFUSED"), text.index("Inside one zone"))
        self.assertIn("Zones/Home/Garden/Garden.md", text[text.index("NEWLY REFUSED"):text.index("Inside one zone")])

    def test_the_zone_rule_is_run_as_if_the_flags_were_written(self):
        page = self.root / "Wikis/Meetings/wiki/entities/orphan.md"
        page.write_text("---\ntitle: Orphan\ntype: entity\n---\n\n# Orphan\n")
        add = ("import os\nif os.environ.get('GARRICK_ZONE_FLAGS_FINAL') == '1':\n"
               "    d['findings'].append({'severity': 'error', 'check': 'walls', 'path': 'Wikis/Meetings/wiki/entities/orphan.md', "
               "'message': 'a page with no zone', 'fid': 'zz1', 'token': ''})\n")
        study, text = self.study(self.zone_rule(add))
        self.assertEqual(1, study["newly_refused"])
        self.assertIn("orphan.md", text[text.index("NEWLY REFUSED"):text.index("Inside one zone")])
        seen = []
        real = update.walls_part().run_wall_check
        with mock.patch.object(update.walls_part(), "run_wall_check", lambda c, r, final=False: seen.append(final) or real(c, r, final)):
            self.study(self.zone_rule())
        self.assertEqual([False, True], seen)                      # the installed check without the switch, the release's with it

    RUN1 = "The harbour committee agreed to move the cedar pier budget into the second quarter plan."
    RUN2 = "Maple street tenants will receive the revised lease schedule before the autumn inspection."
    RUN3 = "Theo proposed a joint survey of the northern orchard boundaries during the spring."

    def wording_fixture(self):
        """The 0.62 refusals the zone rule words differently or releases, over real files of invented zones."""
        z = self.root / "Zones"
        pages = self.root / "Wikis/Meetings/wiki/sources"
        self.write(pages / "260320-emp-budget.md", self.zones_meeting("Work", "[emp]") + "\n" + self.RUN1 + "\n")
        self.write(z / "Advisory/BirchAdv/Threads/Entry/Budget.md", "# b\n\n" + self.RUN1 + "\n")
        self.write(z / "Advisory/AcmeAdv/Threads/Review/Budget.md", "# b\n\n" + self.RUN1 + "\n")
        self.write(z / "Work/Northwind/Threads/Pricing/Plan.md", "# p\n\n" + self.RUN2 + "\n")
        self.write(z / "Home/Garden/Threads/Beds/Note.md", "# n\n\n" + self.RUN2 + "\n")
        self.write(z / "Home/Garden/Threads/Beds/Extra.md", "# e\n\n" + self.RUN3 + "\n")
        self.write(z / "Advisory/BirchAdv/Threads/Entry/Other.md", "# o\n\n" + self.RUN3 + "\n")

    def zones_meeting(self, zone, parties):
        sys.path.insert(0, str(REPO / "tests"))
        from fixtures import meeting_page
        return meeting_page(zone, parties, "Budget call")

    def old_wording(self, rows):
        found = [{"severity": "error", "check": "walls", "path": p, "message": m, "fid": "w%d" % i, "token": ""}
                 for i, (p, m) in enumerate(self.OLD + rows)]
        return self.stub("old_wording.py", "import json\nprint(json.dumps({'findings': %r}))\n" % (found,))

    def wording_study(self, rows):
        self.wording_fixture()
        return update.walls_study(self.root, update.walls_pending(self.root), old_check=self.old_wording(rows))

    OLD_MEETING = "repeats wording from meeting 260320-emp-budget, a meeting with %s; %s is walled and this project does not name it"
    OLD_FILE = "repeats wording from %s, in project %s for %s; %s is walled and this project does not name it"

    def test_wording_held_in_the_files_own_zone_is_inside_one_zone_and_printed_once(self):
        rows = [("Zones/Advisory/BirchAdv/Threads/Entry/Budget.md", self.OLD_MEETING % ("emp", "emp")),
                ("Zones/Advisory/BirchAdv/Threads/Entry/Budget.md", self.OLD_MEETING % ("mint", "mint")),
                ("Zones/Advisory/AcmeAdv/Threads/Review/Budget.md", self.OLD_MEETING % ("emp", "emp"))]
        study, text = self.wording_study(rows)
        self.assertEqual({"inside": 2 + 2, "name": 1, "other": 0}, study["released"])  # 2 and 1 are the fixture's own; the second tag is one finding
        self.assertNotIn("Budget.md", text[:text.index("Inside one zone")])      # neither newly refused nor anything else
        self.assertEqual(2, text.count("Threads/Entry/Budget.md") + text.count("Threads/Review/Budget.md"))

    def test_a_reworded_refusal_is_the_same_refusal_and_a_new_source_is_not(self):
        plan = "Zones/Work/Northwind/Threads/Pricing/Plan.md"
        rows = [("Zones/Home/Garden/Threads/Beds/Note.md", self.OLD_FILE % (plan, "Northwind", "emp", "emp")),
                (plan, self.OLD_FILE % ("Zones/Home/Garden/Threads/Beds/Note.md", "Garden", "jo", "jo")),
                # the old check had Extra.md copy from the Work file; the zone rule finds it copies a file of Advisory
                ("Zones/Home/Garden/Threads/Beds/Extra.md", self.OLD_FILE % (plan, "Northwind", "emp", "emp"))]
        study, text = self.wording_study(rows)
        refused = text[text.index("NEWLY REFUSED"):text.index("Inside one zone")]
        self.assertIn("Zones/Home/Garden/Threads/Beds/Extra.md", refused)        # a new source in another walled zone
        self.assertNotIn("Beds/Note.md", refused)                                # the same refusal, reworded
        self.assertNotIn("Pricing/Plan.md", refused)
        self.assertEqual({"inside": 2, "name": 1, "other": 1}, study["released"])  # the fixture's own, and the one the zone rule no longer makes

    def test_a_page_stem_of_several_words_is_never_cut_to_its_last_word(self):
        mine = lambda stem: {"path": "Zones/Advisory/BirchAdv/Threads/Entry/Budget.md",
                             "message": "repeats wording from meeting page %s, a meeting with emp; emp is walled" % stem}
        self.assertEqual("a sync", update._source(mine("A sync")))
        released, refused = update.diff_findings([mine("A sync")], [mine("B sync")])
        self.assertEqual((1, 1), (len(released), len(refused)))                # two pages, two findings
        bare = {"path": "x.md", "message": "repeats wording from meeting notes, an unfinished meeting page (no zone or parties)"}
        self.assertEqual("meeting notes", update._source(bare))
        odd = {"path": "x.md", "message": "repeats wording from some odd words, a thing with emp; emp is walled"}
        self.assertEqual("", update._source(odd))                              # unsure: today's key

    def test_the_near_wording_test_is_for_wording_findings_only(self):
        lib = update.install.lib()
        path = "Zones/Advisory/BirchAdv/Threads/Entry/Budget.md"
        link = {"path": path, "message": "links [[260320-emp-budget]], a meeting with emp; emp is walled"}
        near = {(path, "260320-emp-budget")}
        self.assertEqual("other", update.classify(self.root, lib, link, {}, {}, [], near))

    def classify_text(self, message, path="Zones/Advisory/BirchAdv/Threads/Entry/Notes.md"):
        lib = update.install.lib()
        return update.classify(self.root, lib, {"path": path, "message": message, "fid": "x", "token": ""},
                               update._meeting_stems(self.root), {}, list(self.zones.FLAGS),
                               names=update._party_names(self.context.read_text()))

    def test_every_form_of_a_target_is_placed_by_the_zone_of_its_one_file(self):
        hub = "AcmeAdv"
        for message in (
                "links [[%s]], a note of acme; acme is walled" % hub,                                    # a hub by name
                "links [[%s/%s|the hub]], a note of acme; acme is walled" % (hub, hub),                  # a hub with its folder
                "links [[Review]], a note of acme; acme is walled",                                      # a note by name
                "links [x](obsidian://open?vault=Meetings&file=wiki%2Fsources%2F260310-acme-kickoff), a meeting",
                "links [x](obsidian://open?vault=Garrick&file=Zones%2FAdvisory%2FAcmeAdv%2FAcmeAdv.md), a note",
                "writes the path Zones/Advisory/AcmeAdv/AcmeAdv, a note of acme",
                "repeats wording from Zones/Advisory/AcmeAdv/AcmeAdv.md, in project AcmeAdv for acme; acme is walled",
                "repeats wording from meeting 260310-acme-kickoff, a meeting with acme; acme is walled"):
            self.assertEqual("inside", self.classify_text(message), message)

    def test_a_target_that_is_not_one_file_in_the_files_own_zone_stays_other(self):
        for message in (
                "links [[Northwind]], a note of emp; emp is walled",                                       # another zone
                "links [[Notes]], a note; acme is walled",                                                # two files
                "links [[Nowhere]], a note; acme is walled",                                              # no file
                "links [[AcmeAdv]] and [[Nowhere]], a note; acme is walled",                              # one placed, one not
                "links [[AcmeAdv]] and [[Northwind]], a note; acme is walled",                            # two zones
                "links [x](obsidian://open?vault=Meetings&file=wiki%2Fsources%2F260312-emp-sync), a meeting",   # another zone
                "links [x](obsidian://open?vault=Meetings&file=wiki%2Fsources%2Fnone), a meeting",
                "repeats wording from meeting 260312-emp-sync, a meeting with emp; emp is walled"):
            self.assertEqual("other", self.classify_text(message), message)

    def masked_fixture(self):
        """Files named after the walled party Acme Corp: 0.62 printed its name as `<acme>` in every message."""
        z = self.root / "Zones"
        self.write(z / "Advisory/Acme Corp OEM/Acme Corp OEM.md", "---\ntitle: Acme Corp OEM\ntype: project\nzone: Advisory\nstatus: active\n---\n\n# Acme Corp OEM\n")
        self.write(z / "Advisory/Acme Corp OEM/Notes/x.md", "# x\n")
        self.write(self.root / "Wikis/Meetings/wiki/sources/260512-deal-acme-corp-review.md",
                   self.zones_meeting("Advisory", "[acme]"))
        self.write(z / "Advisory/Acme Corp OEM/Threads/A/Acme Corp plan.md", "# a\n")
        self.write(z / "Advisory/BirchAdv/Threads/Entry/Acme Corp plan.md", "# a\n")
        self.write(z / "Work/Northwind/Threads/Pricing/Acme Corp Notes.md", "# w\n")

    def test_a_target_whose_party_name_was_masked_as_a_tag_is_found_again(self):
        self.masked_fixture()
        for message in (
                "links [[<acme> OEM]], a note of acme; acme is walled and this project does not name it",
                "links [[<acme> OEM/<acme> OEM|the hub]], a note; acme is walled",
                "repeats wording from Zones/Advisory/<acme> OEM/Notes/x.md, in project <acme> OEM for <acme>; <acme> is walled",
                "links [x](obsidian://open?vault=Wikis&file=Meetings/wiki/sources/260512-deal-<acme>-review), a meeting",
                "repeats wording from meeting 260512-deal-<acme>-review, a meeting with <acme>; <acme> is walled"):
            self.assertEqual("inside", self.classify_text(message), message)

    def test_a_masked_target_that_matches_two_files_or_the_wrong_zone_stays_other(self):
        self.masked_fixture()
        for message in (
                "links [[<acme> plan]], a note; acme is walled",                       # two files of that name
                "links [[<acme> Notes]], a note; acme is walled",                      # one file, in another walled zone
                "links [[<nobody> OEM]], a note",                                      # a label that names no party
                "repeats wording from Zones/Advisory/<acme> OEM/../../Work/x.md, a note"):
            self.assertEqual("other", self.classify_text(message), message)

    def test_a_wording_check_that_cannot_run_is_said_above_the_groups(self):
        self.wording_fixture()
        rows = [("Zones/Advisory/BirchAdv/Threads/Entry/Budget.md", self.OLD_MEETING % ("emp", "emp"))]
        with mock.patch.object(update.walls_part(), "near_wording", lambda *a: None):
            study, text = update.walls_study(self.root, update.walls_pending(self.root), old_check=self.old_wording(rows))
        self.assertTrue(study["wording_unplaced"])
        said = text.index("could not be run")
        self.assertLess(said, text.index("Inside one zone"))
        self.assertGreater(said, text.index("released by the zone rule"))
        self.assertIn("Budget.md", text[text.index("Other:"):])

    def test_a_check_that_does_not_run_stops_the_step(self):
        broken = self.stub("broken.py", "import sys\nsys.exit(3)\n")
        with self.assertRaises(update.UpdateError):
            self.study(broken)

    def test_the_report_says_what_it_would_do_and_writes_nothing(self):
        before, head = self.context.read_bytes(), self.head(self.root)
        r = self.run_update()
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("The flag each zone would get", r.stdout)
        self.assertIn("installs nothing", r.stdout)
        self.assertEqual(before, self.context.read_bytes())
        self.assertEqual(head, self.head(self.root))

    def test_no_answer_leaves_the_workspace_as_it_was(self):
        before, head = self.context.read_bytes(), self.head(self.root)
        tools = {p.name: p.read_bytes() for p in self.tools.glob("*.py")}
        stamp = (self.root / STAMP).read_bytes()
        r = self.run_update("--apply")                       # no terminal: a headless run never answers
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("Nothing was installed and nothing was written", r.stdout)
        self.assertIn("release.py update --apply --yes", r.stdout)
        self.assertEqual(before, self.context.read_bytes())
        self.assertEqual(head, self.head(self.root))
        self.assertEqual(tools, {p.name: p.read_bytes() for p in self.tools.glob("*.py")})
        self.assertEqual(stamp, (self.root / STAMP).read_bytes())
        self.assertEqual("", self.git(self.root, "status", "--porcelain", "--", "System"))
        self.run_update("--yes")                             # a yes without --apply writes nothing either
        self.assertEqual(before, self.context.read_bytes())

    def test_only_waits_with_the_step(self):
        head = self.head(self.root)
        r = self.run_update("--apply", "--yes", "--only", "System/tools/check.py")
        self.assertIn("without --only", r.stdout)
        self.assertEqual(head, self.head(self.root))

    def test_the_yes_writes_the_tables_and_installs(self):
        r = self.run_update("--apply", "--yes")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        text = self.context.read_text()
        self.assertIn(self.zones.ZONES_AFTER, text)
        self.assertIn(self.zones.PARTIES_AFTER, text)
        self.assertNotIn("New parties", text)
        ctx = update.install.lib().load_context(self.root)
        self.assertFalse(ctx["pending"])
        self.assertEqual(self.zones.FLAGS, ctx["zone_walled"])
        self.assertEqual("", self.git(self.root, "status", "--porcelain", "--", "System/context.md"))
        subjects = self.git(self.root, "log", "--format=%s").splitlines()
        self.assertTrue(any("Walled flag on each zone" in s for s in subjects), subjects)
        self.assertNotIn("migrate_walls.py", [p.name for p in self.tools.glob("*.py")])
        self.assertNotEqual("0000000", json.loads((self.root / STAMP).read_text())["commit"])
        self.assertIn("People rows that repeat a person", r.stdout)       # the lists are proposed, not applied
        self.assertIn("| Dana Whitlock | `emp` |", self.context.read_text())

    def with_prose(self, parties_extra=""):
        text = self.context.read_text()
        text = text.replace("## Zones\n\n", "## Zones\n\n" + update.OLD_PROSE["zones"] + "\n\n", 1)
        text = text.replace("## Parties\n\n", "## Parties\n\n" + "\n\n".join(update.OLD_PROSE["parties"]) + "\n\n" + parties_extra, 1)
        self.context.write_text(text)
        self.commit(self.root, "0.62 prose")

    def test_the_prose_about_party_flags_goes_on_the_yes(self):
        self.with_prose()
        r = self.run_update("--apply", "--yes")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        text = self.context.read_text()
        for phrase in ("may name one party", "New parties", "walled party's material", "Walled says whether a party"):
            self.assertNotIn(phrase, text)
        self.assertIn("Each zone is either **walled** or **open**", text)
        self.assertNotIn("edit it by hand", r.stdout)

    def test_prose_in_the_users_own_words_stays_and_is_named(self):
        self.with_prose("My own note: a walled party's material goes only into work that names that party.\n\n")
        r = self.run_update("--apply", "--yes")
        self.assertIn("walled party's material goes only into work that names that party.", self.context.read_text())
        self.assertIn("The Parties section of System/context.md still describes the party flags in your own words; edit it by hand.", r.stdout)

    def test_a_second_run_changes_nothing(self):
        self.run_update("--apply", "--yes")
        written, head = self.context.read_bytes(), self.head(self.root)
        r = self.run_update("--apply", "--yes")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertNotIn("zone would get", r.stdout)
        self.assertNotIn("People rows", r.stdout)
        self.assertEqual(written, self.context.read_bytes())
        self.assertEqual(head, self.head(self.root))

    def test_a_context_with_changes_not_committed_is_left_alone(self):
        self.context.write_text(self.context.read_text() + "\nMy own line.\n")
        mine, tools = self.context.read_bytes(), (self.tools / "check.py").read_bytes()
        r = self.run_update("--apply", "--yes")
        self.assertIn("not committed", r.stdout)
        self.assertEqual(mine, self.context.read_bytes())
        self.assertEqual(tools, (self.tools / "check.py").read_bytes())

    def test_a_0_59_workspace_is_told_to_take_0_62_first(self):
        text = self.context.read_text().replace("| Walled |", "|").replace("| yes |", "|")
        legacy = ("# Context\n\n## Zones\n\n| Zone | Holds |\n|---|---|\n| Work | Clients |\n\n## Parties\n\n"
                  "| Party | What it is | Zone | Tag | Domains |\n|---|---|---|---|---|\n| Acme | Client | Work | `acme` | |\n\n"
                  "## Walls\n\n| Between | And |\n|---|---|\n| `acme` | `birch` |\n")
        self.context.write_text(legacy)
        self.commit(self.root, "0.59")
        head = self.head(self.root)
        for args in ((), ("--apply", "--yes")):
            r = self.run_update(*args)
            self.assertEqual(1, r.returncode)
            self.assertIn("Update to Garrick 0.62.0 first", r.stderr)
        self.assertEqual(head, self.head(self.root))

    def test_the_tables_keep_other_columns(self):
        text = ("## Zones\n\n| Zone | Holds | Party | New parties | Learned |\n|---|---|---|---|---|\n| **Work** | Jobs | `x` | walled | 2026-01-01, user |\n"
                "\n## Parties\n\n| Party | What it is | Zone | Tag | Walled | Domains | Learned |\n|---|---|---|---|---|---|---|\n"
                "| X | y | Work | `x` | no | | 2026-02-02, user |\n")
        flags = update.zone_flags(text)
        self.assertTrue(flags["Work"][0])                          # its default is walled, its party is open
        out = update.rewrite_tables(text, {"Work": (True, "")})
        self.assertIn("| Zone | Holds | Walled | Learned |", out)
        self.assertIn("| **Work** | Jobs | yes | 2026-01-01, user |", out)
        self.assertIn("| Party | What it is | Zone | Tag | Domains | Learned |", out)
        self.assertIn("| X | y | Work | `x` | | 2026-02-02, user |", out)
        self.assertEqual(out, update.rewrite_tables(out, {"Work": (True, "")}))          # a table in the new shape stays

    def test_the_lists_are_answered_one_by_one(self):
        self.run_update("--apply", "--yes")
        r = self.run_update("--apply", "--clean", "people")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertNotIn("`emp` | Head of procurement", self.context.read_text())
        self.assertIn("| Dana Whitlock | `acme` | Head of procurement |", self.context.read_text())
        self.assertIn("one People row", self.git(self.root, "log", "-1", "--format=%s", "--", "System/context.md"))

    def test_an_allowance_with_no_finding_goes_on_its_yes(self):
        self.run_update("--apply", "--yes")
        ledger = self.root / "System" / "walls-allowed.json"
        ledger.write_text(json.dumps({"version": 1, "allowed": [
            {"path": "Zones/Work/Gone/Notes.md", "id": "0123456789", "blob": "a" * 40, "rule": "link",
             "date": "2026-10-01", "by": "terminal"}]}) + "\n")
        self.commit(self.root, "a stale allowance")
        r = self.run_update("--apply")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("Zones/Work/Gone/Notes.md", ledger.read_text())
        r = self.run_update("--apply", "--clean", "ledger")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertEqual([], json.loads(ledger.read_text())["allowed"])

    def test_a_mixed_page_is_split_per_zone_on_its_yes(self):
        page = self.root / "Wikis/Meetings/wiki/entities/dana-whitlock.md"
        page.write_text("---\ntitle: Dana Whitlock\ntype: entity\nsources:\n"
                        "  - \"[[wiki/sources/260310-acme-kickoff]]\"\n  - \"[[wiki/sources/260312-emp-sync]]\"\n---\n\n"
                        "# Dana Whitlock\n\n## Claims\n\n- Leads the review. [[wiki/sources/260310-acme-kickoff]]\n"
                        "- Joined the sync. [[wiki/sources/260312-emp-sync]]\n")
        self.git(self.root / "Wikis", "add", "-A")
        subprocess.run(["git", "-C", str(self.root / "Wikis"), "commit", "-q", "--no-verify", "-m", "mixed"], capture_output=True)
        self.run_update("--apply", "--yes")
        self.assertTrue(page.exists())                             # proposed, not done
        r = self.run_update("--apply", "--clean", "pages")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertFalse(page.exists(), r.stdout)
        advisory = page.with_name("dana-whitlock-advisory.md").read_text()
        work = page.with_name("dana-whitlock-work.md").read_text()
        self.assertIn("zone: Advisory", advisory)
        self.assertIn("Leads the review", advisory)
        self.assertNotIn("Joined the sync", advisory)
        self.assertNotIn("emp-sync", advisory)
        self.assertIn("zone: Work", work)
        self.assertIn("Joined the sync", work)
        self.assertNotIn("acme-kickoff", work)

    def test_a_page_with_an_unplaced_block_is_left_for_hand_work(self):
        page = self.root / "Wikis/Meetings/wiki/entities/dana-whitlock.md"
        before = page.read_bytes()
        self.run_update("--apply", "--yes")
        r = self.run_update("--apply", "--clean", "pages")
        self.assertIn("split by hand", r.stdout)
        self.assertEqual(before, page.read_bytes())


class TestIgnoreFiles(Case):
    """A .gitignore has no local file beside it: Garrick's lines sit between two
    markers, yours anywhere outside, and an update replaces only the block."""

    ZONE = "Zones/Work/.gitignore"

    def lib(self):
        return update.install.lib()

    def garricks(self, path):
        return self.lib().garrick_ignores(update.zones_of(self.root, self.stamp()))[path]

    def findings(self):
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root),
                            "--json"], capture_output=True, text=True, env=self.env)
        return [(f["path"], f["message"]) for f in json.loads(r.stdout)["findings"] if f["check"] == "updates"]

    def test_the_installer_writes_the_block(self):
        for path in (".gitignore", "Wikis/.gitignore", self.ZONE, "System/templates/zone/.gitignore"):
            text = (self.root / path).read_text()
            self.assertEqual(self.lib().ignore_block(self.garricks(path)), text, path)
            self.assertTrue(text.startswith(self.lib().IGNORE_BEGIN + "\n"))

    def test_a_line_of_yours_outside_the_block_survives_an_update(self):
        mine = "\n# Exports I make by hand.\nexports/\n"
        work = self.root / "Zones" / "Work"
        (self.root / self.ZONE).write_text((self.root / self.ZONE).read_text() + mine)
        self.commit(work, "My ignores")
        self.assertIn(self.ZONE, self.plan()["current"])            # nothing to offer: the block is Garrick's
        self.as_if_older(self.ZONE, self.lib().ignore_block(".DS_Store\n") + mine)
        p = self.plan()
        self.assertEqual([self.ZONE], p["actions"]["replace"])
        self.assertEqual([], p["actions"]["merge"])
        self.apply()
        want = self.lib().ignore_block(self.garricks(self.ZONE)) + mine
        self.assertEqual(want, (self.root / self.ZONE).read_text())
        self.assertFalse((self.root / (self.ZONE + ".new")).exists())
        self.assertEqual("", self.git(work, "status", "--porcelain"))
        self.assertEqual(sha(want), self.stamp()["files"][self.ZONE])
        self.assertNotIn(self.ZONE, [x for k in update.KINDS for x in self.plan()["actions"][k]])

    def test_an_installed_zone_gets_the_proposals_file_ignored_by_an_update(self):
        """S10: .todo-proposals.json must never show as an uncommitted file of an existing zone."""
        work = self.root / "Zones" / "Work"
        self.as_if_older(self.ZONE, self.lib().ignore_block(".DS_Store\n"))
        self.assertNotIn(".todo-proposals.json", (self.root / self.ZONE).read_text())
        self.apply()
        self.assertIn("\n.todo-proposals.json\n", (self.root / self.ZONE).read_text())
        (work / ".todo-proposals.json").write_text("[]\n")
        self.assertEqual("", self.git(work, "status", "--porcelain"))

    def test_a_file_without_markers_gets_the_block_with_nothing_lost(self):
        path = ".gitignore"
        older = ("# Zones and wikis are their own repositories.\nZones/\nWikis/\nSystem/generated/\n"
                 ".DS_Store\n\n\n# Birch & Co exports\n*.xlsx.tmp\nzones/\n.DS_Store \n")
        self.as_if_older(path, older)
        p = self.plan()
        self.assertEqual([path], p["actions"]["replace"])
        self.apply()
        text = (self.root / path).read_text()
        block = self.lib().ignore_block(self.garricks(path))
        self.assertTrue(text.startswith(block))
        own = text[len(block):]
        self.assertEqual("\n# Birch & Co exports\n*.xlsx.tmp\nzones/\n.DS_Store \n", own)
        # Exact copies of Garrick's lines went into the block; one that only looks like one stays yours.
        self.assertEqual(1, text.splitlines().count("Zones/"))
        self.assertEqual(1, text.splitlines().count(".DS_Store"))
        for line in older.splitlines():
            self.assertIn(line, text.splitlines())
        self.assertEqual([], [x for k in update.KINDS for x in self.plan()["actions"][k]])

    def test_a_copy_of_garricks_line_outside_an_existing_block_is_left(self):
        text = (self.root / self.ZONE).read_text() + "Inbox/*\n"
        self.assertEqual(text, self.lib().with_ignore_block(text, self.garricks(self.ZONE)))

    def test_a_lone_marker_is_not_a_block(self):
        lib = self.lib()
        got = lib.with_ignore_block(lib.IGNORE_BEGIN + "\nmine/\n", "Zones/\n")
        self.assertEqual(lib.ignore_block("Zones/\n") + "\nmine/\n", got)

    def test_a_changed_block_is_found_and_the_update_puts_garricks_back(self):
        work = self.root / "Zones" / "Work"
        shipped = (self.root / self.ZONE).read_text()
        changed = shipped.replace("Inbox/*\n", "Inbox/*\nscratch/\n") + "\nexports/\n"
        (self.root / self.ZONE).write_text(changed)
        self.commit(work, "My ignores")
        found = self.findings()
        self.assertEqual([self.ZONE], [path for path, _ in found])
        self.assertIn("between Garrick's markers", found[0][1])
        self.assertEqual([self.ZONE], self.plan()["actions"]["replace"])
        self.apply()
        self.assertEqual(shipped + "\nexports/\n", (self.root / self.ZONE).read_text())
        self.assertEqual([], self.findings())


class ExtrasCase(Case):
    """A workspace with extras copied in, as their pages say. PATH, the app
    folders and the assistants' settings are the test's own, so nothing on
    this machine is read or changed."""

    def setUp(self):
        super().setUp()
        # The page waits for the view model (System/tools/view.py); a stand-in keeps these tests about what they test.
        if not (self.root / "System/tools/view.py").is_file():
            (self.root / "System/tools/view.py").write_text("# view model, stand-in\n")
        for patch in (mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}),
                      mock.patch.object(update, "app_folders", lambda: [self.base / "Applications"]),
                      mock.patch.object(update, "on_mac", lambda: False)):
            patch.start()
            self.addCleanup(patch.stop)

    def install_extra(self, *names):
        """Copy these extras in by hand. The status page a new workspace already
        has (#208) is taken out of the stamp's list, so it too counts as copied in
        by hand, with no record of what Garrick gave it."""
        extra = update.extras_shipped(names)
        for path, (data, mode) in extra.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            os.chmod(target, mode)
        self.commit(self.root, "extras by hand")
        stamp = self.stamp()
        if any(path in stamp["files"] for path in extra):
            stamp["files"] = {k: v for k, v in stamp["files"].items() if k not in extra}
            self.set_stamp(stamp)

    def built_app(self, workspace=None, args=("--no-graph",)):
        app = self.base / "Applications" / "Garrick.app" / "Contents"
        app.mkdir(parents=True)
        import plistlib
        with (app / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": "local.garrick.status", "GarrickWorkspace": str(workspace or self.root),
                           "GarrickStatusArgs": list(args)}, f)


class TestExtras(ExtrasCase):
    def test_a_new_workspace_has_the_status_page_installed(self):
        """#208: the installer puts it in place, so an update
        treats it as one copied in by hand, with nothing to do."""
        p = self.plan()
        self.assertEqual(["status"], p["extras"])
        self.assertEqual({k: [] for k in update.KINDS}, p["actions"])
        self.assertIn("System/status/status.py", p["current"])

    def test_a_workspace_without_extras_has_none_to_update(self):
        shutil.rmtree(self.root / "System" / "status")      # installed without it, or taken out
        self.commit(self.root, "no status page")
        p = self.plan()
        self.assertEqual([], p["extras"])
        self.assertFalse([x for x in p["files"] if x.startswith(("System/status/", "System/jobs/", "System/cmux/"))])

    def test_installed_extras_are_found_and_recorded(self):
        self.install_extra("status", "jobs")
        p = self.plan()
        self.assertEqual(["status", "jobs"], p["extras"])
        self.assertEqual({k: [] for k in update.KINDS}, p["actions"])
        self.assertIn("System/status/status.py", p["current"])
        self.assertIn("Extras updated with the rest: the status page (System/status); the scheduled jobs (System/jobs).",
                      update.report(p))
        update.apply(self.root, p)
        self.assertEqual(sha((self.root / "System/status/status.py").read_bytes()),
                         self.stamp()["files"]["System/status/status.py"])

    def test_an_unchanged_extra_file_is_replaced_and_a_changed_one_gets_a_new(self):
        self.install_extra("status")
        same, mine = "System/status/effort.py", "System/jobs/job.py"
        self.install_extra("jobs")
        new_same, new_mine = (self.root / same).read_bytes(), (self.root / mine).read_bytes()
        self.as_if_older(same, "# an older effort\n")
        self.as_if_older(mine, "# an older job\n", "# an older job\n# my own line\n")
        p = self.plan()
        self.assertEqual([same], p["actions"]["replace"])
        self.assertEqual([mine], p["actions"]["merge"])
        result = self.apply()
        self.assertEqual(new_same, (self.root / same).read_bytes())
        self.assertEqual("# an older job\n# my own line\n", (self.root / mine).read_text())
        self.assertEqual(new_mine, (self.root / (mine + ".new")).read_bytes())
        self.assertEqual("", self.git(self.root, "status", "--porcelain"))
        self.assertTrue(result["stamped"])
        self.assertEqual(sha(new_same), self.stamp()["files"][same])

    def test_a_file_an_installed_extra_lacks_is_added_and_only_is_honoured(self):
        self.install_extra("status")
        (self.root / "System/status/ask.py").unlink()
        self.commit(self.root, "no ask")
        self.as_if_older("System/status/effort.py", "# an older effort\n")
        p = self.plan()
        self.assertEqual(["System/status/ask.py"], p["actions"]["add"])
        result = self.apply(only=["System/status/ask.py"])
        self.assertEqual(["System/status/ask.py"], result["done"]["add"])
        self.assertTrue((self.root / "System/status/ask.py").is_file())
        self.assertEqual("# an older effort\n", (self.root / "System/status/effort.py").read_text())

    def test_desks_skill_alone_counts_as_the_cmux_extra(self):
        skill = self.root / "System/skills/desk/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes((REPO / "extras/cmux/desk/SKILL.md").read_bytes())
        self.commit(self.root, "desk skill")
        p = self.plan()
        self.assertEqual(["status", "cmux"], p["extras"])          # status: a new workspace has it (#208)
        self.assertIn("System/cmux/desk.py", p["actions"]["add"])
        self.assertNotIn("System/cmux/desk/SKILL.md", p["files"])

    def test_a_file_as_an_older_release_shipped_it_is_replaced_without_a_record(self):
        self.install_extra("status")
        path = "System/status/todo_lines.py"
        (self.root / path).write_text("# as 0.15.0 shipped it\n")
        self.commit(self.root, "older by hand")
        with mock.patch.object(update, "known_hashes", lambda zones=(): {path: [sha("# as 0.15.0 shipped it\n")]}):
            self.assertEqual([path], self.plan()["actions"]["replace"])
        self.assertEqual([path], self.plan()["actions"]["merge"])      # unknown bytes: yours

    def test_release_hashes_know_where_an_extra_goes(self):
        self.assertEqual("System/status/app/make-app.sh", update.extra_place("extras/status/app/make-app.sh"))
        self.assertEqual("System/skills/desk/SKILL.md", update.extra_place("extras/cmux/desk/SKILL.md"))
        self.assertEqual("System/cmux/desk.py", update.extra_place("extras/cmux/desk.py"))
        self.assertIsNone(update.extra_place("extras/hooks/zone_guard.py"))
        self.assertIsNone(update.extra_place("extras/fetch/imap_fetch.py"))


class TestWhatExtrasNeedNext(ExtrasCase):
    def older_app(self):
        self.install_extra("status")
        self.as_if_older("System/status/app/make-app.sh", "#!/bin/bash\n# older\n")

    def test_the_app_is_rebuilt_with_the_flags_stored_in_it(self):
        self.older_app()
        self.built_app(args=("--no-graph", "--obsidian", "Acme Vault"))
        with mock.patch.object(update, "on_mac", lambda: True), \
                mock.patch.object(update, "make_app", return_value=(0, "/Applications/Garrick.app")) as make:
            p = self.plan()
            self.assertIn("Rebuild Garrick.app in %s, with the flags it was built with: --no-graph."
                          % (self.base / "Applications"), self.report_of(p))        # less the flags gone in 0.51.0 (#318)
            self.assertFalse(make.called)                       # the report changes nothing
            result = update.apply(self.root, p)
        make.assert_called_once_with(["/bin/bash", str(self.root / "System/status/app/make-app.sh"), "--workspace",
                                      str(self.root), "--dest", str(self.base / "Applications"), "--", "--no-graph"])
        self.assertIn("Rebuilt Garrick.app: /Applications/Garrick.app.", result["then"])

    def one_file_app(self):
        """The app as Garrick before 0.87.0 shipped it: Garrick.swift alone, with no list."""
        self.install_extra("status")
        folder = self.root / "System/status/app"
        names = [n.strip() for n in (folder / "sources.txt").read_text().splitlines() if n.strip()]
        for name in names + ["sources.txt"]:
            if name not in ("Garrick.swift", "GarrickShared.swift"):
                (folder / name).unlink()
        self.as_if_older("System/status/app/Garrick.swift", "// one file, as 0.86.0 shipped it\n")
        self.as_if_older("System/status/app/make-app.sh", "#!/bin/bash\n# older\n")
        return names

    def test_an_update_from_the_app_in_one_file_installs_every_file_the_list_names(self):
        names = self.one_file_app()
        self.built_app()
        with mock.patch.object(update, "on_mac", lambda: True), \
                mock.patch.object(update, "make_app", return_value=(0, "/Applications/Garrick.app")) as make:
            result = self.apply()
        folder = self.root / "System/status/app"
        listed = [n.strip() for n in (folder / "sources.txt").read_text().splitlines() if n.strip()]
        self.assertEqual(names, listed)
        self.assertEqual([], [n for n in listed if not (folder / n).is_file()])     # every file of the list is there
        self.assertIn("System/status/app/AppHead.swift", result["done"]["add"])
        self.assertIn("System/status/app/sources.txt", result["done"]["add"])
        self.assertIn("// The head, drawn by the app", (folder / "AppHead.swift").read_text())
        self.assertEqual(1, make.call_count)                                         # and the app is built from them
        self.assertIn("Rebuilt Garrick.app: /Applications/Garrick.app.", result["then"])

    def test_the_app_is_not_rebuilt_from_some_of_the_files_its_list_names(self):
        self.older_app()
        self.built_app()
        (self.root / "System/status/app/AppHead.swift").unlink()            # an update that stopped halfway
        with mock.patch.object(update, "on_mac", lambda: True), \
                mock.patch.object(update, "make_app", return_value=(0, "/Applications/Garrick.app")) as make:
            result = self.apply()
        self.assertFalse(make.called)                                       # no build from some of the files
        self.assertTrue(any("AppHead.swift is not in System/status/app" in w for w in result["then"]), result["then"])

    def test_a_changed_entry_file_is_kept_beside_the_new_one_and_the_app_is_not_rebuilt(self):
        self.one_file_app()
        self.built_app()
        self.as_if_older("System/status/app/Garrick.swift", "// one file, as 0.86.0 shipped it\n", "// one file, and mine\n")
        with mock.patch.object(update, "on_mac", lambda: True), mock.patch.object(update, "make_app") as make:
            result = self.apply()
        self.assertFalse(make.called)
        self.assertEqual("// one file, and mine\n", (self.root / "System/status/app/Garrick.swift").read_text())
        self.assertTrue((self.root / "System/status/app/Garrick.swift.new").is_file())
        self.assertTrue((self.root / "System/status/app/AppHead.swift").is_file())      # the files of its concerns are installed
        self.assertTrue(any("merge the .new files under System/status first" in w for w in result["then"]), result["then"])

    def test_a_rebuild_reports_only_the_notices_make_app_writes_for_the_user(self):
        """#387: compiler output on stderr stays out of the message; a failed rebuild keeps its last line."""
        stub = Path(self.tmp.name) / "make-app-stub.sh"
        stub.write_text("#!/bin/bash\n"
                        "echo 'main.swift:7:13: warning: value was defined but never used' >&2\n"
                        "echo '  7 |     let folder = 1' >&2\n"
                        "echo '    |         `- note: consider a boolean test' >&2\n"
                        "echo 'make-app: Accessibility was reset for Garrick once; allow it again when macOS asks.' >&2\n"
                        "echo '/Applications/Garrick.app'\n")
        done = update.make_app(["/bin/bash", str(stub)])
        self.assertEqual((0, "/Applications/Garrick.app. Accessibility was reset for Garrick once; "
                             "allow it again when macOS asks"), done)
        stub.write_text("#!/bin/bash\necho 'make-app: the app did not build.' >&2\n"
                        "echo 'main.swift:9:1: error: expected declaration' >&2\nexit 1\n")
        self.assertEqual((1, "main.swift:9:1: error: expected declaration"), update.make_app(["/bin/bash", str(stub)]))

    def report_of(self, p):
        p["then"] = [what for what, _ in update.next_steps(self.root, p)]
        return update.report(p)

    def test_no_rebuild_off_a_mac_for_another_workspace_or_with_the_app_unchanged(self):
        self.older_app()
        self.built_app()
        with mock.patch.object(update, "make_app") as make:
            self.apply()                                        # not a Mac
        self.assertFalse(make.called)
        self.as_if_older("System/status/app/make-app.sh", "#!/bin/bash\n# older again\n")
        shutil.rmtree(self.base / "Applications")
        self.built_app(workspace=self.base / "elsewhere")
        with mock.patch.object(update, "on_mac", lambda: True), mock.patch.object(update, "make_app") as make:
            self.apply()
        self.assertFalse(make.called)
        shutil.rmtree(self.base / "Applications")
        self.built_app()
        self.as_if_older("System/status/effort.py", "# an older effort\n")
        with mock.patch.object(update, "on_mac", lambda: True), mock.patch.object(update, "make_app") as make:
            self.apply()
        self.assertFalse(make.called)

    PAGE = "System/generated/status.html"

    def stale_page(self):
        page = self.root / self.PAGE
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("<p>drawn by the older status.py</p>\n")
        return page

    def no_page_after(self, prepare):
        """0.98.0 (P7k): an update whose status files changed, with what `prepare` set up, and a page an older build left. The
        report and the steps after the files name no page and run no status.py; the page is gone; and the workspace's own
        status.py then runs and writes none. Returns (the report, apply's result)."""
        self.stale_page()
        prepare()
        ran = []
        real_run, real_popen = subprocess.run, subprocess.Popen

        def seen(cmd):
            argv = list(cmd) if isinstance(cmd, (list, tuple)) else [cmd]
            if any(str(c).endswith("status.py") for c in argv[:2]):
                ran.append(argv)                # a run of status.py; git or the check naming the file is not one

        def run(cmd, *a, **kw):
            seen(cmd)
            return real_run(cmd, *a, **kw)

        def popen(cmd, *a, **kw):
            seen(cmd)
            return real_popen(cmd, *a, **kw)
        with mock.patch.object(update, "on_mac", lambda: True), \
                mock.patch.object(update, "make_app", return_value=(0, "/Applications/Garrick.app")), \
                mock.patch.object(subprocess, "run", run), mock.patch.object(subprocess, "Popen", popen):
            p = self.plan()
            report = self.report_of(p)
            result = update.apply(self.root, p)
        self.assertNotIn("Rebuild the status page", report)
        self.assertEqual([], [line for line in result["then"] if "status page" in line.lower()], result["then"])
        self.maxDiff = None
        self.assertEqual([], ran)
        self.assertFalse((self.root / self.PAGE).exists())
        r = real_run([sys.executable, str(self.root / "System/status/status.py"), "--workspace", str(self.root)],
                     capture_output=True, text=True, timeout=300)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertFalse((self.root / self.PAGE).exists())
        return report, result

    def test_an_update_rebuilds_the_app_and_builds_no_page(self):
        def prepare():
            self.older_app()
            self.as_if_older("System/status/status.py", "# an older status page\n")
            self.built_app(args=("--no-graph",))
        _, result = self.no_page_after(prepare)
        self.assertIn("Rebuilt Garrick.app: /Applications/Garrick.app.", result["then"])

    def test_an_update_with_the_app_rebuild_left_for_later_builds_no_page(self):
        def prepare():
            self.install_extra("status")
            self.as_if_older("System/status/app/make-app.sh", "#!/bin/bash\n# older\n", "#!/bin/bash\n# older, and mine\n")
            self.as_if_older("System/status/status.py", "# an older status page\n")
            self.built_app()
        report, result = self.no_page_after(prepare)
        self.assertIn("merge the .new files under System/status first, then rebuild it", report)
        self.assertNotIn("Rebuilt Garrick.app: /Applications/Garrick.app.", result["then"])

    def test_an_update_with_no_app_builds_no_page(self):
        def prepare():
            self.install_extra("status")
            self.as_if_older("System/status/status.py", "# an older status page\n")
        self.no_page_after(prepare)

    def test_the_obsidian_plugin_is_removed_where_it_is_as_garrick_wrote_it(self):
        """#508: the plugin is retired. A copy still as a released Garrick wrote it goes, with its entry in that
        vault's community-plugins.json; one with changes stays and the report names it."""
        self.install_extra("status")
        main, manifest = b"// the plugin Garrick shipped\n", b'{"id": "garrick-status"}\n'
        known = {update.PLUGIN_SOURCE + "main.js": [update.digest(main)], update.PLUGIN_SOURCE + "manifest.json": [update.digest(manifest)]}
        wikis = self.root / "Wikis" / ".obsidian" / "plugins" / "garrick-status"
        wikis.mkdir(parents=True)
        (wikis / "main.js").write_bytes(main)
        (wikis / "manifest.json").write_bytes(manifest)
        (wikis / "data.json").write_text("{}")                       # what Obsidian itself keeps there goes with it
        listing = self.root / "Wikis" / ".obsidian" / "community-plugins.json"
        listing.write_text(json.dumps(["dataview", "garrick-status"]))
        self.commit(self.root / "Wikis", "plugin")
        top = self.root / ".obsidian" / "plugins" / "garrick-status"
        top.mkdir(parents=True)
        (top / "main.js").write_text("// my own plugin\n")
        (top / "manifest.json").write_bytes(manifest)
        (top.parent.parent / "community-plugins.json").write_text(json.dumps(["garrick-status"]))
        with mock.patch.object(update, "known_hashes", return_value=known):
            report = self.report_of(self.plan())
            self.assertIn("Remove the Obsidian plugin in Wikis, which is as Garrick wrote it", report)
            self.assertIn("The Obsidian plugin in the workspace's top has changes of yours, so it is left as it is", report)
            self.assertTrue(wikis.is_dir())                            # the report changes nothing
            result = self.apply()
        self.assertFalse(wikis.exists())
        self.assertEqual(["dataview"], json.loads(listing.read_text()))
        self.assertEqual("// my own plugin\n", (top / "main.js").read_text())          # a plugin with changes stays
        self.assertEqual(["garrick-status"], json.loads((top.parent.parent / "community-plugins.json").read_text()))
        self.assertEqual("", self.git(self.root / "Wikis", "status", "--porcelain"))
        self.assertEqual("Garrick: remove the Obsidian plugin", self.git(self.root / "Wikis", "log", "-1", "--format=%s"))
        self.assertIn("Removed the Obsidian plugin in %s." % wikis, result["then"])
        self.assertFalse(any("switch Garrick off and on" in line for line in result["then"]))

    def test_an_obsidian_plugin_with_a_file_of_the_users_stays(self):
        self.install_extra("status")
        main = b"// the plugin Garrick shipped\n"
        known = {update.PLUGIN_SOURCE + "main.js": [update.digest(main)], update.PLUGIN_SOURCE + "manifest.json": [update.digest(b"{}")]}
        folder = self.root / ".obsidian" / "plugins" / "garrick-status"
        folder.mkdir(parents=True)
        (folder / "main.js").write_bytes(main)
        (folder / "manifest.json").write_bytes(b"{}")
        (folder / "notes.md").write_text("mine\n")
        with mock.patch.object(update, "known_hashes", return_value=known):
            report = self.report_of(self.plan())
            self.apply()
        self.assertIn("has changes of yours, so it is left as it is", report)
        self.assertTrue((folder / "notes.md").is_file() and (folder / "main.js").is_file())

    def test_the_home_setting_goes_and_the_update_says_so_in_one_line(self):
        """#503: the Garrick App has one home. The update takes "home" out of the settings file, keeps every other key, and names
        the projects whose Files/ folder it leaves where it is."""
        settings = self.root / "System" / "garrick-settings.json"
        settings.write_text(json.dumps({"home": "simple", "launchers": {"note": True}}))
        files = self.root / "Zones" / "Work" / "Acme" / "Files"
        files.mkdir(parents=True)
        (files / "price sheet.xlsx").write_text("mine")
        (self.root / "Zones" / "Work" / "Birch" / "Files").mkdir(parents=True)      # empty: nothing to name
        report = self.report_of(self.plan())
        self.assertIn('Remove "home" from System/garrick-settings.json: the Garrick App opens on the full page only', report)
        self.assertIn("stay where they are, in Work/Acme;", report)
        self.assertNotIn("Work/Birch", report)
        self.assertEqual({"home": "simple", "launchers": {"note": True}}, json.loads(settings.read_text()))     # the report changes nothing
        result = self.apply()
        self.assertEqual({"launchers": {"note": True}}, json.loads(settings.read_text()))
        self.assertIn('Removed "home" from System/garrick-settings.json: the Garrick App opens on the full page only.', result["then"])
        self.assertEqual("mine", (files / "price sheet.xlsx").read_text())             # what the user put there is where it was
        self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if '"home"' in w])     # done: nothing left

    def test_no_home_key_means_no_step(self):
        (self.root / "System" / "garrick-settings.json").write_text(json.dumps({"launchers": {"note": True}}))
        self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if "home" in w])

    def ask_flags(self, flags):
        (self.root / "System" / "garrick-flags.json").write_text(json.dumps(flags))

    def test_ask_false_in_the_flags_becomes_the_switch_off(self):
        """#528: Ask is released. A leftover "ask": false is read once and written as the Settings switch, off; the flags
        file is not rewritten and nothing else in it is read."""
        settings = self.root / "System" / "garrick-settings.json"
        settings.write_text(json.dumps({"launchers": {"note": True}}))
        self.ask_flags({"ask": False, "effort": True})
        before = (self.root / "System" / "garrick-flags.json").read_text()
        report = self.report_of(self.plan())
        self.assertIn('Switch Ask off in System/garrick-settings.json', report)
        self.assertEqual({"launchers": {"note": True}}, json.loads(settings.read_text()))     # the report changes nothing
        result = self.apply()
        self.assertEqual({"launchers": {"note": True}, "ask": False}, json.loads(settings.read_text()))
        self.assertTrue(any("Ask is off" in line for line in result["then"]))
        self.assertEqual(before, (self.root / "System" / "garrick-flags.json").read_text())
        self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if "Ask" in w])     # done: once

    def test_ask_false_carried_file_is_written_as_the_page_writes_it(self):
        """The carried file has the page's formatting, so a later save from the page shows no reformatting diff."""
        settings = self.root / "System" / "garrick-settings.json"
        settings.write_text(json.dumps({"launchers": {"note": True}}))
        self.ask_flags({"ask": False})
        self.apply()
        carried = settings.read_text()
        lib = update.install.lib()
        lib.save_preferences(self.root, {"launchers": {"note": True}})
        self.assertEqual(carried, settings.read_text())

    def test_ask_false_with_no_settings_file_still_switches_it_off(self):
        settings = self.root / "System" / "garrick-settings.json"
        if settings.exists():
            settings.unlink()
        self.ask_flags({"ask": False})
        self.apply()
        self.assertEqual({"ask": False}, json.loads(settings.read_text()))

    def test_ask_true_or_no_line_leaves_the_switch_on(self):
        settings = self.root / "System" / "garrick-settings.json"
        for flags in ({"ask": True}, {"effort": True}, {}, {"ask": "false"}):
            settings.write_text(json.dumps({"home": "full"}))
            self.ask_flags(flags)
            self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if "Ask" in w], flags)
            self.apply()
            self.assertNotIn("ask", json.loads(settings.read_text()), flags)
        (self.root / "System" / "garrick-flags.json").unlink()                      # no flags file at all
        self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if "Ask" in w])

    def test_a_switch_the_user_already_set_is_not_overwritten(self):
        settings = self.root / "System" / "garrick-settings.json"
        settings.write_text(json.dumps({"ask": True}))
        self.ask_flags({"ask": False})
        self.assertFalse([w for w, _ in update.next_steps(self.root, self.plan()) if "Ask" in w])
        self.apply()
        self.assertEqual({"ask": True}, json.loads(settings.read_text()))

    def test_a_desk_link_to_another_copy_is_pointed_at_the_workspaces(self):
        self.install_extra("cmux")
        old = self.base / "old-garrick" / "extras" / "cmux" / "desk.py"
        old.parent.mkdir(parents=True)
        old.write_text("# an older desk\n")
        bin_ = self.base / "home" / ".local" / "bin"
        bin_.mkdir(parents=True)
        (bin_ / "desk").symlink_to(old)
        self.assertIn("Point the desk command, %s, at the workspace's System/cmux/desk.py, in place of %s."
                      % (bin_ / "desk", old), self.report_of(self.plan()))
        self.apply()
        self.assertEqual(self.root / "System/cmux/desk.py", Path(os.readlink(str(bin_ / "desk"))))
        self.assertEqual([], [w for w, _ in update.next_steps(self.root, self.plan())])     # done: nothing left

    def desk_settings(self, data):
        (self.root / "System").mkdir(exist_ok=True)
        (self.root / "System" / "desk.json").write_text(json.dumps(data))

    def test_before_quit_commands_move_into_the_nightly_local_file(self):
        self.install_extra("jobs")
        self.desk_settings({"agent": "codex", "before_quit": ["git -C 'Zones/Work' status", ["python3", "backup.py", "--all"]]})
        report = self.report_of(self.plan())
        self.assertIn("Move before_quit in System/desk.json into System/jobs/nightly.local", report)
        result = self.apply()
        local = self.root / "System" / "jobs" / "nightly.local"
        self.assertTrue(os.access(str(local), os.X_OK))
        self.assertEqual(local.read_text().splitlines()[-2:], ["git -C 'Zones/Work' status", "python3 backup.py --all"])
        self.assertEqual({"agent": "codex"}, json.loads((self.root / "System" / "desk.json").read_text()))
        self.assertTrue(any("Moved the before_quit commands" in line for line in result["then"]))
        self.assertEqual([], [w for w, _ in update.next_steps(self.root, self.plan()) if "before_quit" in w])

    def test_before_quit_with_a_nightly_local_of_its_own_only_warns(self):
        self.install_extra("jobs")
        local = self.root / "System" / "jobs" / "nightly.local"
        local.write_text("#!/bin/sh\necho mine\n")
        self.desk_settings({"before_quit": ["backup.sh"]})
        self.apply()
        self.assertEqual("#!/bin/sh\necho mine\n", local.read_text())
        self.assertIn("before_quit", (self.root / "System" / "desk.json").read_text())
        self.assertTrue([w for w, fn in update.next_steps(self.root, self.plan()) if "backup.sh" in w and fn is None])

    def test_before_quit_without_the_jobs_extra_only_warns(self):
        self.desk_settings({"before_quit": ["backup.sh"]})
        steps = update.next_steps(self.root, self.plan())
        self.assertTrue([w for w, fn in steps if "jobs extra is not installed" in w and fn is None])
        self.assertFalse((self.root / "System" / "jobs" / "nightly.local").exists())

    def test_a_zone_guard_run_from_an_older_copy_is_named(self):
        guard = self.base / "kept" / "zone_guard.py"
        guard.parent.mkdir(parents=True)
        guard.write_text("# an older guard\n")
        settings = self.base / "home" / ".claude" / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [
            {"type": "command", "command": "python3 %s" % guard}]}]}}))
        self.assertIn("The zone guard runs from %s, which differs from this Garrick's" % guard,
                      self.report_of(self.plan()))
        guard.write_bytes((REPO / "extras/hooks/zone_guard.py").read_bytes())
        self.assertNotIn("zone guard", self.report_of(self.plan()))

    def test_a_read_guard_run_from_an_older_copy_is_named(self):
        guard = self.base / "kept" / "read_guard.py"
        guard.parent.mkdir(parents=True)
        guard.write_text("# an older guard\n")
        settings = self.base / "home" / ".claude" / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [
            {"type": "command", "command": "python3 %s" % guard}]}]}}))
        self.assertIn("The read guard runs from %s, which differs from this Garrick's" % guard,
                      self.report_of(self.plan()))
        guard.write_bytes((REPO / "extras/hooks/read_guard.py").read_bytes())
        self.assertNotIn("read guard", self.report_of(self.plan()))


class TestBandKeptOutside(ExtrasCase):
    """The Garrick band runs from a Garrick kept outside the workspace. Two fake
    releases, built here as ZIP archives, stand for the downloads; the settings,
    the home and the network are the test's own."""

    OLD, NEW = ("0.60.0", "aaaa111"), ("0.63.1", "bbbb222")

    def release_tree(self, folder, release, commit, band="the band"):
        for name, text in (("install.py", "# installer\n"), ("update.py", "# updater\n"),
                           ("VERSION", "# Which Garrick\ncommit: %s\ndate: 2026-11-01\n" % commit),
                           ("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n## [%s] - 2026-11-01\n\n- A change.\n" % release),
                           ("extras/mods/garrick-band/hooks/register.tsx",
                            "// %s\n" % band if getattr(self, "same_band", False) else "// %s %s\n" % (band, release))):
            f = Path(folder) / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return Path(folder)

    def archive(self, release, commit):
        import io
        import zipfile
        src = self.release_tree(self.base / ("zip-" + release) / "garrick", release, commit)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    z.write(f, "garrick/" + str(f.relative_to(src)))
        return out.getvalue()

    def setUp(self):
        super().setUp()
        self.ours = self.release_tree(self.base / "ours", *self.NEW)        # the Garrick that is updating
        (self.ours / "VERSION").write_text("commit: %s\n" % self.NEW[1])
        self.kept = self.release_tree(self.base / "kept" / "garrick-release", *self.OLD)
        (self.base / "home" / ".claude").mkdir(parents=True, exist_ok=True)
        self.point(self.kept)
        update.install.lib()
        import release
        self.release = release
        self.fetched = []

        def fetch(url, root, timeout, accept="", limit=0, say=None):
            self.fetched.append(url)
            tag = url.rsplit("/", 1)[1][:-len(".zip")]
            return self.archive(*{"v" + self.OLD[0]: self.OLD, "v" + self.NEW[0]: self.NEW}[tag])
        patch = mock.patch.object(release, "fetch", fetch)
        patch.start()
        self.addCleanup(patch.stop)

    def point(self, top):
        (self.base / "home" / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(top / "extras" / "mods" / "garrick-band")}}))

    def band_steps(self):
        p = self.plan()                                     # of the real Garrick; only the band's check sees `ours`
        with mock.patch.object(update, "REPO", self.ours):
            return [(w, fn) for w, fn in update.next_steps(self.root, p) if "band" in w]

    def test_an_unmodified_download_is_refreshed_and_the_old_copy_kept_beside_it(self):
        ((what, fn),) = self.band_steps()
        self.assertIn("Refresh the Garrick band kept at %s, a download of Garrick 0.60.0" % self.kept, what)
        self.assertEqual([], self.fetched)                                  # offering it asks nobody
        said = fn()
        self.assertIn("is now Garrick 0.63.1", said)
        aside = self.kept.with_name("garrick-release-aaaa111")
        self.assertIn("// the band 0.60.0", (aside / "extras/mods/garrick-band/hooks/register.tsx").read_text())
        self.assertIn("// the band 0.63.1", (self.kept / "extras/mods/garrick-band/hooks/register.tsx").read_text())
        self.assertEqual(["v0.60.0", "v0.63.1"], [u.rsplit("/", 1)[1][:-4] for u in self.fetched])
        self.assertEqual([], self.band_steps())                              # the settings' path is current now

    def same_band_releases(self):
        """Two releases whose band files are the same, as 0.63.1 and 0.64.0 were."""
        self.same_band = True
        self.release_tree(self.ours, *self.NEW)
        (self.ours / "VERSION").write_text("commit: %s\n" % self.NEW[1])
        self.release_tree(self.kept, *self.OLD)

    def test_an_update_between_releases_with_the_same_band_files_refreshes_the_download_too(self):
        """#515: the band warns from the commit in its download's VERSION, so the update refreshes the download
        whenever that commit is not the release's, even with every band file the same."""
        self.same_band_releases()
        ((what, fn),) = self.band_steps()
        self.assertIn("Refresh the Garrick band kept at %s, a download of Garrick 0.60.0" % self.kept, what)
        self.assertIn("is now Garrick 0.63.1", fn())
        self.assertIn("commit: %s" % self.NEW[1], (self.kept / "VERSION").read_text())     # what the band reads
        self.assertEqual([], self.band_steps())                                         # no stale warning is left

    def test_a_download_of_the_same_release_is_left_alone(self):
        self.same_band_releases()
        self.release_tree(self.kept, self.NEW[0], "bbbb222")
        self.assertEqual([], self.band_steps())

    def test_a_copy_with_changes_of_its_own_is_left_as_it_is_with_the_command(self):
        (self.kept / "extras/mods/garrick-band/hooks/register.tsx").write_text("// mine\n")
        ((what, fn),) = self.band_steps()
        said = fn()
        self.assertIn("was left as it is: its files differ from Garrick 0.60.0", said)
        self.assertIn("git -C %s pull" % self.kept, said)
        self.assertEqual("// mine\n", (self.kept / "extras/mods/garrick-band/hooks/register.tsx").read_text())
        self.assertEqual([self.kept.name], [p.name for p in self.kept.parent.iterdir()])

    def test_a_clone_gets_the_line_with_the_command_and_no_step_with_a_function(self):
        (self.kept / ".git").mkdir()
        ((what, fn),) = self.band_steps()
        self.assertIsNone(fn)
        self.assertIn("runs from %s" % (self.kept / "extras/mods/garrick-band"), what)
        self.assertIn("git -C %s pull" % self.kept, what)

    def test_a_copy_with_no_commit_in_its_version_is_a_clone_too(self):
        (self.kept / "VERSION").write_text("commit: $Format:%h$\n")
        ((what, fn),) = self.band_steps()
        self.assertIsNone(fn)

    def test_a_garrick_that_is_not_a_release_offers_no_download(self):
        (self.ours / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n- Waiting.\n\n## [0.63.1] - 2026-11-01\n")
        ((what, fn),) = self.band_steps()
        self.assertIsNone(fn)

    def test_a_relative_entry_is_never_taken_for_a_folder_to_replace(self):
        (self.base / "home" / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": "extras/mods/garrick-band"}}))
        here = os.getcwd()
        os.chdir(str(self.kept))
        self.addCleanup(os.chdir, here)
        self.assertIsNone(update.band_refresh("extras/mods/garrick-band", self.root))
        self.assertEqual([], [fn for w, fn in self.band_steps() if fn])         # no crash, no step with a function

    def test_a_folder_that_holds_the_workspace_or_is_the_running_garrick_is_not_moved(self):
        band = self.base / "extras" / "mods" / "garrick-band"
        self.release_tree(self.base, *self.OLD)                                # the workspace's own folder is inside it
        self.assertTrue(self.root.is_relative_to(self.base))
        with mock.patch.object(update, "REPO", self.ours):
            self.assertIsNone(update.band_refresh(str(band), self.root))
            self.assertIsNone(update.band_refresh(str(self.ours / "extras/mods/garrick-band"), self.root))
            inner = self.release_tree(self.root / "Garrick copy", *self.OLD)   # one inside the workspace
            self.assertIsNone(update.band_refresh(str(inner / "extras/mods/garrick-band"), self.root))
            self.assertIsNotNone(update.band_refresh(str(self.kept / "extras/mods/garrick-band"), self.root))

    HASHES = {"releases": ["v0.59.0", "v0.60.0"], "paths": {"System/rules.md": ["h1", "h2"]}, "zone": {"Todo.md": ["# Todo"]}}

    def main_after_the_tag(self, **changed):
        """The copy as main was just after its tag (#898): the same files, but release-hashes.json, which that commit rewrites."""
        def tree(top, *of):
            made = type(self).release_tree(self, top, *of)
            then = {"releases": ["v0.59.0"], "paths": {"System/rules.md": ["h1"]}, "zone": {"Todo.md": ["# Todo"]}} if of == self.OLD else \
                dict(self.HASHES, releases=self.HASHES["releases"] + ["v0.63.0"], paths={"System/rules.md": ["h1", "h2", "h3"], "new.md": ["h4"]})
            (made / "release-hashes.json").write_text(json.dumps(then))
            return made
        self.release_tree = tree
        (self.kept / "release-hashes.json").write_text(json.dumps(dict(self.HASHES, **changed)))

    def test_a_copy_of_main_from_just_after_its_tag_is_refreshed(self):
        """#898: the commit after each tag rewrites release-hashes.json and nothing else, so a copy of main taken there was held for one the person had
        changed, and the band's warning stayed after every update."""
        self.main_after_the_tag()
        ((what, fn),) = self.band_steps()
        self.assertIn("is now Garrick 0.63.1", fn())
        self.assertTrue(self.kept.with_name("garrick-release-aaaa111").is_dir())

    def test_a_release_hashes_file_garrick_did_not_write_is_a_change(self):
        for changed in ({"releases": ["v0.59.0"]}, {"releases": ["v0.1.0-mine", "v0.60.0"]}, {"paths": {"System/rules.md": ["mine"]}}, {"mine": 1}):
            with self.subTest(changed=changed):
                self.main_after_the_tag(**changed)
                ((what, fn),) = self.band_steps()
                self.assertIn("was left as it is: its files differ from Garrick 0.60.0", fn())
                self.assertEqual([self.kept.name], [p.name for p in self.kept.parent.iterdir()])
                del self.release_tree

    def test_an_older_copy_with_the_same_band_files_is_named_when_this_garrick_is_a_clone(self):
        """#898: the warning goes by the commit. A clone offers no download, and with the band's files the same the report said nothing while the warning stayed."""
        self.same_band_releases()
        (self.kept / "VERSION").write_text("commit: aaaa111\ndate: 2026-10-01\n")
        (self.ours / "VERSION").write_text("commit: $Format:%h$\n")
        for mine, named in (({"commit": "bbbb222", "date": "2026-11-01"}, True), ({"commit": "aaaa1112", "date": "2026-10-01"}, False),
                            ({"commit": "bbbb222", "date": "2026-09-01"}, False), ({"commit": "unknown", "date": ""}, False)):
            with self.subTest(mine=mine), mock.patch.object(update.install, "source_version", return_value=mine):
                steps = self.band_steps()
                self.assertEqual(named, len(steps) == 1, steps)
                if named:
                    self.assertIsNone(steps[0][1])
                    self.assertIn("runs from %s" % (self.kept / "extras/mods/garrick-band"), steps[0][0])

    def test_a_version_file_with_a_longer_commit_is_not_a_change(self):
        (self.kept / "VERSION").write_text("commit: aaaa1112\ndate: 2026-11-01\n")
        ((what, fn),) = self.band_steps()
        self.assertIn("is now Garrick 0.63.1", fn())
        self.assertTrue(self.kept.with_name("garrick-release-aaaa1112").is_dir())

    def test_any_download_error_is_a_message_and_a_failed_put_back_says_where_the_copy_is(self):
        import http.client
        ((what, fn),) = self.band_steps()

        def cut(*a, **k):
            raise http.client.IncompleteRead(b"x")
        with mock.patch.object(self.release, "fetch", cut):
            self.assertIn("was not refreshed", fn())
        self.assertEqual([self.kept.name], [p.name for p in self.kept.parent.iterdir()])
        real = os.rename
        aside = self.kept.with_name("garrick-release-aaaa111")

        def rename(a, b):
            if Path(b) == self.kept and Path(a) == aside:
                raise OSError("busy")
            return real(a, b)
        with mock.patch.object(update.shutil, "move", side_effect=OSError("disk full")), \
                mock.patch.object(update.os, "rename", rename):
            said = fn()
        self.assertIn("could not be put back: it is now at %s" % aside, said)
        self.assertTrue(aside.is_dir())

    def test_nothing_is_moved_when_the_download_fails_or_the_aside_name_is_taken(self):
        def refuse(*a, **k):
            raise OSError("no network")
        with mock.patch.object(self.release, "fetch", refuse):
            ((what, fn),) = self.band_steps()
            self.assertIn("was not refreshed: no network", fn())
        self.assertEqual([self.kept.name], [p.name for p in self.kept.parent.iterdir()])
        self.kept.with_name("garrick-release-aaaa111").mkdir()
        self.assertIn("already exists", fn())
        self.assertEqual([], self.fetched)


class TestJobsRenamed(ExtrasCase):
    """#275, #276: a workspace still running Garrick's jobs under their old
    names, from a fake LaunchAgents folder and a fake jobs folder. The update
    names each plist and gives the commands; it runs none and writes nothing
    there."""

    def setUp(self):
        super().setUp()
        self.install_extra("status", "jobs")
        self.home = self.base / "home"
        self.agents = self.home / "Library" / "LaunchAgents"
        self.agents.mkdir(parents=True)
        self.logs = self.home / "Library" / "Logs" / "garrick-jobs"
        # The jobs folder of the shell running the suite is never the one a launchd job writes to:
        # GARRICK_JOBS_DIR points at a trap, which the tests fill to show it is not read.
        self.trap = self.base / "shell-jobs"
        self.trap.mkdir()
        for patch in (mock.patch.object(update, "on_mac", lambda: True),
                      mock.patch.object(update, "launch_agents", lambda: self.agents),
                      mock.patch.dict(os.environ, {"GARRICK_JOBS_DIR": str(self.trap), "HOME": str(self.home)})):
            patch.start()
            self.addCleanup(patch.stop)
        self.old_plists()

    def filled(self, value):
        """A shipped plist's value as the user's copy has it: <you> filled in."""
        if isinstance(value, str):
            return value.replace("/Users/<you>/Garrick", str(self.root)).replace("/Users/<you>", str(self.home))
        if isinstance(value, list):
            return [self.filled(v) for v in value]
        if isinstance(value, dict):
            return {k: self.filled(v) for k, v in value.items()}
        return value

    def old_plists(self):
        """The plists Garrick shipped before 0.49.0, loaded: each new one taken
        back to its old name, as the user copied it in, and the evening build."""
        import plistlib
        back = {new: old for old, new in update.job_names()[0].items()}
        for path in sorted((REPO / "extras" / "jobs" / "launchd").glob("*.plist")):
            data = self.filled(plistlib.loads(path.read_bytes()))
            new = data["Label"][len("garrick."):]
            if new not in back:                      # a job that never ran under another name, the notes job (#572)
                continue
            old = back[new]
            args = data["ProgramArguments"]
            args[args.index(new)] = old
            if new == "gr-nightly":
                del args[args.index("--timeout"):args.index("--timeout") + 2]
                args[args.index(str(self.root / "System/jobs/nightly.py"))] = str(self.root / "System/jobs/nurture_sweep.py")
            data.update(Label="garrick." + old, StandardOutPath=str(self.logs / (old + ".launchd.log")),
                        StandardErrorPath=str(self.logs / (old + ".launchd.log")))
            if old == "backup":
                del data["EnvironmentVariables"]["GARRICK_ABOUT"]          # a copy from before #273
            with (self.agents / ("garrick.%s.plist" % old)).open("wb") as f:
                plistlib.dump(data, f)
        status = {"Label": "garrick.status", "ProgramArguments": [
            "/usr/bin/python3", str(self.root / "System/jobs/job.py"), "status", "--cwd", str(self.root), "--",
            "/usr/bin/python3", str(self.root / "System/status/status.py"), "--workspace", str(self.root), "--same-flags"],
            "StartCalendarInterval": {"Hour": 23, "Minute": 30}}
        mine = {"Label": "com.acme.backup", "ProgramArguments": [            # yours, under an old name: not Garrick's
            "/usr/bin/python3", str(self.root / "System/jobs/job.py"), "backup", "--", "/bin/sh", "/opt/acme/sync.sh"]}
        elsewhere = {"Label": "garrick.todo-sweep.other", "ProgramArguments": [   # another workspace's
            "/usr/bin/python3", str(self.base / "other/System/jobs/job.py"), "todo-sweep", "--", "/usr/bin/python3",
            str(self.base / "other/System/jobs/todo_sweep.py")]}
        for name, data in (("garrick.status", status), ("com.acme.backup", mine), ("other.todo-sweep", elsewhere)):
            with (self.agents / (name + ".plist")).open("wb") as f:
                plistlib.dump(data, f)
        self.before = {p.name: p.read_bytes() for p in self.agents.iterdir()}

    def test_the_update_names_each_old_plist_and_gives_the_commands(self):
        import plistlib
        p = self.plan()
        names = [(Path(r["plist"]).name, r["job"], r["new"], r["state"]) for r in p["renames"]]
        self.assertEqual([("garrick.backup.plist", "backup", "gr-backup", "old"),
                          ("garrick.nurture.plist", "nurture", "gr-nightly", "old"),
                          ("garrick.reading-sweep.plist", "reading-sweep", "gr-reading-sweep", "old"),
                          ("garrick.status.plist", "status", "gr-nightly", "retire"),
                          ("garrick.todo-sweep.plist", "todo-sweep", "gr-todo-sweep", "old"),
                          ("garrick.whats-open.plist", "whats-open", "gr-whats-open", "old")], names)
        report = update.report(p)
        self.assertEqual(1, report.count("Garrick's scheduled jobs have new names"))     # one message
        self.assertIn("6 plists in %s still need the change. Each keeps working as it is until you make it: this "
                      "update changes nothing in that folder and runs none of these commands." % self.agents, report)
        old = plistlib.loads((self.agents / "garrick.backup.plist").read_bytes())
        args = [str(self.root / "System/jobs/job.py" if a.endswith("job.py") else a) for a in old["ProgramArguments"]]
        args[2] = "gr-backup"
        env = dict(old["EnvironmentVariables"], GARRICK_ABOUT="Commits and pushes every repository, holding back what "
                   "the wall check refuses.", GARRICK_RENAMED_FROM="backup")
        target = "~/Library/LaunchAgents/garrick.gr-backup.plist"
        backup = next(r for r in p["renames"] if r["job"] == "backup")["commands"]
        self.assertEqual([
            "launchctl bootout gui/$(id -u)/garrick.backup",
            "mv -n ~/Library/LaunchAgents/garrick.backup.plist %s" % target,
            "plutil -replace Label -string garrick.gr-backup %s" % target,
            "plutil -replace ProgramArguments -json %s %s" % (update.shlex.quote(json.dumps(args)), target),
            "plutil -replace StandardOutPath -string ~/Library/Logs/garrick-jobs/gr-backup.launchd.log %s" % target,
            "plutil -replace StandardErrorPath -string ~/Library/Logs/garrick-jobs/gr-backup.launchd.log %s" % target,
            "plutil -replace EnvironmentVariables -json %s %s" % (update.shlex.quote(json.dumps(env)), target),
            "launchctl bootstrap gui/$(id -u) %s" % target], backup)
        self.assertIn("    " + backup[-1], report)
        nurture = next(r for r in p["renames"] if r["job"] == "nurture")["commands"]
        program = json.loads(update.shlex.split(next(c for c in nurture if " ProgramArguments " in c))[4])
        self.assertEqual(["gr-nightly", "--timeout", "3600", "--cwd"], program[2:6])
        self.assertEqual(str(self.root / "System/jobs/nightly.py"), program[program.index("--") + 2])
        self.assertEqual(["launchctl bootout gui/$(id -u)/garrick.status",
                          "mv -n ~/Library/LaunchAgents/garrick.status.plist ~/Library/LaunchAgents/garrick.status.plist.retired"],
                         next(r for r in p["renames"] if r["job"] == "status")["commands"])
        self.assertIn("set it aside as garrick.status.plist.retired, which launchd does not load. You may delete that "
                      "file afterwards", report)
        self.assertNotIn(".Trash", report)
        self.assertIn("The nightly job now also records effort for the Effort view and rebuilds the status page", report)
        self.assertNotIn("com.acme", report)
        self.assertNotIn("other.todo-sweep", report)
        update.apply(self.root, p)
        self.assertEqual(self.before, {p.name: p.read_bytes() for p in self.agents.iterdir()})   # nothing written there
        self.assertIn("garrick.whats-open.plist runs whats-open, which is now gr-whats-open:",
                      update.say_applied(p, update.apply(self.root, self.plan())))

    def test_a_timeout_on_the_old_nurture_plist_becomes_the_hour(self):
        import plistlib
        path = self.agents / "garrick.nurture.plist"
        data = plistlib.loads(path.read_bytes())
        data["ProgramArguments"][3:3] = ["--timeout", "1500"]
        path.write_bytes(plistlib.dumps(data))
        nurture = next(r for r in self.plan()["renames"] if r["job"] == "nurture")["commands"]
        program = json.loads(update.shlex.split(next(c for c in nurture if " ProgramArguments " in c))[4])
        self.assertEqual(["gr-nightly", "--timeout", "3600", "--cwd"], program[2:6])
        self.assertNotIn("1500", program)

    def test_a_plist_part_way_through_its_rename_gets_the_rest(self):
        """The label and the job's name changed, the script, the move and the
        load not done: still reported, with what is left."""
        import plistlib
        path = self.agents / "garrick.nurture.plist"
        data = plistlib.loads(path.read_bytes())
        data["Label"] = "garrick.gr-nightly"
        data["ProgramArguments"][2] = "gr-nightly"
        path.write_bytes(plistlib.dumps(data))
        got = next(r for r in self.plan()["renames"] if r["new"] == "gr-nightly" and not r["retired"])
        self.assertEqual("part", got["state"])
        cmds = got["commands"]
        self.assertEqual(["launchctl bootout gui/$(id -u)/garrick.gr-nightly", "launchctl bootout gui/$(id -u)/garrick.nurture",
                          "mv -n ~/Library/LaunchAgents/garrick.nurture.plist ~/Library/LaunchAgents/garrick.gr-nightly.plist"],
                         cmds[:3])
        self.assertFalse([c for c in cmds if c.startswith("plutil -replace Label")])          # done already
        self.assertTrue([c for c in cmds if "nightly.py" in c])
        self.assertEqual("launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/garrick.gr-nightly.plist", cmds[-1])
        self.assertIn("garrick.nurture.plist is part way through its rename from nurture to gr-nightly.",
                      update.report(self.plan()))

    def test_a_new_plist_already_there_leaves_only_the_old_one_to_put_away(self):
        """The user copied the shipped gr-backup plist in: the old one is set
        aside, and the copy learns the old name, its other keys kept, so the
        old row does not stay for good."""
        import plistlib
        shipped = self.filled(plistlib.loads((REPO / "extras/jobs/launchd/garrick.gr-backup.plist").read_bytes()))
        (self.agents / "garrick.gr-backup.plist").write_bytes(plistlib.dumps(shipped))
        got = next(r for r in self.plan()["renames"] if r["job"] == "backup")
        self.assertEqual("duplicate", got["state"])
        env = dict(shipped["EnvironmentVariables"], GARRICK_RENAMED_FROM="backup")
        self.assertEqual(["launchctl bootout gui/$(id -u)/garrick.backup",
                          "mv -n ~/Library/LaunchAgents/garrick.backup.plist ~/Library/LaunchAgents/garrick.backup.plist.retired"],
                         got["commands"][:2])
        mark = update.shlex.split(got["commands"][2])
        self.assertEqual(["plutil", "-replace", "EnvironmentVariables", "-json"], mark[:4])
        self.assertEqual((env, "~/Library/LaunchAgents/garrick.gr-backup.plist"), (json.loads(mark[4]), mark[5]))
        self.assertIn("garrick.backup.plist runs backup, and garrick.gr-backup.plist is already there.",
                      update.report(self.plan()))
        if shutil.which("plutil") and sys.platform == "darwin":
            self.run_blocks(2)
            there = plistlib.loads((self.agents / "garrick.gr-backup.plist").read_bytes())
            self.assertEqual(env, there["EnvironmentVariables"])
            self.assertEqual(shipped["ProgramArguments"], there["ProgramArguments"])
            self.assertFalse([r for r in self.plan()["renames"] if r["job"] == "backup"])     # nothing left for it

    def test_fresh_shipped_plists_need_nothing(self):
        """A Mac that never ran the old names, with only the shipped gr-
        plists copied in: nothing to report, and no old name stamped on them."""
        import plistlib
        for path in list(self.agents.iterdir()):
            path.unlink()
        for path in sorted((REPO / "extras/jobs/launchd").glob("*.plist")):
            (self.agents / path.name).write_bytes(plistlib.dumps(self.filled(plistlib.loads(path.read_bytes()))))
        p = self.plan()
        self.assertEqual([], p["renames"])
        self.assertNotIn("scheduled jobs have new names", update.report(p))
        # The jobs folder holding only gr- heartbeats and logs: still nothing. gr-backup is not backup.
        self.logs.mkdir(parents=True)
        for name in ("gr-backup", "gr-nightly", "gr-todo-sweep", "gr-reading-sweep", "gr-whats-open"):
            (self.logs / (name + ".heartbeat.json")).write_text(json.dumps({"job": name, "exit": 0}))
            (self.logs / (name + ".log")).write_text("===== 2026-10-30 05:15:00  %s  exit 0  (3s) =====\n" % name)
            (self.logs / (name + ".launchd.log")).write_text("")
        self.assertEqual([], self.plan()["renames"])
        # An old heartbeat in the shell's GARRICK_JOBS_DIR is not the jobs' folder: still nothing.
        (self.trap / "backup.heartbeat.json").write_text(json.dumps({"job": "backup", "exit": 0}))
        self.assertEqual([], self.plan()["renames"])
        # The old name's heartbeat in the jobs folder is evidence of a rename part way through.
        (self.logs / "backup.heartbeat.json").write_text(json.dumps({"job": "backup", "exit": 0}))
        got = [(Path(r["plist"]).name, r["state"]) for r in self.plan()["renames"]]
        self.assertEqual([("garrick.gr-backup.plist", "part")], got)

    def test_a_plist_with_a_date_is_left_for_you_and_the_rest_go_on(self):
        import datetime as dt
        import plistlib
        path = self.agents / "garrick.whats-open.plist"
        data = plistlib.loads(path.read_bytes())
        data["EnvironmentVariables"]["SINCE"] = dt.datetime(2026, 1, 1)
        path.write_bytes(plistlib.dumps(data))
        p = self.plan()                                                    # no TypeError: the update goes on
        got = next(r for r in p["renames"] if r["job"] == "whats-open")
        self.assertEqual(("manual", []), (got["state"], got["commands"]))
        self.assertIn("garrick.whats-open.plist runs whats-open, which is now gr-whats-open, but has a value plutil -json "
                      "cannot write, a date or data; rename it by hand", update.report(p))
        self.assertEqual(6, len(p["renames"]))

    def run_blocks(self, times):
        """Run every printed line but launchctl's, `times` over, as a user
        pasting each block that often would; never launchctl."""
        for r in self.plan()["renames"]:
            for _ in range(times):
                for cmd in r["commands"]:
                    if not cmd.startswith("launchctl "):
                        subprocess.run(["/bin/bash", "-c", cmd], env=dict(os.environ, HOME=str(self.home)),
                                       capture_output=True, text=True)

    def folder(self):
        return {p.name: p.read_bytes() for p in sorted(self.agents.iterdir())}

    @unittest.skipUnless(shutil.which("plutil") and sys.platform == "darwin", "plutil is macOS's")
    def test_each_block_run_twice_gives_what_it_gives_once(self):
        import plistlib
        start = self.folder()
        self.run_blocks(1)
        once = self.folder()
        for name in list(once):
            (self.agents / name).unlink()
        for name, data in start.items():
            (self.agents / name).write_bytes(data)
        self.run_blocks(2)
        twice = self.folder()
        self.assertEqual(sorted(once), sorted(twice))
        for name in once:
            if name.endswith(".plist") or name.endswith(".retired"):
                self.assertEqual(plistlib.loads(once[name]), plistlib.loads(twice[name]), name)
        args = plistlib.loads(twice["garrick.gr-nightly.plist"])["ProgramArguments"]
        self.assertEqual(1, args.count("--"))                                  # the separator survives a second paste
        self.assertEqual([], self.plan()["renames"])

    def test_none_without_the_jobs_extra_or_off_a_mac(self):
        with mock.patch.object(update, "on_mac", lambda: False):
            self.assertEqual([], self.plan()["renames"])
        shutil.rmtree(self.root / "System" / "jobs")
        self.commit(self.root, "no jobs")
        self.assertEqual([], self.plan()["renames"])

    @unittest.skipUnless(shutil.which("plutil") and sys.platform == "darwin", "plutil is macOS's")
    def test_the_commands_rename_each_job_and_its_history_follows(self):
        """Run every command but launchctl's against the fake folder, then read
        it as the status page does: one row per job, with the runs from
        before the rename."""
        (self.agents / "other.todo-sweep.plist").unlink()                    # another workspace's runs todo-sweep still
        jobs = self.base / "jobs"
        jobs.mkdir()
        import datetime as dt
        import importlib.util
        spec = importlib.util.spec_from_file_location("garrick_status_renamed", REPO / "extras/status/status.py")
        status = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(status)
        now = dt.datetime.now().replace(microsecond=0)
        ran = now - dt.timedelta(hours=20)
        for old in ("backup", "nurture", "reading-sweep", "status", "todo-sweep", "whats-open"):
            (jobs / (old + ".log")).write_text("===== %s  %s  exit 0  (9s) =====\n\n" % (ran.strftime("%Y-%m-%d %H:%M:%S"), old))
            (jobs / (old + ".heartbeat.json")).write_text(json.dumps(
                {"job": old, "finished": ran.strftime("%Y-%m-%d %H:%M:%S"), "exit": 0, "ok": True}))
        before = {j["name"] for j in status.jobs(jobs, now, status.launchd_jobs(self.agents))}
        self.assertEqual({"backup", "nurture", "reading-sweep", "status", "todo-sweep", "whats-open"}, before)
        for r in self.plan()["renames"]:
            for cmd in r["commands"]:
                if not cmd.startswith("launchctl "):
                    done = subprocess.run(["/bin/bash", "-c", cmd], env=dict(os.environ, HOME=str(self.home)),
                                          capture_output=True, text=True)
                    self.assertEqual(0, done.returncode, cmd + "\n" + done.stderr)
        self.assertEqual([], self.plan()["renames"])                             # nothing left to rename
        self.assertTrue((self.agents / "garrick.status.plist.retired").is_file())
        sched = status.launchd_jobs(self.agents)
        self.assertEqual({"backup", "gr-backup", "gr-nightly", "gr-reading-sweep", "gr-todo-sweep", "gr-whats-open"},
                         set(sched))                                              # backup: the user's own, untouched
        nightly = sched["gr-nightly"]
        import plistlib
        args = plistlib.loads((self.agents / "garrick.gr-nightly.plist").read_bytes())["ProgramArguments"]
        self.assertEqual(["gr-nightly", "--timeout", "3600", "--cwd"], args[2:6])
        self.assertEqual(str(self.root / "System/jobs/nightly.py"), args[args.index("--") + 2])
        self.assertEqual(("garrick.gr-nightly", "daily 05:15"), (nightly["label"], nightly["schedule"]))
        self.assertTrue(nightly["about"].startswith("Each night: applies the checks"))
        self.assertEqual("Commits and pushes every repository, holding back what the wall check refuses.",
                         sched["gr-backup"]["about"])
        rows = {j["name"]: j for j in status.jobs(jobs, now, sched)}
        self.assertEqual({"backup", "gr-backup", "gr-nightly", "gr-reading-sweep", "gr-todo-sweep", "gr-whats-open"},
                         set(rows))                                              # no nurture, no status
        # A plist of the user's still runs a job called backup, so that name's runs stay its own.
        self.assertEqual(("none", [ran]), (rows["gr-backup"]["state"], [r[0] for r in rows["backup"]["runs"]]))
        for name in ("gr-nightly", "gr-reading-sweep", "gr-todo-sweep", "gr-whats-open"):
            with self.subTest(name):
                self.assertEqual(([ran], "good", True), ([r[0] for r in rows[name]["runs"]], rows[name]["state"],
                                                         rows[name]["garrick"]))
        self.assertEqual(str(self.logs / "gr-nightly.launchd.log"),
                         plistlib.loads((self.agents / "garrick.gr-nightly.plist").read_bytes())["StandardOutPath"])


def has_tag(tag):
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "-q", "--verify", "refs/tags/" + tag],
                       capture_output=True, text=True)
    return r.returncode == 0


class TestCheckOnlyWhatWasWritten(ExtrasCase):
    """#412: an update asks the workspace's check about the files it wrote, not
    about the whole workspace, and starts no more than one whole run."""

    def project(self):
        subprocess.run([sys.executable, str(self.root / "System/tools/scaffold.py"), "project", "--zone", "Work",
                        "--name", "Acme Review", "--party", "acme", "--thread", "Intake"],
                       capture_output=True, text=True, env=self.env, cwd=self.root, check=True)
        self.commit(self.root / "Zones" / "Work", "project")

    def whole(self):
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root), "--json"],
                           capture_output=True, text=True, env=self.env)
        return [f for f in json.loads(r.stdout)["findings"] if f["severity"] == "error"]

    def scoped(self, paths):
        r = subprocess.run([sys.executable, str(self.root / "System/tools/check.py"), "--root", str(self.root), "--json",
                            "--paths", *paths], capture_output=True, text=True, env=self.env)
        return [f for f in json.loads(r.stdout)["findings"] if f["severity"] == "error"]

    def test_it_is_given_the_written_paths_and_never_starts_a_whole_run(self):
        calls = []
        real = subprocess.run

        def spy(cmd, *a, **kw):
            calls.append(list(cmd))
            return real(cmd, *a, **kw)
        paths = ["System/tools/scaffold.py", "System/rules.md"]
        with mock.patch.object(update.subprocess, "run", spy):
            self.assertEqual([], update.check_errors(self.root, paths))
        self.assertEqual(1, len(calls))
        self.assertIn("--paths", calls[0])
        self.assertEqual(sorted(paths), calls[0][calls[0].index("--paths") + 1:])

    def test_a_check_that_predates_paths_runs_whole_and_still_answers(self):
        tool = self.root / "System/tools/check.py"
        tool.write_text("import json\nprint(json.dumps({'findings': []}))\n")      # a check.py from before the flag
        seen = []
        real = subprocess.run
        with mock.patch.object(update.subprocess, "run", lambda cmd, *a, **kw: seen.append(list(cmd)) or real(cmd, *a, **kw)):
            self.assertEqual([], update.check_errors(self.root, ["System/rules.md"]))
        self.assertNotIn("--paths", seen[0])

    def test_the_errors_it_reports_for_a_file_are_those_of_a_whole_run(self):
        self.project()
        bad = {"System/skills/threads/SKILL.md": "\nUnfilled {{ZONE}} left here.\n",
               "Zones/Work/Acme Review/Threads/Intake/note.md": "# Note\n\nSee [[260401-home-call]] for the dates.\n",
               "Wikis/Meetings/wiki/sources/260401-home-call.md": "---\ntitle: Home call\ntype: meeting\nzone: Personal\n---\n\n# Home call\n"}   # a link to a meeting of another walled zone
        for path, extra in bad.items():
            with (self.root / path).open("a" if (self.root / path).exists() else "w") as f:
                f.write(extra)
        whole = {(f["path"], f["message"]) for f in self.whole() if f["path"] in bad}
        scoped = {(f["path"], f["message"]) for f in self.scoped(sorted(bad))}
        self.assertEqual({p for p in bad if p.startswith(('System', 'Zones'))}, {p for p, _ in whole}, whole)        # the fixture holds both defects, wall included
        self.assertEqual(whole, scoped)
        self.assertEqual([], self.scoped(["System/rules.md"]))          # a clean file is clean

    def test_an_update_starts_one_whole_check_at_most(self):
        self.install_extra("status")
        self.as_if_older("System/rules.md", "# older rules\n")
        self.as_if_older("System/status/status.py", "# an older status page\n")
        (self.root / "System/generated/status.html").parent.mkdir(parents=True, exist_ok=True)
        (self.root / "System/generated/status.html").write_text("<p>old</p>\n")
        starts = []
        real = subprocess.run

        def spy(cmd, *a, **kw):
            if cmd[0] != "git" and any(str(c).endswith("check.py") for c in cmd) and "--staged" not in cmd and "--paths" not in cmd:
                starts.append(list(cmd))
            return real(cmd, *a, **kw)
        with mock.patch.object(subprocess, "run", spy):
            result = update.apply(self.root, self.plan())
        self.assertTrue(result["stamped"], result)
        self.assertLessEqual(len(starts), 1, starts)

    def test_an_error_in_a_written_file_still_stops_the_update(self):
        self.as_if_older("System/skills/threads/SKILL.md", "# older\n")
        before = self.stamp()
        with mock.patch.object(update, "stamp") as stamp, \
                mock.patch.object(update, "check_errors", wraps=update.check_errors) as check:
            real_shipped = update.shipped
            with mock.patch.object(update, "shipped", lambda *a, **kw: {
                    k: ((v[0].replace(b"---", b"{{ZONE}}", 1), v[1]) if k == "System/skills/threads/SKILL.md" else v)
                    for k, v in real_shipped(*a, **kw).items()}):
                result = update.apply(self.root, update.plan(self.root))
        self.assertIn("System/skills/threads/SKILL.md", check.call_args[0][1])
        self.assertTrue(result["problems"], result)
        self.assertTrue(any("{{ZONE}}" in x for x in result["problems"]), result["problems"])
        self.assertFalse(result["stamped"])
        stamp.assert_not_called()
        self.assertEqual(before, self.stamp())


class TestReleases(unittest.TestCase):
    def test_tags_sort_as_versions(self):
        tags = ["v0.10.0", "v0.7.0", "v0.7.0-rc10", "v0.7.0-rc2", "v0.6.1", "vnext"]
        self.assertEqual(["v0.6.1", "v0.7.0-rc2", "v0.7.0-rc10", "v0.7.0", "v0.10.0"],
                         sorted((t for t in tags if update.version_key(t)), key=update.version_key))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_release_hashes_reads_0_1_0s_zone_template_and_a_pre_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid",
                       GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.invalid")

            def git(*args):
                subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
                                *args], check=True, capture_output=True, env=env)

            git("init", "-q")
            todo = repo / "template" / "Zones" / "_zone" / "Todo.md"
            todo.parent.mkdir(parents=True)
            todo.write_text("# {{ZONE}}: the first todo\n")
            git("add", "-A")
            git("commit", "-q", "-m", "one")
            git("tag", "v0.1.0")
            todo.write_text("# {{ZONE}}: a candidate\n")
            git("commit", "-q", "-am", "two")
            git("tag", "v0.1.1-rc1")
            data = update.release_hashes(repo)
        self.assertEqual(["v0.1.0", "v0.1.1-rc1"], data["releases"])
        self.assertEqual({}, data["paths"])
        self.assertEqual({"Todo.md": ["# {{ZONE}}: the first todo\n", "# {{ZONE}}: a candidate\n"]}, data["zone"])

    @unittest.skipUnless(shutil.which("git") and has_tag("v0.6.0"), "needs the release tags")
    def test_release_hashes_are_current(self):
        self.assertEqual(update.release_hashes(), json.loads(update.RELEASE_HASHES.read_text()),
                         "run python3 update.py --release-hashes and commit release-hashes.json")

    @unittest.skipUnless(shutil.which("git") and has_tag("v0.6.0"), "needs the release tags")
    def test_a_real_0_6_0_workspace_is_told_to_take_0_62_first(self):
        """A workspace with a Walls table and no flags, whatever its age, has no way to this Garrick but through 0.62.0."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "home").mkdir()
            (base / "gitconfig").write_text("[user]\n\tname = T\n\temail = t@example.invalid\n[commit]\n\tgpgsign = false\n")
            env = dict(os.environ, HOME=str(base / "home"), GIT_CONFIG_GLOBAL=str(base / "gitconfig"),
                       GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
            old = base / "old"
            old.mkdir()
            archive = subprocess.run(["git", "-C", str(REPO), "archive", "v0.6.0"], capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", str(old)], input=archive.stdout, check=True)
            ws = base / "ws"
            r = subprocess.run([sys.executable, str(old / "install.py"), "--config", str(EXAMPLE), "--target", str(ws)],
                               capture_output=True, text=True, env=env)
            self.assertEqual(0, r.returncode, r.stderr)
            before = subprocess.run(["git", "-C", str(ws), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
            for args in ((), ("--apply",)):
                r = subprocess.run([sys.executable, str(INSTALL), "--update", str(ws), *args],
                                   capture_output=True, text=True, env=env)
                self.assertEqual(1, r.returncode, r.stdout)
                self.assertIn("Update to Garrick 0.62.0 first", r.stderr)
            self.assertEqual(before, subprocess.run(["git", "-C", str(ws), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)


class TestExtrasWaitForTheReader(Case):
    """#644: the status page and the todo sweep read the pieces of work through System/tools/work.py, so an update holds them
    back while the tool is missing and does not bring it in the same step."""

    TOOL = "System/tools/work.py"
    PAGE = "System/status/status.py"
    SWEEP = "System/jobs/todo_sweep.py"

    def setUp(self):
        super().setUp()
        # The page also waits for the view model (System/tools/view.py); a stand-in is in place so only work.py is in question.
        if not (self.root / "System/tools/view.py").is_file():
            (self.root / "System/tools/view.py").write_text("# view model, stand-in\n")

    def older(self):
        self.as_if_older(self.PAGE, "# status, older\n")

    def test_the_page_and_the_sweep_wait_when_the_tool_is_missing(self):
        self.older()
        (self.root / self.TOOL).unlink()
        self.commit(self.root, "tool gone")
        result = self.apply()
        held = dict(result["skipped"])
        self.assertIn(self.PAGE, held)
        self.assertIn(self.TOOL, held[self.PAGE])
        self.assertEqual("# status, older\n", (self.root / self.PAGE).read_text())

    def test_they_are_written_when_the_tool_is_there(self):
        self.older()
        self.assertTrue((self.root / self.TOOL).is_file())
        result = self.apply()
        self.assertEqual((REPO / "extras" / "status" / "status.py").read_text(), (self.root / self.PAGE).read_text())
        self.assertNotIn(self.PAGE, dict(result["skipped"]))

    def test_they_are_written_in_the_same_step_as_a_tool_the_update_adds(self):
        self.older()
        (self.root / self.TOOL).unlink()
        self.commit(self.root, "tool gone")
        stamp = self.stamp()
        stamp["files"].pop(self.TOOL, None)
        self.set_stamp(stamp)
        result = self.apply()
        self.assertTrue((self.root / self.TOOL).is_file())
        self.assertEqual((REPO / "extras" / "status" / "status.py").read_text(), (self.root / self.PAGE).read_text())
        self.assertNotIn(self.PAGE, dict(result["skipped"]))


class TestStatusWaitsForTheViewModel(Case):
    """The status page builds its cards through System/tools/view.py, so an update holds System/status/ back while the
    tool is missing from the workspace and from what the update ships. A fake template has or lacks view.py."""

    TOOL = "System/tools/view.py"
    PAGE = "System/status/status.py"

    def older(self):
        self.as_if_older(self.PAGE, "# status, older\n")

    def run_with(self, has_view):
        """An update of a workspace with no view.py, from a template that has it or lacks it, whatever the real one does."""
        self.older()
        if (self.root / self.TOOL).exists():
            (self.root / self.TOOL).unlink()
        self.commit(self.root, "no view tool")
        stamp = self.stamp()
        stamp["files"].pop(self.TOOL, None)
        self.set_stamp(stamp)
        real = update.shipped

        def fake(zones):
            files = dict(real(zones))
            files.pop(self.TOOL, None)
            if has_view:
                files[self.TOOL] = (b"# view model\n", 0o644)
            return files

        with mock.patch.object(update, "shipped", fake):
            p = self.plan()
            self.assertEqual(has_view, self.TOOL in p["actions"]["add"])
            return update.apply(self.root, p)

    def test_the_page_waits_when_view_py_is_in_neither_place(self):
        result = self.run_with(False)
        held = dict(result["skipped"])
        self.assertIn(self.PAGE, held)
        self.assertIn(self.TOOL, held[self.PAGE])
        self.assertEqual("# status, older\n", (self.root / self.PAGE).read_text())

    def test_the_page_is_written_in_the_step_that_adds_view_py(self):
        result = self.run_with(True)
        self.assertTrue((self.root / self.TOOL).is_file())
        self.assertNotIn(self.PAGE, dict(result["skipped"]))
        self.assertNotEqual("# status, older\n", (self.root / self.PAGE).read_text())


if __name__ == "__main__":
    unittest.main()


class TestThreadsSkillWaitsForItsTool(Case):
    """#645: the threads skill calls System/tools/wrap.py, so an update holds the skill back while the tool is missing."""

    SKILL = "System/skills/threads/reference/wrap.md"
    TOOL = "System/tools/wrap.py"

    def older(self):
        self.as_if_older(self.SKILL, "# Wrap, older\n")
        self.as_if_older("System/rules.md", "# Rules, older\n")

    def test_the_skill_and_the_rules_wait_when_the_tool_is_missing(self):
        self.older()
        (self.root / self.TOOL).unlink()
        self.commit(self.root, "tool gone")
        result = self.apply()
        self.assertEqual("# Wrap, older\n", (self.root / self.SKILL).read_text())
        held = dict(result["skipped"])
        self.assertIn(self.SKILL, held)
        self.assertIn(self.TOOL, held[self.SKILL])
        self.assertIn("System/rules.md", held)                          # the rules wait for the skills they point to
        self.assertEqual("# Rules, older\n", (self.root / "System/rules.md").read_text())

    def test_the_skill_is_written_when_the_tool_is_there(self):
        self.older()
        self.assertTrue((self.root / self.TOOL).is_file())
        result = self.apply()
        self.assertEqual((REPO / "template" / self.SKILL).read_text(), (self.root / self.SKILL).read_text())
        self.assertNotIn(self.SKILL, dict(result["skipped"]))

    def test_the_skill_is_written_in_the_same_step_as_a_tool_the_update_adds(self):
        self.older()
        (self.root / self.TOOL).unlink()
        self.commit(self.root, "tool gone")
        stamp = self.stamp()
        stamp["files"].pop(self.TOOL, None)                             # a workspace from before the tool existed
        self.set_stamp(stamp)
        result = self.apply()
        self.assertTrue((self.root / self.TOOL).is_file())
        self.assertEqual((REPO / "template" / self.SKILL).read_text(), (self.root / self.SKILL).read_text())
        self.assertNotIn(self.SKILL, dict(result["skipped"]))


KICKOFF_LINK = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F260310-acme-kickoff"
GONE_LINK = "obsidian://open?vault=Wikis&file=Meetings%2Fwiki%2Fsources%2F991231-nothing-here"


class TestLinkOffer(Case):
    """#747: once, after an update installs this release, the offer to write the links that open Obsidian as links to
    the files: asked, never forced, never asked again, and never reaching a record or an archive."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(REPO / "tests"))
        from fixtures import meeting_page, project_hub, thread_note
        self.work = self.root / "Zones" / "Work"
        self.acme = self.work / "Acme Review"
        self.page = self.root / "Wikis" / "Meetings" / "wiki" / "sources" / "260310-acme-kickoff.md"
        for path, text in ((self.acme / "Acme Review.md", project_hub("Work", "Acme Review", "acme", ["Pricing"])
                            + "\nKick-off: [the call](%s)\n" % KICKOFF_LINK),
                           (self.acme / "Threads" / "Pricing" / "Pricing.md",
                            thread_note("Acme Review", "Pricing", "acme", "Draws on [the call](%s).\n\nAnd [gone](%s)." % (KICKOFF_LINK, GONE_LINK))),
                           (self.acme / "archive" / "Old.md", "# Old\n\n[the call](%s)\n" % KICKOFF_LINK),
                           (self.page, meeting_page("Work", "[acme]", "Acme kick-off")),
                           (self.root / "Wikis" / "Meetings" / "raw" / "260310-old.md", "[the call](%s)\n" % KICKOFF_LINK)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        todo = self.work / "Todo.md"
        todo.write_text(todo.read_text().replace("- [ ] [[<Thread>]]: <action> 📅 <YYYY-MM-DD>\n",
                                                 "- [ ] [[Pricing]]: chase Dana · [Acme kick-off](%s)\n" % KICKOFF_LINK))
        self.commit(self.work, "notes")
        self.commit(self.root / "Wikis", "pages")
        self.kept = [self.acme / "archive" / "Old.md", self.root / "Wikis" / "Meetings" / "raw" / "260310-old.md"]
        self.kept_before = [f.read_bytes() for f in self.kept]
        self.as_if_older("System/tools/scaffold.py", "# older\n")      # an update with something to install

    def run_update(self, *args):
        return subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), "--apply", *args],
                              capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL)

    def live(self):
        return [self.acme / "Acme Review.md", self.acme / "Threads" / "Pricing" / "Pricing.md", self.work / "Todo.md"]

    def offers(self):
        return self.stamp().get("offers", {})

    def test_with_no_terminal_it_says_how_many_changes_no_note_and_says_nurture_can_do_it_later(self):
        before = [f.read_bytes() for f in self.live()]
        r = self.run_update("--details")                                        # an offer nobody was asked is one of the details (#955)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("4 lines in your notes write a link that opens Obsidian", r.stdout)
        self.assertIn("3 can become a link to the file itself", r.stdout)
        self.assertIn("Nothing was changed", r.stdout)
        self.assertIn("nurture the context", r.stdout)
        self.assertEqual(before, [f.read_bytes() for f in self.live()])
        self.assertEqual(self.kept_before, [f.read_bytes() for f in self.kept])
        self.assertEqual({}, self.offers())                                     # nobody was asked, so the offer is not used up (C1)

    def test_with_no_terminal_the_short_report_passes_the_offer_on(self):
        """R2 of the 0.105.0 review: the assistant that ran the update hears of the offer, in its one line, and can ask."""
        said = self.run_update().stdout
        self.assertEqual("4 lines in your notes write a link that opens Obsidian, whatever app you chose; 3 can become a link to the file itself.",
                         said.splitlines()[-1])
        self.assertNotIn("Nothing was changed", said)

    def test_an_update_with_no_terminal_asks_again_at_the_next_one(self):
        self.run_update()
        self.as_if_older("System/tools/scaffold.py", "# older again\n")
        r = self.run_update("--details")
        self.assertIn("lines in your notes write a link that opens Obsidian", r.stdout)
        self.assertEqual({}, self.offers())
        self.as_if_older("System/tools/scaffold.py", "# older once more\n")
        r = self.run_update("--rewrite-links")                                  # someone says yes
        self.assertIn("Rewrote", r.stdout)
        self.assertEqual({"obsidian-links": "yes"}, self.offers())

    def test_it_is_never_asked_again_once_answered(self):
        self.run_update("--rewrite-links")
        self.as_if_older("System/tools/scaffold.py", "# older again\n")
        r = self.run_update()
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertNotIn("opens Obsidian", r.stdout)
        self.assertEqual({"obsidian-links": "yes"}, self.offers())

    def test_a_yes_rewrites_what_leads_to_a_file_and_never_a_record_or_an_archive(self):
        r = self.run_update("--rewrite-links")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("Rewrote 3 lines as links to the file.", r.stdout)
        self.assertIn("Left as they are, for you:", r.stdout)
        hub, thread, todo = (f.read_text() for f in self.live())
        self.assertIn("[the call](../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", hub)
        self.assertIn("Draws on [the call](../../../../../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", thread)
        self.assertIn(GONE_LINK, thread)                                       # no file there: left, never guessed
        self.assertIn("· [Acme kick-off](../Wikis/Meetings/wiki/sources/260310-acme-kickoff.md)", todo.replace("(../../Wikis", "(../Wikis"))
        self.assertNotIn("obsidian://", hub + todo)
        self.assertEqual(self.kept_before, [f.read_bytes() for f in self.kept])
        self.assertEqual({"obsidian-links": "yes"}, self.offers())

    def test_a_program_asking_for_json_is_asked_nothing_and_keeps_nothing(self):
        r = self.run_update("--json")
        self.assertEqual(0, r.returncode, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual({"found": 4, "rewritable": 3}, data["obsidian_links"])
        self.assertEqual({}, self.offers())
        self.assertIn("obsidian://", self.live()[0].read_text())

    def test_a_terminal_is_asked_and_a_no_changes_nothing(self):
        result = {"stamped": True, "done": {}}
        before = [f.read_bytes() for f in self.live()]
        with mock.patch("builtins.input", return_value="n") as asked:
            lines, data = update.link_offer(self.root, result, False, True)
        self.assertEqual(1, asked.call_count)
        self.assertIn("Rewrite the 3 now? [y/N] ", asked.call_args[0][0] + " [y/N] ")
        self.assertEqual("no", data["answer"])
        self.assertEqual(before, [f.read_bytes() for f in self.live()])
        self.assertEqual({"obsidian-links": "no"}, self.offers())
        with mock.patch("builtins.input", return_value="y") as asked:
            self.assertEqual(([], None), update.link_offer(self.root, result, False, True))   # asked once
        self.assertEqual(0, asked.call_count)

    def test_a_terminal_that_says_yes_runs_the_same_fix(self):
        with mock.patch("builtins.input", return_value="y"):
            lines, data = update.link_offer(self.root, {"stamped": True, "done": {}}, False, True)
        self.assertEqual("yes", data["answer"])
        self.assertNotIn("obsidian://", self.live()[0].read_text())
        self.assertEqual(self.kept_before, [f.read_bytes() for f in self.kept])

    def test_nothing_installed_nothing_offered(self):
        self.assertEqual(([], None), update.link_offer(self.root, {"stamped": False, "done": {"replace": []}}, True, True))
        self.assertEqual({}, self.offers())

    def test_no_links_no_question_and_the_workspace_is_marked_answered(self):
        for f in self.live() + self.kept:
            f.write_text(f.read_text().replace("obsidian://", "https://acme.example/"))
        self.commit(self.work, "plain links")
        self.commit(self.root / "Wikis", "plain links")
        r = self.run_update()
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertNotIn("opens Obsidian", r.stdout)
        self.assertEqual({}, self.offers())                                    # nobody answered: nothing is kept (C1 of the 0.89.0 review)
        with mock.patch("builtins.input", return_value="n") as asked:
            self.assertEqual(([], {"found": 0, "rewritable": 0}), update.link_offer(self.root, {"stamped": True, "done": {}}, False, True))
        self.assertEqual(0, asked.call_count)
        self.assertEqual({"obsidian-links": "none"}, self.offers())            # at a terminal there was a count to answer, and it was none

    def test_links_none_of_which_lead_to_one_file_keep_no_answer_without_a_terminal(self):
        for f in self.live():
            f.write_text(f.read_text().replace(KICKOFF_LINK, GONE_LINK))
        self.commit(self.work, "links to nothing")
        r = self.run_update("--details")
        self.assertIn("None of them leads to one file", r.stdout)
        self.assertEqual({}, self.offers())
        lines, data = update.link_offer(self.root, {"stamped": True, "done": {}}, False, True)
        self.assertIn("None of them leads to one file", " ".join(lines))
        self.assertEqual({"obsidian-links": "none"}, self.offers())

    def test_a_yes_that_nurture_never_ran_is_not_recorded(self):
        """`--rewrite-links` with nobody-watching set: nurture refuses `links --yes` and prints no JSON, so the yes
        reached nothing and the offer is not used up."""
        counted = {"found": 4, "rewritable": 3, "fixed": 0, "left": [], "held": [], "commits": [], "refused": []}
        with mock.patch.object(update, "nurture_links", side_effect=lambda root, *args: None if args else counted):
            lines, data = update.link_offer(self.root, {"stamped": True, "done": {}}, True, False)
        self.assertIn("could not be written", " ".join(lines))
        self.assertEqual({}, self.offers())
        with mock.patch.object(update, "nurture_links", side_effect=lambda root, *args: dict(counted, fixed=3) if args else counted):
            update.link_offer(self.root, {"stamped": True, "done": {}}, True, False)
        self.assertEqual({"obsidian-links": "yes"}, self.offers())            # nurture ran and answered: now it is kept

    def test_a_terminal_with_nobody_watching_set_asks_nothing_and_keeps_nothing(self):
        result = {"stamped": True, "done": {}}
        with mock.patch.dict(os.environ, {"GARRICK_HEADLESS": "1"}), mock.patch("builtins.input", return_value="y") as asked:
            lines, data = update.link_offer(self.root, result, False, True)
            self.assertEqual(0, asked.call_count)
            self.assertNotEqual("yes", (data or {}).get("answer"))
            for f in self.live() + self.kept:
                f.write_text(f.read_text().replace("obsidian://", "https://acme.example/"))
            self.commit(self.work, "plain links")
            self.commit(self.root / "Wikis", "plain links")
            lines, data = update.link_offer(self.root, result, False, True)
        self.assertEqual(0, asked.call_count)
        self.assertEqual({}, self.offers())                                     # no count, no "none" kept

    def test_a_note_that_could_not_be_put_back_is_named_and_nothing_half_done_is_not_claimed(self):
        counted = {"found": 4, "rewritable": 3, "fixed": 0, "left": [], "held": [], "commits": [],
                   "refused": [{"repo": ".", "why": "x", "stuck": ["Zones/Work/Acme/Acme.md"]}], "stuck": ["Zones/Work/Acme/Acme.md"]}
        with mock.patch.object(update, "nurture_links", side_effect=lambda root, *args: counted):
            lines, data = update.link_offer(self.root, {"stamped": True, "done": {}}, True, False)
        said = " ".join(lines)
        self.assertIn("could not be put back", said)
        self.assertIn("Zones/Work/Acme/Acme.md", said)
        self.assertNotIn("Nothing half-done", said)

    def test_a_yes_under_nobody_watching_changes_nothing_and_keeps_nothing(self):
        before = [f.read_bytes() for f in self.live()]
        env = dict(self.env, GARRICK_HEADLESS="1")
        r = subprocess.run([sys.executable, str(INSTALL), "--update", str(self.root), "--apply", "--rewrite-links"],
                           capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(before, [f.read_bytes() for f in self.live()])
        self.assertEqual({}, self.offers())
