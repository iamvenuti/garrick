"""The rows of the wall diff (wall_diff.py): one note for each link form and page kind, and each case of
`walls/forms/`, run through a wall check on a fixture workspace.

Northwind is a project for Acme, Harbour one for Birch & Co, both in the Work zone; neither folder is named like its
party. The rows were written for the party walls, where Northwind and Harbour were walled from each other. Under the
zone wall they are one zone, so a row that went from refused to passed is *inside one zone*; a Cedar zone named like a
party is a row of its own. Every workspace is built in a temporary folder with invented names only. This is a table
for the gate, not a test module: `tests/wall_diff.py` runs it through two checks.
"""

from __future__ import annotations

import itertools
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from fixtures import build_workspace, meeting_page, project_hub, thread_note, write  # noqa: E402

import check  # noqa: E402

KINDS = ("source", "person", "entity", "decision", "question", "answer", "raw")
GRADES = ("", "dormant", "archive")           # live, then the two that faded

# Two pages of each kind and grade, one for each side of the wall.
FAR, NEAR = "birch", "acme"
SLUGS = {FAR: ("harvest", "orchard", "meadow"), NEAR: ("quarry", "forge", "lantern")}
PEOPLE = {FAR: ("kai-ross", "lee-ross", "max-ross"), NEAR: ("jo-lane", "ana-lane", "tom-lane")}
ENTITIES = {FAR: ("harvest-co", "orchard-co", "meadow-co"), NEAR: ("quarry-ltd", "forge-ltd", "lantern-ltd")}
DECISION_BODY = ("\n# Pick a supplier\n\n## Decision\n\nGo.\n\n## Assumptions\n\nNone.\n\n"
                 "## Options turned down\n\nNone.\n\n## Revisit when\n\nNever.\n")


def meetings_home(root: Path, grade: str) -> Path:
    home = root / "Wikis" / "Meetings"
    return home / grade if grade else home


def page_files(root: Path, kind: str, grade: str, party: str, n: int):
    """(path, text) of each file one page of `kind` needs, the page first."""
    home = meetings_home(root, grade)
    slug = SLUGS[party][n]
    day = "26031%d" % (5 + n)
    if kind == "source":
        return [(home / "wiki" / "sources" / ("%s-%s.md" % (day, slug)),
                 meeting_page("Work", "[%s]" % party, slug.title()).replace(
                     "people:", "transcript: \"[[raw/%s-%s-call]]\"\npeople:" % (day, slug)))]
    if kind == "raw":
        return [(home / "raw" / ("%s-%s-call.txt" % (day, slug)), "Someone: we start Monday.\n")]
    if kind == "person":
        name = PEOPLE[party][n]
        return [(home / "wiki" / "people" / (name + ".md"),
                 "---\ntitle: %s\ntype: person\nparty: %s\n---\n\n# %s\n" % (name.replace("-", " ").title(), party, name))]
    if kind == "entity":
        name = ENTITIES[party][n]
        return [(home / "wiki" / "entities" / (name + ".md"),
                 "---\ntitle: %s\ntype: entity\nparty: %s\n---\n\n# %s\n" % (name, party, name))]
    if kind == "decision":
        text = ("---\ntitle: Pick a supplier\ntype: decision\nstatus: valid\nzone: Work\nparties: [%s]\n---\n" % party
                + DECISION_BODY)
        return [(home / "wiki" / "decisions" / ("%s - pick-%s.md" % (day, slug)), text)]
    if kind == "question":
        if grade:
            return []
        text = "---\ntitle: Which region\ntype: question\nzone: Work\nparties: [%s]\n---\n\n# Which region\n" % party
        return [(home / "questions" / ("%s - region-%s.md" % (day, slug)), text)]
    if kind == "answer":
        text = "---\ntitle: Which region\ntype: answer\nzone: Work\nparties: [%s]\n---\n\nThe north.\n" % party
        return [(home / "raw" / "answers" / ("%s - region-%s.md" % (day, slug)), text)]
    raise ValueError(kind)


