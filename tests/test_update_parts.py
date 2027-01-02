"""A program that loads parts of itself from files beside it, and an update (0.119.0).

    python3 -m unittest discover -s tests

`page_action.py` and `check.py` each need their parts. An update holds the program back while a part is neither in the workspace nor in the same
update, writes the parts before the program, and is run again safely wherever it was stopped. Each test runs `install.py --update` from a copy of
this Garrick, in which a part this Garrick does not ship yet is a small one made here, and in which both programs stop when a part is not there.
"""

import json
import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home
os.environ["GARRICK_INSTALL_APP"] = "off"   # and none builds the app
import shutil
import subprocess
import sys
from pathlib import Path

import test_update
from test_update import OLDER, REPO, STAMP, Case, case_env, sha, tearDownModule, update  # noqa: F401  (tearDownModule: shared_install.py says why)

PAGE, CHECK = "System/status/page_action.py", "System/tools/check.py"
PAGE_PARTS = ["System/status/page_updates.py", "System/status/page_walls.py", "System/status/page_files.py"]
MORE = "System/tools/check_more.py"
PARTS = PAGE_PARTS + [MORE]
WAITS_ONE, WAITS_MANY = update.SKIPS["waits"]
BEGIN = '\nif __name__ == "__main__":'

# Runs the update of the Garrick at argv[1], and ends it, as a kill would, at the step argv[2]: "write 3" just after the third file is written,
# "commit 1" just before the first commit, "committed 1" just after it. argv[3:] is the update's own command line.
STOPPED = """
import os, sys
sys.path.insert(0, sys.argv[1])
import update
kind, at = sys.argv[2].split()
seen = {"write": 0, "commit": 0, "committed": 0}
def count(what):
    seen[what] += 1
    if what == kind and seen[what] == int(at):
        os._exit(9)
write, git = update.write_bytes, update.git
def write_bytes(path, data, mode):
    write(path, data, mode)
    count("write")
def run_git(repo, *args, **kw):
    commit = args[:1] == ("commit",)
    if commit:
        count("commit")
    out = git(repo, *args, **kw)
    if commit:
        count("committed")
    return out
update.write_bytes, update.git = write_bytes, run_git
sys.exit(update.main(sys.argv[3:]))
"""


def setUpModule():
    test_update.setUpModule()


def source_of(path):
    """Where a workspace's file is in a Garrick."""
    return path.replace("System/status/", "extras/status/", 1) if path.startswith("System/status/") else "template/" + path


def last_release(path):
    """The program as 0.118.0 shipped it, with no parts; this tree's own where the clone has no such tag."""
    r = subprocess.run(["git", "-C", str(REPO), "show", "v0.118.0:" + source_of(path)], capture_output=True)
    return r.stdout if r.returncode == 0 else (REPO / source_of(path)).read_bytes()


