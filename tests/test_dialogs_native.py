"""The dialogs the app draws (0.90.0, D1): what the page does for an app that says it draws them, and the way the app's code is built.

    cd tests && python3 -m unittest test_dialogs_native

The page side runs MANAGE_JS in Node over a stand-in of the page's own objects: a click on a card's button for a dialog the app draws
tells the app and draws nothing; with no flag (an older app, a browser) the page draws its own dialog and tells the app nothing; the app
reads what its dialog needs back with GarrickManageRead. The app side is held by what the source says: the one call that hands a request to
the owner of what is in flight is in the one function that takes a plan, and a plan is made only on the way to the plan stage.
What the app does with a click is held by tools/app_check.py (the dialogs' cases), and the request bytes by test_dialogs_identity.py.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

from test_status import status  # noqa: E402

APP = Path(__file__).resolve().parent.parent / "extras" / "status" / "app"
SOURCE = (APP / "AppDialogs.swift").read_text(encoding="utf-8")

HARNESS = """const vm=require("vm");const [code,flag,kind,mg]=JSON.parse(process.argv[1]);const L={},posted=[],made=[];const els={};
function el(k){return els[k]||(els[k]={innerHTML:"",value:"",focus(){},select(){},querySelector:(q)=>el(q),close(){},remove(){},addEventListener(){}})}
const card={dataset:{card:JSON.stringify({n:"Pricing",mg:["Work","Acme","Pricing",3,1,[],[]]})}};
const ctx={JSON,String,Date,Math,Array,Object,setTimeout:()=>0,clearTimeout:()=>0,localStorage:{getItem:()=>null,setItem:()=>0,removeItem:()=>0},
document:{readyState:"complete",getElementById:(id)=>id==="manage-data"?{textContent:'{"zones":{"Work":{"projects":["Acme","Zeta"],"parties":[]}},"acting":true}'}:null,
querySelectorAll:(q)=>q==="[data-card]"?[card]:[],
createElement:()=>{made.push(1);const d=el("dialog");d.showModal=()=>0;return d},addEventListener:(k,f)=>{L[k]=f},body:{appendChild:()=>0}}};
ctx.window={webkit:{messageHandlers:{garrick:{postMessage:(m)=>posted.push(m)}}}};if(flag!==null)ctx.window.GarrickDialogs=flag;
vm.createContext(ctx);vm.runInContext(code,ctx);
L.click({target:{closest:()=>({dataset:{manage:kind,mg:JSON.stringify(mg)}})},preventDefault(){},stopPropagation(){}});
process.stdout.write(JSON.stringify({posted,made:made.length,read:JSON.parse(ctx.window.GarrickManageRead("Work","Acme","Pricing"))}));"""


def click(flag, kind="rename", mg=("Work", "Acme", "Pricing", 3, 1, [], [])):
    if not shutil.which("node"):
        raise unittest.SkipTest("Node is not installed")
    done = subprocess.run(["node", "-e", HARNESS, json.dumps([status.MANAGE_JS, flag, kind, None if mg is None else list(mg)])], capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class TestThePageAndTheAppsDialogs(unittest.TestCase):
    def test_a_page_told_the_app_draws_rename_asks_the_app_and_draws_nothing(self):
        out = click(["rename"])
        self.assertEqual([{"dialog": {"kind": "rename", "zone": "Work", "project": "Acme", "thread": "Pricing"}}], out["posted"])
        self.assertEqual(0, out["made"])

    def test_a_page_told_nothing_draws_its_own_and_tells_the_app_nothing(self):
        for flag in (None, [], ["move"]):
            with self.subTest(flag):
                out = click(flag)
                self.assertEqual([], out["posted"])
                self.assertEqual(1, out["made"])

    def test_the_app_reads_what_a_dialog_needs_back_from_the_page(self):
        out = click(["rename"])["read"]
        self.assertTrue(out["acting"])
        self.assertEqual(["Work", "Acme", "Pricing", 3, 1, [], []], out["mg"])
        self.assertIn("Acme", out["zones"]["Work"]["projects"])

    def test_a_card_that_is_not_there_has_no_data(self):
        self.assertTrue(shutil.which("node") or self.skipTest("Node is not installed"))
        code = HARNESS.replace('GarrickManageRead("Work","Acme","Pricing")', 'GarrickManageRead("Work","Acme","Missing")')
        done = subprocess.run(["node", "-e", code, json.dumps([status.MANAGE_JS, ["rename"], "rename", ["Work", "Acme", "Pricing", 3, 1, [], []]])],
                              capture_output=True, text=True, timeout=30)
        self.assertIsNone(json.loads(done.stdout)["read"]["mg"])


class TestTheAppsCodeIsBuiltToShowItsPlanFirst(unittest.TestCase):
    def test_the_dialogs_are_in_the_apps_sources(self):
        self.assertIn("AppDialogs.swift", (APP / "sources.txt").read_text(encoding="utf-8").split())

    def test_one_call_hands_a_request_to_the_owner_of_what_is_in_flight(self):
        self.assertEqual(1, len(re.findall(r"workActions\.act\(", SOURCE)), "a second way to send a request")
        body = SOURCE[SOURCE.index("private func hand("):]
        self.assertLess(body.index("workActions.act("), body.index("func replied("))      # and it is inside hand
        # a verb the owner does not hold as its own is refused before anything is given to it
        self.assertLess(body.index("workActions.isZoned(q)"), body.index("workActions.act("))

    def test_the_two_hand_overs_take_a_plan_or_a_token_and_no_other_file_can_call_them(self):
        self.assertIn("fileprivate func transmit(_ plan: ShownPlan) -> String?", SOURCE)
        self.assertIn("fileprivate func transmit(undo token: UndoToken) -> String?", SOURCE)
        self.assertIn("fileprivate func look(zone: String, project: String, heading: Bool, op: String)", SOURCE)
        look = SOURCE[SOURCE.index("fileprivate func look(zone:"):]
        look = look[:look.index("\n\t}")]
        self.assertIn('"check": true, "plan": true', look)           # a look is always a look
        for name in (APP / "sources.txt").read_text(encoding="utf-8").split():
            if not name.endswith(".swift") or name == "AppDialogs.swift":
                continue
            text = (APP / name).read_text(encoding="utf-8")
            self.assertNotIn("transmit(", text, name)
            self.assertNotIn("dialogCenter.look(", text, name)
            self.assertNotIn("dialogCenter.hand(", text, name)
        self.assertEqual(1, len(re.findall(r"app\?\.act\(", SOURCE)), "the look is the one request that does not go through the owner")

    def test_only_confirm_and_undo_call_a_hand_over_and_each_takes_what_it_needs(self):
        confirm = SOURCE[SOURCE.index("func confirm()"):SOURCE.index("func cancel()")]
        self.assertIn("guard case .plan(let plan) = stage, canConfirm else { return }", confirm)
        self.assertIn("center?.transmit(plan)", confirm)
        undo = SOURCE[SOURCE.index("func undo()"):SOURCE.index("// MARK: as text")]
        self.assertIn("guard case .done(let r) = stage, let token = r.undo", undo)
        self.assertIn("center?.transmit(undo: token)", undo)
        self.assertEqual(2, len(re.findall(r"center\?\.transmit\(", SOURCE)), "a third caller of a hand-over")

    def test_a_held_return_confirms_nothing(self):
        view = SOURCE[SOURCE.index("@ViewBuilder var buttons"):]
        view = view[:view.index("// MARK: the list's entry point")]
        self.assertNotIn("Button(p.draft.action) { m.confirm() }.keyboardShortcut", view)       # the confirm button has no key of its own
        self.assertIn('if m.defaultButton == "Cancel"', view)
        self.assertIn('case .plan: return kind == .delete && !parking ? "Cancel" : ""', SOURCE)

    def test_a_page_message_does_not_replace_a_dialog_on_show(self):
        self.assertIn("dialogCenter.current == nil", SOURCE[SOURCE.index("func dialogMessage"):])

    def test_back_from_park_instead_asks_for_the_name_again(self):
        back = SOURCE[SOURCE.index("func back()"):SOURCE.index("// MARK: what the form asks the page")]
        self.assertIn('f["confirm"] = ""', back)

    def test_layout_undo_reads_the_commit_as_the_page_does(self):
        self.assertIn('"Changed in commit [0-9a-f]{7,40}"', SOURCE)

    def test_a_plan_is_made_only_by_the_engine(self):
        self.assertIn("fileprivate init(_ draft: PlanDraft)", SOURCE)
        self.assertIn("fileprivate init(request: WorkJSON", SOURCE)
        for m in re.finditer(r"ShownPlan\(", SOURCE):
            line = SOURCE[:m.start()].count("\n")
            context = SOURCE.splitlines()[line]
            self.assertTrue("stage = .plan(ShownPlan(" in context or "final class ShownPlan" in context or "fileprivate init" in context or "func " in context, context)

    def test_closing_a_dialog_sends_nothing(self):
        close = SOURCE[SOURCE.index("func close("):SOURCE.index("let dialogCenter")]
        self.assertNotIn("transmit", close)
        self.assertNotIn("act(", close)

    def test_the_app_tells_the_page_which_dialogs_it_draws(self):
        bridge = (APP / "AppBridge.swift").read_text(encoding="utf-8")
        self.assertIn("window.GarrickDialogs=\\(dialogFlags());", bridge)
        self.assertIn('if let dialog = body["dialog"] as? [String: Any], !checking || driving { return dialogMessage(dialog) }', bridge)
        self.assertIn("dialogCenter.replied(request, said)", bridge)


class TestEachOfTheOtherDialogsAsksTheApp(unittest.TestCase):
    MG = ("Work", "Acme", "Pricing", 3, 1, [], [])
    PROJECT = ("Work", "Acme", "", 5, 2, ["Pricing"], ["split"])

    def check(self, flag_kind, click_kind, mg, posted, made_without=1):
        out = click([flag_kind], click_kind, mg)
        self.assertEqual([{"dialog": posted}], out["posted"], click_kind)
        self.assertEqual(0, out["made"], click_kind)
        out = click(None, click_kind, mg)
        self.assertEqual([], out["posted"], click_kind)
        self.assertEqual(made_without, out["made"], click_kind)

    def test_move(self):
        self.check("move", "move", self.MG, {"kind": "move", "zone": "Work", "project": "Acme", "thread": "Pricing"})

    def test_delete(self):
        self.check("delete", "delete", self.MG, {"kind": "delete", "zone": "Work", "project": "Acme", "thread": "Pricing"})

    def test_new_thread_here_and_from_the_head(self):
        self.check("new-thread", "new-thread", self.PROJECT, {"kind": "new-thread", "zone": "Work", "project": "Acme", "thread": ""})
        out = click(["new-thread"], "new-thread", None)
        self.assertEqual([{"dialog": {"kind": "new-thread", "zone": "", "project": "", "thread": ""}}], out["posted"])

    def test_new_project(self):
        out = click(["new-project"], "new-project", None)
        self.assertEqual([{"dialog": {"kind": "new-project", "zone": "", "project": "", "thread": ""}}], out["posted"])
        self.assertEqual(0, out["made"])
        out = click(None, "new-project", None)
        self.assertEqual([], out["posted"])
        self.assertEqual(1, out["made"])

    def test_layout_says_which_way(self):
        for kind, extra in (("layout-split", {"heading": True}), ("layout-join", {"join": True}), ("layout-mend", {"join": True})):
            with self.subTest(kind):
                out = click(["layout"], kind, self.PROJECT)
                self.assertEqual([{"dialog": dict({"kind": "layout", "zone": "Work", "project": "Acme", "thread": ""}, **extra)}], out["posted"])
                self.assertEqual(0, out["made"])
                out = click(None, kind, self.PROJECT)
                self.assertEqual([], [m for m in out["posted"] if "dialog" in m])      # the page's own dialog asks for its plan itself
                self.assertEqual(1, out["made"])

    def test_the_app_can_ask_the_pages_own_tests_for_a_name_close_to_one_there(self):
        self.assertTrue(shutil.which("node") or self.skipTest("Node is not installed"))
        code = HARNESS.replace('process.stdout.write(JSON.stringify({posted', 'ctx.window.GarrickFind={alike:(n)=>n==="Pricing"?[{n:"Pricing",k:"t",p:"Acme",z:"Work",s:"live",u:"x"}]:[],soundsAlike:(a,b)=>a===b};process.stdout.write(JSON.stringify({alike:JSON.parse(ctx.window.GarrickManageAlike("Pricing")),none:JSON.parse(ctx.window.GarrickManageAlike("Other")),sounds:JSON.parse(ctx.window.GarrickManageSounds("A",["A","B"])),order:JSON.parse(ctx.window.GarrickManageRead("Work","Acme","Pricing")).order,posted')
        done = subprocess.run(["node", "-e", code, json.dumps([status.MANAGE_JS, ["rename"], "rename", ["Work", "Acme", "Pricing", 3, 1, [], []]])], capture_output=True, text=True, timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual([{"n": "Pricing", "k": "t", "p": "Acme", "z": "Work", "s": "live"}], out["alike"])
        self.assertEqual([], out["none"])
        self.assertEqual(["A"], out["sounds"])
        self.assertEqual(["Work"], out["order"])


if __name__ == "__main__":
    unittest.main()
