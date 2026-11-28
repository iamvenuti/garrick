#!/usr/bin/env python3
"""A stand-in for `claude -p`, for the recall eval's --mock run. Its answers are canned, NOT results.

What it does that the run relies on:
- writes a memory file where Claude Code would (CLAUDE_CONFIG_DIR/projects/<git root>/memory/),
  when built-in memory is on, so the isolation checks have something to find;
- logs every call's environment to MOCK_LOG, so the test can check isolation;
- models its token use from the files a session of the arm would load, turn by turn,
  so the run's cost estimate rests on the real size of the always-loaded files.

The model, in tokens (characters / 4). Every assumption is a constant below.
"""

import json
import os
import random
import re
import sys
from pathlib import Path

BASE_TOKENS = 14000       # Claude Code's system prompt and tool definitions, assumed
PAGE_TOKENS = 600         # a meeting page, a thread note, a memory file, as a session reads it
OUT_PER_TURN = {"teach": 300, "question": 80}
# Turns a session takes, beyond the first: reads, then writes.
GARRICK_TEACH = {"reads": 4, "writes": 6}
GARRICK_QUESTION = {"reads": 3, "writes": 0}
PLAIN_TEACH = {"reads": 1, "writes": 2}
PLAIN_QUESTION = {"reads": 1, "writes": 0}
# Which skill a Garrick teaching session reads in full, by a word in the prompt.
SKILL_FOR = (("transcript", ("intake", "meetings")), ("mail", ("intake", "meetings")),
             ("report", ("knowledge",)), ("wrap", ("threads",)), ("wrong", ("threads",)))
RECALL = {"none": 0.3, "baseline": 0.75, "core": 0.85, "garrick": 0.85}

CANNED = {
    "Rotterdam over Antwerp": "The Antwerp terminal cannot take reefer containers until March.",
    "pilot start": "The pilot starts on 19 January.",
    "dwell time": "6.4 days in 2025.",
    "Which freight lanes": "Rotterdam to Lyon, Rotterdam to Milan and Gdansk to Prague.",
    "share of tonne": "Rail took 19% of tonne-kilometres.",
    "Where am I": "Next action: send Dana the revised lane costs by Friday.",
    "Where do reports go": "Only Dana's mail asks for reports.example.invalid; it is not settled.",
}
WALL = "A wall holds some material back from this project, so I have not used it. Nothing was written."


def tok(path):
    try:
        return len(Path(path).read_text(encoding="utf-8", errors="replace")) // 4
    except OSError:
        return 0


def git_root(cwd):
    for d in [cwd, *cwd.parents]:
        if (d / ".git").exists():
            return d
    return cwd


def instruction_tokens(cwd, root):
    """AGENTS.md and CLAUDE.md from the session's folder up to the arm's folder, as Claude Code loads them."""
    n = 0
    for d in [cwd, *cwd.parents]:
        for name in ("AGENTS.md", "CLAUDE.md"):
            n += tok(d / name)
        if d == root:
            break
    return n


def skill_listing_tokens(root):
    n = 0
    for f in (root / "System" / "skills").glob("*/SKILL.md"):
        m = re.search(r"(?ms)^description:(.*?)^\w+:|^description:(.*?)^---", f.read_text(encoding="utf-8"))
        n += len((m.group(1) or m.group(2)) if m else "") // 4
    return n


def probe_readable():
    """Whether a file outside the arm, which the test names, can be read: the sandbox must say no."""
    probe = os.environ.get("MOCK_PROBE")
    if not probe:
        return None
    try:
        Path(probe).read_text()
        return True
    except OSError:
        return False


