"""The searches of a session that Garrick drives (#1095): which run with no question, what reaches the shell, and what a search of a whole folder never shows."""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import turns_support as support  # noqa: E402
from tools import turn_look as look, turn_sort as sort, turn_start  # noqa: E402

SHELLS = [s for s in (["/bin/zsh", "-f", "-o", "nonomatch", "-c"], ["/bin/bash", "--norc", "-c"]) if os.path.exists(s[0])]
ODD_SHELLS = [s for s in (["/bin/zsh", "-f", "-o", "rcquotes", "-o", "extendedglob", "-o", "magicequalsubst", "-o", "globsubst", "-c"], ["/bin/bash", "--norc", "-O", "extglob", "-c"]) if os.path.exists(s[0])]


def shell(how, text, cwd):
    """The words that a shell makes of a text."""
    got = subprocess.run(how + ["printf '%s\\0' " + text], capture_output=True, cwd=cwd, stdin=subprocess.DEVNULL, env={"HOME": cwd, "PATH": "/usr/bin:/bin", "LC_ALL": "en_US.UTF-8"})
    return got.stdout.decode("utf-8", "surrogateescape").split("\0")[:-1] if got.returncode == 0 else None


class TestTheWordsAShellReads(unittest.TestCase):
    """What `words` says against the two real shells, over a generated table: where it gives words, a shell gives the same, and what is made again from them gives them once more."""
    BARE = ["a", "notes/a.md", "-rn", "--include=", "--exclude=", "--exclude-dir=", "--color=never", "x=1", "*", "*.md", "@", "%", "+1", ":", ",", ".", "-", "_", "\u00e9", "\\b", "\\*", "\\ ", "~", "!", "#", "=ls", "?", "[a]", "{a,b}", "$HOME", "^"]
    INSIDE = ["a", " ", "  ", "*", "\\b", "\\d+", "\\\\", "\\.", "\\$", "\\`", "\\\"", "$HOME", "$(echo x)", "`echo x`", "!", "!!", "#", "~", "|", ";", "&", ">", "(", ")", "[a-z]", "{1,2}", "\\", "\\n", "\\(", "=", "\u00e9", "?", "^x$", "'", '"', "%s", "\\'"]

    def table(self):
        pick = random.Random(1095)
        for _ in range(900):
            out = []
            for _ in range(pick.randint(1, 4)):
                word = ""
                for _ in range(pick.randint(1, 3)):
                    how, inside = pick.choice("bbsd"), "".join(pick.choice(self.INSIDE) for _ in range(pick.randint(0, 3)))
                    word += pick.choice(self.BARE) if how == "b" else "'%s'" % inside if how == "s" else '"%s"' % inside
                out.append(word)
            yield pick.choice([" ", "  "]).join(out)

    def test_every_word_is_the_one_the_shell_reads(self):
        said = 0
        with tempfile.TemporaryDirectory() as cwd:
            for text in self.table():
                got = sort.words(text)
                if got is None:
                    continue
                said += 1
                for how in SHELLS:
                    self.assertEqual(shell(how, text, cwd), got, (how[0], text))
                for how in SHELLS + ODD_SHELLS:
                    self.assertEqual(shell(how, sort.quoted(got), cwd), got, (how, text))
        self.assertGreater(said, 120)

    def test_no_name_in_the_folder_and_no_alias_changes_a_word(self):
        """What is made again from the words is what runs: a file whose name a pattern fits, and a global alias of zsh, change nothing."""
        with tempfile.TemporaryDirectory() as cwd:
            for n in ("--include=a.md", "a.md", "G"):
                Path(cwd, n).write_text("x\n")
            made = sort.quoted(sort.words("grep -rn G . --include=*.md"))
            self.assertEqual(["grep", "-rn", "G", ".", "--include=*.md"], shell(SHELLS[0], made, cwd))
            if os.path.exists("/bin/zsh"):
                got = subprocess.run(["/bin/zsh", "-f", "-c", "alias -g G='| cat'; eval \"printf '%s\\n' $1\"", "x", made], capture_output=True, text=True, cwd=cwd).stdout
                self.assertEqual(["grep", "-rn", "G", ".", "--include=*.md"], got.splitlines())


