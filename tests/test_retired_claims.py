"""#709: a current page never names a host, card or wall model Garrick has retired.

    cd tests && python3 -m unittest test_retired_claims

It reads README.md and every page under docs/ except docs/decisions/ and docs/assets/ (the notes
behind a concept and the images), plus the installer's summary line. CHANGELOG.md is history and is
not read. docs/updating.md keeps a section of release history, so it is left out of the host rule only.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent

# (what is retired, the words that name it, pages where the words are history and so allowed)
RETIRED = (
    ("Resume opens Claude with its answer already shown (since 0.80.0 a new session opens, request typed, not sent)",
     re.compile(r"Claude's answer already on screen|with the answer already on screen|Claude's answer to where it stands already on screen"), ("docs/concepts.md",)),
    ("the Obsidian plugin as a host that acts",
     re.compile(r"in the Mac app and in Obsidian|Mac app and in Obsidian, its buttons|in Obsidian, its buttons act", re.I), ()),
    ("the Obsidian status plugin as the page's host", re.compile(r"Obsidian (status )?plugin"), ("docs/updating.md",)),
    ("the wall model by party", re.compile(r"walls? between (the )?parties|walled part(y|ies)|\d+ part(y|ies) \(\d+ walled\)"
                                           r"|Walls between the parties", re.I), ()),
    ("a card the App no longer has", re.compile(r"\*At a glance\*|\*All findings\*|[Ss]imple home|tile row"), ()),
)


def pages():
    yield "README.md", (REPO / "README.md").read_text(encoding="utf-8")
    for path in sorted((REPO / "docs").rglob("*.md")):
        rel = path.relative_to(REPO).as_posix()
        if not rel.startswith(("docs/decisions/", "docs/assets/")):
            yield rel, path.read_text(encoding="utf-8")


class RetiredClaims(unittest.TestCase):
    def test_no_current_page_names_a_retired_host_card_or_wall_model(self):
        found = []
        for rel, text in pages():
            for what, pattern, allowed in RETIRED:
                if rel in allowed:
                    continue
                for m in pattern.finditer(text):
                    found.append("%s: %s (%r)" % (rel, what, m.group(0)))
        self.assertEqual([], found)

    # "Preview" said of remote access: beside its name, as its label, or in a sentence that says it is one. The preview a rename shows,
    # *Preview features* and Explore's *Preview* are other things and stay.
    PREVIEW = re.compile(r"\bpreview\)|\b(?:is|as|marked|labelled|says|access,)[ *]+(?:a )?preview\b|this is a preview|[>\"]preview[.\"<]", re.I)

    def calls_it_a_preview(self, text, everywhere=False):
        """The lines that name remote access and call it a preview; every line of a text that is about nothing else."""
        return [ln.strip()[:160] for ln in text.splitlines() if (everywhere or "remote access" in ln.lower()) and self.PREVIEW.search(ln)]

    def test_no_text_a_user_reads_calls_remote_access_a_preview(self):
        """#968. The changelog and docs/decisions/ keep what was true when they were written."""
        app = (REPO / "extras" / "status" / "app" / "AppSettingsViews.swift").read_text(encoding="utf-8")
        pane = app.split("struct RemoteSettingsView: View {", 1)[1].split("\n}\n", 1)[0]
        texts = [(rel, text, rel == "docs/extras/remote-access.md" or rel.startswith("docs/reference/remote-")) for rel, text in pages()]
        texts += [("the Settings pane", pane, True)]
        for rel in ("extras/status/settings_remote.py", "extras/remote/extra.json", "extras/remote/notice.md", "extras/remote/state.py"):
            texts.append((rel, (REPO / rel).read_text(encoding="utf-8"), True))
        for rel in ("install.py", "docs/assets/adoption-ladder.html", "template/System/tools/view_settings.py", "template/System/skills/setup/SKILL.md"):
            texts.append((rel, (REPO / rel).read_text(encoding="utf-8").replace("\n   ", " "), False))
        for path in sorted((REPO / "presentation").glob("*.html")):
            texts.append((path.name, path.read_text(encoding="utf-8"), False))
        found = {rel: hits for rel, text, whole in texts for hits in [self.calls_it_a_preview(text, whole)] if hits}
        self.assertEqual({}, found)

    def test_the_ladder_image_source_walls_zones(self):
        html = (REPO / "docs" / "assets" / "adoption-ladder.html").read_text(encoding="utf-8")
        self.assertIn("Walls around the zones you mark walled.", html)
        self.assertNotRegex(html, r"(?i)walls between")

    def test_the_installer_summary_counts_zones_not_a_party_wall(self):
        source = (REPO / "install.py").read_text(encoding="utf-8")
        self.assertNotIn("walled) in System/context.md", source)
        self.assertNotRegex(source, r"\{len\(walled\)\} walled\) in")


if __name__ == "__main__":
    unittest.main()
