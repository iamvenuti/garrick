"""Remote access (preview): the open panel reads its view again after an action (#822).

    cd tests && python3 -m unittest test_remote_refresh

Turn on, Turn off, Check the address again and a role change in This computer each answer with `remote_view`, the panel as it is after the
action, so the page never keeps a step or a refusal from before it. The extra here is a fake that records what it did; the real `state.view`
has its own tests (test_remote_state).
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

import test_settings_actions as sa  # noqa: E402

pa = sa.pa

FAKE = '''
import json
from pathlib import Path

def run(ws, req):
    Path(ws, "System", "remote", "last.json").write_text(json.dumps(req), encoding="utf-8")
    if req.get("grant") == "bad":
        return {"ok": False, "say": "No such grant."}
    if req.get("grant") == "boom":
        raise RuntimeError("secret detail")
    return {"ok": True, "say": "Done: %s." % req["action"]}

def view(ws):
    last = json.loads(Path(ws, "System", "remote", "last.json").read_text(encoding="utf-8")) if Path(ws, "System", "remote", "last.json").is_file() else {}
    role = "solo"
    try:
        role = json.loads(Path.home().joinpath(".config", "garrick", "machine.json").read_text(encoding="utf-8")).get("role", "solo")
    except (OSError, ValueError):
        pass
    return {"installed": True, "after": last.get("action", ""), "role": role,
            "refusal": "This computer is set up as a roaming computer." if role == "roaming" else ""}
'''


class Refresh(sa.SettingsCase):
    def install(self, text=FAKE):
        folder = self.root / "System" / "remote"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "settings_actions.py").write_text(text, encoding="utf-8")

    def test_turn_on_answers_with_the_panel_as_it_is_after_it(self):
        self.install()
        out = self.go({"verb": "remote", "action": "enable", "adapter": "own", "address": "https://mcp.acme.example"})
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["remote_view"]["after"], "enable")

    def test_turn_off_answers_with_the_panel_as_it_is_after_it(self):
        self.install()
        self.go({"verb": "remote", "action": "enable"})
        out = self.go({"verb": "remote", "action": "off"})
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["remote_view"]["after"], "off")

    def test_check_the_address_again_answers_with_the_panel_as_it_is_after_it(self):
        self.install()
        self.go({"verb": "remote", "action": "off"})
        out = self.go({"verb": "remote", "action": "enable", "adapter": "own", "address": "https://mcp.acme.example"})   # what the button sends
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["remote_view"]["after"], "enable")

    def test_a_role_change_answers_with_the_panel_as_it_is_after_it(self):
        self.install()
        out = self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["remote_view"]["role"], "roaming")
        self.assertIn("roaming", out["remote_view"]["refusal"])
        back = self.go({"verb": "machine-role", "role": "server", "name": "mini"})
        self.assertEqual((back["remote_view"]["role"], back["remote_view"]["refusal"]), ("server", ""))

    def test_a_refusal_answers_with_the_panel_too(self):
        self.install()
        out = self.go({"verb": "remote", "action": "revoke", "grant": "bad"})
        self.assertFalse(out["ok"])
        self.assertEqual(out["say"], "No such grant.")
        self.assertEqual(out["remote_view"]["after"], "revoke")
        boom = self.go({"verb": "remote", "action": "revoke", "grant": "boom"})
        self.assertFalse(boom["ok"])
        self.assertIn("RuntimeError", boom["say"])
        self.assertNotIn("secret detail", json.dumps(boom))
        self.assertIn("remote_view", boom)

    def test_without_the_extra_or_without_a_view_there_is_no_panel_in_the_reply(self):
        self.assertNotIn("remote_view", self.go({"verb": "machine-role", "role": "server", "name": "mini"}))
        self.install(FAKE.split("def view")[0])                                      # an older extra: no `view`
        self.assertNotIn("remote_view", self.go({"verb": "remote", "action": "enable"}))
        self.install(FAKE.replace("def view(ws):", "def view(ws):\n    raise RuntimeError('x')\n"))          # a view that fails
        out = self.go({"verb": "remote", "action": "enable"})
        self.assertTrue(out["ok"], out)
        self.assertNotIn("remote_view", out)

    def test_a_laptop_copy_is_refused_while_remote_access_is_on_or_paused_and_the_service_is_not_touched(self):
        status = FAKE.replace('return {"installed": True,', 'return {"installed": True, "status": Path(ws, "System", "remote", "status.txt").read_text().strip(),')
        self.install(status)
        remote = self.root / "System" / "remote"
        for state in ("on", "paused"):
            (remote / "status.txt").write_text(state)
            out = self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})
            self.assertFalse(out["ok"], out)
            self.assertEqual("Turn remote access off first. A laptop copy cannot serve it.", out["say"])
            self.assertEqual(state, out["remote_view"]["status"])
            self.assertFalse((remote / "last.json").exists())                          # no remote action ran
            self.assertFalse((self.home / ".config" / "garrick" / "machine.json").exists())   # no role was written
        (remote / "status.txt").write_text("off")
        self.assertTrue(self.go({"verb": "machine-role", "role": "roaming", "name": "laptop", "server": "mini"})["ok"])

    def test_no_other_verb_carries_it(self):
        self.install()
        out = self.go({"verb": "read-guard", "mode": "warn"})
        self.assertNotIn("remote_view", out)


if __name__ == "__main__":
    unittest.main()


# ---- the page script: what it draws from the view in the reply --------------------------------------------------------------------

import shutil  # noqa: E402
import subprocess  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "extras" / "status"))
import settings_remote as sr  # noqa: E402

HARNESS = r"""
function El(tag){var e={tagName:tag,children:[],dataset:{},className:'',hidden:false,text:'',attrs:{},listeners:{},
 appendChild:function(c){this.children.push(c);return c},addEventListener:function(n,f){this.listeners[n]=f},
 querySelector:function(sel){var f=null;(function walk(n){n.children.forEach(function(c){if(!f&&c.tagName===sel)f=c;walk(c)})})(this);return f},
 querySelectorAll:function(){return[]}};
 Object.defineProperty(e,'textContent',{get:function(){return this.text+this.children.map(function(c){return c.textContent}).join('')},
 set:function(v){this.text=String(v);this.children=[]}});return e}
