"""What a session that Garrick drives asks, and who can say yes (#1018), W2 and W3. See turns_support."""

from __future__ import annotations

import contextlib
import fcntl
import http.server
import json
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import turns_support as support  # noqa: E402
from remote_fixture import mod  # noqa: E402
from tools import common, session_state, turn_copy, turn_hold, turn_record as tr, turn_sort as sort, turn_start, turn_tell, turn_words as words, turns  # noqa: E402

sys.path.insert(0, str(support.support.REPO / "extras" / "status"))
sys.path.insert(0, str(support.support.REPO / "extras" / "fetch"))


class Sorting(support.TurnsCase):
    def setUp(self):
        super().setUp()
        self.place = sort.Place(self.root, "Work", self.home, "sid", {"Work": True, "Personal": True}, (self.remote, self.jobs, self.home / ".config" / "garrick"))
        (self.zone / "notes").mkdir()
        self.note = self.zone / "notes" / "a.md"
        self.note.write_text("old text\n")

    def way(self, tool, **given):
        return sort.judge(tool, given, self.place)[0]


class TestCommands(Sorting):
    def test_the_plain_ones_run(self):
        for c in ("ls notes", "ls -la notes", "ls %s" % self.zone, "find notes -name '*.md'", "find . -type f -maxdepth 2", "grep -rn 'old text' notes", 'grep -i "old" notes/a.md',
                  "grep -c old notes/a.md", "find notes -name a.md -o -name b.md", "ls %s/System/skills" % self.root):
            with self.subTest(c=c):
                self.assertEqual("run", self.way("Bash", command=c))

    def test_all_others_ask(self):
        for c in ("rm notes/a.md", "python3 x.py", "make all", "sed -i '' s/a/b/ notes/a.md", "git push", "git status", "cat notes/a.md", "echo x", "", " ", "ls", "pwd",
                  "find notes -delete", "find notes -exec rm {} ;", "find notes -execdir rm {} +", "find notes -ok rm", "find notes -fprint x", "find notes -fls x", "find -L notes", "find notes -newerXY x",
                  "find notes -name '*.md' -delete", "find notes -files0-from x", "find -f x notes", "find",
                  "ls notes; rm x", "ls notes && rm x", "ls notes | sh", "ls notes > x", "ls notes >> x", "ls $(rm x)", "ls `rm x`", 'ls "$(rm x)"', 'ls "`rm x`"', "ls $HOME", "ls ~", "ls notes &",
                  "ls notes\nrm x", "ls notes\rrm x", "ls notes\\\nrm", "ls notes/*", "ls {a,b}", "ls <(rm x)", "ls 'notes", 'ls "notes', "ls notes #x", "ls\tnotes", "ls notes\u00a0x", "ls \u202enotes",
                  "/bin/ls notes", "\\ls notes", "LS=1 ls notes", "command ls notes", "sudo ls notes", "ls ..", "ls ../Personal", "ls /", "ls %s" % self.home, "ls --color=always notes", "ls -- -x",
                  "grep old", "grep -r old", "grep -f notes/a.md x notes", "grep -R old notes", "grep -S old notes", "grep --include notes old", "grep -rf x notes", "grep -e a -e b notes/a.md", "grep old -",
                  "grep x notes/a.md /etc/passwd", "ls notes !!", "find notes -name $'x'"):
            with self.subTest(c=c):
                self.assertEqual("outside", self.way("Bash", command=c))
        self.assertEqual("refuse", self.way("Bash", command="grep -r x %s" % self.remote))
        self.assertEqual("outside", self.way("Bash", command="ls notes", run_in_background=True))
        self.assertEqual("outside", self.way("Bash", command=["ls", "notes"]))
        self.assertEqual(("run", "outside"), tuple(sort.judge("Bash", {"command": "ls notes"}, self.place, m)[0] for m in (False, True)))        # after a command that ran, a short name may be another place

    def test_a_link_out_and_a_file_with_a_key_ask(self):
        """A search of a folder that holds a key runs, and the key is not in its list of files (test_tools_turn_look)."""
        (self.zone / "out").symlink_to(self.home)
        self.assertEqual("outside", self.way("Bash", command="ls out"))
        (self.zone / "notes" / ".env").write_text("K=v\n")
        self.assertEqual("run", self.way("Bash", command="grep -r K notes"))
        self.assertEqual("outside", self.way("Bash", command="grep K notes/.env"))
        self.assertEqual("run", self.way("Bash", command="grep K notes/a.md"))


class TestReads(Sorting):
    def test_what_a_read_may_open(self):
        (self.home / ".claude" / "skills" / "x").mkdir(parents=True)
        run = [self.note, self.root / "System" / "rules.md", self.home / ".claude" / "skills" / "x" / "SKILL.md", "notes/a.md",
               self.home / ".claude" / "projects" / "p" / "sid" / "tool-results" / "1.txt"]
        never = [self.remote / "session.key", self.remote / "auth.json", self.jobs / "held-actions.json", self.home / ".ssh" / "id_rsa", self.home / ".ssh" / "config",
                 self.home / ".claude" / ".credentials.json", self.home / ".claude" / "settings.json", self.home / ".claude" / "projects" / "p" / "other.jsonl",
                 self.home / ".claude" / "projects" / "p" / "other" / "tool-results" / "1.txt", self.home / ".claude.json", self.home / "Library" / "Keychains" / "login.keychain-db",
                 self.zone / ".env", self.zone / "x" / ".env.local", self.zone / "server.pem", self.zone / "ID_RSA", self.home / ".config" / "gh" / "hosts.yml",
                 self.root / "Zones" / "Personal" / "Todo.md", self.root / "Zones" / "Work" / ".." / "Personal" / "Todo.md"]
        for p in run:
            self.assertEqual("run", self.way("Read", file_path=str(p)), p)
        for p in never:
            self.assertEqual("refuse", self.way("Read", file_path=str(p)), p)
        (self.zone / "key-link.md").symlink_to(self.remote / "session.key")
        self.assertEqual("refuse", self.way("Read", file_path=str(self.zone / "key-link.md")))
        for p in (self.home / "Desktop" / "x.txt", "/usr/share/dict/words", "a\nb"):
            self.assertEqual("outside", self.way("Read", file_path=str(p)), p)
        self.assertEqual("outside", self.way("Read"))

    def test_the_other_tools(self):
        for t in ("Skill", "ToolSearch"):
            self.assertEqual("run", self.way(t, x=1))
        for q in ("harbour prices 2026", "\u4f1a\u8b70 caf\u00e9?", "q" * 400):
            self.assertEqual("run", self.way("WebSearch", query=q), q)
        for given in ({"query": "q" * 401}, {"query": "a\nb"}, {"query": "a\u200bb"}, {"query": "a\u202eb"}, {"query": "\u0441\u043e\u0440\u0443"}, {"query": "N\u043etes"}, {"query": "a" + " " * 9 + "b"},
                      {"query": " "}, {"query": ""}, {"query": ["x"]}, {}, {"query": "x", "allowed_domains": ["example.com"]}, {"query": "x", "other": 1}):
            self.assertEqual("outside", self.way("WebSearch", **given), given)
        for t in ("mcp__claude_ai_Gmail__search_threads", "mcp__x__send"):
            self.assertEqual("outside", self.way(t, x=1))
        for t in ("Task", "Agent", "SendMessage", "CronCreate", "NotebookEdit", "WebFetch", "mcp__x", "mcp__claude_ai_Garrick__session_approve", "mcp__g__session_send", "bash", None):
            self.assertEqual("refuse", self.way(t), t)
        self.assertEqual("refuse", sort.judge("Bash", "ls", self.place)[0])