def build(root: Path):
    """The workspace: the base fixture, Northwind (Acme), Harbour (Birch & Co) and every page of every kind and
    grade for each party. Returns {(kind, grade, party): page path}."""
    build_workspace(root)
    work = root / "Zones" / "Work"
    for name, party, thread in (("Northwind", NEAR, "Freight"), ("Harbour", FAR, "Tender")):
        write(work / name / (name + ".md"), project_hub("Work", name, party, [thread]))
        write(work / name / "Threads" / thread / (thread + ".md"), thread_note(name, thread, party))
    write(work / "Harbour" / "Sources" / "brief.docx", "far brief\n")
    write(work / "Northwind" / "Sources" / "brief.docx", "near brief\n")
    pages = {}
    for kind, grade, party in itertools.product(KINDS, GRADES, (FAR, NEAR)):
        files = page_files(root, kind, grade, party, GRADES.index(grade))
        for path, text in files:
            write(path, text)
        if files:
            pages[(kind, grade, party)] = files[0][0]
    return pages


# --- The reviewers' case files -------------------------------------------------------------------------------------

FORMS = Path(__file__).resolve().parent / "walls" / "forms"
NAMES = {
    FAR: dict(person="wiki/people/kai-ross", pname="kai-ross", pesc="kai\\-ross", punder="kai_ross", pspace="kai ross",
              pstar="kai-ro*", ptail="ross", entity="wiki/entities/harvest-co", source="wiki/sources/260315-harvest",
              sname="260315-harvest", dec="wiki/decisions/260315 - pick-harvest", project="Harbour"),
    NEAR: dict(person="wiki/people/jo-lane", pname="jo-lane", pesc="jo\\-lane", punder="jo_lane", pspace="jo lane",
               pstar="jo-la*", ptail="lane", entity="wiki/entities/quarry-ltd", source="wiki/sources/260315-quarry",
               sname="260315-quarry", dec="wiki/decisions/260315 - pick-quarry", project="Northwind"),
}


def fill(text: str, party: str, root: str = "") -> str:
    names = dict(NAMES[party], long="x " * 600, root=root)
    harness = "Zones/Work/%s/.claude/harbour-ledger.md" % names["project"]
    names.update(harness=harness, abspath="%s/%s" % (root, harness), harnessuri=harness.replace("/", "%2F"))
    text = re.sub(r"<U\+([0-9A-Fa-f]{4,6})>", lambda m: chr(int(m.group(1), 16)), text)
    return re.sub(r"\{(\w+)\}", lambda m: names[m.group(1)], text)


