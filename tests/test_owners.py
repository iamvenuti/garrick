"""Which note a Todo line belongs to (#1082, R1): work.py's `Owners` gives the one answer, and every reader takes it from there. A name
that fits two notes belongs to neither, and a link of another zone's belongs to nothing here."""

import datetime as dt
import importlib.util
import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "extras" / "status"))
import check  # noqa: E402
import view_todo  # noqa: E402
import view_work  # noqa: E402
import work  # noqa: E402

TODAY = dt.date(2026, 11, 22)


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


todo = load(REPO / "template" / "System" / "skills" / "todo" / "todo.py", "garrick_todo_owners")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def note(name: str, step: str = "Ring the depot", status: str = "active", kind: str = "thread", layout: str = "") -> str:
    return ("---\ntitle: %s\ntype: %s\nstatus: %s\n%supdated: 2026-11-20\n---\n\n# %s\n\n### Resume here\n\n**Where it stands, 20 November 2026.** Fine.\n\n"
            "| | |\n|---|---|\n| Next action | %s |\n| Waiting on | nobody |\n| Deadline | not given |\n\n---\n"
            % (name, kind, status, "layout: %s\n" % layout if layout else "", name, step))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "w"
        self.zone = self.root / "Zones" / "Work"
        write(self.root / "System" / "rules.md", "# Rules\n")
        write(self.root / "System" / "context.md", "# Context\n\n## Zones\n\n| Zone | Holds | Walled |\n|---|---|---|\n| Work | Work | no |\n| Home | Home | no |\n")
        self.project("Acme")
        self.pricing = self.thread("Acme", "Pricing")
        self.fence = self.thread("Acme", "Fence")
        self.project("Birch")
        self.birch = self.thread("Birch", "Pricing")

    def project(self, name, zone="Work", **more):
        base = self.root / ("System" if zone is None else "Zones/" + zone)
        hub = write(base / name / (name + ".md"), note(name, kind="project", **more).replace("### Resume here", "### Resume here" if more.get("step") else "### Gone"))
        return hub

    def thread(self, project, name, zone="Work", **more):
        base = self.root / ("System" if zone is None else "Zones/" + zone)
        return write(base / project / "Threads" / name / (name + ".md"), note(name, **more))

    def list(self, *lines, zone="Work"):
        return write(self.root / "Zones" / zone / "Todo.md", "# Work\n\n## Inbox\n\n%s\n\n## Waiting on\n\n## Done\n" % "\n".join("- [ ] " + l for l in lines))

    def owners(self, zone="Work"):
        return work.Owners(self.root, self.root / "Zones" / zone)

    def rows(self):
        return {r["text"]: r for z in view_todo.tab(self.root, TODAY)["zones"] for g in z["groups"] for r in g["rows"]}


class TestTheOneAnswer(Base):
    def test_a_name_of_one_note_leads_to_it(self):
        self.assertEqual(self.fence, work.belongs(self.root, self.zone, "Fence"))
        self.assertEqual(self.zone / "Acme" / "Acme.md", work.belongs(self.root, self.zone, "[[Acme]]"))

    def test_a_name_that_two_threads_have_belongs_to_neither(self):
        o = self.owners()
        self.assertEqual((work.TWO, None), o.look("Pricing"))
        self.assertEqual([self.pricing, self.birch], o.fits("Pricing"))
        self.assertEqual(["Acme/Threads/Pricing/Pricing|Pricing", "Birch/Threads/Pricing/Pricing|Pricing"], [o.link_for(n) for n in o.fits("Pricing")])
        self.assertEqual("Fence", o.link_for(self.fence))

    def test_every_form_of_a_link_leads_to_the_same_note(self):
        o = self.owners()
        for link in ("Acme/Threads/Pricing/Pricing", "Acme/Threads/Pricing/Pricing.md", "Acme/Threads/Pricing", "Acme/Pricing", "Work/Acme/Threads/Pricing/Pricing",
                     "Zones/Work/Acme/Threads/Pricing/Pricing", "./Acme/Threads/Pricing/Pricing", "Acme/Threads/Pricing/Pricing|the price",
                     "Acme/Threads/Pricing/Pricing\\|the price", "Acme/Threads/Pricing/Pricing#Resume here", "acme/threads/PRICING/pricing"):
            self.assertEqual(self.pricing, o.find(link), link)

    def test_capitals_and_the_way_an_accent_is_stored_do_not_count(self):
        cafe = self.thread("Acme", unicodedata.normalize("NFC", "Café"))
        for link in (unicodedata.normalize("NFD", "Café"), "CAFÉ", unicodedata.normalize("NFD", "cafÉ")):
            self.assertEqual(cafe, self.owners().find(link), ascii(link))

    def test_a_hub_with_the_name_of_another_projects_thread_fits_both(self):
        self.project("Fence")
        self.assertEqual(work.TWO, self.owners().look("Fence")[0])
        self.assertEqual(self.zone / "Fence" / "Fence.md", self.owners().find("Fence/Fence"))

    def test_a_path_that_leads_nowhere_is_not_tried_again_by_its_name(self):
        self.assertEqual((work.NONE, None), self.owners().look("Cedar/Threads/Fence/Fence"))
        self.assertEqual((work.NONE, None), self.owners().look("../Acme/Threads/Fence/Fence"))
        self.assertEqual((work.NONE, None), self.owners().look(""))

    def test_a_parked_and_a_finished_thread_still_own_their_lines(self):
        for status in ("parked", "done"):
            old = self.thread("Acme", "Old " + status, status=status)
            self.assertEqual(old, self.owners().find("Old " + status))

    def test_a_renamed_a_moved_and_a_joined_thread_are_found_where_they_are(self):
        self.fence.parent.rename(self.zone / "Birch" / "Threads" / "Fence")
        self.assertEqual(self.zone / "Birch" / "Threads" / "Fence" / "Fence.md", self.owners().find("Fence"))
        self.assertIsNone(self.owners().find("Acme/Threads/Fence/Fence"))

    def test_a_project_in_system_owns_a_line_of_a_zone_and_a_plain_folder_there_does_not(self):
        self.project("Desk", zone=None)
        job = self.thread("Desk", "Job", zone=None)
        write(self.root / "System" / "tools" / "tools.md", "# Tools\n")
        self.assertEqual(job, self.owners().find("Job"))
        self.assertIsNone(self.owners().find("tools"))

    def test_a_link_to_another_zone_belongs_to_nothing_here(self):
        self.project("Garden", zone="Home")
        self.thread("Garden", "Beds", zone="Home")
        for link in ("Beds", "Garden", "Zones/Home/Garden/Threads/Beds/Beds", "Home/Garden/Threads/Beds/Beds"):
            self.assertEqual((work.NONE, None), self.owners().look(link), link)
            self.assertEqual([], self.owners().fits(link))

    def test_a_file_in_a_threads_folder_is_its_threads(self):
        o = self.owners()
        self.assertEqual(self.fence, o.of_file("Acme/Threads/Fence/Fence.md"))
        self.assertEqual(self.fence, o.of_file("Acme/Threads/Fence/calls/list.md"))
        self.assertEqual(self.zone / "Acme" / "Acme.md", o.of_file("Acme/plan.md"))
        self.assertIsNone(o.of_file("Todo.md"))