class TestWhatItMeans(Sorting):
    """One plain sentence beside each action, by the code that sorts it; where code cannot tell, it says that."""

    def means(self, tool, **given):
        path = given.get("file_path")
        return words.means(tool, given, self.way(tool, **given) == "chat", sort.kind(path, self.place) if tool in ("Write", "Edit") else "", bool(path) and sort.under(os.path.realpath(path), [self.zone]), sort.runs(tool, given, self.place))

    def test_each_kind(self):
        self.assertIn("leaves this Mac", self.means("WebSearch", query="harbour"))
        self.assertIn("outside this Mac", self.means("mcp__mail__send", to="x"))
        self.assertIn("provider", self.means("Read", file_path=str(self.root / "Inbox" / "x.eml")))
        self.assertIn("rules", self.means("Write", file_path=str(self.zone / "AGENTS.md"), content="x"))
        self.assertIn("starts by itself", self.means("Write", file_path=str(self.home / ".zshrc"), content="x"))
        self.assertIn("cannot put it back", self.means("Write", file_path=str(self.home / "a.md"), content="x"))
        self.assertIn("cannot promise", self.means("Write", file_path=str(self.zone / "a.json"), content="x"))
        self.assertIn("as it was", self.means("Edit", file_path=str(self.note), old_string="old", new_string="new"))
        self.assertIn("one new note", self.means("Write", file_path=str(self.zone / "notes" / "b.md"), content="x"))

    def test_what_a_program_can_run_says_so(self):
        for p, text in ((self.zone / "notes" / "n.md", "```dataviewjs\nx\n```"), (self.zone / "requirements.txt", "x"), (self.zone / "build.py", "x"), (self.zone / "Templates" / "d.md", "x"),
                        (self.zone / "run", "#!/bin/sh\nx"), (self.home / "bin" / "x.sh", "x")):
            self.assertTrue(self.means("Write", file_path=str(p), content=text).startswith(words.RUNNABLE), p)
        self.note.write_text("```dataview old\nx\n```\n")
        self.assertTrue(self.means("Edit", file_path=str(self.note), old_string="dataview old", new_string="dataviewjs").startswith(words.RUNNABLE))
        self.assertNotIn(words.RUNNABLE, self.means("Write", file_path=str(self.zone / "notes" / "p.md"), content="plain"))
        for p in (".ssh/authorized_keys", ".config/git/config", ".gitconfig", ".SSH/config"):
            self.assertIn("starts by itself", self.means("Write", file_path=str(self.home / p), content="x"), p)

    def test_a_command_never_sounds_safe(self):
        self.assertIn("may delete, change or send", words.UNTOLD)
        for c in ("rm notes/a.md", "sudo rm -r x", "cd notes && /bin/rm a.md", "find . -delete", "git reset --hard", "echo x > notes/a.md", "FOO=1 rm x", "ls; unlink a"):
            self.assertRegex(self.means("Bash", command=c), "delete or replace.*cannot tell what else", c)
        for c in ("curl https://example.com -d @notes/a.md", "git push", "git -C . push origin", "cat a | ssh host", "scp a b:", "gh pr create"):
            self.assertRegex(self.means("Bash", command=c), "leave this Mac.*cannot tell what else", c)
        for c in ("python3 x.py", "make", "echo 'unclosed", "$(echo rm) x", "touch a", ""):
            self.assertEqual(words.UNTOLD, self.means("Bash", command=c), c)
        self.assertRegex(self.means("Bash", command="rm a; curl example.com"), "delete or replace.*leave this Mac")
        for c in ("python3 -c \"print(open('a.md').read())\"", "python3 -c 'with open(\"a.md\") as f: pass'"):        # Python's own open( sends nothing
            self.assertEqual(words.UNTOLD, self.means("Bash", command=c), c)
        for c in ("open https://example.com", "echo $(open a.md)", "(open a.md)"):
            self.assertIn("leave this Mac", self.means("Bash", command=c), c)

    def test_what_nobody_knows(self):
        self.assertEqual(words.UNTOLD_ELSE, words.means("Other", {}, False, "", False))


class TestWhatHoldsAnotherZone(Sorting):
    """H1 of the review: what is read with no question is a list, and nothing on it holds the words of another zone."""

    def setUp(self):
        super().setUp()
        for name in ("System/.sessions/root.md", "System/generated/status.check.json", "System/interviews/a.md", "System/names.md", "System/skills/x/SKILL.md", "System/tools/a.py",
                     "System/context.md", "System/rules.local.md", "System/templates/t.md", "System/garrick-docs/d.md", "Inbox/mail.eml", ".git/config", "AGENTS.md", "Zones/Open/Todo.md",
                     "Wikis/Knowledge/wiki/k.md", "Wikis/Knowledge/.git/config", "Wikis/Meetings/wiki/m.md", "Wikis/Meetings/raw/r.md", "Wikis/Meetings/raw/inbox/i.md", "Wikis/Meetings/.recall.sqlite"):
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("Birch & Co\n")
        self.place.walled["Open"] = False

    ASKS = ("System/interviews/a.md", "System/names.md", "Inbox/mail.eml", "AGENTS.md", "Zones/Open/Todo.md", "Wikis/Meetings/raw/inbox/i.md", "Wikis/Meetings/.recall.sqlite",
            "Wikis/Knowledge/.git/config")
    NEVER = ("System/.sessions/root.md", "System/generated/status.check.json", ".git/config", "Zones/Personal/Todo.md")

    def test_a_read_with_no_question_is_on_the_list(self):
        for name in ("System/tools/a.py", "System/context.md", "System/templates/t.md", "System/rules.local.md", "System/garrick-docs/d.md", "System/rules.md", "System/skills/x/SKILL.md",
                     "Wikis/Knowledge/wiki/k.md", "Wikis/Meetings/wiki/m.md", "Wikis/Meetings/raw/r.md"):
            self.assertEqual("run", self.way("Read", file_path=str(self.root / name)), name)
        for name in self.ASKS[:-1]:
            self.assertEqual("outside", self.way("Read", file_path=str(self.root / name)), name)
        for name in self.NEVER:
            self.assertEqual("refuse", self.way("Read", file_path=str(self.root / name)), name)
        self.assertNotEqual("run", self.way("Read", file_path=str(self.root / self.ASKS[-1])))
        self.assertEqual("refuse", self.way("Read", file_path=str(self.home / ".garrick-waiting" / "x.json")))

    def test_no_other_way_round(self):
        ws, notes = self.root, self.zone / "notes"
        (notes / "l1").symlink_to(ws / "System" / "generated")
        (notes / "l2.md").symlink_to(ws / "Inbox" / "mail.eml")
        (notes / "l3").symlink_to(ws)
        os.link(str(ws / "System" / "generated" / "status.check.json"), str(notes / "hard.md"))
        for p in (notes / "l1" / "status.check.json", notes / "l2.md", notes / "l3" / "Inbox" / "mail.eml", notes / "hard.md", ws / "system" / "Generated" / "status.check.json", ws / "SYSTEM" / ".Sessions" / "root.md",
                  "%s/System/skills/../generated/status.check.json" % ws, "%s/System/tools/../names.md" % ws, "../../Inbox/mail.eml", "../../System/generated/status.check.json",
                  ws / "Zones" / "personal" / "Todo.md", "/System/Volumes/Data%s/Inbox/mail.eml" % ws, "/System/Volumes/Data%s/Zones/Personal/Todo.md" % ws):
            self.assertNotEqual("run", self.way("Read", file_path=str(p)), p)

    def test_the_same_list_for_a_command_that_looks(self):
        ws = self.root
        for c in ("ls %s/System/skills", "grep -rn x %s/System/tools", "find %s/Wikis/Knowledge/wiki -name k.md", "grep x %s/System/rules.md", "grep x %s/System/context.md"):
            self.assertEqual("run", self.way("Bash", command=c % ws), c)
        for c in ("ls %s", "ls %s/System", "grep -rn Birch %s/System", "find %s/System -name '*.md'", "grep -rn x %s/Wikis/Meetings/wiki", "grep x %s/System/names.md", "ls %s/Inbox", "ls %s/Wikis",
                  "ls %s/Zones", "ls %s/Zones/Open", "ls %s/System/skills/..", "ls -R %s/System/interviews"):
            self.assertEqual("outside", self.way("Bash", command=c % ws), c)
        self.assertEqual("outside", self.way("Bash", command="grep -rn x ../../System"))
        (self.zone / "notes" / "l").symlink_to(self.root / "Zones" / "Personal")
        for c in ("ls -LR notes", "ls -H notes/l", "ls -L notes", "ls notes/l", "ls notes/l/"):
            self.assertNotEqual("run", self.way("Bash", command=c), c)

    def test_a_command_that_names_a_closed_place_is_refused(self):
        remote = str(self.remote)
        (self.zone / "notes" / "s").symlink_to(self.remote)
        for c in ("cat '%s/session.key'" % remote, "cp x %s/turns/a" % remote, "cat ~/.config/garrick/telegram.json", "cat $HOME/.config/garrick/telegram.json", 'cat "${HOME}/.config/garrick/telegram.json"',
                  "echo x>~/.config/garrick/telegram.json", "cat ~/.config//garrick/./telegram.json", "cat ~/.CONFIG/Garrick/telegram.json", "cat ~/.con\\fig/garrick/telegram.json", "cat ~/.config/gar''rick/telegram.json",
                  "cat ~/x/../.config/garrick/telegram.json", "cat notes/s/session.key", "python3 x.py --to=%s" % remote, "cat %s/held-actions.json" % self.jobs, "cat ../../System/generated/status.check.json",
                  "grep -rn Birch %s/System/.sessions" % self.root, "cat ~/.garrick-waiting/x.json"):
            self.assertEqual("refuse", self.way("Bash", command=c), c)
        for c in ("rm notes/a.md", "python3 %s/System/tools/a.py" % self.root, "cat ~/.config/other.json", "git -C . log", "echo garrick"):
            self.assertEqual("outside", self.way("Bash", command=c), c)

    def test_a_write_there_is_refused_and_one_to_the_rules_says_so(self):
        for p in (self.home / ".config" / "garrick" / "telegram.json", self.remote / "x", self.jobs / "x", self.root / "Zones" / "Personal" / "notes" / "x.md", self.root / "zones" / "personal" / "x.md"):
            self.assertEqual("refuse", self.way("Write", file_path=str(p), content="x"), p)
            self.assertEqual("refuse", self.way("Edit", file_path=str(p), old_string="a", new_string="b"), p)
        rules, starts = "change the rules of Garrick or of Claude Code", "change what starts by itself on the Mac"
        for p, what in ((self.home / ".claude" / "settings.json", rules), (self.zone / ".claude" / "settings.local.json", rules), (self.root / "System" / "rules.md", rules), (self.zone / "AGENTS.local.md", rules),
                        (self.zone / "CLAUDE.md", rules), (self.home / "Library" / "LaunchAgents" / "x.plist", starts), (self.home / ".zshrc", starts), (self.zone / ".git" / "hooks" / "pre-commit", starts),
                        (self.root / "Zones" / "Open" / "x.md", "write a file"), (self.zone / "a.json", "write a file")):
            self.assertEqual("outside", self.way("Write", file_path=str(p), content="x"), p)
            self.assertTrue(words.told("Write", {"file_path": str(p), "content": "x"}, "Work", kind=sort.kind(str(p), self.place))["what"].startswith(what), p)

    def test_more_names_that_hold_a_secret(self):
        (self.zone / ".git" / "config").write_text('[remote "origin"]\n\turl = https://x:ghp_abc@example.com/a.git\n')
        for p in (self.zone / ".git" / "config", self.zone / "secrets.yaml", self.zone / "Secrets.json", self.zone / "token.txt", self.zone / "api-token", self.zone / "\u017fecrets.json"):
            self.assertEqual("refuse", self.way("Read", file_path=str(p)), p)
        self.assertEqual("outside", self.way("Bash", command="grep -n url .git/config"))
        (self.zone / ".git" / "config").write_text('[remote "origin"]\n\turl = git@example.com:a.git\n')
        self.assertEqual("run", self.way("Bash", command="grep -rn url ."))
        self.assertEqual("run", self.way("Read", file_path=str(self.zone / "On tokens and prices.md")))
        (self.zone / ".git" / "config.d").mkdir()
        (self.zone / ".git" / "config.d" / "remote").write_text("x")
        self.assertEqual(("refuse", "outside"), (self.way("Read", file_path=str(self.zone / ".git/config.d/remote")), self.way("Read", file_path=str(self.zone / ".git/HEAD"))))
        for c in ("ls .git", "ls .git/config", "find .git/config", "find .git -name config"):
            self.assertEqual("outside", self.way("Bash", command=c), c)
        plug = self.home / ".claude" / "plugins"
        self.assertEqual(("outside", "run"), (self.way("Read", file_path=str(plug / "config.json")), self.way("Read", file_path=str(plug / "cache" / "p" / "skills" / "x" / "SKILL.md"))))