class Parts(Case):
    """A workspace from before the parts, and a Garrick that ships them."""

    def setUp(self):
        super().setUp()
        self.src = self.base / "newer" / "garrick"
        shutil.copytree(REPO, self.src, ignore=shutil.ignore_patterns(".git", "tests", "presentation", "examples", "__pycache__"))
        (self.src / "VERSION").write_text("commit: 1190aaa\ndate: 2027-01-01\n")
        self.new = {}
        for part in PARTS:
            there = self.src / source_of(part)
            there.write_bytes((there.read_bytes() if there.exists() else b'"""A part."""\n') + b"\n\ndef only_in_this_garrick():\n    return 1\n")
            self.new[part] = there.read_bytes()
        for main, names in ((PAGE, [Path(p).name for p in PAGE_PARTS]), (CHECK, [Path(MORE).name])):
            text = (self.src / source_of(main)).read_text()
            self.assertIn(BEGIN, text)
            need = "\nfor _needed in %r:\n    Path(__file__).with_name(_needed).read_bytes()\n\n" % (names,)
            (self.src / source_of(main)).write_text(text.replace(BEGIN, need + BEGIN))
            self.new[main] = (self.src / source_of(main)).read_bytes()
        stamp = self.stamp()
        stamp["commit"] = OLDER
        self.old = {}
        for part in PARTS:
            stamp["files"].pop(part, None)
            if (self.root / part).exists():
                (self.root / part).unlink()
        for main in (PAGE, CHECK):
            self.old[main] = last_release(main) + b"\n# as an older Garrick had it\n"
            (self.root / main).write_bytes(self.old[main])
            stamp["files"][main] = sha(self.old[main])
        self.commit(self.root, "from before the parts")
        self.set_stamp(stamp)

    def update(self, *args, rc=0):
        r = subprocess.run([sys.executable, str(self.src / "install.py"), "--update", str(self.root), *args], capture_output=True, text=True,
                           env=dict(os.environ, **case_env(self.base)), cwd=str(self.base))
        self.assertEqual(rc, r.returncode, r.stdout + r.stderr)
        return json.loads(r.stdout) if "--json" in args else r.stdout

    def on_disk(self, path):
        try:
            return (self.root / path).read_bytes()
        except OSError:
            return None

    def committed(self, path):
        r = subprocess.run(["git", "-C", str(self.root), "show", "HEAD:" + path], capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def whole(self, but=""):
        """Both programs and every part are this Garrick's, on disk and in the last commit, and nothing waits for a commit, `but` this file."""
        for path, data in self.new.items():
            self.assertEqual(data, self.on_disk(path), path)
            self.assertEqual(data, self.committed(path), path)
        self.assertEqual([], [x for x in self.git(self.root, "status", "--porcelain").splitlines() if not but or not x.endswith(" " + but)])

    def waits(self, result, main):
        held = dict(result["skipped"])
        self.assertIn(main, held)
        self.assertTrue(held[main].startswith(update.PART_HELD), held[main])
        self.assertEqual(self.old[main], self.on_disk(main))
        self.assertEqual("waits", update.skip_group(main, held[main]))
        self.assertIn(WAITS_ONE, [n["say"] for n in result["short"]["needs"]])
        self.assertFalse(result["short"]["good"])
        return held[main]

    def hooks(self):
        return {p: (p.read_bytes(), p.stat().st_mode) for top in ("Zones/Work", "Wikis", "Zones/Personal")
                for p in sorted((self.root / top / ".git" / "hooks").glob("*")) if p.is_file() and not p.name.endswith(".sample")}

    def old_hook(self):
        """Zones/Work's commit hook as an older Garrick wrote it: an update refreshes it."""
        hook = self.root / "Zones" / "Work" / ".git" / "hooks" / "pre-commit"
        hook.write_text(hook.read_text() + "# an older one\n")
        return hook

    def commit_runs_the_check(self):
        """A commit in a zone goes through its hook, which runs the workspace's check.py."""
        zone = self.root / "Zones" / "Work"
        (zone / "Inbox-note.md").write_text("A line.\n%s\n" % os.urandom(4).hex())
        self.git(zone, "add", "Inbox-note.md")
        r = subprocess.run(["git", "-C", str(zone), "commit", "-m", "a note"], capture_output=True, text=True, env=dict(os.environ, **case_env(self.base)))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-B", str(self.root / CHECK), "--root", str(self.root), "--walls-only"], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stderr)


class TestAWholeUpdate(Parts):
    def test_the_parts_and_their_programs_come_together(self):
        result = self.update("--apply", "--json")
        self.assertEqual([], result["skipped"])
        self.assertTrue(result["short"]["good"], result["short"])
        self.whole()
        self.commit_runs_the_check()
        self.assertFalse(self.update("--apply", "--json")["stamped"])

    def test_a_part_counts_only_when_this_garrick_ships_it(self):
        for part in PARTS:
            (self.src / source_of(part)).unlink()
        for main in (PAGE, CHECK):
            (self.src / source_of(main)).write_bytes(last_release(main) + b"\n# newer, and still with no parts\n")
        said = self.update("--json")
        self.assertNotIn("held", said)
        result = self.update("--apply", "--json")
        self.assertEqual({PAGE, CHECK}, set(result["done"]["replace"]) & {PAGE, CHECK})
        self.assertEqual([], result["skipped"])
        self.assertEqual([], [part for part in PARTS if self.on_disk(part)])

    def test_the_table_names_files_of_one_folder(self):
        for part, main in update.PARTS:
            self.assertEqual(Path(main).parent, Path(part).parent)
            self.assertTrue((REPO / source_of(main)).is_file(), main)


class TestOnlySomeFiles(Parts):
    def test_the_program_alone_waits(self):
        for main, parts in ((PAGE, PAGE_PARTS), (CHECK, [MORE])):
            with self.subTest(main):
                said = self.update("--json", "--only", main)
                self.assertEqual({main}, set(said["held"]))
                result = self.update("--apply", "--json", "--only", main)
                self.assertEqual(said["held"][main], self.waits(result, main))
                for part in parts:
                    self.assertIn(part, said["held"][main])
                    self.assertIsNone(self.on_disk(part))
        self.assertIn("--only", self.update("--help"))
        self.update("--apply")
        self.whole()

    def test_a_part_alone_is_written_and_the_program_follows_when_all_are_there(self):
        for n, part in enumerate(PAGE_PARTS):
            result = self.update("--apply", "--json", "--only", part)
            self.assertEqual([part], result["done"]["add"])
            self.assertEqual(self.old[PAGE], self.on_disk(PAGE))
            self.assertEqual(PAGE_PARTS[n + 1:], [x for x in PAGE_PARTS if x in self.update("--json", "--only", PAGE).get("held", {}).get(PAGE, "")])
        result = self.update("--apply", "--json", "--only", PAGE)
        self.assertEqual([PAGE], result["done"]["replace"])
        self.assertEqual([], result["skipped"])

    def test_the_program_with_its_part(self):
        result = self.update("--apply", "--json", "--only", "%s,%s" % (CHECK, MORE))
        self.assertEqual([], result["skipped"])
        self.assertEqual(self.new[CHECK], self.committed(CHECK))
        self.assertEqual(self.new[MORE], self.committed(MORE))


class TestAPartThatIsNotThere(Parts):
    def as_removed(self, *parts):
        """Parts an earlier update gave the workspace, and the user deleted."""
        stamp = self.stamp()
        for part in parts:
            stamp["files"][part] = sha(self.new[part])
        self.set_stamp(stamp)

    def test_a_part_the_user_removed_comes_back_by_name_only(self):
        self.as_removed(PAGE_PARTS[1])
        result = self.update("--apply", "--json")
        why = self.waits(result, PAGE)
        self.assertIn("You removed %s" % PAGE_PARTS[1], why)
        self.assertEqual(self.new[PAGE_PARTS[0]], self.on_disk(PAGE_PARTS[0]))
        self.assertEqual(self.new[CHECK], self.on_disk(CHECK))                  # the other program is not held for it
        self.waits(self.update("--apply", "--json"), PAGE)                      # nor does a second run write it
        result = self.update("--apply", "--json", "--only", "%s,%s" % (PAGE, PAGE_PARTS[1]))
        self.assertEqual([], result["skipped"])
        self.whole()

    def test_a_link_in_the_place_of_a_part(self):
        away = self.base / "away.py"
        for text, there in (("# nothing of Garrick's\n", True), (None, False)):
            with self.subTest(there=there):
                away.unlink() if away.exists() else None
                if there:
                    away.write_text(text)
                link = self.root / MORE
                if link.is_symlink():
                    link.unlink()
                link.symlink_to(away)
                self.commit(self.root, "a link of mine")
                result = self.update("--apply", "--json", "--only", "%s,%s" % (CHECK, MORE))
                self.waits(result, CHECK)
                if not there:
                    self.assertIn("link", dict(result["skipped"])[MORE])

    def test_another_file_under_the_name_of_a_part(self):
        """A file of the user's stands there: Garrick's goes beside it as .new, and the program waits until it is taken in, on a second run too."""
        (self.root / MORE).write_text("def mine():\n    pass\n")
        self.commit(self.root, "a file of mine")
        for run in (1, 2):
            with self.subTest(run=run):
                result = self.update("--apply", "--json")
                self.assertIn("Another version", self.waits(result, CHECK))
                self.assertEqual(self.new[MORE], self.on_disk(MORE + ".new"))
                self.assertEqual(self.new[PAGE], self.on_disk(PAGE))
        os.replace(self.root / (MORE + ".new"), self.root / MORE)
        self.commit(self.root, "merged")
        self.assertEqual([], self.update("--apply", "--json")["skipped"])
        self.whole()

    def test_a_part_the_user_edited_serves_when_it_has_every_function(self):
        self.update("--apply")
        mine = self.new[MORE] + b"\n# a line of mine\n"
        (self.root / MORE).write_bytes(mine)
        self.commit(self.root, "mine")
        more = self.src / source_of(MORE)
        main = self.src / source_of(CHECK)
        main.write_text(main.read_text() + "\n# the next Garrick\n")
        more.write_text(more.read_text() + "\n# the next Garrick\n")
        result = self.update("--apply", "--json")
        self.assertEqual([], result["skipped"])
        self.assertEqual(mine, self.on_disk(MORE))
        self.assertEqual(main.read_bytes(), self.on_disk(CHECK))
        # The one after it has a new function there, which the program calls: it waits for the merge.
        self.old[CHECK] = main.read_bytes()
        main.write_text(main.read_text() + "\n# and the one after it\n")
        more.write_text(more.read_text() + "\n\ndef newer_still():\n    pass\n")
        self.waits(self.update("--apply", "--json"), CHECK)

    def test_a_part_with_changes_not_committed(self):
        (self.root / MORE).write_text("def mine():\n    pass\n")
        said = self.update("--json")
        self.assertIn(CHECK, said["held"])
        self.git(self.root, "add", MORE)
        result = self.update("--apply", "--json")
        self.waits(result, CHECK)

    def test_a_program_not_committed_is_skipped_as_before(self):
        as_written = self.old[PAGE] + b"# as Garrick wrote it, and never committed\n"
        stamp = self.stamp()
        stamp["files"][PAGE] = sha(as_written)
        self.set_stamp(stamp)
        (self.root / PAGE).write_bytes(as_written)
        result = self.update("--apply", "--json")
        self.assertEqual(as_written, self.on_disk(PAGE))
        self.assertIn("not committed", dict(result["skipped"])[PAGE])
        self.assertEqual(self.new[PAGE_PARTS[0]], self.committed(PAGE_PARTS[0]))


class TestAProgramTheUserEdited(Parts):
    def setUp(self):
        super().setUp()
        for main in (PAGE, CHECK):
            self.old[main] += b"# a line of mine\n"
            (self.root / main).write_bytes(self.old[main])
        self.commit(self.root, "mine")

    def test_its_new_goes_beside_it_and_the_parts_are_installed(self):
        result = self.update("--apply", "--json")
        self.assertEqual([], result["skipped"])
        self.assertEqual({PAGE, CHECK}, set(result["done"]["merge"]))
        for main in (PAGE, CHECK):
            self.assertEqual(self.old[main], self.on_disk(main))
            self.assertEqual(self.new[main], self.committed(main + ".new"))
        for part in PARTS:
            self.assertEqual(self.new[part], self.committed(part))
        self.commit_runs_the_check()

    def test_its_new_waits_too_while_a_part_is_not_there(self):
        """Merged, it would be the program without its part. It is offered again by the update that has the part."""
        result = self.update("--apply", "--json", "--only", PAGE)
        self.waits(result, PAGE)
        self.assertIsNone(self.on_disk(PAGE + ".new"))
        result = self.update("--apply", "--json")
        self.assertEqual({PAGE, CHECK}, set(result["done"]["merge"]))


class TestTheCheckThatWaits(Parts):
    def setUp(self):
        super().setUp()
        stamp = self.stamp()
        stamp["files"][MORE] = sha(self.new[MORE])          # removed by the user
        self.set_stamp(stamp)

    def test_the_hooks_are_from_the_check_that_is_there_and_work(self):
        whole = self.hooks()
        self.old_hook()
        (self.root / "Wikis" / ".git" / "hooks" / "pre-commit").unlink()
        said = self.update("--json")
        self.assertEqual(([], ""), (said["hooks"], said["wiki_hook"]))
        text = self.update()
        self.assertNotIn("Wall check:", text)
        self.assertIn("  %s  (waits: %s)" % (CHECK, said["held"][CHECK]), text)
        result = self.update("--apply", "--json")
        self.assertIn("Until then the commit hooks run the check.py you have", self.waits(result, CHECK))
        self.assertEqual(([], []), (result["hooks"], result["hooks_added"]))         # this Garrick's own refresh waits
        self.assertEqual(whole, self.hooks())                                        # the workspace's own check put both right
        self.commit_runs_the_check()
        # Once the part is back, the same update goes on and refreshes them.
        self.old_hook()
        result = self.update("--apply", "--json", "--only", "%s,%s" % (CHECK, MORE))
        self.assertEqual(["Work"], result["hooks"])
        self.assertEqual(whole, self.hooks())
        self.commit_runs_the_check()

    def test_a_zone_with_no_hook_gets_one_that_refuses_a_commit_across_a_wall(self):
        zone = self.root / "Zones" / "Work"
        hook = zone / ".git" / "hooks" / "pre-commit"
        hook.unlink()
        result = self.update("--apply", "--json")
        self.waits(result, CHECK)
        self.assertTrue(hook.is_file(), "the zone has no wall check while check.py waits")
        other = self.root / "Zones" / "Personal" / "House" / "House.md"
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text("---\ntype: project\nzone: Personal\n---\n# House\n")
        (zone / "Cedar").mkdir()
        (zone / "Cedar" / "crossing.md").write_text("See [[Zones/Personal/House/House]].\n")
        self.git(zone, "add", "Cedar")
        r = subprocess.run(["git", "-C", str(zone), "commit", "-m", "x"], capture_output=True, text=True, env=dict(os.environ, **case_env(self.base)))
        self.assertNotEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("Commit refused", r.stdout + r.stderr)
        self.assertEqual(self.old[CHECK], self.on_disk(CHECK))

    def test_the_short_report_counts_it_with_the_rest(self):
        stamp = self.stamp()
        stamp["files"][PAGE_PARTS[2]] = sha(self.new[PAGE_PARTS[2]])
        self.set_stamp(stamp)
        out = self.update("--apply")
        self.assertIn("- " + WAITS_MANY % 2, out)
        self.assertNotIn("All good.", out)
        details = self.update("--details")
        self.assertIn("Skipped %s: %s (%s)" % (CHECK, update.PART_HELD, MORE), details)


class TestAnUpdateThatStops(Parts):
    """The update is ended after each file it writes, and before and after each commit, and is run again."""

    def stopped(self, at, *args):
        r = subprocess.run([sys.executable, "-c", STOPPED, str(self.src), at, str(self.root), "--apply", *args], capture_output=True, text=True,
                           env=dict(os.environ, **case_env(self.base)), cwd=str(self.base))
        self.assertIn(r.returncode, (0, 9), r.stdout + r.stderr)
        return r.returncode == 9

    def never_without_its_parts(self, read):
        for main, parts in ((PAGE, PAGE_PARTS), (CHECK, [MORE])):
            if read(main) == self.new[main]:
                for part in parts:
                    self.assertEqual(self.new[part], read(part), "%s is there without %s" % (main, part))
            else:
                self.assertEqual(self.old[main], read(main))

    def test_wherever_it_stops(self):
        before = self.base / "before"
        shutil.copytree(self.root, before, symlinks=True)
        steps = 0
        for kind in ("write", "commit", "committed"):
            for n in range(1, 30):
                with self.subTest(stop="%s %d" % (kind, n)):
                    shutil.rmtree(self.root)
                    shutil.copytree(before, self.root, symlinks=True)
                    if not self.stopped("%s %d" % (kind, n)):
                        break
                    steps += 1
                    self.never_without_its_parts(self.on_disk)
                    self.never_without_its_parts(self.committed)
                    self.commit_runs_the_check()
                    said = self.update("--json")
                    self.assertNotIn("held", said)
                    self.assertEqual([], said["uncommitted"])
                    result = self.update("--apply", "--json")
                    self.assertEqual([], result["skipped"])
                    self.assertTrue(result["short"]["finished"], result["short"])
                    # Stopped between the stamp's write and its commit, the next update finds the stamp as it would write it, and leaves it
                    # for the user to commit, as every release before did.
                    self.whole(but=STAMP if (kind, n) in (("write", 7), ("commit", 2)) else "")
            else:
                self.fail("the update never came to its end")
        self.assertGreaterEqual(steps, 10)           # four parts, two programs, the stamp and the report; two commits

    def test_a_refused_commit_puts_everything_back(self):
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.update("--apply", "--json", rc=1)
        self.assertFalse(result["short"]["finished"])
        for main in (PAGE, CHECK):
            self.assertEqual(self.old[main], self.on_disk(main))
        for part in PARTS:
            self.assertIsNone(self.on_disk(part))
        hook.unlink()
        self.assertEqual([], self.update("--apply", "--json")["skipped"])
        self.whole()


if __name__ == "__main__":
    import unittest
    unittest.main()
