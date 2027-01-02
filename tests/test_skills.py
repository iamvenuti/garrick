"""The skills folder as a whole: every skill is where the installer links it,
and no spoken trigger belongs to two skills.

    python3 -m unittest discover -s tests

Two skills answering to the same phrase would leave the assistant to pick one,
which is exactly the guess the rules forbid. "Process the inbox" belongs to
intake alone; meetings and knowledge are the procedures it calls.
"""

from __future__ import annotations

import os
os.environ["GARRICK_NO_OUTSIDE"] = "1"   # no install or update started here reaches this Mac's home (H1)
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "template" / "System" / "skills"
# zsh is the macOS default and the shell an assistant's tools run there; bash the other common one.
SHELLS = ("/bin/zsh", "/bin/bash")


def description(skill: Path) -> str:
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    head = text.split("---", 2)[1]
    return head.split("description:", 1)[1]


def triggers(skill: Path) -> set:
    """The phrases in quotes in a skill's description, lower-cased, with any
    trailing punctuation dropped."""
    found = re.findall(r'"([^"]+)"', " ".join(description(skill).split()))
    return {re.sub(r"[.,;:!?]+$", "", f.strip().lower()) for f in found}


def section(text: str, heading: str) -> str:
    """A skill's section, from its heading to the next heading of the same level."""
    level = heading.split(" ", 1)[0]
    body = text.split("\n" + heading + "\n", 1)[1]
    return re.split(r"\n%s " % re.escape(level), body, maxsplit=1)[0]


def flat(text: str) -> str:
    """Text with every run of white space as one space, so wrapping never matters."""
    return " ".join(text.split())


def meetings_files() -> list:
    """The meetings skill: its core, then one reference per request (#941)."""
    return [SKILLS / "meetings" / "SKILL.md"] + sorted((SKILLS / "meetings" / "reference").glob("*.md"))


def meetings_all() -> str:
    return "\n".join(f.read_text(encoding="utf-8") for f in meetings_files())


THREADS = SKILLS / "threads"


def threads_files() -> list:
    """The threads skill: its dispatcher, then one reference per request (#512)."""
    return [THREADS / "SKILL.md"] + sorted((THREADS / "reference").glob("*.md"))


def threads_all() -> str:
    """The whole skill as one text, for a test that asks whether a sentence is in it somewhere."""
    return "\n".join(f.read_text(encoding="utf-8") for f in threads_files())


def threads_rules() -> str:
    """The rules behind the commands: the dispatcher's own, and each reference's."""
    text = section((THREADS / "SKILL.md").read_text(encoding="utf-8"), "## The rules behind the commands")
    for f in sorted((THREADS / "reference").glob("*.md")):
        body = f.read_text(encoding="utf-8")
        if "\n## The rules behind this request\n" in body:
            text += "\n" + section(body, "## The rules behind this request")
    return text


def skill_text(name: str) -> str:
    """A skill's text; a split skill's is its core and its references together."""
    if name == "meetings":
        return meetings_all()
    if name == "threads":
        return threads_all()
    files = [SKILLS / name / "SKILL.md"] + sorted((SKILLS / name / "reference").glob("*.md"))     # a split skill (#941)
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def listing_snippet() -> str:
    """The shell lines the threads skill gives for listing every thread."""
    text = (THREADS / "reference" / "catch-up.md").read_text(encoding="utf-8")
    after = text.split("To list every thread with its status and last update:", 1)[1]
    return re.search(r"```sh\n(.*?)```", after, re.S).group(1)


