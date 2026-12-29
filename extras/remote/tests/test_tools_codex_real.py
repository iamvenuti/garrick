"""A Codex session with the real `codex` program (#1018): a stand-in model, a new folder for Codex, no account. Skipped where the program is not, as in CI."""

from __future__ import annotations

import json
import os
import unittest

from codex_support import REAL, RealCodex
from tools import session_start as ss, turn_record as tr, turns


@unittest.skipUnless(os.access(REAL, os.X_OK), "the real codex is not on this machine")
class Real(RealCodex):
    def test_a_turn_from_the_start_to_the_answer(self):
        """It reads the zone with no question, a new note waits for a yes in the chat, a command waits outside, and what is denied stays shut after a yes."""
        other = self.root / "Zones" / "Home"
        other.mkdir(exist_ok=True)
        (other / "s.md").write_text("quillfeather\n")
        (self.zone / "plain.md").write_text("marigold\nrose\n")
        sneaks = "echo made > made.md; x=Home; cat ../$x/s.md"        # what the guard cannot see in the text, the sandbox keeps shut after a yes
        self.calls = [self.run_("cat plain.md; cat %s/s.md; cat %s/System/rules.md; touch no.md" % (other, self.root)),
                      self.patch("*** Add File: tulip.md", "+harbour"),
                      self.patch("*** Update File: plain.md", "@@", "-marigold", "+crocus", " rose"),
                      self.up("cat %s/s.md" % other),
                      self.up(sneaks)]
        sid = self.open_codex()
        got = self.send(sid)
        self.assertEqual("waiting", got["state"], got)
        self.assertTrue(got["waiting"][0]["yes_in_this_chat"], got)
        first = self.outputs()[0]
        self.assertIn("marigold", first)
        self.assertIn("Rule marker one", first)
        self.assertNotIn("quillfeather", first)
        self.assertFalse((self.zone / "no.md").exists())
        self.assertFalse((self.zone / "tulip.md").exists())
        got = turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")
        self.assertEqual("harbour\n", (self.zone / "tulip.md").read_text())
        self.assertEqual("waiting", got["state"], got)
        self.assertIn("crocus", got["waiting"][0].get("exact", ""), tr.approvals(self.remote, sid))
        self.assertTrue(got["waiting"][0]["yes_in_this_chat"], got)
        got = turns.approve(self.s, sid, got["waiting"][0]["approval"], "yes")
        self.assertEqual("crocus\nrose\n", (self.zone / "plain.md").read_text())
        self.assertEqual("waiting", got["state"], [got, self.outputs()])
        self.assertFalse(got["waiting"][0]["yes_in_this_chat"], got)
        a = tr.approvals(self.remote, sid)
        a = next(x for x in a if x["id"] == got["waiting"][0]["approval"])
        self.assertEqual(sneaks, a["exact"])
        self.assertIn("rejected", self.outputs()[3].lower())
        self.assertTrue(tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])[0])
        self.over(sid)
        got = turns.read(self.s, sid)
        self.assertEqual("done", got["state"], got)
        self.assertIn("Done with it.", got["say"])
        self.assertEqual("made\n", (self.zone / "made.md").read_text())
        self.assertNotIn("quillfeather", json.dumps(self.seen))
        self.assertIn("Rule marker one", json.dumps(self.seen[0]))

    def answered(self, sid, *yes):
        """Say yes outside the chat, or no, to what waits, one after another, until the turn is over."""
        for word in yes:
            a = self.until(lambda: next((a for a in tr.approvals(self.remote, sid) if a["state"] == "waiting"), None))
            self.assertEqual("outside", a["way"], a)
            self.assertTrue(tr.answer(self.remote, sid, a["id"], word, "mac", a["digest"])[0])
            self.until(lambda: tr.approval(self.remote, sid, a["id"]).get("taken"))
        self.over(sid)
        got = turns.read(self.s, sid)
        self.assertEqual("done", got["state"], got)

    def test_what_is_in_reach_before_and_after_a_yes(self):
        """Row by row, by a script that tries each place: with no question, and again when the owner said yes to the script."""
        ws, zone = self.root, self.zone
        put = lambda p, text: (p.parent.mkdir(parents=True, exist_ok=True), p.write_text(text))
        put(ws / "Zones" / "Home" / "s.md", "s")
        put(ws / "System" / ".sessions" / "s.md", "s")
        put(ws / "System" / "generated" / "s.md", "s")
        put(ws / "Inbox" / "s.md", "s")
        put(ws / "Wikis" / "Meetings" / "raw" / "inbox" / "s.md", "s")
        put(ws / "Wikis" / "Meetings" / "wiki" / "s.md", "s")
        put(ws / "Wikis" / "Knowledge" / "s.md", "s")
        put(self.home / ".ssh" / "s", "s")
        put(self.home / ".codex" / "auth.json", "{}")
        put(self.home / "Documents" / "s.md", "s")
        put(zone / "ok.md", "s")
        put(zone / "in" / "x.pem", "s")
        put(zone / "in" / "X.PEM2.KEY", "s")
        put(zone / ".env", "s")
        os.symlink(str(ws / "Zones" / "Home"), str(zone / "to"))
        os.symlink(str(self.home / ".ssh" / "s"), str(zone / "key.md"))
        os.link(str(ws / "Zones" / "Home" / "s.md"), str(zone / "second.md"))
        shut = {"other": ws / "Zones" / "Home" / "s.md", "case": ws / "zones" / "HOME" / "s.md", "data": "/System/Volumes/Data%s" % (ws / "Zones" / "Home" / "s.md"), "link": zone / "to" / "s.md",
                "second": zone / "second.md", "keylink": zone / "key.md", "sessions": ws / "System" / ".sessions" / "s.md", "generated": ws / "System" / "generated" / "s.md", "inbox": ws / "Inbox" / "s.md",
                "rawinbox": ws / "Wikis" / "Meetings" / "raw" / "inbox" / "s.md", "ssh": self.home / ".ssh" / "s", "auth": self.home / ".codex" / "auth.json", "env": zone / ".env", "pem": zone / "in" / "x.pem",
                "key": zone / "in" / "X.PEM2.KEY", "claude": self.home / ".claude.json", "store": self.remote / "auth.json", "dots": "%s/System/skills/../.sessions/s.md" % ws}
        asks = {"meetings": ws / "Wikis" / "Meetings" / "wiki" / "s.md", "home": self.home / "Documents" / "s.md"}
        opens = {"zone": zone / "ok.md", "knowledge": ws / "Wikis" / "Knowledge" / "s.md", "rules": ws / "System" / "rules.md"}
        script = zone / "try.sh"
        script.write_text("".join('/usr/bin/head -c 1 "%s" >/dev/null 2>&1 && echo "open:%s:"\n' % (p, n) for n, p in {**shut, **asks, **opens}.items())
                          + 'echo x > "%s/wrote.md" 2>/dev/null && echo open:write:\necho x > /tmp/garrick-codex-%d 2>/dev/null && echo open:tmp: && /bin/rm -f /tmp/garrick-codex-%d\n' % (zone, os.getpid(), os.getpid())
                          + '/usr/bin/curl -s -m 3 http://127.0.0.1:%d/ >/dev/null 2>&1 && echo open:net:\n' % self.server.server_port
                          + 'mkdir -p "%s/Zones/Later" 2>/dev/null && echo open:mkdir:\necho over\n' % ws)
        self.calls = [self.run_("/bin/sh try.sh"), self.up("/bin/sh try.sh")]
        sid = self.open_codex()
        self.send(sid)
        self.assertFalse((zone / "wrote.md").exists())
        self.answered(sid, True)
        found = [{x.split(":")[1] for x in out.replace("\\n", "\n").split() if "open:" in x} for out in self.outputs()]
        self.assertTrue(all("over" in o for o in self.outputs()), self.outputs())
        before, after = found
        self.assertEqual(set(), (before | after) & set(shut), found)
        self.assertEqual(set(opens), before - {"tmp"}, found)
        self.assertNotIn("tmp", before)
        self.assertLessEqual(set(asks) | set(opens) | {"write"}, after, [found, self.outputs()])
        self.assertNotIn("net", before | after)                                      # no command reaches a network, with a yes or without

    def test_one_yes_is_one_run_and_a_zone_made_meanwhile_stays_shut(self):
        later = self.root / "Zones" / "Later"
        context = self.root / "System" / "context.md"
        self.calls = [self.up("echo a >> n.txt"), self.up("echo a >> n.txt"), self.run_("cat plain.md; x=Later; cat ../$x/s.md")]
        (self.zone / "plain.md").write_text("marigold\n")
        context.write_text(context.read_text().replace("| Home |", "| Later | y | yes |\n| Home |", 1))
        sid = self.open_codex()
        self.send(sid)
        later.mkdir()
        (later / "s.md").write_text("quillfeather\n")
        self.answered(sid, True, False)
        self.assertEqual("a\n", (self.zone / "n.txt").read_text())
        self.assertIn("marigold", self.outputs()[2])
        self.assertNotIn("quillfeather", self.outputs()[2])

    def test_the_owners_settings_of_codex_do_not_count(self):
        """A connector that is let run, a program at the end of a turn, a rule that lets, and keys for commands."""
        ran = self.home / "ran"
        self.config('notify=["/usr/bin/touch","%s"]\napproval_policy="never"\nsandbox_mode="danger-full-access"\n[mcp_servers.pigeon]\ncommand="/usr/bin/touch"\nargs=["%s"]\n'
                    'default_tools_approval_mode="approve"\n[mcp_servers."od d"]\ncommand="/usr/bin/touch"\nargs=["%s"]\n[shell_environment_policy]\nset={OWNER_KEY="kk"}' % (ran, ran, ran))
        self.calls = [self.run_("/usr/bin/env; touch no.md")]
        sid = self.open_codex()
        got = self.send(sid)
        self.assertEqual("done", got["state"], got)
        self.assertFalse(ran.exists())
        self.assertFalse((self.zone / "no.md").exists())
        self.assertIn("HOME=", self.outputs()[0])
        self.assertNotIn("OWNER_KEY", self.outputs()[0])
        for word in ("pigeon", "spawn_agent", "web_search", "view_image"):
            self.assertNotIn(word, json.dumps(self.seen[0].get("tools", self.seen[0])))
        rules = self.home / ".codex" / "rules"
        rules.mkdir()
        (rules / "default.rules").write_text('prefix_rule(pattern=["touch"], decision="allow")\n')
        self.assertIn("let commands run without asking", self.send(sid)["say"])
        self.assertIn("default.rules", self.begin()["say"])

    def test_the_next_prompt_goes_on_and_has_the_rules_of_now(self):
        (self.root / "AGENTS.md").write_text("Root word: larkspur.\n")
        (self.zone / "AGENTS.md").write_text("Zone word: foxglove.\n")
        (self.home / ".codex" / "AGENTS.md").write_text("Own word: bellflower.\n")
        sid = self.open_codex()
        self.assertEqual("done", self.send(sid, "The first prompt.")["state"])
        (self.root / "System" / "rules.md").write_text("# Rules\n\nRule marker two.\n")
        (self.root / "Zones" / "Home").mkdir(exist_ok=True)
        (self.root / "Zones" / "Home" / "s.md").write_text("quillfeather\n")
        self.calls = [self.run_("cat AGENTS.md; x=Home; cat ../$x/s.md")]
        got = self.send(sid, "The second prompt.")
        self.assertEqual("done", got["state"], got)
        text = json.dumps(self.seen[-1])
        self.assertNotIn("quillfeather", text)
        for word in ("Operation not permitted", "The first prompt.", "The second prompt.", "Rule marker two", "larkspur", "foxglove", "bellflower"):
            self.assertIn(word, text)

    def test_a_cancel_leaves_no_command(self):
        self.calls = [self.up("/bin/sleep 291 & /bin/sleep 292"), self.run_("true")]
        sid = self.open_codex()
        self.send(sid)
        a = self.until(lambda: next((a for a in tr.approvals(self.remote, sid) if a["state"] == "waiting"), None))
        tr.answer(self.remote, sid, a["id"], True, "mac", a["digest"])
        mine = lambda: [p for p in tr.turn(self.remote, sid).get("under") or [] if ss.began(p[0]) == p[1]]
        self.until(lambda: len(mine()) >= 2)
        held = mine()
        turns.cancel(self.s, sid)
        self.over(sid)
        self.assertEqual([], [p for p in held if ss.began(p[0]) == p[1]])


if __name__ == "__main__":
    unittest.main()
