"""What becomes of each finding (#970): template/System/tools/finding_kinds.py is one table for every kind the checks can give.

The kinds are read from the sources of check.py, nurture.py and drift.py, never from a list kept here: a new finding with no
row, or with no plain words, fails.
"""

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "template" / "System" / "tools"
sys.path.insert(0, str(TOOLS))

import finding_kinds as FK  # noqa: E402

FILL = {"d": "7", "s": "Acme", "r": "'Acme'", "i": "7", "g": "7", "f": "7"}


def words(node):
    """Every text an expression can be, its blanks filled: a finding's message as a workspace would show it."""
    if isinstance(node, ast.Constant):
        return [str(node.value)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return [re.sub(r"%[-+0-9.]*([dsrigf%])", lambda m: "%" if m.group(1) == "%" else FILL[m.group(1)], t) for t in words(node.left)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in words(node.left) for b in words(node.right)]
    if isinstance(node, ast.IfExp):
        return words(node.body) + words(node.orelse)
    if isinstance(node, ast.JoinedStr):
        return ["".join(str(v.value) if isinstance(v, ast.Constant) else "Acme" for v in node.values)]
    return [""]


def functions(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


def sites():
    """(line, check, message) for every finding check.py and its part check_more.py can make. A check's name that is a parameter is read
    at the calls of its function."""
    out = set()
    for name in ("check.py", "check_more.py"):
        found, registry = sites_in(Uncore().visit(ast.parse((TOOLS / name).read_text(encoding="utf-8"))))
        out |= {("%s:%d" % (name, line), check, text) for line, check, text in found}
    return sorted(out), registry


class Uncore(ast.NodeTransformer):
    """In the part, `core.Finding` is check.py's `Finding`."""

    def visit_Attribute(self, n):
        self.generic_visit(n)
        return ast.copy_location(ast.Name(id=n.attr, ctx=n.ctx), n) if isinstance(n.value, ast.Name) and n.value.id == "core" else n


def sites_in(tree):
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    import check
    codes = {code for code, _ in check.CHECKS}
    registry = codes | {f.__name__.replace("check_", "", 1) for f in check.ALL_CHECKS}
    out = set()
    for fn in functions(tree):
        params = [a.arg for a in fn.args.args]
        for n in ast.walk(fn):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "Finding"):
                continue
            code = n.args[1]
            if isinstance(code, ast.Constant):
                names = {code.value}
            elif isinstance(code, ast.IfExp):
                names = set(words(code))
            elif isinstance(code, ast.Name) and code.id in params:
                at = params.index(code.id)
                names = {c.args[at].value for c in calls if c.func.id == fn.name and len(c.args) > at and isinstance(c.args[at], ast.Constant)}
            else:
                names = set(registry)
            for name in names or registry:
                for text in words(n.args[3]):
                    if name not in codes and not isinstance(code, ast.Constant) and not text.startswith("the check stopped"):
                        continue                     # a function's name is a check's name only where the check stopped
                    out.add((n.lineno, name, text))
    return out, registry


def items_of(path):
    """The (source, check) names nurture.py gives a finding it gathers itself."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "Item" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
            out.add(n.args[1].value)
    return {x for x in out if x}


def judged(check, message, path="Zones/Work/Acme/Acme.md"):
    return {"kind": "judgment", "check": check, "path": path, "line": "%s: %s" % (path, message), "message": message}


# The texts of check.py that speak of a wall, a zone, a party or a confidence, and are form all the same: read one by one.
FORM = ("a Walls table is still there", "still sends work to", "the same text in both", "which is not a full path", "names zone Acme, which has no folder",
        "wording in Knowledge", "`folder` is empty", "`type: Acme` is not a kind", "no Zones folder", "no zones yet", "mail and files for this zone have nowhere",
        "zone name does not say how it is said", "holds a `home`", "lists project hub notes", "a mail for this zone", "never open in the zone's history")


class TestEveryKindHasARow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites, cls.registry = sites()

    def test_the_sources_are_read(self):
        self.assertGreater(len(self.sites), 200)
        self.assertIn("links", self.registry)

    def test_a_finding_of_every_check_has_a_row_and_plain_words(self):
        for line, check, message in self.sites:
            with self.subTest(line=line, check=check, message=message[:80]):
                item = judged(check, message)
                self.assertTrue(FK.known(item), "%s gives a finding of `%s`, which finding_kinds.TABLE does not know" % (line, check))
                r = FK.row(item)
                self.assertIn(r.cls, FK.CLASSES)
                self.assertTrue(r.what.strip() and r.why.strip())

    def test_a_kind_nurture_registers_or_gathers_has_a_row(self):
        text = (TOOLS / "nurture.py").read_text(encoding="utf-8")
        kinds = set(re.findall(r'register\(Kind\("([^"]+)"', text)) | {re.search(r'(?m)^BEHIND = "([^"]+)"', text).group(1)}
        self.assertGreater(len(kinds), 5)
        self.assertEqual(set(), kinds - {"judgment"} - set(FK.KINDS))
        states = set(ast.literal_eval(re.search(r"(?m)^DRIFT_STATES = (\(.*\))", text).group(1)))
        self.assertEqual(set(), (items_of(TOOLS / "nurture.py") | states) - set(FK.TABLE))

    def test_the_words_are_plain(self):
        for r in list(FK.KINDS.values()) + list(FK.TABLE.values()) + [s[2] for s in FK.SHAPES] + [FK.STOPPED_ASKED, FK.STOPPED_CLOSED, FK.CROSSES, FK.UNKNOWN_ASKED]:
            with self.subTest(what=r.what):
                self.assertNotRegex(r.what + r.why, r"[`/]|\.py|\.json|\.md|plain wording")
                self.assertTrue(r.why.endswith("."))
                self.assertFalse(r.what.endswith("."))

    def test_every_shape_is_one_a_check_can_give(self):
        texts = {}
        for _, check, message in self.sites:
            texts.setdefault(check, []).append(message)
        import history
        for check in ("projects", "threads"):
            texts[check].append(history.note_over(4900, 4000))
        texts["resume"] += [history.resume_over(900, 350), history.resume_over(900, 350, "auto")]
        texts["knowledge"] += ["schema.json is not an object; Garrick's layout applies"]
        import check
        texts["memory"].append("a learned entry whose %s" % check.INBOUND_FIX)
        texts["zones"].append("has no AGENTS.md")
        for c in ("meetings", "knowledge"):
            texts[c].append("`date` is 'x', should be a date written YYYY-MM-DD")
        for check, shape, _ in FK.SHAPES:
            with self.subTest(check=check, shape=shape.pattern):
                self.assertTrue(any(shape.search(t) for t in texts[check]), "no finding of check.py has these words any more")

    def test_a_finding_that_speaks_of_a_wall_is_asked(self):
        for line, check, message in self.sites:
            if not re.search(r"\bwalls?\b|\bwalled|confidence|another zone|\bzone\b|part(?:y|ies)\b", message) or any(f in message for f in FORM):
                continue
            if FK.row(judged(check, message)).cls != FK.QUESTION:
                with self.subTest(line=line, check=check, message=message):
                    self.fail("a finding about a wall or a zone is not asked, and is not on the list of those read one by one")


class TestAWallIsAlwaysAsked(unittest.TestCase):
    def test_a_wall_or_an_attribution_is_a_question_also_when_malformed_or_unknown(self):
        for item in ({"kind": "wall"}, {"kind": "wall", "check": "", "path": "", "line": ""}, {"kind": "attribution"}, {"kind": "Wall-2"}, {"kind": "attribution-new"},
                     {"kind": "judgment", "check": "walls", "line": ""}, {"kind": "", "check": "walls"}, {"kind": "judgment", "check": "new-walls-check"},
                     {"kind": "judgment", "check": "brand-new", "path": "Zones/Work/a.md", "line": "Zones/Work/a.md: names a party of the Home zone"},
                     {"kind": "brand-new", "check": "x", "line": "repeats wording from another page"}, {"kind": None, "check": "walls", "line": None}):
            with self.subTest(item=item):
                self.assertEqual(FK.QUESTION, FK.row(item).cls)
                self.assertTrue(FK.always_asked(item))

    def test_a_pages_own_words_do_not_put_a_crossing_away(self):
        for text in ("links [[no `parent:`, a link to its thread note or hub]], in the Home zone; zones never reference each other unless asked",
                     "names `x` as code; write it as a wikilink`, a path in another zone; zones never reference each other unless asked",
                     "links [[a]], a name both wikis hold, so Obsidian picks one]], in the Home zone; zones never reference each other unless asked"):
            with self.subTest(text=text):
                self.assertEqual(FK.QUESTION, FK.row(judged("links", text)).cls)

    def test_an_unknown_finding_goes_to_the_closed_line_with_words_of_its_own(self):
        for path, said in (("Wikis/Meetings/wiki/a.md", "a page of the Meetings wiki"), ("Zones/Work/Todo.md", "a to-do list"), ("Zones/Work/Acme/Acme.md", "a project page"),
                           ("Zones/Work/Acme/Threads/T/T.md", "a thread's note"), ("", "holds something a check found")):
            r = FK.row({"kind": "judgment", "check": "brand-new", "path": path, "line": "something is odd"})
            self.assertEqual(FK.CLOSED, r.cls)
            self.assertIn(said, r.what)
            self.assertIn("no fix", r.why)

    def test_a_check_that_stopped_is_asked_where_it_looks_for_a_wall(self):
        import check
        found, _ = sites()
        asks = {c for _, c, text in found if not text.startswith("the check stopped") and FK.row(judged(c, text)).cls == FK.QUESTION}
        for name in [f.__name__.replace("check_", "", 1) for f in check.ALL_CHECKS]:
            if name in asks or name in ("obsidian_links", "connector_tools", "guard_hooks"):
                with self.subTest(check=name):
                    self.assertEqual(FK.QUESTION, FK.row(judged(name, "the check stopped: KeyError: 1")).cls)
        self.assertEqual(FK.QUESTION, FK.row(judged("links", "the check stopped: KeyError: 1")).cls)
        self.assertEqual(FK.CLOSED, FK.row(judged("names", "the check stopped: KeyError: 1")).cls)


class TestWhatEachIs(unittest.TestCase):
    def test_the_kinds_the_issue_counted(self):
        for check, text, cls in (("links", "no `parent:`, a link to its thread note or hub", FK.ASSISTANT),
                                 ("links", "links [[acme]], a name both wikis hold, so Obsidian picks one; name the wiki, [[Meetings/...]] or [[Knowledge/...]]", FK.ASSISTANT),
                                 ("threads", "has 4900 words, over the 4000 of `note-max-words`; move", FK.ASSISTANT),
                                 ("meetings", "its body is 900 words, over the 600 of `meeting-max-words`; a page is", FK.CLOSED),
                                 ("resume", "Resume here names `draft.md`, which is not there", FK.CLOSED), ("orphan", "links to no other page, and no page links to it", FK.CLOSED)):
            with self.subTest(text=text):
                self.assertEqual(cls, FK.row(judged(check, text)).cls)

    def test_what_came_only_from_inbound_is_a_question_of_whose_it_is(self):
        import check
        for text, path in (("a learned entry whose %s" % check.INBOUND_FIX, "System/memory/acme.md"),
                           ("the Parties row Acme is learned, and %s" % check.INBOUND_FIX, "System/context.md"),
                           ("a learned entry with no origin: no `source:`; %s" % check.ORIGIN_FIX, "System/memory/acme.md"),
                           ("the People row Acme has a Learned cell that does not read as `YYYY-MM-DD, source`: `mail`", "System/names.md")):
            with self.subTest(text=text):
                item = judged("memory", text, path)
                self.assertEqual((FK.QUESTION, FK.WHOSE), (FK.row(item).cls, FK.row(item).why))
                self.assertTrue(FK.always_asked(item))
        self.assertNotIn("does not say", FK.row(judged("memory", "a learned entry whose %s" % check.INBOUND_FIX)).what)

    def test_a_reason_said_once_for_several_rows_fits_them(self):
        """The app says it above the rows: "These 3: ..."."""
        rows = list(FK.TABLE.values()) + list(FK.KINDS.values()) + [r for _, _, r in FK.SHAPES]
        self.assertEqual([], [r.why for r in rows if r.cls != FK.QUESTION and re.search(r"\bthis (?:name|page|note|file)\b", r.why)])

    def test_a_protection_that_is_off_or_a_choice_of_the_users_is_a_question(self):
        """By the check's own words, taken from its source: (check, words that stand in the message)."""
        found, _ = sites()
        for check, needle in (("decisions", "rests on no raw answer"), ("claude-md", "stops reading AGENTS.md"), ("claude-md", "above the workspace"), ("updates", "does not read as JSON"),
                              ("updates", "is missing"), ("updates", "differs from what Garrick shipped"), ("updates", "waits to be merged"), ("updates", "between Garrick's markers"),
                              ("settings", "no memory entry is checked there"), ("instructions", "gets no instructions"), ("instructions", "may never read it"),
                              ("instructions", "differs from what Garrick shipped"), ("instructions", "from the split to settle"), ("raw", "which git does not know"),
                              ("generated", "generated output is committed"), ("generated", "does not ignore"), ("machines", "is at"), ("placeholders", "did not finish"),
                              ("deliverables", "not watched for drift"), ("memory", "a learned entry with no origin"),
                              ("questions", "never comes back"), ("questions", "no bold line to ask"), ("questions", "`status` is"), ("questions", "points at no raw answer")):
            texts = [t for _, c, t in found if c == check and needle in t]
            with self.subTest(check=check, needle=needle):
                self.assertTrue(texts)
                self.assertEqual({FK.QUESTION}, {FK.row(judged(check, t)).cls for t in texts})
        for text in ("does not read as JSON (Expecting value); every check runs as shipped until it does", "should hold one JSON object; every check runs as shipped until it does",
                     "`wals` is not a setting; the ones there are: parent-links", "`parent-links` should be a list of names"):
            self.assertEqual(FK.QUESTION, FK.row(judged("settings", text, "System/garrick-checks.json")).cls, text)
        self.assertEqual(FK.QUESTION, FK.row(judged("zones", "has no AGENTS.md", "Zones/Work")).cls)

    def test_the_record_s_line_is_read_as_the_message_is(self):
        path = "Zones/Work/Acme/One.md"
        item = {"kind": "judgment", "check": "links", "path": path, "line": path + ": no `parent:`, a link to its thread note or hub"}
        self.assertEqual(FK.ASSISTANT, FK.row(item).cls)


if __name__ == "__main__":
    unittest.main()