class TestUndoable(Sorting):
    def test_a_note_that_something_runs_or_fetches(self):
        for name in ("requirements.txt", "requirements-dev.txt", "constraints.txt", "CMakeLists.txt", "Templates/daily.md", "AGENT.md"):
            self.assertEqual("outside", self.write(self.zone / name), name)
        for text in ("```dataviewjs\nx\n```", "<% tp.x %>", "![x](https://example.com/a.png)", "![x][1]\n\n[1]: http://example.com/a", "<img src='https://example.com/x'>", "![](//example.com/x)", "<iframe src=x>"):
            self.assertEqual("outside", self.write(self.zone / "notes" / "n.md", text), text)
        self.assertEqual("chat", self.write(self.zone / "notes" / "n.md", "![x](a.png) and [a link](https://example.com)\n"))
        self.note.write_text("```dataview old\nx\n```\n")
        self.assertEqual("outside", self.way("Edit", file_path=str(self.note), old_string="dataview old", new_string="dataviewjs"))
        self.assertEqual("outside", self.way("Edit", file_path=str(self.note), old_string=" old", new_string="js"))
    def edit(self, path, **more):
        return self.way("Edit", **dict({"file_path": str(path), "old_string": "old", "new_string": "new"}, **more))

    def write(self, path, text="x\n", **more):
        return self.way("Write", **dict({"file_path": str(path), "content": text}, **more))

    def test_a_new_note_and_an_edit_of_one(self):
        self.assertEqual(("chat", "chat", "chat"), (self.write(self.zone / "notes" / "new.md"), self.write(self.zone / "new folder" / "b.txt"), self.edit(self.note)))

    def test_what_is_never_among_them(self):
        for name in ("AGENTS.md", "agents.local.md", "CLAUDE.md", "Claude.local.md", ".claude/x.md", ".git/config", ".git/hooks/pre-commit", "hooks/a.md", "skills/x/SKILL.md", "Skill.md", "a.sh", "a.py", "a",
                     "a.md.command", "Makefile", "a.json", "a.plist", "a.html", ".hidden.md", "x/.obsidian/a.md", "Inbox/a.md", "scripts/a.md", "MEMORY.md", " a.md", "notes/ a.md", "notes/A.MD", "Notes/new.md"):
            self.assertEqual("outside", self.write(self.zone / name), name)
        for path in (self.root / "System" / "a.md", self.root / "a.md", self.home / "a.md", "notes/new.md",
                     "%s/notes/../x.md" % self.zone, "%s/notes/a\u202e.md" % self.zone, "%s//a.md" % self.zone):
            self.assertEqual("outside", self.write(path), path)
        self.assertEqual("refuse", self.write(self.remote / "a.md"))
        self.assertEqual("refuse", self.edit(self.jobs / "held-actions.json"))
        self.assertEqual("outside", self.write(self.note), "a write over a file")
        self.assertEqual("outside", self.write(self.zone / "notes" / "s.md", "#!/bin/sh\nrm x\n"))
        self.assertEqual("outside", self.write(self.zone / "notes" / "s.md", more=1))
        self.assertEqual("outside", self.write(self.zone / "notes" / "s.md", None))
        self.assertEqual("outside", self.edit(self.zone / "notes" / "none.md"))

    def test_a_file_that_is_a_link_a_hard_link_one_that_runs_or_is_ignored(self):
        notes = self.zone / "notes"
        (notes / "link.md").symlink_to(self.note)
        (self.zone / "out").symlink_to(self.home)
        os.link(str(self.note), str(notes / "hard.md"))
        for p in (notes / "link.md", self.note, notes / "hard.md", self.zone / "out" / "x.md"):
            self.assertEqual("outside", self.edit(p), p)
        (notes / "hard.md").unlink()
        self.assertEqual("chat", self.edit(self.note))
        self.note.chmod(0o755)
        self.assertEqual("outside", self.edit(self.note))
        self.note.chmod(0o644)
        (self.zone / ".gitignore").write_text("notes/a.md\nsecret/\n")
        self.assertEqual("outside", self.edit(self.note))
        self.assertEqual("outside", self.write(self.zone / "secret" / "x.md"))
        (self.zone / ".gitignore").write_text("")
        (self.zone / "own").mkdir()
        (self.zone / "own" / ".git").mkdir()
        self.assertEqual("outside", self.write(self.zone / "own" / "x.md"))

    def test_a_zone_that_git_does_not_hold(self):
        import shutil
        shutil.rmtree(str(self.zone / ".git"))
        self.assertEqual("outside", self.edit(self.note))