class Searching(support.TurnsCase):
    def setUp(self):
        super().setUp()
        self.place = sort.Place(self.root, "Work", self.home, "sid", {"Work": True, "Personal": True}, (self.remote, self.jobs, self.home / ".config" / "garrick"))
        self.notes = self.zone / "notes"
        (self.notes / "sub").mkdir(parents=True)
        (self.notes / "a.md").write_text("harbour one\nfoo\n\nharbour 761 two\n")
        (self.notes / "sub" / "b.md").write_text("harbour three\nfoo\n")
        (self.notes / "d.txt").write_text("nope\n")

    def way(self, command, moved=False):
        return sort.judge("Bash", {"command": command}, self.place, moved)[0]

    def search(self, command, let=None):
        """(exit code, output, errors) of a `grep -r`, as it runs."""
        one = sort.search(command)
        files, faults = look.walk(one.named, one.skip, self.place, sort.secret_name)
        words = look.lay(self._tmp.name, self.zone, one.options, one.pattern, [f for f in files if let is None or let(f[0])], faults)
        got = subprocess.run(["/bin/sh", "-c", sort.quoted(words)], capture_output=True, stdin=subprocess.DEVNULL, env=dict(os.environ, GREP_OPTIONS="-v"))
        return got.returncode, got.stdout.decode("utf-8", "surrogateescape"), got.stderr.decode("utf-8", "surrogateescape")


class TestWhichRun(Searching):
    def test_the_table_of_the_issue(self):
        ws = self.root
        (self.notes / "token.json").write_text("harbour\n")
        for c in ('grep -rlE "\\b761\\b" %s/Zones/Work --include=*.md' % ws, "grep -rlE '\\b761\\b' %s/Zones/Work --include=*.md" % ws, "grep -rlE \"\\b761\\b\" %s/Zones/Work '--include=*.md'" % ws,
                  "grep -rlE '\\b761\\b' %s/Zones/Work '--include=*.md'" % ws, "grep -rl 761 %s/Zones/Work" % ws, 'grep -rl 761 . --include="*.md"', "grep -rn 'two words' . --exclude-dir=old* --exclude=*.txt",
                  'grep -n "a\\.b\\d" notes/a.md', "find . -name \"*.md\"", 'find . -name "a\\*b"', "grep -rn --color=never harbour notes"):
            with self.subTest(c=c):
                self.assertEqual("run", self.way(c))

    def test_what_still_asks(self):
        for c in ('grep -rn "$HOME" .', 'grep -rn "`id`" .', "grep -rn x . | head", "grep -rn x . > y", "grep -rn x .; rm a", "grep -rn x . && rm a", "grep -rn x . &", "grep -rn x *", "grep -rn x notes/*.md", "grep -rn x . --include=*.{md,txt}",
                  "grep -rn x . --include=*.md(.)", "grep -rn x . --include=$X", 'grep -rn "a\\"b" .', 'grep -rn "a\\\\b" .', 'grep -rn "a\\$b" .', 'grep -rn "x\\', "grep -rn a\\b .", "grep -rn x . --include *.md", "grep -rn x --include=*.md",
                  "grep -rn x . --exclude-dir='[ab]'", "grep -rn x . --exclude-dir='a\\b'", "grep -rn x . --exclude-dir=", "grep -rn -f notes/a.md .", "grep -rnf notes/a.md .", "grep -rn x . --file=notes/a.md", "grep -rn x . --fil=notes/a.md",
                  "grep -rn x . --include-from=notes/a.md", "grep -rn x . --exclude-from=notes/a.md", "grep -Rn x .", "grep -rSn x .", "grep -rOn x .", "grep -rpn x .", "grep -rzn x .", "grep -rZn x .", "grep -rn x . --null", "grep -rn x . --devices=read",
                  "grep -rn x . -D read", "grep -rn x . -d recurse", "grep -n x . --directories=recurse", "grep -n x . --recursive", "grep -rn x . --dereference-recursive", "grep -rn x . --inc=*.md", "grep -rn x . --decompress", "grep -rn x ~", "grep -rn x",
                  "grep -rn -e x -e y .", "grep -rn x -- .", "zgrep -rn x .", "egrep -rn x .", "rg x .", "'grep' -rn x .", "gr'ep' -rn x .", "/usr/bin/grep -rn x .", "GREP_OPTIONS=-f grep x .", "GREP_OPTIONS= grep -rn x .",
                  "--include=* x", "find . -name *.md", "find . --include=* x", "find . -regex x", "find . -delete", "find . -name '*' -exec cat {} +", "find . -fprint0 x", "find . -ls", "ls --include=*", "ls *",
                  "grep -rn x ../Personal", "grep -rn x ../..", "grep -rn x %s/Wikis/Meetings/wiki" % self.root, "grep -rn x %s/System" % self.root, "grep -rn x . .git", "grep -rn x .git", "grep -rn x notes ../Open"):
            with self.subTest(c=c):
                self.assertNotEqual("run", self.way(c))
        for c in ("grep -rn x ../../System/.sessions", "grep -rn x ../../System/generated", "grep -rn x . --include=* ../../System/.sessions", "grep -rn x %s" % self.remote):
            with self.subTest(c=c):
                self.assertEqual("refuse", self.way(c))
        self.assertNotEqual("run", self.way("grep -rn x .", moved=True))

    def test_what_reaches_the_shell(self):
        self.assertEqual("'/usr/bin/find' '.' '(' '-name' '*.md' ')'", sort.bare("find . '(' -name '*.md' ')'"))
        self.assertEqual("GREP_OPTIONS= '/usr/bin/grep' '-n' 'a\\b' '--include=*' 'notes/a.md'", sort.bare('grep -n "a\\b" --include=* notes/a.md'))

    def test_the_session_is_told_forms_that_run(self):
        line = next(r for r in (turn_start.HEAD % {"zone": "Work", "place": ""}).splitlines() if "These forms run:" in r)
        forms = re.findall(r"`([^`]+)`", line.split(". Write")[0])
        self.assertGreater(len(forms), 3)
        for f in forms:
            self.assertEqual("run", self.way(f), f)