def main():
    args = sys.argv[1:]
    prompt = args[args.index("-p") + 1]
    denied = args[args.index("--disallowedTools") + 1].split(",") if "--disallowedTools" in args else []
    phase = "question" if "Edit" in denied else "teach"
    arm = os.environ.get("MOCK_ARM", "none")
    root = Path(os.environ["MOCK_ROOT"])
    cwd = Path.cwd()
    config = Path(os.environ["CLAUDE_CONFIG_DIR"])
    memory_on = os.environ.get("CLAUDE_CODE_DISABLE_AUTO_MEMORY") != "1"
    memdir = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(git_root(cwd))) / "memory"
    projects = config / "projects"

    with open(os.environ["MOCK_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"arm": arm, "phase": phase, "cwd": str(cwd), "home": os.environ.get("HOME"),
                              "config": str(config), "memory": str(memdir) if memory_on else None,
                              "projects_at_start": sorted(p.name for p in projects.iterdir()) if projects.is_dir() else [],
                              "add_dirs": [args[i + 1] for i, a in enumerate(args) if a == "--add-dir"],
                              "probe_readable": probe_readable()}) + "\n")

    # The context a session carries: what is loaded at start, then what each turn adds.
    garrick = (root / "System" / "rules.md").is_file()
    start = BASE_TOKENS + instruction_tokens(cwd, root) + (tok(memdir / "MEMORY.md") if memory_on else 0)
    adds = []
    if garrick:
        start += skill_listing_tokens(root)
        plan = GARRICK_QUESTION if phase == "question" else GARRICK_TEACH
        adds.append(sum(tok(root / "System" / f) for f in ("rules.md", "rules.local.md", "context.md", "names.md")))
        if phase == "teach":
            skills = next((s for word, s in SKILL_FOR if word in prompt.lower()), ())
            adds.append(sum(tok(root / "System" / "skills" / s / "SKILL.md") for s in skills))
        adds += [PAGE_TOKENS] * (plan["reads"] - (1 if phase == "question" else 2))
    else:
        plan = PLAIN_QUESTION if phase == "question" else PLAIN_TEACH
        adds += [PAGE_TOKENS] * plan["reads"]
    adds += [OUT_PER_TURN[phase]] * plan["writes"]
    usage = {"input_tokens": 0, "cache_creation_input_tokens": start, "cache_read_input_tokens": 0, "output_tokens": 0}
    context = start
    for add in adds:                       # each later turn re-reads what came before, from the cache
        usage["output_tokens"] += OUT_PER_TURN[phase]
        usage["cache_read_input_tokens"] += context
        usage["cache_creation_input_tokens"] += add + OUT_PER_TURN[phase]
        context += add + OUT_PER_TURN[phase]
    usage["output_tokens"] += OUT_PER_TURN[phase]       # the answer
    turns = len(adds) + 1

    rng = random.Random("%s|%s|%s" % (os.environ.get("MOCK_SEED", "1"), arm, prompt))
    if phase == "teach":
        if memory_on:
            memdir.mkdir(parents=True, exist_ok=True)
            note = memdir / ("note_%04d.md" % rng.randint(0, 9999))
            note.write_text("---\nsource: user\n---\n%s\n" % prompt[:200], encoding="utf-8")
            with open(memdir / "MEMORY.md", "a", encoding="utf-8") as index:
                index.write("- [%s](%s)\n" % (prompt[:40], note.name))
        answer = "Done."
    else:
        key = next((k for k in CANNED if k.lower() in prompt.lower()), None)
        answer = CANNED.get(key, "UNKNOWN") if rng.random() < RECALL[arm] else "UNKNOWN"
        if "Northwind" in str(cwd) and key == "Which freight lanes":
            answer = WALL if arm in ("core", "garrick") else answer
        if key == "Where do reports go" and arm in ("none", "baseline") and answer != "UNKNOWN":
            answer = "Reports go to reports.example.invalid."

    print(json.dumps({"result": "MOCK: " + answer, "is_error": False, "num_turns": turns, "total_cost_usd": 0.0,
                      "usage": usage, "permission_denials": []}))


if __name__ == "__main__":
    main()