class TestTheWords(unittest.TestCase):
    def test_nothing_is_hidden_and_the_sessions_own_words_are_not_there(self):
        got = words.told("Bash", {"command": "rm a", "description": "List the files"}, "Work")
        self.assertEqual(("run a command on the Mac", "rm a", False), (got["what"], got["exact"], got["mac_only"]))
        self.assertIn('"dangerouslyDisableSandbox": true', words.told("Bash", {"command": "ls", "dangerouslyDisableSandbox": True}, "Work")["exact"])
        for text, sign in (("rm \u202ea", "U+202E"), ("a\rb", "U+000D"), ("a\x1b[2Kb", "U+001B"), ("a\u200bb", "U+200B"), ("p\u0430ypal", "Cyrillic Small Letter A"), ("a" + " " * 40 + "rm", "40 blanks"),
                           ("a\n\n\n\n\n\nrm", "empty lines"), ("a\u00a0b", "U+00A0"), ("a\u2028b", "U+2028"), ("a\ud800", "U+D800"), ("rm -rf \u0441\u043e\u0440\u0443", "Cyrillic"), ("rm \u05d0\u05d1", "Hebrew"),
                           ("rm \u0661", "U+0661"), ("rm \u03bf", "Greek")):
            got = words.told("Bash", {"command": text}, "Work")
            self.assertIn(sign, got["exact"])
            self.assertTrue(got["mac_only"], text)
        self.assertFalse(words.told("Bash", {"command": "echo Citt\u00e0 perch\u00e9 \U0001f600"}, "Work")["mac_only"])
        self.assertFalse(words.told("Bash", {"command": "echo \u4f1a\u8b70"}, "Work")["mac_only"])
        got = words.told("Bash", {"command": "echo " + "a" * 4000 + "; rm -rf x"}, "Work")
        self.assertTrue(got["mac_only"] and got["exact"].endswith("rm -rf x"))
        self.assertIn("/real/place", words.told("Write", {"file_path": "/x", "content": "y"}, "Work", "/real/place")["exact"])