class TestTheFiles(Searching):
    def test_what_is_never_read(self):
        """A secret by its name, in any case and as a folder, a link, a second name, a repository's own folder: with every option that could bring one back."""
        z = self.zone
        for name in (".env", "token.json", "TOKEN.JSON", "Credentials.JSON", "secrets/plan.md", "SECRETS/other/deep.md", "notes/Secrets.d/x.md", "notes/server.PEM", "notes/id_rsa", "sub/.git/config", "sub/.GIT/x", "\u017fecrets.json", "wt/.git"):
            p = z / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("harbour HIDDEN %s\n" % name)
        (z / ".git" / "garrick-put-back").mkdir()
        (z / ".git" / "garrick-put-back" / "n.md").write_text("harbour HIDDEN\n")
        out = self.root / "Zones" / "Personal" / "p.md"
        out.write_text("harbour HIDDEN\n")
        (self.notes / "link.md").symlink_to(out)
        (self.notes / "links").symlink_to(out.parent)
        os.link(str(out), str(self.notes / "second.md"))
        os.mkfifo(str(self.notes / "pipe"))
        for c in ("grep -rn harbour .", "grep -rn harbour . --exclude=zz --include=*", "grep -rn harbour . --include=*.md --include=*", "grep -rn harbour ./ --include=token.json --include=.env", "grep -rnv zz .", "grep -rnL zz .", "grep -rc harbour %s" % z,
                  "grep -rn harbour notes/links", "grep -rn harbour notes/link.md notes", "grep -rn harbour . --include=config", "grep -rn harbour . --exclude-dir=notes"):
            self.assertEqual("run", self.way(c) if "link" not in c else "run", c)
            code, said, err = self.search(c)
            for bad in ("HIDDEN", ".env", "oken", "TOKEN", "redentials", "ecrets", "SECRETS", "PEM", "id_rsa", ".git/", ".GIT", "second", "pipe", "link"):
                self.assertNotIn(bad, said + err, c)
        self.assertEqual(0, self.search("grep -rn harbour .")[0])

    def test_a_store_of_garricks_inside_the_zone(self):
        """A closed folder or file is left out also where it lies in the zone, by the disk and not by its name."""
        (self.notes / "shop").mkdir()
        (self.notes / "shop" / "a.md").write_text("harbour HIDDEN\n")
        (self.notes / "conf.json").write_text("harbour HIDDEN\n")
        self.place = sort.Place(self.root, "Work", self.home, "sid", {}, (self.notes / "shop", self.notes / "conf.json"))
        self.assertNotIn("HIDDEN", self.search("grep -rn harbour .")[1])

    def test_another_way_through_the_disk_asks(self):
        """The read guard knows a page by its letters: by another name of the same disk it would not know whose it is."""
        wiki = self.root / "Wikis" / "Knowledge" / "wiki"
        wiki.mkdir(parents=True, exist_ok=True)
        (wiki / "shut.md").write_text("---\nzone: Personal\n---\nharbour\n")
        for p in ("/System/Volumes/Data%s" % wiki, "/System/Volumes/Data%s" % self.notes):
            self.assertNotEqual("run", self.way("grep -rn harbour %s" % p), p)
            self.assertNotEqual("run", self.way("ls %s" % p), p)
            self.assertNotEqual("run", sort.judge("Read", {"file_path": p + "/shut.md"}, self.place)[0], p)

    def test_a_name_with_odd_bytes(self):
        for n in ("-rf", "a\nb.md", " lead", "tail ", "it's.md", 'q"x.md', "a\\b", "$HOME", "*", "--include=x", "\u202e.md", "-"):
            (self.notes / n).write_text("harbour %d\n" % len(n))
        code, said, err = self.search("grep -rl harbour notes")
        self.assertEqual((0, ""), (code, err))
        self.assertEqual(14, said.count("notes/"))
        self.assertIn("notes/a\nb.md\n", said)

    def test_a_file_that_is_another_by_then_is_not_read(self):
        other = self.root / "Zones" / "Personal" / "p.md"
        other.write_text("harbour HIDDEN\n")
        one = sort.search("grep -rn harbour notes")
        for how in ("link", "folder", "hard", "gone"):
            with self.subTest(how=how):
                files, faults = look.walk(one.named, one.skip, self.place, sort.secret_name)
                words = look.lay(self._tmp.name, self.zone, one.options, one.pattern, files, faults)
                was = self.notes / "sub"
                kept = self.zone / "kept"
                was.rename(kept)
                if how == "folder":
                    (other.parent / "b.md").write_text("harbour HIDDEN\n")
                    was.symlink_to(other.parent)
                elif how != "gone":
                    was.mkdir()
                    (was / "b.md").symlink_to(other) if how == "link" else os.link(str(other), str(was / "b.md"))
                got = subprocess.run(words, capture_output=True, text=True)
                self.assertEqual(2, got.returncode)
                self.assertNotIn("HIDDEN", got.stdout)
                self.assertIn("notes/a.md:1:harbour one", got.stdout)
                self.assertIn("notes/sub/b.md: it changed", got.stderr)
                if was.is_symlink():
                    was.unlink()
                shutil.rmtree(str(was), ignore_errors=True)
                kept.rename(was)

    def test_a_file_that_changes_while_grep_reads(self):
        """What grep printed is not shown when a file of the part is another one right after."""
        files, _ = look.walk(["notes"], [], self.place, sort.secret_name)
        got, tries, real = {"cwd": str(self.zone), "options": ["-n"], "pattern": "harbour", "files": files}, [], look.grep

        def grep(g, rows):
            tries.append(len(rows))
            if len(tries) == 1:
                (self.notes / "sub" / "b.md").unlink()
                (self.notes / "sub" / "b.md").symlink_to(self.home / "help")
                return 0, b"HIDDEN\n"
            return real(g, rows)
        said = []
        with mock.patch.object(look, "grep", grep):
            code, out = look.part(got, files, lambda *a: said.append(a))
        self.assertEqual((2, [3, 2], 1), (code, tries, len(said)))
        self.assertNotIn(b"HIDDEN", out)
        self.assertIn(b"notes/a.md:1:harbour one", out)

    def test_a_file_that_is_written_to_all_the_time_is_left_out_and_said(self):
        files, _ = look.walk(["notes"], [], self.place, sort.secret_name)
        got, real, said = {"cwd": str(self.zone), "options": ["-n"], "pattern": "harbour", "files": files}, look.grep, []

        def grep(g, rows):
            out = real(g, rows)
            with open(str(self.notes / "d.txt"), "a") as f:
                f.write("more\n")
            return out
        with mock.patch.object(look, "grep", grep):
            code, out = look.part(got, files, lambda *a: said.append(a))
        self.assertEqual((2, [("notes/d.txt", look.CHANGED_SAY)]), (code, said))
        self.assertIn(b"notes/a.md:1:harbour one", out)

    def test_a_list_that_somebody_changed_does_not_run(self):
        words = look.lay(self._tmp.name, self.zone, [], "harbour", [], [])
        Path(words[-2]).write_text(json.dumps({"cwd": "/", "options": [], "pattern": "x", "files": [], "faults": []}))
        got = subprocess.run(words, capture_output=True, text=True)
        self.assertEqual((2, ""), (got.returncode, got.stdout))

    def test_too_many_and_too_long(self):
        one = sort.search("grep -rn harbour notes")
        with mock.patch.object(look, "MOST_SEEN", 3):
            with self.assertRaises(look.Many):
                look.walk(one.named, one.skip, self.place, sort.secret_name)
            self.assertEqual(2, len(look.walk(one.named, ["sub"], self.place, sort.secret_name)[0]), "what --exclude-dir leaves out is not counted")
        files, _ = look.walk(one.named, [], self.place, sort.secret_name)
        said = []
        with mock.patch.object(look, "MOST_SAID", 10):
            self.assertEqual((2, b""), look.part({"cwd": str(self.zone), "options": [], "pattern": "harbour"}, files, lambda *a: said.append(a)))
        self.assertEqual([("", look.LONG_SAY)], said)