def first_value(path: Path, key: str) -> str:
    """What `grep -m1 '^key:' | cut -d' ' -f2` gives for a file."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(key + ":"):
            fields = line.split(" ")
            return fields[1] if len(fields) > 1 else ""
    return ""


class SkillsTest(unittest.TestCase):
    def skills(self):
        return sorted(p.parent for p in SKILLS.glob("*/SKILL.md"))

    def test_the_skills(self):
        self.assertEqual(["intake", "interview", "knowledge", "meetings", "nurture", "recall", "setup", "threads", "todo", "update"],
                         [p.name for p in self.skills()])

    def test_every_skill_names_itself(self):
        for skill in self.skills():
            head = (skill / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
            self.assertIn("name: %s\n" % skill.name, head, skill)

    def test_no_trigger_is_claimed_twice(self):
        owners = {}
        for skill in self.skills():
            phrases = triggers(skill)
            self.assertTrue(phrases, skill)
            for phrase in phrases:
                owners.setdefault(phrase, []).append(skill.name)
        shared = {p: o for p, o in owners.items() if len(o) > 1}
        self.assertEqual({}, shared)

    def test_intake_owns_the_inbox(self):
        for phrase in ("process the inbox", "check the inbox", "file my mail", "file this mail"):
            self.assertIn(phrase, triggers(SKILLS / "intake"), phrase)
        self.assertIn("file this transcript", triggers(SKILLS / "meetings"))
        self.assertIn("read this", triggers(SKILLS / "knowledge"))

    def test_intake_procedure_points_at_the_rules_and_the_two_memories(self):
        text = flat(skill_text("intake"))
        for needle in ("*Ways in*", "`meetings`", "`knowledge`", "file-reading", "file-to-project",
                       "extract-attachment",
                       "A wall holds some material back from this project, so I have not used it. "
                       "Nothing was written.", "## What this skill does not do"):
            self.assertIn(needle, text, needle)
        rules = (REPO / "template" / "System" / "rules.md").read_text(encoding="utf-8")
        self.assertIn("## Ways in", rules)

    def test_interview_asks_first_and_builds_on_a_yes(self):
        text = (SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("one question at a time", "Whose information must stay out of your other work?", "System/interviews/",
                       "## Proposal", "Still unknown", "## On a yes", "Never push",
                       "never guesses a flag", "who and what kind"):
            self.assertIn(needle.lower(), flat(text).lower(), needle)
        self.assertEqual({"interview me", "get to know me", "ask me about my work",
                          "help me set up my workspace", "where do i start"}, triggers(SKILLS / "interview"))

    def test_the_interview_asks_three_questions(self):
        """#1073: three questions, one more by name where two outside parties would share a zone, one follow-up in all."""
        body = (SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8")
        asks = section(body, "## The questions")
        self.assertEqual(["What do you do, and for whom?",
                          "Whose information must stay out of your other work? Think of clients, an employer, a business of your own.",
                          "What do you owe someone next, and by when?"],
                         [flat(q) for q in re.findall(r'(?ms)^\d\. "(.*?)"$', asks)])
        said = flat(asks)
        for needle in ('"You named Acme and Birch. If Acme tells you something, may I use it when I help you with Birch, and the other way round?"',
                       "Shall I keep each one's material to that one, or may I mix them?", 'where only "mix" joins them',
                       "in the first answer, in a later one or in the follow-up", "two roles and two zones", "paid or not",
                       "They belong in the job's zone, together, with no question", "take it as an outside party"):
            self.assertIn(needle, said, needle)
        self.assertIn("One follow-up at most in the whole interview", said)
        self.assertIn("Only a clear *yes* puts them in one zone", said)
        self.assertIn("at most five turns", flat(body))
        self.assertIn("Allow five minutes", flat(body))
        for gone in ("The five things you do every week", "What you keep forgetting", "Where your files and notes live",
                     "Anything else I should know", "twenty minutes"):
            self.assertNotIn(gone, flat(body), gone)

    def test_the_proposal_keeps_two_clients_apart(self):
        """The wall is a zone's, so a zone that is walled and holds two clients guards nothing between them (#1073)."""
        body = (SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8")
        proposal = flat(section(body, "## The proposal"))
        for needle in ("**Zones, and who belongs in each**", "Every new zone is walled, unless the user named it in this interview and said that it is open",
                       '"none of it is secret", and "Nothing" to question 2, open no zone', "A second role always gets a walled zone of its own, paid or not",
                       "what one tells you can turn up in work for the other", "so I can use anything in it for any of your work",
                       "Holds Acme and Birch, which you said must stay apart. They share it until you move one.", "**Nothing new for either goes into that zone.**",
                       'For 3M propose "Three M"', "**What I'll write about you**", "nothing that no line says",
                       "so nothing from one turns up in work for another",
                       "Two outside parties share a zone only on the clear *yes* above", "**A zone already here stays as it is**",
                       "It needs a yes of its own", "**How a hard name is said**", "Do not ask for it",
                       "no new work goes in a zone that holds two roles, or two outside parties without the user's clear yes"):
            self.assertIn(needle, proposal, needle)

    def test_the_interview_asks_nothing_twice_and_leaves_empty_rows(self):
        body = (SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8")
        yes = flat(section(body, "## On a yes"))
        self.assertIn("**Ask nothing again**", yes)
        self.assertIn("Where it does not say, a project is one job", yes)
        self.assertIn("a row the user said nothing about stays empty", yes)
        self.assertIn("only those the proposal named", yes)
        self.assertIn("a party that gets a zone of its own beside the one it shares, is two rows: the second with `--also`", yes)
        self.assertNotIn("reads any words under", yes)
        self.assertIn("Never run it for a zone that is already here", yes)
        self.assertIn("Do not offer it here", yes)
        block = body.split("### Resume here\n", 1)[1].split("```", 1)[0]
        for row in ("Live artifact", "Rebuild with", "Keep in mind", "Waiting on"):
            self.assertIn("| %s | |\n" % row, block)

    def test_fill_in_my_resume_points_finds_the_empty_rows(self):
        fill = flat(section((SKILLS / "setup" / "SKILL.md").read_text(encoding="utf-8"), '## "Fill in my resume points"'))
        for needle in ("**Find them yourself.**", "a row is empty or still a `<...>` prompt", "passes over an empty row",
                       "**Ask only about what is missing**", "the row stays empty"):
            self.assertIn(needle, fill, needle)

    def test_interview_commits_by_name_and_names_its_record_one_way(self):
        """The record is `YYMMDD - <Topic>.md` throughout, and is committed on its own:
        step 2 has already committed the context change by then."""
        text = (SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("<topic>", text)
        self.assertEqual(3, text.count("System/interviews/YYMMDD - <Topic>.md"))
        on_a_yes = flat(section(text, "## On a yes"))
        for needle in ("Every commit stages its files by name, never `git add -A`", "git add -- System/context.md",
                       'git -C "Zones/<Zone>" add -- Todo.md',
                       'git add -- "System/interviews/YYMMDD - <Topic>.md"', "commit it on its own"):
            self.assertIn(needle, on_a_yes, needle)
        self.assertNotIn("with the context change", on_a_yes)

    def test_meetings_files_pasted_notes(self):
        """The first session pastes notes of a call; the skill saves them as a transcript and files them."""
        for phrase in ("file these notes", "file these as notes of a conversation", "file this transcript"):
            self.assertIn(phrase, triggers(SKILLS / "meetings"), phrase)
        text = meetings_all()
        pasted = flat(section(text, "## Notes pasted in"))
        for needle in ("**Save what was pasted, unedited**", "`Wikis/Meetings/raw/inbox/<YYMMDD-slug>.txt`",
                       "not the request around them", "**Confirm date, zone and parties**",
                       "exactly as a dropped one**: *Ingest a transcript*, from step 4 on"):
            self.assertIn(needle, pasted, needle)
        missing = flat(text.split("**No transcript yet, but the user names a meeting**", 1)[1].split("\n\n", 1)[0])
        for needle in ("offer both routes", "drop the transcript in `Wikis/Meetings/raw/inbox/`",
                       "paste the notes or the transcript into the conversation (*Notes pasted in*)"):
            self.assertIn(needle, missing, needle)
        self.assertNotIn("drop the transcript in the inbox first", flat(text))

    def test_prep_is_read_only_until_asked_to_save(self):
        """The first session asks for the brief to be saved: prep writes it to Deliverables, dated, and commits it."""
        self.assertIn("prepare a brief for x", triggers(SKILLS / "meetings"))
        text = meetings_all()
        prep = flat(section(text, '## Prep: "prep me for X", "brief me for X", "prepare a brief for X"'))
        for needle in ("Read-only by default", "**Save it only when asked**",
                       "`Zones/<Zone>/<Project>/Deliverables/YYMMDD - <name>.md`", "*Files* in `System/rules.md`",
                       "Write the brief that passed step 4", "`[[Meetings/wiki/sources/<slug>|<title>]]`",
                       'git -C "Zones/<Zone>" commit', "the pre-commit hook runs the wall check on it",
                       "Saving is not sending"):
            self.assertIn(needle, prep, needle)
        for gone in ("It never writes anything", "never committed, so this check is the only one",
                     "`prep` never writes anything"):
            self.assertNotIn(gone, flat(text), gone)
        rules = section((REPO / "template" / "System" / "rules.md").read_text(encoding="utf-8"), "## Files")
        self.assertIn("`YYMMDD - <name>.<ext>`", rules)

    def test_a_brief_for_a_project_offers_to_save_it(self):
        """A brief made for a project ends with one question offering it a home (#117);
        a yes saves it as step 7 always did and points the thread in focus at it in the
        same commit; a no writes nothing; the unfiltered record offers nothing."""
        text = meetings_all()
        prep = flat(section(text, '## Prep: "prep me for X", "brief me for X", "prepare a brief for X"'))
        for needle in ("A brief made for a project ends with one question, the offer to save it: "
                       "\"Save it in Supplier Review's deliverables?\" A yes runs step 7.",
                       "A no writes nothing.",
                       "the unfiltered record of step 2 has no project to hold it, so it offers nothing",
                       "Then the save offer, which takes the place of \"Want the open actions read out?\", "
                       "because the saved file holds them.",
                       "add the file to the Live artifact row of that thread note's Resume here block",
                       "It goes beside whatever the row already names, never in its place",
                       "With no thread in focus, no thread note is edited.",
                       "The thread note whose row was edited goes in the same commit",
                       'git -C "Zones/<Zone>" add -- "<Project>/Threads/<Thread>/<Thread>.md"',
                       "Never on your own initiative"):
            self.assertIn(needle, prep, needle)
        # Step 7's naming and commit message stay as they were.
        for kept in ("`Zones/<Zone>/<Project>/Deliverables/YYMMDD - <name>.md`",
                     'git -C "Zones/<Zone>" commit -m "<Project>: brief for <X>"'):
            self.assertIn(kept, prep, kept)
        route = flat(section(text, "## Nothing there yet: from an ordinary request to a saved brief"))
        self.assertIn("then *Prep*'s one question, the save offer.", route)
        self.assertIn("Save it in Supplier Review's deliverables?\"", route)

    def test_thread_commands_survive_being_heard(self):
        """The docs tell the user to say "wrap it". Waking is "wake X" or "unpark X":
        "pick X up again" sounds like "pick up X", which opens a thread."""
        phrases = triggers(SKILLS / "threads")
        for phrase in ("wrap it", "wrap this", "wrap up", "pick up x", "wake x", "unpark x"):
            self.assertIn(phrase, phrases, phrase)
        text = flat(threads_all())
        self.assertIn('**No name given** ("wrap it", "wrap this", "wrap up")', text)
        self.assertIn('## Park: "park X", "put X aside"; wake: "wake X", "unpark X"',
                      threads_all())
        self.assertNotIn("up again", text)
        rules = flat(threads_rules())
        for needle in ('**"wrap it"** for the thread in hand', '**"Wake X"** or **"unpark X"**'):
            self.assertIn(needle, rules, needle)

    def test_fading_has_words_of_its_own(self):
        """Fading is said "fade the meetings", "fade the library", "what would
        fade", and a page is kept with "keep X": never "wake", "back", "open",
        "park" or "restore", which are thread and desk commands."""
        phrases = triggers(SKILLS / "nurture")
        for phrase in ("fade the meetings", "fade the library", "what would fade", "keep x"):
            self.assertIn(phrase, phrases, phrase)
        text = (SKILLS / "nurture" / "SKILL.md").read_text(encoding="utf-8")
        fading = flat(section(text, '## Fading: "fade the meetings", "fade the library", "what would fade"'))
        for needle in ("python3 System/tools/fade.py propose --wiki Meetings",
                       "python3 System/tools/fade.py apply --wiki Meetings --id <id>",
                       "**The first fade on a wiki only proposes.**", "`System/retention.local.md`, which wins",
                       '"Keep" is the word, never "wake", "back", "open" or "restore"'):
            self.assertIn(needle, fading, needle)
        rules = flat(section(text, '## Fading: "fade the meetings", "fade the library", "what would fade"'))
        self.assertIn('**"Fade the meetings"**, **"fade the library"** or **"what would fade"**', rules)
        self.assertIn('**"Keep X"** keeps a wiki page in working memory for good', rules)
        for skill in ("meetings", "knowledge"):
            said = flat(meetings_all() if skill == "meetings" else (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn("search the archive", said, skill)
            self.assertIn("python3 System/tools/fade.py settings", said, skill)

    def test_catching_up_is_the_threads_skills_and_brief_me_the_meetings(self):
        """"Catch me up" (#27) is a thread command, which gathers through
        briefing.py, which holds the judgment (the local file wins), quotes no
        meeting, and writes nothing (#441). "Brief me" stays with the meetings skill."""
        phrases = triggers(SKILLS / "threads")
        for phrase in ("catch me up", "catch me up on x", "catch me up on x since monday", "catch me up this week"):
            self.assertIn(phrase, phrases, phrase)
        self.assertFalse([p for p in phrases if p.startswith("brief")])
        self.assertIn("brief me for x", triggers(SKILLS / "meetings"))
        text = threads_all()
        catch = flat(section(text, '## Catch up: "catch me up", "catch me up on X", "since Monday", "this week"'))
        for needle in ("python3 System/tools/briefing.py --zone Work", "`System/briefing.local.md`, when it",
                       "`judgment` is what to raise", "writes nothing", "never opened, quoted or summarised",
                       "is said as a gap", "Spoken: the overview alone, then offer the detail",
                       "One zone at a time"):
            self.assertIn(needle, catch, needle)
        self.assertLessEqual(len(section(text, '## Catch up: "catch me up", "catch me up on X", "since Monday", "this week"').splitlines()), 40)
        for gone in ("Offer to save it", "Save it only on a yes", "System/briefing.md"):
            self.assertNotIn(gone, catch)
        self.assertFalse((REPO / "template" / "System" / "briefing.md").exists())

    def test_a_new_zone_goes_through_the_scaffold(self):
        """A zone is made as the installer makes one, by the scaffold script, once the
        name and what it holds are given; the interview hands over to it."""
        for phrase in ("add a zone called x", "new zone x"):
            self.assertIn(phrase, triggers(SKILLS / "threads"), phrase)
        text = threads_all()
        new_zone = flat(section(text, '## New zone: "add a zone called X", "new zone X"'))
        for needle in ('python3 System/tools/scaffold.py zone "<Zone>" --holds "<what it holds>"',
                       "**A name and what it holds is enough to go ahead**", "never `git add -A`",
                       "python3 System/tools/check.py"):
            self.assertIn(needle, new_zone, needle)
        self.assertIn("offer to add it (*New zone*, below)", flat(text))
        interview = flat((SKILLS / "interview" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("through the `threads` skill's *New zone* procedure", interview)
        for path in threads_files() + [SKILLS / "interview" / "SKILL.md"]:
            body = flat(path.read_text(encoding="utf-8"))
            self.assertNotIn("not this skill's job", body, path)
            self.assertNotIn("does not create zones", body, path)

    def test_threads_names_no_template_folders(self):
        """`_zone`, `_project` and `_thread` live only in this repository, never in a workspace."""
        text = threads_all()
        for name in ("`_zone`", "`_project`", "`_thread`"):
            self.assertNotIn(name, text, name)
        self.assertIn("A folder whose name starts with `_` is not part of the work", flat(text))

    def test_meetings_assumes_no_zones_and_no_recorder(self):
        """Zones are the user's to name, and the template ships no recorder skill."""
        text = flat(meetings_all())
        self.assertNotIn("Work or Personal", text)
        self.assertIn('Spoken: "Which zone?"', text)
        self.assertNotIn("plaud", text.lower())
        self.assertIn("a recorder connector", text)

    def test_mail_filed_as_reading_loses_its_recipients(self):
        """intake.py file-reading strips a mail's recipients before freezing it, so
        neither skill may say the mail goes into Knowledge untouched."""
        intake = flat(skill_text("intake"))
        knowledge = flat((SKILLS / "knowledge" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("a mail with its recipients taken out first", intake)
        self.assertIn("`you@removed.invalid`", intake)
        self.assertIn("a mail goes in with its recipients taken out", knowledge)
        self.assertNotIn("moves the item, untouched", intake)
        self.assertNotIn("moves it, untouched", knowledge)

    def test_knowledge_says_what_the_check_holds_it_to(self):
        """`parties`, `party` and `zone` are errors on a Knowledge page; wording shared
        with a meeting is a warning; and only the installer's placeholders are flagged."""
        text = flat((SKILLS / "knowledge" / "SKILL.md").read_text(encoding="utf-8"))
        boundary = flat(section((SKILLS / "knowledge" / "SKILL.md").read_text(encoding="utf-8"),
                                "## The boundary: what may not come in here"))
        for needle in ("never has `parties`, a `party` or a `zone`", "treats one that does as an error",
                       "shares a run of eight words with a finished meeting page or its transcript"):
            self.assertIn(needle, boundary, needle)
        self.assertIn("reports only the installer's placeholders", text)
        self.assertNotIn("unfinished install", text)

    def test_the_hook_is_only_as_good_as_git_running_it(self):
        """A `core.hooksPath` setting sends commits past the zone's hook; the check warns
        then, and neither the rules nor the threads skill promises more than that."""
        rules = flat(section(threads_all(),
                             "## The wall check"))
        threads = flat(threads_all())
        for text in (rules, threads):
            self.assertIn("Git skips the hook when its `core.hooksPath` setting sends commits past it", text)
            self.assertIn("`check.py` warns when", text)
        self.assertNotIn("does not rely on you", threads)

    def test_rules_own_the_memory_pointer_and_the_generated_folder(self):
        """"Close X" means wrap, and a parked thread's pointer waits in parked/; the rule for
        System/generated/ lives in the rules, and the root AGENTS.md points to it."""
        rules = (REPO / "template" / "System" / "rules.md").read_text(encoding="utf-8")
        threads = flat(threads_rules())
        self.assertIn("one entry per live thread", threads)
        self.assertIn("A parked thread's entry is moved to `parked/`", threads)
        self.assertIn("Delete the entry when the thread is finished.", threads)
        self.assertNotIn("when the thread closes", threads)
        files = flat(section(rules, "## Files"))
        self.assertIn("**`System/generated/` belongs to the tools**", files)
        self.assertIn("Never edit one, never file anything there, and never commit it.", files)
        agents = (REPO / "template" / "AGENTS.md").read_text(encoding="utf-8")
        row = [line for line in agents.splitlines() if line.startswith("| `System/generated/` |")]
        self.assertEqual(1, len(row), row)
        self.assertIn("*Files* in `System/rules.md`", row[0])
        self.assertNotIn("never edit", row[0].lower())

    def test_parked_threads_are_not_live(self):
        text = flat(threads_all())
        for needle in ("A thread is **live** unless its frontmatter says `status: done` (finished) or "
                       "`status: parked`", "Parked threads are not live", "Skip threads marked done or parked"):
            self.assertIn(needle, text, needle)
        self.assertNotIn("Skip threads marked done.", text)

    def test_one_todo_line_format(self):
        """Wrap and finish find a thread's open actions by the thread the line names,
        so the zone's list and every skill that writes to it use the same line."""
        writers = [REPO / "template" / "System" / "templates" / "zone" / "Todo.md"] + [
            SKILLS / name / "SKILL.md" for name in ("threads", "meetings", "interview")]
        for path in writers:
            whole = {"threads": lambda: skill_text("threads"), "meetings": meetings_all}.get(path.parent.name)
            text = flat(whole() if whole else path.read_text(encoding="utf-8"))
            lines = re.findall(r"- \[ \] \[\[<Thread>\]\]: <action>[^`\n]*?<YYYY-MM-DD>", text)
            self.assertTrue(lines, path)
            # the thread first, the date last as Obsidian Tasks reads it; a meeting adds its page as the source
            # (a relative link to the page's file, never obsidian://, #318)
            self.assertLessEqual(set(lines), {"- [ ] [[<Thread>]]: <action> 📅 <YYYY-MM-DD>",
                                              "- [ ] [[<Thread>]]: <action> · [<short title>]"
                                              "(../../Wikis/Meetings/wiki/sources/<slug>.md) 📅 <YYYY-MM-DD>"}, path)
            self.assertNotIn("<project>, <thread>", text, path)
        threads = flat(threads_all())
        for needle in ("that is how a later wrap or finish finds its lines", "Touch no line that names another thread",
                       "unticked lines that name this thread"):
            self.assertIn(needle, threads, needle)

    def test_the_list_holds_actions_not_records(self):
        """A wrap or a finish ticks a line as it was written and writes no line
        for work already done; what came of it is the thread note's. The todo
        skill says the same, and names the check that holds them to it."""
        threads = threads_all()
        wrap = flat(section(threads, '## Wrap: "close X", "wrap X", "I\'m being interrupted", "hold this", "hold X"'))
        finish = flat(section(threads, '## Finish: "finish X", "X is done"'))
        todo = (SKILLS / "todo" / "SKILL.md").read_text(encoding="utf-8")
        does_not = flat(section(todo, "## What this skill does not do"))
        for text in (wrap, finish, does_not):
            self.assertIn("Never add a line for work that is already done.", text)
            self.assertRegex(text, r"[Tt]ick a line as it was written")
            self.assertIn("not on the line", text)
        self.assertIn("**Tick a line as it was written; the outcome goes in the dated entry, not on the line.**", wrap)
        self.assertIn("`✅ <YYYY-MM-DD>`, today, goes last", wrap)
        self.assertIn("It never writes a record.", does_not)
        for text in (wrap, does_not):
            self.assertIn("`check.py` warns about a ticked line the zone's history never held open", text)

    def test_a_wrap_archives_before_it_commits(self):
        """So a zone the nightly sweep never reaches still loses the lines ticked
        on an earlier day, and the archive goes in the wrap's own commit: the wrap
        tool does both, in that order (#645)."""
        threads = threads_all()
        wrap = flat(section(threads, '## Wrap: "close X", "wrap X", "I\'m being interrupted", "hold this", "hold X"'))
        self.assertIn("the archive of lines ticked on an earlier day, staging by name, one commit", wrap)
        source = (REPO / "template" / "System" / "tools" / "wrap.py").read_text(encoding="utf-8")
        self.assertLess(source.index("todo.archive(zone, today)"), source.index('git(zone, "add"'))
        self.assertIn("beyond that archive", flat(section(threads, "## What a wrap does not do")))

    def test_the_example_line_goes_with_the_first_real_action(self):
        """A new zone's list opens with an example line to show the shape. It is a
        task like any other, so every skill that writes a real action takes it out
        in the same edit, and the list's own header says so."""
        for name in ("todo", "threads", "meetings", "interview"):
            text = flat(skill_text(name))
            self.assertIn("**The example line goes with the first real action.**", text, name)
            self.assertIn("delete it in the same edit that writes the first real line", text, name)
        todo = flat((SKILLS / "todo" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("It never deletes a line**, but for the example line", todo)
        header = flat((REPO / "template" / "System" / "templates" / "zone" / "Todo.md").read_text(encoding="utf-8"))
        self.assertIn("the first real action takes it out", header)

    def test_what_is_owed_comes_from_the_todo_list(self):
        """Nothing updates a meeting page's actions table once an action is done:
        what is still open is the zone's Todo.md, for a question and for a brief."""
        agents = (REPO / "template" / "AGENTS.md").read_text(encoding="utf-8")
        route = [line for line in agents.splitlines() if "what do i owe them" in line.lower()]
        self.assertEqual(1, len(route), route)
        self.assertIn("`Todo.md`", route[0])
        self.assertNotIn("Wikis/Meetings", route[0])
        self.assertIn("what was agreed at the time, not what is still open", route[0])
        text = meetings_all()
        prep = flat(section(text, '## Prep: "prep me for X", "brief me for X", "prepare a brief for X"'))
        for needle in ("from the `Todo.md` of the project's zone", "A `Todo.md` line of another walled zone",
                       "what is still open (the `Todo.md` lines)"):
            self.assertIn(needle, prep, needle)
        self.assertNotIn("from each page's actions table", prep)

    def test_the_naming_rule_says_what_the_code_decides(self):
        """One rule, three questions: the wording in the rules and in the threads
        skill follows garrick_lib's three functions, and names the frontmatter key
        that carries a spoken form, which is the key the scaffold writes."""
        tools = REPO / "template" / "System" / "tools"
        lib = (tools / "garrick_lib.py").read_text(encoding="utf-8")
        for decides in ("def is_path_safe(", "def is_display_name(", "def is_sayable("):
            self.assertIn(decides, lib, decides)
        rules = flat(threads_rules())
        for needle in ("a full stop inside an acronym", "`spoken:` in the note's frontmatter",
                       "a zone name has to say how it is said"):
            self.assertIn(needle, rules, needle)
        threads = flat(threads_all())
        for needle in ("the `spoken:` form in its note", "as `spoken:`", "--spoken"):
            self.assertIn(needle, threads, needle)
        self.assertIn("spoken: %s", (tools / "scaffold.py").read_text(encoding="utf-8"))
        self.assertIn("`spoken:` form", (tools / "check_more.py").read_text(encoding="utf-8"))

    def test_setup_offers_the_allowance_and_changes_no_settings(self):
        """Like its other per-assistant offers: only where it applies, and it says
        how rather than doing it."""
        text = (SKILLS / "setup" / "SKILL.md").read_text(encoding="utf-8")
        rest = section(text, '## "What else can Garrick do"')
        row = [l for l in rest.splitlines() if l.startswith("| Claude Code, and the probe found no commands allowed here |")]
        self.assertEqual(1, len(row), rest)
        self.assertIn("*Commands*, below", row[0])
        offer = [flat(p) for p in rest.split("\n\n") if "install.py --allowlist" in p]
        self.assertEqual(1, len(offer), rest)
        self.assertTrue(offer[0].startswith("**Commands.**"), offer[0])
        self.assertIn("never change the settings for them", offer[0])
        for word in ("status", "diff", "log", "add", "commit"):
            self.assertIn(word, row[0])
        for word in ("push", "reset", "checkout"):
            self.assertNotIn(word, row[0] + offer[0])

    def test_setup_offers_the_mac_app_at_its_end(self):
        """#208: the installer puts the status page in place and builds it; the
        app is the setup skill's to offer, once, in one plain sentence, and to
        build only on a yes, with make-app.sh from the workspace's own copy."""
        text = (SKILLS / "setup" / "SKILL.md").read_text(encoding="utf-8")
        steps = section(text, '## "Set up Garrick"')
        offer = flat(steps[steps.index("6. **Offer the Mac app**"):steps.index("7. **Hand over.**")])
        self.assertNotIn("simple", offer)                       # asked as for any other workspace (#503)
        for needle in ("`System/status/app/make-app.sh` is there", "this is a Mac",
                       "`~/Applications/Garrick.app` is not there yet", "the last question before you hand over",
                       "in one plain sentence", "On a yes",
                       '`System/status/app/make-app.sh --workspace "<this workspace>"`', "downloads nothing"):
            self.assertIn(needle, offer, needle)
        question = re.findall(r'Ask in one plain sentence: "([^"]+)"', offer)
        self.assertEqual(1, len(question), offer)
        self.assertEqual(1, len(re.findall(r"[.?!](?:\s|$)", question[0])), question[0])   # one sentence
        never = flat(section(text, "## Never"))
        self.assertIn("the Garrick app", never)
        self.assertIn("each only on the yes its question asks for", never)

    def test_setup_says_what_a_mac_with_no_compiler_lacks(self):
        """#654: the app is the one frontend, so a Mac that cannot build it has no front door. Step 6's
        failure path says what is missing and how to get it, says Garrick works in the assistant meanwhile,
        and names no browser and no page file."""
        text = (SKILLS / "setup" / "SKILL.md").read_text(encoding="utf-8")
        steps = section(text, '## "Set up Garrick"')
        offer = flat(steps[steps.index("6. **Offer the Mac app**"):steps.index("7. **Hand over.**")])
        failure = offer[offer.index("If it fails"):]
        for needle in ("no Swift compiler", "Apple's command line tools", "`xcode-select --install`",
                       "Then ask me again to make the app", "Garrick works here, in your assistant"):
            self.assertIn(needle, failure, needle)
        for gone in ("browser", "status.html", "Safari", "Chrome", "file://"):
            self.assertNotIn(gone, offer, gone)

    def test_no_dashes_in_the_new_prose(self):
        for path in (SKILLS / "intake" / "SKILL.md", *sorted((SKILLS / "intake" / "reference").glob("*.md")),
                     SKILLS / "interview" / "SKILL.md",
                     SKILLS / "knowledge" / "SKILL.md", *meetings_files(),
                     *threads_files(), SKILLS / "setup" / "SKILL.md", SKILLS / "update" / "SKILL.md",
                     REPO / "template" / "System" / "rules.md",
                     REPO / "template" / "AGENTS.md", REPO / "template" / "System" / "templates" / "zone" / "Todo.md",
                     REPO / "AGENTS.md"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("—", text, path)
            self.assertNotIn("–", text, path)


class ThreadsDispatcherTest(unittest.TestCase):
    """#512: `threads/SKILL.md` is a short dispatcher, and each request is carried
    out by one reference that stands alone."""

    def table(self):
        text = (THREADS / "SKILL.md").read_text(encoding="utf-8")
        rows = []
        for line in section(text, "## Which reference to read").splitlines():
            m = re.match(r"\|\s*([^|]+?)\s*\|\s*`(reference/[a-z-]+\.md)`\s*\|", line)
            if m:
                rows.append(([r.strip() for r in m.group(1).split(",")], m.group(2)))
        return rows

    def test_the_dispatcher_is_short(self):
        words = len((THREADS / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertLess(words, 1500, "SKILL.md is %d words; a request's procedure belongs in a reference" % words)

    def test_every_reference_is_named_in_the_table_once(self):
        files = sorted("reference/" + f.name for f in (THREADS / "reference").glob("*.md"))
        self.assertEqual(files, sorted(ref for _, ref in self.table()))

    def test_each_request_maps_to_one_reference_that_carries_it(self):
        seen = {}
        for requests, ref in self.table():
            for request in requests:
                self.assertNotIn(request, seen, request)
                seen[request] = ref
                body = (THREADS / ref).read_text(encoding="utf-8")
                self.assertRegex(body, r"(?m)^## %s\b" % re.escape(request), "%s is not in %s" % (request, ref))
        for request in ("Open", "Wrap", "Checkpoint", "Close for the day", "Finish", "Park", "New", "Rename",
                        "Move", "Delete", "New zone", "Correct", "List", "Next", "Catch up", "Find", "Back",
                        "The wall check"):
            self.assertIn(request, seen, request)

    def test_the_dispatcher_keeps_what_every_request_needs(self):
        text = (THREADS / "SKILL.md").read_text(encoding="utf-8")
        for heading in ("## Where things are", "## The rules behind the commands", "## Resolving a name",
                        "## Listening mode", "## Which reference to read"):
            self.assertIn("\n" + heading + "\n", text, heading)
        self.assertEqual(1, len(re.findall(r"(?m)^description:", text)))      # one trigger list

    def test_a_wrap_reads_the_dispatcher_and_one_reference(self):
        """The wrap carries what it runs on: the wall check and the call to the wrap tool. What a plain wrap does not need, the
        checkpoint, close for the day and the executor, has files of its own (#1046), and the wrap says where."""
        wrap = flat((THREADS / "reference" / "wrap.md").read_text(encoding="utf-8"))
        for needle in ("## The request file", "## The wall check", "`checkpoint.md`", "`close-day.md`", "`action.md`", "python3 System/tools/wrap.py < Zones/Work/Acme/Threads/Pricing/.wrap-<eight random letters and digits>.json",
                       "python3 System/tools/wrap_lock.py end --abandon", "Read `System/garrick-settings.json`: the limit is `resume-max-words`, 400 where the file does not set it"):
            self.assertIn(needle, wrap, needle)
        for gone in ("## Running an action", "## Checkpoint", "## Close for the day"):
            self.assertNotIn(gone, wrap)
        read = sum(len((THREADS / f).read_text(encoding="utf-8")) for f in ("SKILL.md", "reference/wrap.md"))
        self.assertLess(read, 38400, "a plain wrap reads %d characters; 45,200 before the split" % read)

    def test_what_two_references_carry_is_the_same_in_both(self):
        """A text repeated so that a reference stands alone says the same in each."""
        text = {n: (THREADS / "reference" / (n + ".md")).read_text(encoding="utf-8") for n in ("wrap", "checkpoint", "lifecycle", "action")}
        self.assertEqual(flat(section(text["wrap"], "## The request file")), flat(section(text["checkpoint"], "## The request file")))
        walls = {n: flat((THREADS / "reference" / (n + ".md")).read_text(encoding="utf-8").split("\n## The wall check\n", 1)[1].split("\n## ", 1)[0])
                 for n in ("wall-check", "wrap", "checkpoint", "action", "lifecycle")}         # each request that writes loads it
        for name in walls:
            self.assertEqual(walls["wall-check"], walls[name], name)
        heading = "## Running an action: one executor, where the status page is installed"
        for rule in ("**Pending hand edits go first.**", "**Check for it first**", "commit your edit first, staging by name"):
            for name in ("lifecycle", "action"):
                self.assertIn(rule, flat(section(text[name], heading)), name)

    def test_the_dispatcher_says_when_a_request_reads_two(self):
        text = flat((THREADS / "SKILL.md").read_text(encoding="utf-8"))
        for needle in ("A background wrap reads `wrap.md` twice: this session, to brief it, and the subagent, before it writes",
                       "Close for the day reads `wrap.md` too, when this session wraps a thread of its own; so does a finish that finds a checkpoint"):
            self.assertIn(needle, text)
        self.assertIn("that it reads `SKILL.md` and this file first", flat((THREADS / "reference" / "wrap.md").read_text(encoding="utf-8")))


class RepositoryInstructionsTest(unittest.TestCase):
    """The repository's own AGENTS.md, which an assistant working on Garrick reads first."""

    def setUp(self):
        self.text = (REPO / "AGENTS.md").read_text(encoding="utf-8")

    def test_the_layout_names_every_top_level_folder(self):
        listed = re.findall(r"^\| `([^`]+)` \|", section(self.text, "## Layout"), re.M)
        folders = sorted(p.name for p in REPO.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
        self.assertTrue(folders)
        for folder in folders:
            self.assertTrue([path for path in listed if path.startswith(folder + "/")], folder)
        self.assertIn("examples/demo/", listed)

    def test_each_placeholder_is_put_to_the_script_that_fills_it(self):
        bullet = [line for line in section(self.text, "## Placeholders").splitlines() if "{{UPPER_CASE}}" in line]
        self.assertEqual(1, len(bullet), bullet)
        sentences = re.split(r"(?<=\.) ", bullet[0])
        installer = [s for s in sentences if s.startswith("The installer fills")]
        scaffold = [s for s in sentences if s.startswith("`System/tools/scaffold.py` fills")]
        self.assertEqual((1, 1), (len(installer), len(scaffold)), sentences)

        def used(folder):
            found = set()
            for path in folder.rglob("*"):
                found.update(re.findall(r"\{\{[A-Z][A-Z0-9_]*\}\}", path.name))
                if path.is_file() and not path.name.startswith("."):
                    found.update(re.findall(r"\{\{[A-Z][A-Z0-9_]*\}\}", path.read_text(encoding="utf-8")))
            return found

        zone, templates = used(REPO / "template" / "System" / "templates" / "zone"), used(REPO / "template" / "System" / "templates")
        self.assertTrue(zone and templates)
        for name in zone:
            self.assertIn("`%s`" % name, installer[0], name)
        for name in templates:
            self.assertIn("`%s`" % name, scaffold[0], name)

    def test_the_clean_room_names_its_one_exception(self):
        rule = [line for line in section(self.text, "## Rules for this repository").splitlines()
                if line.startswith("- **Clean room.**")]
        self.assertEqual(1, len(rule), rule)
        self.assertIn("The one exception is the maintainer's own name", rule[0])
        for place in ("`LICENSE`", "the deck's byline", "commit metadata"):
            self.assertIn(place, rule[0], place)

    def test_a_test_never_reads_this_mac(self):
        """The rule, and the check that section's own rule requires. The status page
        offers only the launchers that will work on the Mac it was built on, so a test
        asserting what it offers asserts a fact about the machine running it: it passes
        where it was written and fails in CI. The helpers all take an `apps` argument
        for exactly this purpose, so a test says which apps exist instead of asking."""
        rule = [line for line in section(self.text, "## Rules for this repository").splitlines()
                if line.startswith("- **A test never reads this Mac.**")]
        self.assertEqual(1, len(rule), rule)
        for phrase in ("builds its own app bundles", "sets its own card fields"):
            self.assertIn(phrase, rule[0], phrase)
        bare = re.compile(r"\b(launcher_state|launchers_installed|cmux_installed)\(\s*\)")
        hits = []
        for path in sorted((REPO / "tests").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            for m in bare.finditer(text):
                hits.append("%s:%d: %s" % (path.name, text.count("\n", 0, m.start()) + 1, m.group(1)))
        self.assertEqual([], hits, "a test asks this Mac which apps it has; pass the apps "
                                   "to look in instead:\n" + "\n".join(hits))


class ThreadListingTest(unittest.TestCase):
    """The listing behind "what's open", run exactly as the threads skill gives it,
    in each shell, on a fresh install, on the demo workspace and on a few odd folders."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name).resolve()
        (base / "home").mkdir()
        env = dict(os.environ, HOME=str(base / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   PYTHONDONTWRITEBYTECODE="1")
        cls.fresh, cls.demo, cls.odd = base / "fresh", base / "demo", base / "odd"
        cls.have_git = shutil.which("git") is not None
        if cls.have_git:
            cls.installed = subprocess.run([sys.executable, str(REPO / "install.py"), "--config",
                                            str(REPO / "examples" / "acme.json"), "--target", str(cls.fresh)],
                                           env=env, capture_output=True, text=True)
            cls.built = subprocess.run([sys.executable, str(REPO / "examples" / "demo" / "build.py"),
                                        "--target", str(cls.demo), "--today", "2026-09-28"],
                                       env=env, capture_output=True, text=True)  # the month as written
        cls.snippet = listing_snippet()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def listings(self, root):
        """(shell, result) for each shell this machine has: on macOS, both."""
        shells = [s for s in SHELLS if os.access(s, os.X_OK)]
        if sys.platform == "darwin":
            self.assertEqual(list(SHELLS), shells)
        if not shells:
            self.skipTest("neither zsh nor bash is installed")
        return [(s, subprocess.run([s, "-c", self.snippet], cwd=str(root), capture_output=True, text=True))
                for s in shells]

    def test_a_fresh_install_lists_nothing(self):
        if not self.have_git:
            self.skipTest("git is not installed")
        self.assertEqual(0, self.installed.returncode, self.installed.stderr)
        self.assertTrue((self.fresh / "Zones" / "Work").is_dir())
        for shell, res in self.listings(self.fresh):
            self.assertEqual((0, "", ""), (res.returncode, res.stdout, res.stderr), shell)

    def test_the_demo_lists_its_threads(self):
        if not self.have_git:
            self.skipTest("git is not installed")
        self.assertEqual(0, self.built.returncode, self.built.stderr)
        expected = []
        for note in (self.demo / "Zones").glob("*/*/Threads/*/*.md"):
            if note.stem == note.parent.name:
                rel = note.relative_to(self.demo).as_posix()
                expected.append("%s\t%s\t%s" % (first_value(note, "updated"), first_value(note, "status"), rel))
        self.assertEqual(7, len(expected), expected)
        self.assertIn("2026-09-23\tactive\tZones/Birch/Birch Entry/Threads/Carrier Choice/Carrier Choice.md", expected)
        self.assertIn("2026-09-17\tdone\tZones/Birch/Birch Entry/Threads/Market Sizing/Market Sizing.md", expected)
        for shell, res in self.listings(self.demo):
            lines = res.stdout.splitlines()
            self.assertEqual((0, ""), (res.returncode, res.stderr), shell)
            self.assertEqual(sorted(expected), sorted(lines), shell)
            dates = [line.split("\t", 1)[0] for line in lines]
            self.assertEqual(sorted(dates, reverse=True), dates, shell)  # newest first

    def test_underscore_folders_and_working_notes_are_left_out(self):
        """An installed workspace has no template folders under Zones/; a folder whose
        name starts with `_` is passed over, as the scripts pass over it."""
        notes = {
            "Zones/Work/Acme Review/Threads/Pricing/Pricing.md": "updated: 2026-03-02\nstatus: active\n",
            "Zones/Work/Acme Review/Threads/Pricing/Call notes.md": "updated: 2026-03-03\n",
            "Zones/Work/_project/Threads/_thread/_thread.md": "updated: 2026-03-04\n",
            "Zones/Work/_project/Threads/Kick Off/Kick Off.md": "updated: 2026-03-04\n",
            "Zones/Personal/House/Threads/Roof Repair/Roof Repair.md": "updated: 2026-03-01\nstatus: parked\n",
            "Zones/Personal/House/House.md": "updated: 2026-03-05\n",
        }
        for rel, body in notes.items():
            path = self.odd / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("---\n" + body + "---\n", encoding="utf-8")
        for shell, res in self.listings(self.odd):
            self.assertEqual((0, ""), (res.returncode, res.stderr), shell)
            self.assertEqual(["2026-03-02\tactive\tZones/Work/Acme Review/Threads/Pricing/Pricing.md",
                              "2026-03-01\tparked\tZones/Personal/House/Threads/Roof Repair/Roof Repair.md"],
                             res.stdout.splitlines(), shell)


if __name__ == "__main__":
    unittest.main()