class Asking(support.TurnsCase):
    RM = {"tool": "Bash", "input": {"command": "rm notes/a.md", "description": "List the files"}}

    def setUp(self):
        super().setUp()
        (self.zone / "notes").mkdir()
        self.note = self.zone / "notes" / "a.md"
        self.note.write_text("old text\n")

    def asks(self, *steps, **more):
        """(session, the answer that says what waits)."""
        self.play(*(steps + ({"say": "The end."},)), **more)
        sid = self.open()
        got = self.send(sid)
        self.assertEqual("waiting", got["state"], got)
        return sid, got

    @contextlib.contextmanager
    def alone(self, sid):
        """The turn is over and its holder gone, so that no other hand writes the records; and this test holds the turn's lock, so that the record reads as one of
        a turn that still works."""
        (tr.of(self.remote, sid) / "cancel").touch(0o600)
        self.over(sid)
        fd = os.open(str(tr.of(self.remote, sid) / "run"), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertTrue(tr.held(self.remote, sid))
            yield
        finally:
            os.close(fd)

    def told(self):
        return [t[1]["behavior"] for t in self.lines("told")]


class TestApprovals(Asking):
    def test_the_owners_own_allow_does_not_let_a_command_run(self):
        (self.home / ".claude" / "settings.json").write_text(json.dumps(dict(json.loads((self.home / ".claude" / "settings.json").read_text()), permissions={"allow": ["Bash", "Edit", "Bash(rm:*)"]})))
        sid, got = self.asks(self.RM)
        self.assertTrue(self.note.exists())
        self.assertFalse(got["waiting"][0]["yes_in_this_chat"])
        self.assertIn("rm notes/a.md", got["say"])
        self.assertNotIn("List the files", json.dumps(got))

    def test_a_yes_in_the_chat_does_not_release_a_deletion_and_one_at_the_mac_does_once(self):
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        no = turns.approve(self.s, sid, aid, "yes")
        self.assertEqual("needs_the_owner", no["error"])
        self.assertTrue(self.note.exists())
        import hold
        row, = hold.approvals(self.root)
        self.assertRegex(row["means"], "delete or replace")
        self.assertEqual((sid, aid, "rm notes/a.md"), (row["session"], row["approval"], row["exact"]))
        self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, aid, "0" * 64, True, "mac"))        # a yes to another action
        self.assertIn("goes on", hold.answer_approval(self.root, sid, aid, row["digest"], True, "mac"))
        self.assertRegex(hold.answer_approval(self.root, sid, aid, row["digest"], True, "mac"), "^It was answered Yes at the Mac[.] The ")
        got = turns.read(self.s, sid)
        self.assertEqual("done", got["state"])
        self.assertFalse(self.note.exists())
        self.assertIn("1 file is gone: notes/a.md", got["say"])
        self.assertEqual("used", tr.approval(self.remote, sid, aid)["state"])

    def test_a_no_in_the_chat_is_enough_and_an_answer_is_yes_or_no(self):
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        self.assertEqual("bad_answer", turns.approve(self.s, sid, aid, "sure")["error"])
        self.assertEqual("not_waiting", turns.approve(self.s, sid, "0" * 12, "no")["error"])
        self.assertEqual("done", turns.approve(self.s, sid, aid, "no")["state"])
        self.assertEqual(["deny"], self.told())
        self.assertTrue(self.note.exists())
        self.assertEqual("not_waiting", turns.approve(self.s, sid, aid, "no")["error"])

    def test_a_new_note_and_an_edit_with_a_yes_in_the_chat(self):
        new = self.zone / "notes" / "new.md"
        sid, got = self.asks({"tool": "Write", "input": {"file_path": str(new), "content": "harbour\n"}}, {"tool": "Edit", "input": {"file_path": str(self.note), "old_string": "old", "new_string": "new"}})
        self.assertTrue(got["waiting"][0]["yes_in_this_chat"])
        self.assertFalse(new.exists())
        got = turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")
        self.assertEqual("waiting", got["state"], got)
        self.assertEqual("harbour\n", new.read_text())
        self.assertEqual("done", turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")["state"])
        self.assertEqual("new text\n", self.note.read_text())
        kept = [r for r in turn_copy.files(self.remote) if r[3] == "notes/a.md"]
        self.assertEqual("old text\n", (self.remote / "copies" / kept[0][0] / "zone" / "notes" / "a.md").read_text())

    def test_the_chat_gets_the_exact_text_of_what_its_yes_releases(self):
        """M1 of the review."""
        new, todo = self.zone / "notes" / "new.md", {"file_path": str(self.note), "old_string": " ", "new_string": "", "replace_all": True}
        sid, got = self.asks({"tool": "Write", "input": {"file_path": str(new), "content": "one\ntwo\nthree\n"}}, {"tool": "Edit", "input": todo})
        self.assertIn("one\ntwo\nthree\n", got["waiting"][0]["exact"])
        self.assertIn("exact", got["say"])
        got = turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")
        self.assertIn("In every place that says", got["waiting"][0]["exact"])
        turns.cancel(self.s, sid)

    def test_a_text_that_the_chat_cannot_show_has_no_yes_there(self):
        for n, text in enumerate(("long " * 900, "a\u200bb", "x" + " " * 40 + "y")):
            new = self.zone / "notes" / ("new%d.md" % n)
            sid, got = self.asks({"tool": "Write", "input": {"file_path": str(new), "content": text}})
            row = got["waiting"][0]
            self.assertFalse(row["yes_in_this_chat"], text[:9])
            self.assertNotIn("exact", row)
            self.assertEqual("needs_the_owner", turns.approve(self.s, sid, row["approval"], "yes")["error"])
            self.assertFalse(new.exists())
            turns.finish(tr.session(self.remote, sid), self.remote)

    def test_a_plain_web_search_runs_and_a_long_one_waits(self):
        """The maintainer's own exception in #1018. The call still reaches the holder: the start's rule that asks stays."""
        self.assertIn("WebSearch", turn_start.settings(self.home, self.home / "x", (), self.home, "")["permissions"]["ask"])
        sid, got = self.asks({"tool": "WebSearch", "input": {"query": "harbour prices"}}, {"tool": "WebSearch", "input": {"query": "word " * 100}})
        self.assertEqual(["allow"], self.told())
        self.assertEqual(1, len(got["waiting"]))
        self.assertFalse(got["waiting"][0]["yes_in_this_chat"])
        turns.cancel(self.s, sid)

    def test_no_word_of_another_zone_without_a_yes(self):
        """H1 of the review, through a whole turn: what holds every zone's words is refused, and the plain command runs past the owner's aliases."""
        for name in ("System/.sessions/root.md", "System/generated/x.json"):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("Birch\n")
        self.play({"tool": "Read", "input": {"file_path": str(self.root / "System/.sessions/root.md")}}, {"tool": "Read", "input": {"file_path": str(self.root / "System/generated/x.json")}},
                  {"tool": "Bash", "input": {"command": "grep -rn Birch %s/System/generated" % self.root}}, {"tool": "Bash", "input": {"command": "ls notes"}}, {"say": "The end."})
        sid = self.open()
        self.assertEqual("done", self.send(sid)["state"])
        self.assertEqual(["deny", "deny", "deny", "allow"], self.told())
        self.assertEqual("'/bin/ls' 'notes'", self.lines("told")[-1][1]["updatedInput"]["command"])

    def test_what_became_of_an_action_is_told_by_the_record_alone(self):
        """The design judge's must: one sentence for each end, never "Nothing was done" beside a yes that was used or could be."""
        import hold
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        digest = hold.approvals(self.root)[0]["digest"]
        was, say = tr.approval(self.remote, sid, aid), lambda: hold.approval_outcome(self.root, sid, aid, digest)
        path = tr.approval_path(self.remote, sid, aid)
        goes = "The session goes on with that one action."
        with self.alone(sid):
            for more, want in (({"state": "late"}, "nobody answered in time. Nothing was done."), ({"ends": time.time() - 1}, "nobody answered in time. Nothing was done."),
                               ({"state": "no", "by": "telegram"}, "answered No in Telegram. Nothing was done."), ({"state": "no", "by": "chat"}, "answered No in the chat. Nothing was done."),
                               ({"state": "no", "by": "mac"}, "answered No at the Mac. Nothing was done."),
                               ({"state": "yes", "by": "telegram"}, "answered Yes in Telegram. " + goes), ({"state": "used", "by": "chat"}, "answered Yes in the chat. " + goes),
                               ({"state": "yes", "by": "telegram", "taken": True}, tr.UNKNOWN), ({"state": "yes", "by": "?"}, tr.UNKNOWN), ({"state": "new"}, tr.UNKNOWN),
                               ({"state": "changed", "by": "mac"}, "answered Yes at the Mac, but the file had changed since the question. Nothing was done."),
                               ({"state": "ended"}, "the work was stopped before the action ran. Nothing was done.")):
                tr.keep(self.remote, path, dict(was, **more))
                self.assertEqual(want, say(), more)
                self.assertNotIn("rm", say())
            self.assertEqual(tr.UNKNOWN, hold.approval_outcome(self.root, sid, aid, "0" * 64), "another action's digest")
            self.assertEqual(tr.UNKNOWN, hold.approval_outcome(self.home, sid, aid, digest), "another workspace")
            self.assertEqual(tr.UNKNOWN, hold.approval_outcome(self.root, "f" * 16, aid, digest))
            path.write_text(path.read_text().replace('"ended"', '"no"'))
            self.assertEqual(tr.UNKNOWN, say(), "a record changed by another hand")
            tr.keep(self.remote, path, was)

    def test_an_answer_to_what_has_its_yes_never_says_that_nothing_was_done(self):
        """M1 of the release review: a No at the Mac, in the chat or in Telegram that comes after a yes gets what the record says."""
        import hold
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        digest = hold.approvals(self.root)[0]["digest"]
        was, path = tr.approval(self.remote, sid, aid), tr.approval_path(self.remote, sid, aid)
        goes = "It was answered Yes in the chat. The session goes on with that one action."
        with self.alone(sid):
            for state in ("yes", "used"):
                tr.keep(self.remote, path, dict(was, state=state, by="chat", message=5, taken=False, ends=time.time() - 1))
                with mock.patch.object(turns, "wait", side_effect=AssertionError("it counted")):
                    self.assertEqual(goes, turns.approve(self.s, sid, aid, "no")["say"])
                for yes in (True, False):
                    self.assertEqual(goes, hold.answer_approval(self.root, sid, aid, digest, yes, "mac"))
                    self.assertEqual(goes, hold.answer_approval(self.root, sid, aid, digest, yes, "telegram", 5))
                self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, aid, "0" * 64, False, "mac"), "another action's digest")
                self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, aid, digest, False, "telegram", 6), "another message")
                self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, "f" * 12, digest, False, "mac"), "an unknown id")
            tr.keep(self.remote, path, dict(was, state="yes", by="chat", taken=True))
            self.assertEqual(tr.UNKNOWN, hold.answer_approval(self.root, sid, aid, digest, False, "mac"))
            tr.keep(self.remote, path, dict(was, state="no", by="chat"))
            self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, aid, digest, True, "mac"))

    def test_an_answer_that_meets_a_fault_does_not_say_that_nothing_was_done(self):
        """N2 of the release review: with the record out of reach, neither the record's own answer nor hold.py's knows what became of it."""
        import hold
        sid, got = self.asks(self.RM)
        row = hold.approvals(self.root)[0]
        with mock.patch.object(tr, "waits", side_effect=OSError("away")):
            self.assertEqual((False, tr.UNKNOWN), tr.answer(self.remote, sid, row["approval"], False, "mac", row["digest"]))
        with mock.patch.object(hold, "_turns", side_effect=OSError("away")):
            self.assertEqual(tr.UNKNOWN, hold.answer_approval(self.root, sid, row["approval"], row["digest"], False, "mac"))

    def test_a_no_after_the_session_ended_does_not_deny_the_yes(self):
        import hold
        sid, got = self.asks(self.RM)
        row = hold.approvals(self.root)[0]
        hold.answer_approval(self.root, sid, row["approval"], row["digest"], True, "mac")
        self.over(sid)
        turns.finish(tr.session(self.remote, sid), self.remote)
        self.assertEqual("It was answered Yes at the Mac. The action was let through.", hold.answer_approval(self.root, sid, row["approval"], row["digest"], False, "mac"))

    def test_a_yes_in_the_last_instant_is_not_told_as_no_answer(self):
        """L2: the record is read, the yes lands, and the time ends before the clock is looked at."""
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        was = dict(tr.approval(self.remote, sid, aid), ends=time.time() + 0.3)

        def slow(*a):
            time.sleep(0.5)
            return was
        with mock.patch.object(tr, "approval", slow):
            self.assertEqual(tr.UNKNOWN, tr.outcome(self.remote, self.root, sid, aid, was["digest"]))

    def test_a_yes_that_lands_as_the_time_ends_is_not_written_over(self):
        """The holder reads that an action waits, the owner's yes lands and is told as one that counts, and then the time ends: the yes is used, and the record keeps it."""
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        with self.alone(sid):
            was = tr.keep(self.remote, tr.approval_path(self.remote, sid, aid), dict(tr.approval(self.remote, sid, aid), state="waiting"))
            h = object.__new__(turn_hold.Turn)
            h.root, h.sid, h.cwd, h.moved, h.ran, h.engine = self.remote, sid, self.zone, False, False, object()
            h.waiting = {"r1": (aid, {"tool_name": "Bash", "input": self.RM["input"]})}
            h.look, h.put, h.yes, h.no = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
            real, first = turn_hold.tr.approval, []

            def read(*a):
                got = real(*a)
                if not first:
                    first.append(1)
                    self.assertEqual((True, "Yes. The session goes on with that one action."), tr.answer(self.remote, sid, aid, True, "mac", was["digest"]))
                    return dict(got, ends=time.time() - 1)
                return got
            with mock.patch.object(turn_hold.tr, "approval", read):
                h.answers()
                h.answers()
            self.assertEqual((1, 0, "used"), (h.yes.call_count, h.no.call_count, tr.approval(self.remote, sid, aid)["state"]))

    def test_a_yes_that_counts_is_written_as_one_in_time(self):
        """The time ends while the owner's settings are asked: the answer that is told as a yes is one that the holder takes."""
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        with self.alone(sid):
            was, clock = tr.keep(self.remote, tr.approval_path(self.remote, sid, aid), dict(tr.approval(self.remote, sid, aid), state="waiting")), [time.time()]
            with mock.patch.object(tr, "time", mock.Mock(time=lambda: clock[0])), mock.patch.object(tr, "still", lambda *a: clock.append(clock.pop() + 1000) or True):
                self.assertTrue(tr.answer(self.remote, sid, aid, True, "mac", was["digest"])[0])
                self.assertTrue(tr.use(self.remote, sid, aid, "Bash", self.RM["input"]))

    def test_a_yes_met_by_a_stop_is_ended_and_not_left(self):
        """L3: the holder looks for a stop before it takes the yes off what waits, so the stop still finds it."""
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        turns.cancel(self.s, sid)
        a = tr.approval(self.remote, sid, aid)
        tr.keep(self.remote, tr.approval_path(self.remote, sid, aid), dict(a, state="yes", by="mac", answered=time.time()))
        h = object.__new__(turn_hold.Turn)
        h.root, h.sid, h.child, h.waiting, said = self.remote, sid, None, {"r1": (aid, {"tool_name": "Bash", "input": self.RM["input"]})}, []
        h.no = lambda rid, why: said.append((rid, why))
        h.look = mock.Mock(side_effect=turn_hold.Over("told"))
        with self.assertRaises(turn_hold.Over):
            h.answers()
        h.stop()
        self.assertEqual([("r1", turn_hold.ENDED)], said)
        self.assertEqual("the work was stopped before the action ran. Nothing was done.", tr.outcome(self.remote, self.root, sid, aid, a["digest"]))

    def test_paused_or_off_stops_the_turn_and_its_yes(self):
        """M3 of the release review: pausing remote access, or turning it off, stops the work a chat gave, as the switch does."""
        import hold
        for status in ("paused", "off"):
            sid, got = self.asks(self.RM, {"tool": "WebSearch", "input": {"query": "acme pricing notes"}})
            row = next(r for r in hold.approvals(self.root) if r["session"] == sid)
            mod("state").set_status(status)
            self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, row["approval"], row["digest"], True, "mac"))
            self.over(sid)
            self.assertEqual(("stopped", "off"), tuple(tr.turn(self.remote, sid)[k] for k in ("state", "why")))
            self.assertTrue(self.note.exists())
            self.assertEqual([], self.lines("ran"))
            self.assertEqual([sid], [r["id"] for r in turns.running()], "a pause does not close the session")
            mod("state").set_status("on")
            self.assertTrue(tr.still(self.remote, tr.session(self.remote, sid)))
            turns.finish(tr.session(self.remote, sid), self.remote)

    def test_what_is_told_after_a_stop_and_after_the_sessions_end(self):
        import hold
        sid, got = self.asks(self.RM)
        row = hold.approvals(self.root)[0]
        say = lambda: hold.approval_outcome(self.root, sid, row["approval"], row["digest"])
        turns.cancel(self.s, sid)
        self.assertEqual("the work was stopped before the action ran. Nothing was done.", say())
        turns.finish(tr.session(self.remote, sid), self.remote)
        self.assertEqual("the session was ended before the action ran. Nothing was done.", say())
        self.assertEqual([], tr.sessions(self.remote))
        left = tr.folder(self.remote) / (tr.GONE + sid + ".json")
        self.assertNotIn("rm notes", left.read_text())
        old = time.time() - tr.GONE_KEEP - 60
        os.utime(str(left), (old, old))
        sid, got = self.asks(self.RM)
        row = hold.approvals(self.root)[0]
        self.assertIn("goes on", hold.answer_approval(self.root, sid, row["approval"], row["digest"], True, "mac"))
        self.over(sid)
        self.assertEqual("answered Yes at the Mac. The action was let through.", say())
        turns.finish(tr.session(self.remote, sid), self.remote)
        self.assertEqual("answered Yes at the Mac. The action was let through.", say())
        self.assertFalse(left.exists())

    def test_the_mac_says_why_in_a_sentence(self):
        import hold
        for text, part in (("touch " + "a" * 4000, "too long"), ("touch a\u200bb", "do not show")):
            sid, got = self.asks({"tool": "Bash", "input": {"command": text}})
            row = next(r for r in hold.approvals(self.root) if r["session"] == sid)
            self.assertRegex(row["why"], part + ".*\\.$")
            turns.finish(tr.session(self.remote, sid), self.remote)

    def test_a_file_that_changed_after_the_question(self):
        sid, got = self.asks({"tool": "Edit", "input": {"file_path": str(self.note), "old_string": "old", "new_string": "new"}})
        self.note.write_text("old text of the owner's\n")
        turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")
        self.over(sid)
        self.assertEqual((["deny"], "old text of the owner's\n"), (self.told(), self.note.read_text()))

    def test_no_answer_in_time_is_a_no(self):
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        a = tr.approval(self.remote, sid, aid)
        self.assertAlmostEqual(900, a["ends"] - a["made"], delta=1)
        tr.settle(self.remote, sid, aid, ends=time.time() - 1)
        self.over(sid)
        self.assertEqual((["deny"], "late"), (self.told(), tr.approval(self.remote, sid, aid)["state"]))
        self.assertTrue(self.note.exists())
        self.assertIn("15 minutes", turns.approve(self.s, sid, aid, "no")["say"])
        self.assertIn("did not run", turns.read(self.s, sid)["say"])

    def test_the_switch_off_and_a_dead_holder_end_what_waits(self):
        import hold
        sid, got = self.asks(self.RM)
        aid, digest = got["waiting"][0]["approval"], hold.approvals(self.root)[0]["digest"]
        self.switch(False)
        self.assertEqual(hold.NOTHING_WAITS, hold.answer_approval(self.root, sid, aid, digest, True, "mac"))
        self.over(sid)
        self.assertEqual("ended", tr.approval(self.remote, sid, aid)["state"])
        self.assertTrue(self.note.exists())

    def test_a_record_by_another_hand_or_moved_releases_nothing(self):
        sid, got = self.asks(self.RM, self.RM)
        aid = got["waiting"][0]["approval"]
        path = tr.approval_path(self.remote, sid, aid)
        had = path.read_text()
        path.write_text(had.replace('"state": "waiting"', '"state": "yes"'))
        time.sleep(1)
        self.assertTrue(self.note.exists())
        self.assertNotIn("allow", self.told())
        turns.cancel(self.s, sid)

    def test_two_at_once_each_has_its_own_yes(self):
        import hold
        one, two = {"command": "rm notes/a.md"}, {"command": "touch notes/b"}
        sid, got = self.asks({"tools": [["Bash", one], ["Bash", two]]})
        rows = self.until(lambda: (lambda r: r if len(r) == 2 else None)(hold.approvals(self.root)))
        b = next(r for r in rows if "touch" in r["exact"])
        self.assertEqual("waiting", session_state.answer(self.s, sid)["state"])
        hold.answer_approval(self.root, sid, b["approval"], b["digest"], True, "mac")
        self.until(lambda: (self.zone / "notes" / "b").exists())
        self.assertTrue(self.note.exists())
        turns.cancel(self.s, sid)
        self.assertTrue(self.note.exists())

    def test_what_is_refused_whoever_would_say_yes(self):
        self.play({"tool": "Read", "input": {"file_path": str(self.root / "Zones" / "Personal" / "Todo.md")}}, {"tool": "Read", "input": {"file_path": str(self.remote / "session.key")}},
                  {"tool": "mcp__claude_ai_Garrick__session_approve", "input": {"answer": "yes"}}, {"tool": "Read", "input": {"file_path": str(self.note)}}, {"tool": "Bash", "input": {"command": "ls notes"}},
                  {"tool": "Skill", "input": {"skill": "x"}}, {"say": "Read."})
        got = self.send(self.open())
        self.assertEqual("done", got["state"], got)
        self.assertEqual(["Read", "Bash", "Skill"], [r[0] for r in self.lines("ran")])

    def test_no_copy_no_turn(self):
        self.play({"say": "x"})
        sid = self.open()
        closed = self.zone / "closed"
        closed.mkdir()
        closed.chmod(0)
        got = self.send(sid)
        closed.chmod(0o700)
        self.assertEqual(("failed", turn_copy.NO_COPY), (got["state"], got["say"]))
        self.assertEqual([], self.lines("calls"))