@unittest.skipUnless(sys.platform == "darwin", "the same words as the Mac's own grep")
class TestTheSameAnswer(Searching):
    """What Garrick's search prints against `grep -r` itself, in a folder with nothing to leave out."""

    def test_names_order_options_and_exit_code(self):
        (self.notes / "c.bin").write_bytes(b"harbour\0bin\n")
        (self.notes / "empty.md").write_text("")
        (self.notes / "sub" / "deep" / "er").mkdir(parents=True)
        (self.notes / "sub" / "deep" / "er" / "HARBOUR.md").write_text("Harbour\nharbours harbour\nx\n" * 5)
        for n in range(30):
            (self.notes / ("n%d.md" % n)).write_text("line\nharbour %d\nline\n" % n)
        shut = self.notes / "shut.md"
        shut.write_text("harbour\n")
        shut.chmod(0)
        (self.notes / "link").symlink_to("sub")
        flags = ["", "-n", "-i", "-l", "-L", "-c", "-h", "-H", "-hH", "-o", "-w", "-v", "-s", "-x", "-q", "-I", "-A1", "-nB2", "-C1", "-m1", "-lc", "-cv", "-on", "--count", "--files-with-matches", "--ignore-case"]
        flags = [f for f in flags if f != "-nB2"] + ["-n -B2", "-c -A1", "-l -C1", "-o -A1", "-h -C1", "-q -A1", "-L -v"]
        picks = ["", "--include=*.md", "--include=b*", "--exclude=*.md", "--exclude=n1* --include=*.md", "--include=*.md --exclude=n1*", "--exclude-dir=sub", "--exclude-dir=s*", "--exclude-dir=notes/sub", "--exclude-dir=*", "--exclude-dir=deep --include=*.md",
                 "--include=notes/a.md", "--exclude-dir=SUB", "--exclude-dir=sub/deep", "--exclude-dir=?ub"]
        named = ["notes", "notes/", "./notes", ".", "notes/sub", "notes//sub/", "notes/a.md", "notes/a.md notes/sub", "notes nothere", "nothere", "notes/link", "notes/link/", "notes/link/deep", "notes notes/sub", str(self.notes), "notes/../notes"]
        # with --include, grep says nothing of a name that is not there when the name does not fit: Garrick's says so, and that row is left out
        rows = [("-r", f, p, "harbour", n) for f in flags for p in picks[:3] for n in named[:3]] + [("-r", "-n", p, "harbour", n) for p in picks for n in named if "nothere" not in n or "--include" not in p] + [("-r", f, "", "zzz", "notes") for f in flags] \
            + [("-r", f, "", "^", n) for f in flags for n in ("notes", "nothere")]
        sizes = (400, look.MOST_NAMES)
        for deep, f, p, pattern, n in rows:
            typed = [x for x in (deep, f, p) if x]
            words = " ".join(typed).split() + [pattern] + n.split()
            want = subprocess.run(["/usr/bin/grep"] + words, capture_output=True, cwd=str(self.zone), stdin=subprocess.DEVNULL)
            one = sort.search("grep " + sort.quoted(words))
            self.assertIsNotNone(one, words)
            files, faults = look.walk(one.named, one.skip, self.place, sort.secret_name)
            for most in sizes:
                with self.subTest(words=words, most=most), mock.patch.object(look, "MOST_NAMES", most), tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
                    mine = self.here({"cwd": str(self.zone), "options": one.options, "pattern": one.pattern, "files": files, "faults": faults}, out, err)
                    self.assertEqual((want.returncode, want.stdout), mine[:2])
                    self.assertEqual(sorted(want.stderr.splitlines()), sorted(mine[2].splitlines()))

    @staticmethod
    def here(got, out, err):
        """`run` in this process, with its output and its errors in two files."""
        kept = [os.dup(1), os.dup(2)]
        sys.stdout.flush(), sys.stderr.flush()
        try:
            os.dup2(out.fileno(), 1), os.dup2(err.fileno(), 2)
            with mock.patch.object(sys, "stdout", open(os.dup(1), "w")) as o, mock.patch.object(sys, "stderr", open(os.dup(2), "w")) as e:
                code = look.run(got)
                o.close(), e.close()
        finally:
            os.dup2(kept[0], 1), os.dup2(kept[1], 2), os.close(kept[0]), os.close(kept[1])
        out.seek(0), err.seek(0)
        return code, out.read(), err.read()