var els={};['remote-settings','remote-said','remote-pill','remote-steps','remote-address'].forEach(function(id){els[id]=El('x');els[id].id=id});
els['remote-address'].appendChild(El('b'));
var posted=[];var io=null;
global.IntersectionObserver=function(cb){io=cb;this.observe=function(){}};
global.window={webkit:{messageHandlers:{garrick:{postMessage:function(m){posted.push(m)}}}}};
global.document={getElementById:function(id){return els[id]||els['remote-settings'].children.filter(function(c){return c.id===id})[0]||null},createElement:function(t){return El(t)},createTextNode:function(t){var n=El('#text');n.text=t;return n}};
var sec=els['remote-settings'];sec.dataset.state=STATE;
%(js)s
var out=[];function snap(){return {state:sec.dataset.state,pill:els['remote-pill'].textContent,steps:els['remote-steps'].children.map(function(li){return li.dataset.done+':'+li.textContent}),
 refusal:(function(){var n=sec.children.filter(function(c){return c.id==='remote-refusal'})[0];return n?[n.textContent,n.hidden]:null})(),
 address:els['remote-address'].querySelector('b').textContent,posted:posted.length}}
SCENARIO
console.log(JSON.stringify(out));
"""


def run_page(state, scenario):
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("no node here")
    code = HARNESS % {"js": sr.JS}
    code = code.replace("STATE", json.dumps(state), 1).replace("SCENARIO", scenario)
    done = subprocess.run([node, "-e", code], capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class PageScript(unittest.TestCase):
    VIEW = ("{installed:true,status:'on',refusal:'',address:{url:'https://mcp.acme.example'},"
            "steps:[{key:'on',text:'Remote access is turned on',done:true},"
            "{key:'service',text:'The service starts when you log in',done:false,note:'The service is not running. Turn remote access off and on again.'}]}")

    def test_after_an_action_the_steps_come_from_the_view_not_from_before_it(self):
        for action in ("enable", "off"):
            with self.subTest(action=action):
                got = run_page("off", "window.GarrickActed({verb:'remote',action:'%s'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % (action, self.VIEW))[0]
                self.assertEqual(got["state"], "on")
                self.assertEqual(got["steps"][0], "true:Done Remote access is turned on")
                self.assertEqual(got["steps"][1], "false:To do The service starts when you log in The service is not running. Turn remote access off and on again.")
                self.assertEqual(got["address"], "https://mcp.acme.example")

    def test_a_refusal_in_the_reply_still_redraws_the_panel(self):
        got = run_page("on", "window.GarrickActed({verb:'remote',action:'enable'},{ok:false,say:'No.',remote_view:%s});out.push(snap())" % self.VIEW)[0]
        self.assertEqual(got["state"], "on")
        self.assertEqual(len(got["steps"]), 2)

    def test_a_role_change_that_refuses_closes_the_open_panel_and_one_that_allows_opens_it(self):
        refused = "{installed:true,status:'off',refusal:'This computer is set up as a roaming computer.',steps:[],address:{}}"
        got = run_page("on", "window.GarrickActed({verb:'machine-role',role:'roaming'},{ok:true,say:'x',remote_view:%s});out.push(snap());"
                             "window.GarrickActed({verb:'machine-role',role:'server'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % (refused, self.VIEW))
        self.assertEqual(got[0]["state"], "refused")
        self.assertEqual(got[0]["pill"], "Cannot be turned on")
        self.assertEqual(got[0]["refusal"], ["This computer is set up as a roaming computer.", False])
        self.assertEqual(got[1]["state"], "on")
        self.assertTrue(got[1]["refusal"][1])                      # the refusal is hidden again

    def test_a_panel_drawn_as_refused_asks_for_a_rebuild_when_the_role_now_allows_it(self):
        allowed = "{installed:true,status:'off',refusal:'',steps:[],address:{}}"
        got = run_page("refused", "window.GarrickActed({verb:'machine-role',role:'server'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % allowed)[0]
        self.assertEqual(got["posted"], 1)
        again = run_page("refused", "window.GarrickActed({verb:'machine-role',role:'roaming'},{ok:true,say:'x',remote_view:{installed:true,refusal:'x',steps:[]}});out.push(snap())")[0]
        self.assertEqual(again["posted"], 0)

    def test_a_panel_that_says_still_on_is_rebuilt_when_turned_off_and_left_alone_while_it_still_serves(self):
        roam = "sec.children.push({id:'remote-roam',children:[]});"
        still = "{installed:true,status:'on',refusal:'This computer is set up as a roaming computer.',steps:[],address:{}}"
        off = "{installed:true,status:'off',refusal:'This computer is set up as a roaming computer.',steps:[],address:{}}"
        done = run_page("refused", roam + "window.GarrickActed({verb:'remote',action:'off'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % off)[0]
        self.assertEqual(done["posted"], 1)                                          # turned off: the plain refusal is drawn
        stays = run_page("refused", roam + "window.GarrickActed({verb:'remote',action:'pause'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % still)[0]
        self.assertEqual(stays["posted"], 0)
        opened = run_page("on", "window.GarrickActed({verb:'machine-role',role:'roaming'},{ok:true,say:'x',remote_view:%s});out.push(snap())" % still)[0]
        self.assertEqual(opened["posted"], 1)                                        # drawn as on, now roaming and still on: the panel is rebuilt

    LIST = ("{installed:true,status:'on',refusal:'',steps:[],address:{},pairing:{request:'bb22'},"
            "requests:[{id:'aa11',name:'Maple phone',started:'less than a minute ago'},{id:'bb22',name:'Cedar tablet',started:'2 minutes ago'}]}")
    BOX = "els['remote-requests']=El('div');els['remote-requests'].id='remote-requests';"

    def test_the_waiting_list_is_drawn_again_from_the_view_in_the_reply(self):
        got = run_page("on", self.BOX + "window.GarrickActed({verb:'remote',action:'pair'},{ok:true,say:'x',code:'123456',seconds:300,remote_view:%s});"
                       "out.push(els['remote-requests'].textContent);"
                       "window.GarrickActed({verb:'remote',action:'pair'},{ok:true,say:'x',remote_view:{installed:true,status:'on',refusal:'',steps:[],address:{},requests:[]}});"
                       "out.push(els['remote-requests'].textContent)" % self.LIST)
        self.assertIn("Sign-in aa11. Started less than a minute ago.", got[0])
        self.assertIn("Cedar tablet", got[0])
        self.assertIn("Pick the sign-in you started", got[0])
        self.assertEqual(got[1], "No sign-in was waiting when this page was last refreshed. Start one in your assistant, then choose Show a code.")

    def test_opening_the_section_asks_for_the_waiting_list_and_the_reply_draws_it(self):
        got = run_page("on", self.BOX + "io([{isIntersecting:false}]);out.push(posted.length);io([{isIntersecting:true}]);out.push(JSON.stringify(posted));"
                       "window.GarrickActed({verb:'remote',action:'waiting'},{ok:true,say:'up to date',remote_view:%s});out.push(els['remote-requests'].textContent);"
                       "out.push(els['remote-said'].textContent)" % self.LIST)
        self.assertEqual(got[0], 0)
        self.assertEqual(json.loads(got[1]), [{"act": {"verb": "remote", "action": "waiting"}}])
        self.assertIn("Maple phone", got[2])
        self.assertEqual(got[3], "")                                                      # a read says nothing in the panel's own line
        off = run_page("off", "io([{isIntersecting:true}]);out.push(posted.length)")
        self.assertEqual(off[0], 0)                                                      # no list is shown while off: nothing to ask for

    def test_the_app_treats_the_waiting_read_as_a_read(self):
        """#827: opening the section asks, and a read gets no toast and no rebuild of the page it asks from (AppBridge.swift `reading`)."""
        src = (REPO / "extras" / "status" / "app" / "AppBridge.swift").read_text(encoding="utf-8")
        body = src[src.index("func reading("):src.index("func rebuilds(")]
        self.assertIn('request["verb"] as? String == "remote", request["action"] as? String == "waiting"', body)
        self.assertIn("{ return true }", body[body.index('"waiting"'):][:200])
        self.assertNotIn('"remote"', body.replace('request["verb"] as? String == "remote", request["action"] as? String == "waiting"', ""))   # no other remote action is a read

    def test_a_reply_with_no_view_leaves_the_panel_as_the_script_set_it(self):
        got = run_page("off", "window.GarrickActed({verb:'remote',action:'enable'},{ok:true,say:'x'});out.push(snap())")[0]
        self.assertEqual(got["state"], "on")
        self.assertEqual(got["steps"], [])

    def test_the_refused_state_hides_what_it_has_no_use_for(self):
        self.assertIn('#remote-settings[data-state="refused"] .remotesteps', sr.CSS)