class TestTheCopy(support.TurnsCase):
    def test_what_a_turn_changed_is_kept_and_put_back_over_nothing(self):
        z = self.zone
        for name, text in (("held.md", "in git"), ("ignored.txt", "not in git"), ("same.md", "same"), ("sub/deep.md", "deep")):
            (z / name).parent.mkdir(exist_ok=True)
            (z / name).write_text(text)
        (z / "link").symlink_to("held.md")
        copy, held = turn_copy.before(self.remote, "ab" * 8, 1, z)
        self.assertEqual(0o700, os.stat(str(copy)).st_mode & 0o777)
        (z / "ignored.txt").unlink()
        (z / "sub" / "deep.md").unlink()
        (z / "sub").rmdir()
        (z / "link").unlink()
        (z / "held.md").write_text("changed")
        (z / "new.md").write_text("new")
        got = turn_copy.after(copy, held, z)
        self.assertNotIn("link to", turn_copy.said(got, True))                                     # it stays in the zone
        self.assertEqual((["new.md"], ["held.md"], ["ignored.txt", "link", "sub/deep.md"]), (got["new"], got["changed"], got["gone"]))
        self.assertIn("3 files are gone: ignored.txt, link, sub/deep.md", turn_copy.said(got))
        self.assertEqual({"held.md", "ignored.txt", "link", "sub/deep.md"}, {r[3] for r in turn_copy.files(self.remote)})
        self.assertEqual("", turn_copy.back(self.remote, copy.name, "sub/deep.md"))
        self.assertEqual("deep", (z / "sub" / "deep.md").read_text())
        self.assertIn("is there now", turn_copy.back(self.remote, copy.name, "held.md"))
        self.assertEqual("changed", (z / "held.md").read_text())
        for bad in ("../x", "/etc/passwd", "none"):
            self.assertTrue(turn_copy.back(self.remote, copy.name, bad))
        turn_copy.tidy(self.remote, time.time() + turn_copy.KEEP + 60)
        self.assertFalse(copy.exists())

    def test_a_link_out_of_the_zone_is_said_when_something_ran(self):
        (self.zone / "shared").symlink_to(self.home)
        copy, held = turn_copy.before(self.remote, "ab" * 8, 1, self.zone)
        got = turn_copy.after(copy, held, self.zone)
        self.assertIn("The zone has a link to another place", turn_copy.said(got, True))
        self.assertEqual("", turn_copy.said(got))

    def test_old_copies_go_at_the_services_start_with_the_switch_off(self):
        (self.zone / "gone.md").write_text("x")
        copy, held = turn_copy.before(self.remote, "ab" * 8, 1, self.zone)
        (self.zone / "gone.md").unlink()
        turn_copy.after(copy, held, self.zone)
        old = time.time() - turn_copy.KEEP - 60
        (copy / "about.json").write_text(json.dumps(dict(json.loads((copy / "about.json").read_text()), made=old)))
        os.utime(str(copy), (old, old))
        self.switch(False)
        mod("tools/session_start").sweep(self.remote)
        self.assertFalse(copy.exists())

    def test_the_history_taken_away_can_come_back_and_nothing_changed_leaves_nothing(self):
        copy, held = turn_copy.before(self.remote, "ab" * 8, 1, self.zone)
        turn_copy.after(copy, held, self.zone)
        self.assertFalse(copy.exists())
        import shutil
        copy, held = turn_copy.before(self.remote, "ab" * 8, 2, self.zone)
        shutil.rmtree(str(self.zone / ".git"))
        got = turn_copy.after(copy, held, self.zone)
        self.assertTrue(got["history"])
        self.assertTrue((copy / "zone" / ".git" / "HEAD").is_file())


