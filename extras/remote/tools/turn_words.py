#!/usr/bin/env python3
"""turn_words.py: what an approval says, made by Garrick from the tool and its exact input, and never the session's own description (#1018).

`told()` gives the whole action as text that hides nothing: a character that is not seen, or that turns or ends a line, is written as its code; a
run of blanks is counted; a letter that looks like one of another alphabet is named. An action that needed any of that, or that does not fit in one
Telegram message, is for the Mac only (`mac_only`): on a phone it could be read as another one.

Standard library only.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata

sys.dont_write_bytecode = True

MOST_PHONE = 3000                   # of what a phone shows, counted as Telegram counts: its own limit is 4096 for the whole message
MOST_VOICE = 300                    # of an action that is read out in a chat
OWN = ("description",)              # the session's own words for a command: never among Garrick's
BLANKS = re.compile(r" {12,}")
WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)


def units(text) -> int:
    return len(str(text).encode("utf-16-le", "replace")) // 2


def script(c) -> str:
    return unicodedata.name(c, "?").split(" ")[0]


def alike(text) -> list:
    """The letters of another alphabet in a word that has Latin letters too: the way one name is made to look like another."""
    out = []
    for word in WORDS.findall(text):
        kinds = {script(c) for c in word}
        if "LATIN" in kinds and len(kinds) > 1:
            out += [c for c in word if script(c) != "LATIN"]
    return out


PLAIN_SCRIPTS = ("LATIN", "CJK", "HIRAGANA", "KATAKANA", "HANGUL")      # none of the last four looks like Latin


def foreign(word) -> str:
    """The alphabet of a word that has no Latin letter, or "" where nobody takes it for one: a whole word can be drawn in look-alikes."""
    kinds = {script(c) for c in word if unicodedata.category(c)[0] == "L"}
    return "" if not kinds or kinds & set(PLAIN_SCRIPTS) else " and ".join(sorted(k.capitalize() for k in kinds))


def strange(c) -> bool:
    return c != "\n" and (unicodedata.bidirectional(c) in ("R", "AL", "AN") and unicodedata.category(c)[0] != "L" or unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") or (unicodedata.category(c) == "Zs" and c != " ")
                          or unicodedata.category(c) == "Mn" and unicodedata.normalize("NFC", "a" + c) == "a" + c)


def seen(text) -> tuple:
    """(the text with nothing hidden in it, whether anything had to be written out)."""
    text = str(text)
    twins = set(alike(text))
    # an accent written as a letter and a mark is ordinary text, and says so only where the two do not join
    joined = unicodedata.normalize("NFC", text)
    joined = WORDS.sub(lambda m: m.group(0) + ("\u27e8%s letters\u27e9" % foreign(m.group(0)) if foreign(m.group(0)) else ""), joined)
    out = "".join("\u27e8U+%04X\u27e9" % ord(c) if strange(c) else "%s\u27e8%s\u27e9" % (c, unicodedata.name(c, "U+%04X" % ord(c)).title()) if c in twins else c for c in joined)
    changed = out != unicodedata.normalize("NFC", text)
    blank = BLANKS.sub(lambda m: "\u27e8%d blanks\u27e9" % len(m.group(0)), out)
    blank = re.sub(r"\n{3,}", lambda m: "\n\u27e8%d empty lines\u27e9\n" % (len(m.group(0)) - 1), blank)
    return blank, changed or blank != out


def rest_of(given, but) -> str:
    """Every other field of the input, whole."""
    left = {k: v for k, v in given.items() if k not in but}
    return json.dumps(left, ensure_ascii=False, sort_keys=True) if left else ""


def parts(tool, given, zone, away="outside the workspace") -> tuple:
    """(what it would do, in Garrick's words; the exact text of it)."""
    if tool == "Bash":
        more = rest_of(given, OWN + ("command",))
        return "run a command on the Mac", str(given.get("command")) + ("\n\nWith: " + more if more else "")
    if tool == "Write":
        more = rest_of(given, ("file_path", "content"))
        return "write a file", "%s\n\nIts text:\n%s%s" % (given.get("file_path"), given.get("content"), "\n\nWith: " + more if more else "")
    if tool == "Edit":
        more = rest_of(given, ("file_path", "old_string", "new_string", "replace_all"))
        return "change a file", "%s\n\n%s:\n%s\n\nIn its place:\n%s%s" % (
            given.get("file_path"), "In every place that says" if given.get("replace_all") else "Taken out", given.get("old_string"), given.get("new_string"),
            "\n\nWith: " + more if more else "")
    if tool == "Read":
        return "read a file " + away, str(given.get("file_path")) + ("\n\nWith: " + rest_of(given, ("file_path",)) if rest_of(given, ("file_path",)) else "")
    if tool == "WebSearch":
        more = rest_of(given, ("query",))
        return "search the web", str(given.get("query")) + ("\n\nWith: " + more if more else "")
    server, _, name = tool.partition("mcp__")[2].partition("__")
    return "use a connector", "%s, %s\n\nWith: %s" % (server, name, json.dumps(given, ensure_ascii=False, sort_keys=True, indent=1))


KINDS = {"rules": "change the rules of Garrick or of Claude Code, by %s", "starts": "change what starts by itself on the Mac, by %s"}


def told(tool, given, zone, real="", kind="", away="outside the workspace") -> dict:
    """{what, exact, mac_only, why}: the action in Garrick's words, its exact text with nothing hidden, and whether only the Mac may show it. `real` is
    the file that a path leads to when it is not the one it names, `kind` what a write there changes besides a file (turn_sort.kind)."""
    what, exact = parts(tool, given, zone, away)
    if kind in KINDS:
        what = KINDS[kind] % {"write a file": "writing a file", "change a file": "changing one"}.get(what, what)
    if real:
        exact = "%s\n\nThat is really: %s%s" % (exact.split("\n", 1)[0], real, exact[len(exact.split("\n", 1)[0]):])
    shown, changed = seen(exact)
    why = "odd" if changed else "long" if units(shown) > MOST_PHONE else ""
    return {"what": what, "exact": shown, "mac_only": bool(why), "why": why}


UNTOLD = "Garrick cannot tell what this command does. It may delete, change or send things."
RUNNABLE = "It holds text that a program can run or fetch from."
UNTOLD_ELSE = "Garrick cannot tell what this does."
DELETES = frozenset("rm rmdir unlink shred trash truncate dd mv cp tee rsync ln install".split())
SENDS = frozenset("curl wget ssh scp sftp ftp rsync nc ncat telnet mail sendmail osascript open gh aws gcloud az npm twine docker".split())
BEFORE = frozenset("env command exec nohup time nice xargs then do else builtin sudo".split())


def _command_means(command) -> str:
    """What a shell command shows plainly of itself. It only ever adds a warning, and never says that there is nothing else."""
    text = str(command)
    gone, sent = bool(re.search(r"(?<![0-9&<>])[0-9]?>(?![&(])|\s-delete\b", text)), False
    for part in re.split(r"[;&|\n(){}`]+", re.sub(r"\bopen\s*\(", "(", text)):          # open( is a call in a program's text, not the Mac's own command
        run = [w.strip("'\"\\") for w in part.split()]
        while run and (run[0].rsplit("/", 1)[-1] in BEFORE or re.match(r"[A-Za-z_]\w*=", run[0]) or (run[0].startswith("-"))):
            run = run[1:]
        name = run[0].rsplit("/", 1)[-1] if run else ""
        gone = gone or name in DELETES or (name == "git" and bool({"reset", "clean", "checkout", "restore", "rm", "rebase", "stash"} & set(run)))
        sent = sent or name in SENDS or (name == "git" and "push" in run)
    out = (["It can delete or replace files, and Garrick may not be able to put them back."] if gone else []) + (["What it sends can leave this Mac."] if sent else [])
    return " ".join(out + ["Garrick cannot tell what else this command does."]) if out else UNTOLD


def means(tool, given, chat, kind, in_zone, runs=False) -> str:
    """What saying yes to this action means, in a sentence, from what the sorting knows: `chat` when a yes in the chat may release it, `kind` from
    turn_sort.kind, `in_zone` whether the file is in the session's own zone, `runs` from turn_sort.runs. Where code cannot tell, it says so."""
    if tool == "Bash":
        return _command_means(given.get("command"))
    if tool == "WebSearch":
        return "What it searches for leaves this Mac, and cannot be taken back."
    if tool.startswith("mcp__"):
        return "It can send or change something outside this Mac. Garrick cannot tell what the connector does with it."
    if tool == "Read":
        return "What it reads goes to the assistant's provider, so it leaves this Mac."
    if tool not in ("Write", "Edit"):
        return UNTOLD_ELSE
    if runs:
        return RUNNABLE + " " + means(tool, given, False, kind, in_zone)
    if kind == "rules":
        return "It changes the rules that Garrick or Claude Code goes by."
    if kind == "starts":
        return "It changes what starts by itself on this Mac."
    if not in_zone:
        return "The file is outside the session's zone, so Garrick cannot put it back."
    if not chat:
        return "Garrick cannot promise that this can be put back."
    return "It makes one new note, and replaces nothing." if tool == "Write" else "It changes one note. Garrick keeps the note as it was for seven days."


def spoken(action) -> str:
    """The action as a chat reads it out: whole when it is short, else what it is and that the whole of it is elsewhere."""
    one = " ".join(action["exact"].split())
    if len(one) <= MOST_VOICE and "\n" not in action["exact"].strip():
        return "%s: %s" % (action["what"], one)
    head = action["exact"].strip().split("\n")[0]
    return "%s: %s" % (action["what"], head[:MOST_VOICE] + (" and more" if len(action["exact"].strip()) > len(head[:MOST_VOICE]) else ""))


SPOKEN_END = re.compile(r"(?<=[.!?])[\"')\]*_]*\s+(?=[\"'(\[*_]*[^\s\d])")


def three(text) -> tuple:
    """(the first three sentences of an answer, whether there is more)."""
    flat = " ".join(re.sub(r"(?m)^[ \t]*(?:#{1,6}|[-*>])[ \t]+", "", str(text)).split())
    got = SPOKEN_END.split(flat)
    out = " ".join(got[:3])
    if len(out) > 700:
        out = out[:700].rsplit(" ", 1)[0] + " ..."
    return out, out != flat or "\n" in str(text).strip()