def load(path: Path):
    """[(case name, far verdict, near verdict, template)] of one round's file."""
    cases, name, meta, body, fenced = [], None, {}, [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if fenced:
            if line.startswith("~~~~~"):
                cases.append((name, meta.get("far"), meta.get("near"), "\n".join(body) + "\n"))
                name, meta, body, fenced = None, {}, [], False
            else:
                body.append(line)
        elif line.startswith("~~~~~"):
            fenced = True
        elif line.startswith("### "):
            name, meta = line[4:].strip(), {}
        elif name and re.match(r"(far|near):", line):
            key, _, value = line.partition(":")
            meta[key] = value.strip()
    return cases


def all_cases():
    out = []
    for path in sorted(FORMS.glob("*.md")):
        if path.name != "README.md":
            out += [(path.stem, n) + case for n, case in enumerate(load(path), 1)]
    return out


# --- The end-to-end rows -------------------------------------------------------------------------------------------

NOTE = "# Notes\n\nSee %s now.\n"
# One for each way a note links or writes a path that the vault resolves.
LINKS = {
    "wikilink-name": lambda r: NOTE % ("[[%s]]" % r["name"]),
    "wikilink-path": lambda r: NOTE % ("[[%s]]" % r["path"]),
    "markdown-link": lambda r: NOTE % ("[the page](<%s>)" % r["path"]),
    "embed": lambda r: NOTE % ("![[%s]]" % r["name"]),
    "code-path": lambda r: NOTE % ("`%s`" % r["path"]),
    "frontmatter": lambda r: "---\nrelated: %s\n---\n\nx\n" % r["path"],
    "html-link": lambda r: NOTE % ('<a href="%s">x</a>' % r["path"]),
    "autolink": lambda r: NOTE % ("<file://%s>" % r["abs"]),
    "obsidian-uri": lambda r: NOTE % ("[x](obsidian://open?vault=Workspace&file=%s)"
                                      % r["path"].replace("/", "%2F").replace(" ", "%20")),
}


def named(root: Path, page: Path) -> dict:
    """How the forms of `LINKS` write a page: its name, its path from the top of the vault, its absolute path."""
    path = page.relative_to(root).as_posix()
    return {"name": page.name if page.suffix != ".md" else page.stem, "path": path, "abs": str(page)}


def rows(root: Path, pages: dict, party: str):
    """(label, text) for each row that points at a page of `party`: every kind and grade, in every form."""
    out = []
    for (kind, grade, owner), page in sorted(pages.items()):
        if owner != party:
            continue
        how = named(root, page)
        for form, write_it in LINKS.items():
            if " " in how["path"] and form in ("code-path", "frontmatter", "html-link", "autolink"):
                continue                       # a name with spaces is written in a link, not bare
            if grade and form not in ("wikilink-name", "wikilink-path", "embed"):
                continue                       # a faded page is reached by its name or by its path
            out.append(("%s/%s/%s" % (kind, grade or "live", form), write_it(how)))
    return out


class Table:
    """The rows and the reviewers' cases, run against one check module in one process."""

    def __init__(self, tools=check, root: Path = None):
        self.check = tools
        self.root = root
        self.pages = build(root)
        ctx = root / "System" / "context.md"       # a walled party named like its zone: the case 0.60.1's gate missed
        text = ctx.read_text(encoding="utf-8").replace("| Work | Client work | | walled |", "| Work | Client work | | walled |\n| Cedar | Its own affairs | | walled |")
        text = text.replace("| Acme Corp |", "| Cedar | The company itself | Cedar | `cedar` | yes | |\n| Acme Corp |", 1)
        ctx.write_text(text, encoding="utf-8")
        write(root / "Zones" / "Cedar" / "Todo.md", "# Todo\n")
        # one walled zone and one open zone beside Work, each with a party and a page of its own: the rows across a
        # zone wall are refused by both checks, the row into an open zone passes in both
        text = ctx.read_text(encoding="utf-8").replace("| Personal | Everything else | | walled |", "| Personal | Everything else | | walled |\n| Ventures | Published work | | open |")
        text = text.replace("| Acme Corp |", "| Own affairs | His own | Personal | `jo` | yes | |\n| Maple | Own venture | Ventures | `maple` | no | |\n| Acme Corp |", 1)
        ctx.write_text(text, encoding="utf-8")
        write(root / "Wikis" / "Meetings" / "wiki" / "entities" / "unplaced.md", "---\ntitle: Unplaced\ntype: entity\n---\n\n# Unplaced\n")
        meetings = root / "Wikis" / "Meetings" / "wiki" / "sources"
        write(meetings / "260320-garden-call.md", meeting_page("Personal", "[jo]", "Garden call"))
        write(meetings / "260321-orchard-call.md", meeting_page("Ventures", "[maple]", "Orchard call"))
        write(root / "Zones" / "Personal" / "Garden" / "Garden.md", project_hub("Personal", "Garden", "jo", ["Beds"]))
        write(root / "Zones" / "Personal" / "Garden" / "Threads" / "Beds" / "Beds.md", thread_note("Garden", "Beds", "jo"))
        write(root / "Zones" / "Ventures" / "Orchard" / "Orchard.md", project_hub("Ventures", "Orchard", "maple", ["Rows"]))
        write(root / "Zones" / "Ventures" / "Orchard" / "Threads" / "Rows" / "Rows.md", thread_note("Orchard", "Rows", "maple"))
        for project in ("Harbour", "Northwind"):
            write(root / "Zones" / "Work" / project / ".claude" / "harbour-ledger.md", "{}\n")
        self.ws = tools.discover(root)
        self.ws.quick = True            # the wording comparison is not the subject here
        self.notes = {}
        for name, party, thread in (("Northwind", NEAR, "Freight"), ("Harbour", FAR, "Tender")):
            project = root / "Zones" / "Work" / name
            self.notes[name] = (project, {party}, project / "Threads" / thread / "Notes.md")

    def verdict(self, project_name: str, text: str) -> str:
        project, ptags, note = self.notes[project_name]
        if hasattr(self.check, "zone_findings_for_file"):       # the zone wall
            found = self.check.zone_findings_for_file(self.ws, note, text)
        else:                                                    # a release before it
            found = self.check.walls_for_file(self.ws, project, ptags, note, text)
        walls = [f for f in found if f.check == "walls"]
        if any(f.severity == "error" for f in walls):
            return "refused"
        return "warned" if walls else "passed"

    OTHER_ZONE_ROWS = {("jo", "other-zone/source-link"): "# Notes\n\nSee [[260320-garden-call]].\n",
                       ("jo", "other-zone/source-path"): "# Notes\n\nSee `Wikis/Meetings/wiki/sources/260320-garden-call.md`.\n",
                       ("jo", "other-zone/project-file"): "# Notes\n\nSee [[Zones/Personal/Garden/Garden]].\n",
                       ("maple", "open-zone/source-link"): "# Notes\n\nSee [[260321-orchard-call]].\n",
                       ("none", "unplaced-entity/final"): "# Notes\n\nSee [[unplaced]].\n",
                       ("maple", "open-zone/project-file"): "# Notes\n\nSee [[Zones/Ventures/Orchard/Orchard]].\n"}
    ZONE_ROWS = {"cedar-zone/prose": "# Notes\n\nCedar asked for the figures.\n",
                 "cedar-zone/zone-key": "---\nzone: Cedar\ntype: note\n---\n\nx\n"}

    def expected(self):
        """{(project, party, label): what the tree owes}: refused across the wall, or by design (text) there too."""
        want = {}
        for project_name, own in (("Northwind", NEAR), ("Harbour", FAR)):
            for party in (FAR, NEAR):
                for label, _ in rows(self.root, self.pages, party):
                    want[(project_name, party, label)] = "refused" if party != own else "passed"
        want[("Northwind", "cedar", "cedar-zone/prose")] = "refused"
        want[("Northwind", "cedar", "cedar-zone/zone-key")] = "by design"       # #465: the `zone:` key is structure
        for rnd, n, name, far, near, _ in all_cases():
            want[("Northwind", FAR, "form/%s/%d %s" % (rnd, n, name))] = "refused" if far == "refused" else "by design"
            want[("Northwind", NEAR, "form/%s/%d %s" % (rnd, n, name))] = "passed"
        return want

    def run(self, full: bool = False):
        """{(project, party, label): verdict}: Northwind reads the pages of both parties, Harbour reads them back, and
        Northwind reads each case of the case files, naming a page of each party."""
        out = {}
        for project_name in ("Northwind", "Harbour"):
            for party in (FAR, NEAR):
                for label, text in rows(self.root, self.pages, party):
                    out[(project_name, party, label)] = self.verdict(project_name, text)
        for label, text in self.ZONE_ROWS.items():
            out[("Northwind", "cedar", label)] = self.verdict("Northwind", text)
        for (party, label), text in self.OTHER_ZONE_ROWS.items():
            out[("Northwind", party, label)] = self.verdict("Northwind", text)
        for rnd, n, name, far, near, template in all_cases():
            for party in (FAR, NEAR):
                out[("Northwind", party, "form/%s/%d %s" % (rnd, n, name))] = self.verdict(
                    "Northwind", fill(template, party, str(self.root)))
        return out


# --- The files of a zone that are in no project ----------------------------------------------------------------------
#
# A second table, on a workspace of its own (zone_fixture.py: Work, Home and Study walled, Ventures open). Each row is a
# real file, staged in a real repository, read twice: by the commit check and by the full one. A row names where the
# words stand, whose they are, and the sign: a link, a link by name alone, a path, twelve copied words, a whole copy.

# Where the words stand: a file of Work.
ZONE_PLACES = {
    "project-note": "Northwind/Threads/Pricing/CaseNote.md",
    "todo": "Todo.md",
    "top-note": "Rota.md",
    "agents": "AGENTS.md",
    "agents-local": "AGENTS.local.md",
    "archive": "archive/Quayside/Old note.md",
    "dot-folder": ".claude/skills/rota/SKILL.md",
    "underscore-folder": "_kept/Seeds.md",
    "no-suffix": "ROTA",
    "script": "rota.py",
    "ignored": "draft.tmp.md",
}
# Whose they are: (zone, path in it, a sentence no other file holds, refused across the wall).
ZONE_SOURCES = {
    "far-project": ("Home", "Garden/Threads/Beds/Ledger.md", "The slate roof repair was quoted by three builders and the middle price was accepted in April.", True),
    "far-todo": ("Home", "Todo.md", "Ask the plumber whether the copper boiler valve leaks again before the autumn inspection visit.", True),
    "far-top-note": ("Home", "Fence notes.md", "Oak posts weather slowly, so the western boundary fence keeps its original iron brackets.", True),
    "far-archive": ("Home", "archive/Shed/Shed plan.md", "The shed foundation trench was filled with crushed limestone after the February flood damage.", True),
    "far-agents-local": ("Home", "AGENTS.local.md", "Receipts from the greengrocer belong beside the kitchen ledger, never inside the holiday folder.", True),
    "far-dot-folder": ("Home", ".claude/skills/beds/SKILL.md", "Prune the climbing roses down to five strong canes whenever the magnolia buds start swelling.", True),
    "far-underscore-folder": ("Home", "_kept/Seeds.md", "Heritage tomato seeds germinate faster when soaked overnight inside lukewarm chamomile tea.", True),
    "far-no-suffix": ("Home", "KEEPSAKES", "Grandmother embroidered seventeen linen napkins with cornflower borders for the silver anniversary.", True),
    "far-ignored": ("Home", "letter.tmp.md", "The unfinished letter to the orchard neighbour mentions a broken drainage culvert near the lane.", False),
    "open-project": ("Ventures", "Orchard/Threads/Drafts/Ledger.md", "Cider pressing demonstrations attract weekend visitors whenever the harvest banners hang outside.", False),
    "open-todo": ("Ventures", "Todo.md", "Order forty wicker baskets and repaint the market stall counter before the opening ceremony.", False),
    "near-project": ("Work", "Harbour/Threads/Sizing/Ledger.md", "Crane inspection certificates expire every eighteen months under the revised terminal regulations.", False),
    "near-top-note": ("Work", "Harbour notes.md", "Container stacking heights were reduced after the surveyor measured the eastern retaining wall.", False),
}
ZONE_SIGNS = ("link", "name", "path", "words", "copy")
# The places read with every source; the others are read with these few.
ZONE_WIDE = ("project-note", "todo", "archive")
ZONE_FEW = ("far-project", "far-todo", "open-todo", "near-project")
HARNESS = ".claude/skills/pruning/SKILL.md"


class ZoneTable:
    """The rows of a zone's own files against one check module, in one process. `rows()` is {key: (place, text or bytes)};
    `owed(key)` what the tree owes for it; `run()` {key: refused, passed or crashed}."""

    def __init__(self, tools=check, root: Path = None):
        import zone_fixture
        from fixtures import commit_all, git, git_init
        self.check, self.root, self.git = tools, root, git
        zone_fixture.build(root)
        self.zones = root / "Zones"
        self.work = self.zones / "Work"
        for zone, rel, says, _ in ZONE_SOURCES.values():
            path = self.zones / zone / rel
            had = path.read_text(encoding="utf-8") if path.exists() else ""
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(had + ("\n" if had else "# Kept\n\n") + says + "\n", encoding="utf-8")
        garden = self.zones / "Home" / "Garden"
        write(garden / HARNESS, "# Pruning\n\nCut above an outward bud.\n")
        write(garden / ".claude" / "skills" / "shared" / "SKILL.md", "# Shared\n\nTwo projects hold this one.\n")
        write(self.work / "Northwind" / ".claude" / "skills" / "shared" / "SKILL.md", "# Shared\n\nOurs.\n")
        # one sentence in two zones' projects, which a third zone's list holds too
        self.third = "Lanterns along the towpath need fresh paraffin wicks before the midsummer regatta procession."
        write(garden / "Threads" / "Beds" / "Towpath.md", "# Towpath\n\n%s\n" % self.third)
        self.append(self.zones / "Study" / "Todo.md", self.third)
        # a sentence of a far project that a list of this zone's own holds already, committed
        self.byway = "Wrap the fig tree trunk in burlap and straw once the thermometer drops below freezing."
        write(garden / "Threads" / "Beds" / "Figs.md", "# Figs\n\n%s\n" % self.byway)
        write(self.work / "Standing list.md", "# Standing list\n\n%s\n" % self.byway)
        # one file held byte for byte at the top of a walled zone and of an open one
        self.twice = ("Shared wording of a note kept at the top of two zones, held word for word in each of them, and nowhere else.\n").encode()
        for zone in ("Home", "Ventures"):
            (self.zones / zone / "Kept twice.md").write_bytes(self.twice)
        for zone in ("Work", "Home", "Ventures", "Study"):
            (self.zones / zone / ".gitignore").write_text("*.tmp.md\nInbox/*\n!Inbox/.gitkeep\n", encoding="utf-8")
            git_init(self.zones / zone)
            commit_all(self.zones / zone, "start")

    @staticmethod
    def append(path: Path, line: str) -> None:
        path.write_text(path.read_text(encoding="utf-8") + "\n" + line + "\n", encoding="utf-8")

    def sign(self, sign: str, zone: str, rel: str, says: str):
        stem = rel[:-3] if rel.endswith(".md") else rel
        if sign == "link":
            return "See [[Zones/%s/%s]].\n" % (zone, stem) if rel.endswith(".md") else "See [it](<Zones/%s/%s>).\n" % (zone, rel)
        if sign == "name":
            return "See [[%s]].\n" % Path(stem).name
        if sign == "path":
            return "The file is `Zones/%s/%s`.\n" % (zone, rel)
        if sign == "words":
            return says + "\n"
        return (self.zones / zone / rel).read_bytes()

    def rows(self) -> dict:
        out = {}
        for place, at in ZONE_PLACES.items():
            for source, (zone, rel, says, _) in ZONE_SOURCES.items():
                if place not in ZONE_WIDE and source not in ZONE_FEW:
                    continue
                for sign in ZONE_SIGNS:
                    # a name that several zones hold, or none, is the link table's subject; a list is never one whole copy
                    if sign == "name" and source not in ("far-project", "far-top-note", "far-archive"):
                        continue
                    if sign == "name" and source == "far-project":
                        continue                   # three projects hold a Ledger
                    if sign == "link" and (source.endswith("no-suffix") or ("dot-folder" in source)):
                        continue                   # no vault opens a file with no suffix, or a hidden one, by this form
                    out[(place, source, sign)] = (at, self.sign(sign, zone, rel, says))
        note, todo = ZONE_PLACES["project-note"], ZONE_PLACES["todo"]
        out[("project-note", "harness", "link")] = (note, "See [[%s]].\n" % HARNESS)
        out[("project-note", "harness", "link-bare")] = (note, "See [[%s]].\n" % HARNESS[:-3])
        out[("project-note", "harness", "path")] = (note, "The file is `%s`.\n" % HARNESS)
        out[("todo", "harness", "link")] = (todo, "See [[%s]].\n" % HARNESS)
        out[("project-note", "harness-of-its-own", "link")] = (note, "See [[.claude/skills/shared/SKILL.md]].\n")
        out[("project-note", "harness-of-its-own", "path")] = (note, "The file is `.claude/skills/shared/SKILL.md`.\n")
        out[("project-note", "third-zone", "words")] = (note, self.third + "\n")
        out[("project-note", "by-way-of-a-list", "words")] = (note, self.byway + "\n")
        out[("project-note", "held-by-an-open-zone", "copy")] = (note, self.twice)
        out[("todo", "nothing", "words")] = (todo, "- [ ] Call the printer about the proofs of the spring catalogue on Monday.\n")
        return {(p, s, "%s/%s" % (mode, sign)): v for (p, s, sign), v in out.items() for mode in ("commit", "full")}

    def owed(self, key) -> str:
        place, source, label = key
        mode, sign = label.split("/")
        if place == "ignored":
            return "passed"                       # git never holds it, so no commit does; the full check leaves it out
        if source in ("harness", "third-zone", "by-way-of-a-list"):
            return "refused"
        if source == "far-ignored":
            # its words are never read, nor its path; a link opens it, and a whole copy is compared with every file
            return "refused" if sign == "link" or label == "commit/copy" else "passed"
        return "refused" if source in ZONE_SOURCES and ZONE_SOURCES[source][3] else "passed"

    def verdict(self, at: str, text, mode: str) -> str:
        path = self.work / at
        where = path.relative_to(self.root).as_posix()
        had = path.read_bytes() if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else (had + b"\n" if had else b"# Note\n\n") + text.encode("utf-8"))
        try:
            if mode == "commit":
                self.git(self.work, "add", "-A")
                found = self.check.run_checks(self.root, staged=self.work)
            else:
                found = self.check.run_checks(self.root, walls_only=True)
            if any("the check stopped" in f.message for f in found):
                return "crashed"
            return "refused" if any(f.severity == "error" and f.path == where for f in found) else "passed"
        except Exception:
            return "crashed"
        finally:
            if had is None:
                path.unlink()
            else:
                path.write_bytes(had)
            if mode == "commit":
                self.git(self.work, "reset", "-q")

    def run(self, part: int = 0, parts: int = 1) -> dict:
        rows = sorted(self.rows().items())[part::parts]
        return {key: self.verdict(at, text, key[2].split("/")[0]) for key, (at, text) in rows}