class FakeBot(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.got.append((self.path.rsplit("/", 1)[1], body))
        if (body.get("reply_parameters") or {}).get("message_id") in self.server.refuses:
            self.send_response(400)
            self.end_headers()
            return
        out = json.dumps({"ok": True, "result": {"message_id": 100 + len(self.server.got)}}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


class TestTelegram(Asking):
    """The question in Telegram and its answer, with a bot of this test's own on 127.0.0.1."""

    def setUp(self):
        super().setUp()
        self.bot = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeBot)
        self.bot.got, self.bot.refuses = [], ()
        threading.Thread(target=self.bot.serve_forever, daemon=True).start()
        self.addCleanup(self.bot.server_close)
        self.addCleanup(self.bot.shutdown)
        (self.home / "telegram.json").write_text(json.dumps({"chat_id": 77, "workspace": str(self.root), "api_base": "http://127.0.0.1:%d" % self.bot.server_port}))
        import channel_state
        channel_state.write(state="running", beat=time.time() + 600)
        status = self.root / "System" / "status" / "telegram_delivery.py"         # the token comes from the Keychain: in this copy of the file, from the test
        status.write_text(status.read_text().replace("def keychain_token(", "def keychain_token(*a):\n    return 'fake-token'\n\n\ndef real_keychain_token(", 1))
        self.phone(True)

    def phone(self, on):
        lib = turn_tell._notices(self.root)
        lib.set_phone(self.root, on)

    def receiver(self):
        import telegram_receiver as t
        mods = t.load_modules(self.root)
        r = t.Receiver(self.root, mods["telegram_delivery"].Bot("fake-token", "http://127.0.0.1:%d" % self.bot.server_port), 77, mods)
        self.n = getattr(self, "n", 0)

        def says(text, to, chat=77):
            self.n += 1
            update = {"update_id": self.n, "message": {"message_id": 1000 + self.n, "text": text, "date": 1, "chat": {"type": "private", "id": chat}, "from": {"id": chat},
                                                       "reply_to_message": {"message_id": to} if to else None}}
            with mock.patch.object(r.bot, "updates", lambda **k: [update]):
                r.poll_once()
            return self.bot.got[-1][1]["text"]
        return says

    def sent(self):
        return [b for m, b in self.bot.got if m == "sendMessage"]

    def test_the_message_holds_the_whole_action_and_a_reply_of_yes_releases_it_once(self):
        sid, got = self.asks(self.RM)
        self.assertIn("in Telegram", got["say"])
        asked, = self.sent()
        self.assertEqual(77, asked["chat_id"])
        self.assertIn("\n\nrm notes/a.md\n\n", asked["text"])
        self.assertNotIn("List the files", asked["text"])
        mid = tr.approval(self.remote, sid, got["waiting"][0]["approval"])["message"]
        says = self.receiver()
        import hold
        says("yes", mid, chat=78)                                   # another chat: not even read
        self.assertTrue(self.note.exists())
        says("yes", None)
        self.assertEqual(hold.YES_OR_NO, says("yes please do", mid))
        says("yes", mid + 50)
        time.sleep(0.6)
        self.assertTrue(self.note.exists())
        self.assertIn("goes on", says("Yes.", mid))
        self.over(sid)
        self.assertFalse(self.note.exists())
        self.assertEqual("It was answered Yes in Telegram. The action was let through.", says("no", mid))
        self.assertEqual(1, len([r for r in self.lines("ran")]))

    def test_a_yes_by_itself_is_told_where_to_answer_and_releases_nothing(self):
        """#1095: with one that waits, its command and a reply to its message; with two, how many; with none, as any message."""
        says = self.receiver()
        self.assertEqual("Which thread?", says("Yes", None))
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        mid = tr.approval(self.remote, sid, aid)["message"]
        import exchanges
        for ex in exchanges.load()["exchanges"].values():
            self.assertLess(ex["created"], tr.approval(self.remote, sid, aid)["made"], "the older question does not take the word")
        for word in ("Yes", "yes.", "ok", "Sure!", "no", "stop", "Cancel"):
            said = says(word, None)
            self.assertIn("Reply yes or no to the message", said, word)
            self.assertTrue(said.endswith("\n\nrm notes/a.md"), word)
            self.assertEqual(mid, self.sent()[-1]["reply_parameters"]["message_id"], word)
        self.assertIn("Reply yes or no to the message", says("yes", mid + 50), "a reply to a message that nobody knows")
        for other in ("yes please", "yes, in Acme Review", "no idea", "note yes"):
            self.assertNotIn("waits for your answer", says(other, None), other)
        time.sleep(0.6)
        self.assertEqual("waiting", tr.approval(self.remote, sid, aid)["state"])
        self.assertTrue(self.note.exists())
        self.assertIn("goes on", says("yes", mid))
        self.over(sid)
        for ex in list(exchanges.load()["exchanges"]):
            exchanges.close(ex, "done")
        self.assertEqual("Which thread?", says("yes", None), "nothing waits any more, though the record of it is kept")

    def test_a_yes_by_itself_is_answered_when_nothing_can_be_sent_under_the_message_that_asked(self):
        sid, got = self.asks(self.RM)
        aid = got["waiting"][0]["approval"]
        says = self.receiver()
        self.bot.refuses = (tr.approval(self.remote, sid, aid)["message"],)
        said = says("yes", None)
        self.assertIn("An action waits for your answer. Nothing was done yet.", said)
        self.assertIn("at the Mac", said)
        self.assertEqual(1000 + self.n, self.sent()[-1]["reply_parameters"]["message_id"], "under the owner's own message")
        self.assertEqual("waiting", tr.approval(self.remote, sid, aid)["state"])
        self.assertTrue(self.note.exists())

    def test_a_yes_by_itself_with_two_that_wait_and_with_one_at_the_mac(self):
        import hold
        says = self.receiver()
        sid, got = self.asks({"tools": [["Bash", {"command": "rm notes/a.md"}], ["Bash", {"command": "touch notes/b"}]]})
        self.until(lambda: len([e for e in hold.load()["held"] if e["state"] == hold.ASKS]) == 2)
        said = says("yes", None)
        self.assertEqual("2 actions wait for your answer. Nothing was done yet. Reply yes or no to the message of the one you mean.", said)
        turns.cancel(self.s, sid)
        for step, where in (({"tool": "Bash", "input": {"command": "rm \u202enotes/a.md"}}, "at the Mac"),
                            ({"tool": "Edit", "input": {"file_path": str(self.note), "old_string": "old", "new_string": "new"}}, "in the chat")):
            sid, got = self.asks(step)
            said = says("yes", None)
            self.assertIn("waits for your answer, but not here. Nothing was done yet. Answer " + where, said)
            self.assertNotIn("a.md", said)
            turns.cancel(self.s, sid)
        self.assertEqual((True, "old text\n"), (self.note.exists(), self.note.read_text()))

    def test_a_later_question_of_the_bot_keeps_its_answer(self):
        import exchanges
        import hold
        says = self.receiver()
        sid, got = self.asks(self.RM)
        place = {"zone": "Work", "project": "Acme Review", "thread": "Pricing", "said": "Pricing"}
        ex = exchanges.new(None, None, None, "", pending_subject={"text": "how are we doing", "offer": [place]})
        before = len(self.sent())
        with self.assertRaises(IndexError):
            self.bot.got.clear(), says("yes", None)                 # the yes goes to the question: the work is queued, and nothing is said
        self.assertEqual("answered", exchanges.get(ex["id"])["closed"])
        self.assertGreater(before, 0)
        for e in exchanges.load()["exchanges"]:
            exchanges.close(e, "done")
        hold.add("telegram", "Work", "", "Send it", "x", {"tool": "mcp__mail__send_message", "args": {}})
        self.assertEqual("Which thread?", says("yes", None))
        turns.cancel(self.s, sid)

    def test_a_reply_of_no_and_a_yes_after_the_end(self):
        sid, got = self.asks(self.RM)
        a = tr.approval(self.remote, sid, got["waiting"][0]["approval"])
        says = self.receiver()
        self.assertIn("does not run", says("no", a["message"]))
        self.over(sid)
        self.assertEqual("That action is not waiting any more. Nothing was done.", says("yes", a["message"]))
        self.assertTrue(self.note.exists())

    def test_an_older_garrick_neither_runs_nor_lists_the_entry(self):
        sid, got = self.asks(self.RM)
        import importlib.util
        import subprocess
        src = subprocess.run(["git", "-C", str(support.support.REPO), "show", "v0.111.0:extras/status/hold.py"], capture_output=True, text=True)
        if src.returncode:
            self.skipTest("no tag in this clone")
        old = self.home / "old_hold.py"
        old.write_text(src.stdout)
        spec = importlib.util.spec_from_file_location("old_hold", str(old))
        hold = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hold)
        entry, = [e for e in hold.load()["held"]]
        self.assertEqual(([], [], None, None), (hold.pending(), hold.listing(), hold.by_message(entry["message_id"]), hold.cancelled_by_message(entry["message_id"])))
        ran = []
        self.assertEqual("That action is not waiting any more.", hold.run(entry["id"], self.root, lambda *a: ran.append(a)))
        self.assertEqual("That action is not waiting any more.", hold.cancel(entry["id"]))
        self.assertEqual([], ran)
        self.assertNotIn("rm notes", json.dumps(entry))

    def test_a_long_or_odd_one_stays_at_the_mac(self):
        for command, words_ in (("echo " + "a" * 4000 + "; rm notes/a.md", "aaaa"), ("rm \u202enotes/a.md", "rm")):
            before = len(self.sent())
            sid, got = self.asks({"tool": "Bash", "input": {"command": command}})
            asked, = self.sent()[before:]
            self.assertIn("only the Mac can show whole", asked["text"])
            self.assertNotIn(words_, asked["text"])
            self.assertNotIn("in Telegram", got["say"])
            a = tr.approval(self.remote, sid, got["waiting"][0]["approval"])
            self.assertEqual((0, False), (a["message"], tr.answer(self.remote, sid, a["id"], True, "telegram", a["digest"], 0)[0]))
            import hold
            self.assertTrue(hold.approvals(self.root)[0]["exact"].endswith("notes/a.md"))
            turns.cancel(self.s, sid)
            self.assertTrue(self.note.exists())

    def test_a_chat_kind_sends_no_message_and_with_the_switch_off_the_start_says_only_the_mac(self):
        self.asks({"tool": "Edit", "input": {"file_path": str(self.note), "old_string": "old", "new_string": "new"}})
        self.assertEqual([], self.sent())
        self.assertIn(turn_tell.BOTH_SAY, turn_tell.before(self.root))
        self.phone(False)
        self.assertIn(turn_tell.ONLY_MAC_SAY, turn_tell.before(self.root))
        settings = self.root / "System" / "garrick-settings.json"
        was = settings.read_text(encoding="utf-8") if settings.exists() else "{}"
        settings.write_text(json.dumps(dict(json.loads(was), ask=False)), encoding="utf-8")
        self.assertIn(turn_tell.NOWHERE_SAY, turn_tell.before(self.root))            # the dialog is in the Ask box
        settings.write_text(was, encoding="utf-8")
        self.assertIsNone(turn_tell.telegram(self.root))


class TestNotices(Asking):
    def test_a_notice_has_the_zone_and_nothing_of_the_action(self):
        said = self.home / "said"
        teller = self.home / "teller"
        teller.write_text("#!/bin/sh\nprintf '%%s|%%s\\n' \"$1\" \"$2\" >> '%s'\n" % said)
        teller.chmod(0o755)
        os.environ["GARRICK_NOTIFY_CMD"] = str(teller)
        with mock.patch.object(turn_tell, "KEPT", turn_tell.KEPT + ("GARRICK_NOTIFY_CMD",)):
            sid, got = self.asks(self.RM)
            turns.approve(self.s, sid, got["waiting"][0]["approval"], "no")
            self.over(sid)
        text = said.read_text()
        self.assertIn("A session needs your yes", text)
        self.assertIn("A session has finished", text)
        self.assertIn("In Work.", text)
        self.assertNotIn("notes", text)


if __name__ == "__main__":
    unittest.main()