class TestEveryReaderTakesIt(Base):
    """Two threads called Pricing, one line that says only the name, and one with the whole path."""

    def setUp(self):
        super().setUp()
        self.list("[[Pricing]]: Send the plan", "[[Acme/Threads/Pricing/Pricing|Pricing]]: Book the room", "[[Fence]]: Paint it")

    def test_the_view_hangs_it_on_no_thread_and_keeps_it_on_the_list(self):
        rows = self.rows()
        lost = rows["Send the plan"]
        self.assertEqual((True, None, None, "", ""), (lost["unsure"], lost["label"], lost["note"], lost["project"], lost["tname"]))
        self.assertEqual("Zones/Work/Acme/Threads/Pricing/Pricing.md", rows["Book the room"]["note"])
        work_rows = {(r["project"], r["thread"]): r for r in view_work.document(self.root, today=TODAY)["rows"]}
        got = {k: [a["text"] for a in (r["actions"] or [])] for k, r in work_rows.items()}
        self.assertEqual({("Acme", "Pricing"): ["Book the room"], ("Acme", "Fence"): ["Paint it"], ("Birch", "Pricing"): []}, got)

    def test_a_hub_and_another_projects_thread_of_one_name_do_not_share_a_line(self):
        self.project("Fence", step="Order posts")
        rows = {(r["project"], r["thread"]): [a["text"] for a in (r["actions"] or [])] for r in view_work.document(self.root, today=TODAY)["rows"]}
        self.assertEqual([[], []], [rows[("Fence", "Fence")], rows[("Acme", "Fence")]])
        self.assertTrue(self.rows()["Paint it"]["unsure"])

    def test_ask_places_it_under_no_project(self):
        import ask_scope
        lib = check.sys.modules["garrick_lib"]
        names = {"Work": {"Acme": {"status": "active", "threads": {"Pricing": "active", "Fence": "active"}},
                          "Birch": {"status": "active", "threads": {"Pricing": "active"}}}}
        real, ask_scope.todo_lib = ask_scope.todo_lib, lambda ws: todo
        self.addCleanup(setattr, ask_scope, "todo_lib", real)
        found = ask_scope.actions(self.root, ask_scope.Scope(route="actions", zone="Work", project=None, thread=None, words="", parties=set()), names, lib.load_context(self.root), lib, TODAY)
        self.assertEqual({"Send the plan": (None, None), "Book the room": ("Acme", "Pricing"), "Paint it": ("Acme", "Fence")},
                         {i["text"]: (i["project"], i["thread"]) for i in found if "line" in i})

    def test_distil_refuses_the_name_and_says_what_to_write(self):
        before = (self.zone / "Todo.md").read_text(encoding="utf-8")
        out = todo.distil(self.root, self.zone, {"thread": "Pricing", "done": ["Send the plan"], "new": [{"text": "Ring Dana"}]}, TODAY)
        self.assertEqual(before, (self.zone / "Todo.md").read_text(encoding="utf-8"))
        self.assertIn("[[Birch/Threads/Pricing/Pricing|Pricing]]", " ".join(out["notes"]))

    def test_the_check_names_it_with_the_link_to_write(self):
        ws = check.load_workspace(self.root) if hasattr(check, "load_workspace") else None
        ws = ws or check.Workspace(self.root, {}, zones=[self.zone])
        said = [f.message for f in check.check_todo(ws) if "cannot tell which" in f.message]
        self.assertEqual(1, len(said))
        self.assertIn("[[Pricing]], which fits 2 notes ([[Acme/Threads/Pricing/Pricing|Pricing]], [[Birch/Threads/Pricing/Pricing|Pricing]])", said[0])

    def test_the_check_counts_a_threads_lines_in_every_form_of_its_link(self):
        self.list(*["[[Fence]]: a%d" % i for i in range(3)] + ["[[Acme/Threads/Fence/Fence|Fence]]: b%d" % i for i in range(3)])
        said = [f.message for f in check.check_todo(check.Workspace(self.root, {}, zones=[self.zone])) if "more than" in f.message]
        self.assertEqual(1, len(said))
        self.assertIn("[[Fence]] holds more than", said[0])
        self.assertIn("(6)", said[0])


if __name__ == "__main__":
    unittest.main()