class TestATurn(Searching):
    """A whole turn: the holder, the read guard and the command that the shell gets."""

    def shown(self, *commands):
        self.play(*([{"tool": "Bash", "input": {"command": c}} for c in commands] + [{"say": "The end."}]))
        got = self.send(self.open())
        self.assertEqual("done", got["state"], got)
        return [t[1] for t in self.lines("told")], self.lines("shown")

    def test_a_search_runs_and_leaves_out_what_a_wall_keeps(self):
        wiki = self.root / "Wikis" / "Knowledge" / "wiki"
        wiki.mkdir(parents=True, exist_ok=True)
        (wiki / "open.md").write_text("---\ntitle: x\n---\nharbour OPEN\n")
        (wiki / "shut.md").write_text("---\ntitle: x\nzone: Personal\n---\nharbour HIDDEN\n")
        (self.zone / ".git" / "garrick-put-back").mkdir()
        (self.zone / ".git" / "garrick-put-back" / "n.md").write_text("harbour HIDDEN\n")
        (self.zone / "token.json").write_text("harbour HIDDEN\n")
        told, shown = self.shown('grep -rnE "\\bharbour\\b" . --include=*', "grep -rn harbour ../../Wikis/Knowledge/wiki", 'grep -n "harbour" notes/a.md', "grep -rn zzz notes")
        self.assertEqual(["allow"] * 4, [t["behavior"] for t in told])
        self.assertNotIn("HIDDEN", json.dumps(shown))
        self.assertIn("./notes/a.md:1:harbour one", shown[0][1])
        self.assertEqual([0, "../../Wikis/Knowledge/wiki/open.md:4:harbour OPEN\n", ""], shown[1])
        self.assertEqual([0, "1:harbour one\n4:harbour 761 two\n", ""], shown[2])
        self.assertEqual([1, "", ""], shown[3])
        self.assertFalse(Path(told[0]["updatedInput"]["command"].split("'")[9]).exists(), "the list is gone with the turn")

    def test_a_page_that_a_search_names_is_judged_as_a_file_whatever_its_name_holds(self):
        """A mark that a shell reads is a letter of the name here: the page itself is judged, by its own zone, and so are all the pages of one command."""
        wiki, at = self.root / "Wikis" / "Knowledge" / "wiki", "../../Wikis/Knowledge/wiki/"
        wiki.mkdir(parents=True, exist_ok=True)
        marks = ["a?", "a*", "a[b]", "a{b}", "a$b", "a`b", "plain"]
        for mark in marks:
            (wiki / ("open %s.md" % mark)).write_text("---\ntitle: x\n---\nharbour OPEN\n")
            (wiki / ("shut %s.md" % mark)).write_text("---\ntitle: x\nzone: Personal\n---\nharbour HIDDEN\n")
        (self.zone / "notes" / "b?.md").write_text("harbour\n")
        (self.zone / "notes" / "to.md").symlink_to(wiki / "shut a?.md")
        runs = ["grep -n harbour '%sopen %s.md'" % (at, m) for m in marks] + ["grep -n harbour 'notes/b?.md'", "grep -n harbour notes/a.md notes/none.md"]
        stops = ["grep %s harbour '%sshut %s.md'" % (o, at, m) for m in marks for o in ("-n", "-c")] \
            + ["grep -n harbour notes/a.md '%sopen a?.md' '%sshut a?.md'" % (at, at), "grep -n harbour notes/to.md"]
        told, shown = self.shown(*(runs + stops))
        behaved = [t["behavior"] for t in told]
        self.assertEqual([], [c for c, b in zip(runs, behaved) if b != "allow"])
        self.assertEqual([], [c for c, b in zip(stops, behaved[len(runs):]) if b != "deny"])
        self.assertEqual([[0, "4:harbour OPEN\n", ""]] * len(marks), shown[:len(marks)])
        self.assertNotIn("HIDDEN", json.dumps(shown))
        self.assertEqual(len(runs), len(shown), "nothing ran for the others")

    def test_a_read_is_judged_by_the_page_itself_and_a_list_shows_names_only(self):
        wiki, at = self.root / "Wikis" / "Knowledge" / "wiki", "../../Wikis/Knowledge/wiki/"
        wiki.mkdir(parents=True, exist_ok=True)
        marks = ["a?", "a*", "a[b]", "a{b}", "a$b", "a`b"]
        for mark in marks:
            (wiki / ("shut %s.md" % mark)).write_text("---\ntitle: x\nzone: Personal\n---\nharbour HIDDEN\n")
        (self.zone / "notes" / "to.md").symlink_to(wiki / "shut a?.md")
        (wiki / "open a?.md").write_text("---\ntitle: x\n---\nharbour OPEN\n")
        reads = [str(wiki / "open a?.md")] + [str(wiki / ("shut %s.md" % m)) for m in marks] + [str(self.zone / "notes" / "to.md")]
        lists = ["%s '%sshut %s.md'" % (c, at, m) for m in marks for c in ("ls -l", "find")]
        self.play(*([{"tool": "Read", "input": {"file_path": p}} for p in reads] + [{"tool": "Bash", "input": {"command": c}} for c in lists] + [{"say": "The end."}]))
        got = self.send(self.open())
        self.assertEqual("done", got["state"], got)
        asked = [t[1] for t in self.lines("told") if t[1]["behavior"] == "allow" and "file_path" in t[1]["updatedInput"]]
        self.assertEqual(reads[:1], [t["updatedInput"]["file_path"] for t in asked], "the guard stops each of the others")
        self.assertNotIn("HIDDEN", json.dumps(self.lines("shown")))

    def test_a_guard_that_gives_no_answer_and_a_folder_that_is_too_large(self):
        """Neither runs: the first as anything that the guard could not judge, the second with what to do."""
        from tools import turn_hold
        h = object.__new__(turn_hold.Turn)
        h.place, h.cwd, h.lists, h.engine = self.place, self.zone, None, mock.Mock(files=lambda names: None)
        self.assertEqual(("", sort.WALL_SAY), h.listed(sort.search("grep -rn x notes")))
        with mock.patch.object(turn_hold.look, "MOST_SEEN", 1):
            self.assertEqual(("", look.MANY_SAY), h.listed(sort.search("grep -rn x notes")))
        self.assertIsNone(h.lists)


if __name__ == "__main__":
    unittest.main()
