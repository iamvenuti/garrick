#!/usr/bin/env python3
"""The Overview seed: a workspace with 70 pieces of work, 17 things that wait on the user, and threads in three zones.

    python3 tools/app_seed_overview.py --target DIR [--home DIR]

A development tool, not shipped. It installs a workspace from this repository (install.py, with a configuration of
invented names), writes the threads, the late actions and the questions below, and builds the page. App check's case
*the Overview is one surface* (tools/app_check.py) opens the window on it, and the snapshot gate reads it as its 23rd seed:
a long list is what the window got wrong in 0.90.0, and the 22 small seeds could not show it.

The facts it holds, and `facts()` states for the case and its test:

  - 70 pieces of work: 40 projects of one thread and 10 projects of three threads, in the zones Work, Birch and Personal;
  - 17 needs on *Waiting on you now*: one row of late actions for each of the three zones, and 14 open questions, each in a thread's Needs you folder;
  - every name is invented (Acme, Birch, Cedar, Maple, Harbour and the people who go with them).

Nothing is read from this Mac but this repository; the workspace, its git identity and its home folder are the ones named.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

ROOT = Path(__file__).resolve().parent.parent

ZONES = ("Work", "Birch", "Personal")
WORK_PIECES = 70
NEEDS = 17
LATE_ROWS = len(ZONES)
QUESTIONS = NEEDS - LATE_ROWS

CONFIG = {
    "owner": {"name": "Sam Rivera", "description": "Independent advisor on supply chains and market entry."},
    "zones": [{"name": "Work", "holds": "Client engagements and the practice itself"},
              {"name": "Birch", "holds": "Birch & Co and its market entry"},
              {"name": "Personal", "holds": "Home, health, money and travel"}],
    "parties": [{"name": "Acme Corp", "what": "Client. Supply-chain review", "zone": "Work", "tag": "acme", "domains": ["acme.example"]},
                {"name": "Birch & Co", "what": "Client. Market-entry advice", "zone": "Birch", "tag": "birch", "domains": ["birch.example"]}],
    "people": [{"name": "Dana Whitlock", "party": "acme", "role": "Head of procurement"},
               {"name": "Theo Marsh", "party": "birch", "role": "Managing partner"}],
    "aliases": [],
    "allow-commands": True,
}

# Project names: ten words for each zone, then a number where more are needed. Invented.
STEMS = ["Cedar", "Maple", "Harbour", "Willow", "Alder", "Juniper", "Rowan", "Hazel", "Linden", "Aspen", "Birchwood", "Elder"]
TOPICS = ["Review", "Entry", "Audit", "Pricing", "Launch", "Sourcing", "Terms", "Rollout", "Plan", "Cover"]
THREADS = ["Port Fees", "Pallet Spec", "Quality Audit", "Returns Policy", "Insurance Cover", "Customs Brokers", "Seal Kits", "Launch Date",
           "Carrier Choice", "Volume Floor", "Rate Card", "Site Visit"]
NEXT = ["Check the figures against the quote, then send them", "Draft the one-page summary for the next call",
        "Ask Dana Whitlock for the signed sheet", "Book the review with Theo Marsh", "Write the first outline",
        "Send the short list to the client"]


def facts() -> dict:
    return {"work": WORK_PIECES, "needs": NEEDS, "zones": list(ZONES), "late": LATE_ROWS, "questions": QUESTIONS}


def layout():
    """[(zone, project, [threads])]: 40 projects of one thread and 10 of three, dealt over the three zones."""
    out, n = [], 0
    for i in range(50):
        zone = ZONES[i % 3]
        project = "%s %s %d" % (STEMS[i % len(STEMS)], TOPICS[(i // len(STEMS) + i) % len(TOPICS)], i + 1)
        if i % 5 == 4:
            names = [THREADS[(i + k) % len(THREADS)] for k in range(3)]
        else:
            names = [project]
        out.append((zone, project, names))
        n += len(names)
    assert n == WORK_PIECES, n
    return out


def run(cmd, env, cwd=None):
    r = subprocess.run([str(c) for c in cmd], env=env, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError("%s failed:\n%s%s" % (" ".join(map(str, cmd[:3])), r.stdout[-600:], r.stderr[-1200:]))
    return r.stdout


def party_line(party: str) -> str:
    return "party: %s\n" % party if party else ""


def thread_note(name: str, project: str, party: str, day: dt.date, i: int) -> str:
    when = day - dt.timedelta(days=i % 40)
    nxt = NEXT[i % len(NEXT)]
    waiting = "Dana Whitlock for the figures" if i % 7 == 3 else "nobody"
    return ("---\ntitle: %s\ntype: thread\nproject: \"[[%s]]\"\nparent: \"[[%s]]\"\n%sstatus: active\ncreated: %s\nupdated: %s\n---\n\n"
            "# %s\n\nAn invented thread for the Overview seed.\n\n## State of play\n\n### Resume here\n\n"
            "**Where it stands, %d %s %d.** Drafting.\n\n| | |\n|---|---|\n| Live artifact | none |\n| Rebuild with | not needed |\n"
            "| Next action | %s |\n| Keep in mind | nothing |\n| Waiting on | %s |\n| Deadline | none |\n\n---\n\n"
            "**%d %s %d.** Opened.\n"
            % (name, project, project, party_line(party), (when - dt.timedelta(days=20)).isoformat(), when.isoformat(), name,
               when.day, when.strftime("%B"), when.year, nxt, waiting, when.day, when.strftime("%B"), when.year))


def hub_note(project: str, zone: str, party: str, names, day: dt.date) -> str:
    links = "\n".join("- [[%s/Threads/%s/%s|%s]]: invented" % (project, n, n, n) for n in names)
    return ("---\ntitle: %s\ntype: project\nzone: %s\n%sstatus: active\ncreated: %s\nupdated: %s\n---\n\n# %s\n\n"
            "An invented project for the Overview seed.\n\n## Threads\n\n%s\n\n## Finished\n\nNothing yet.\n\n## Contents\n\n"
            "| Folder | Holds |\n|---|---|\n| `Sources/` | Material received |\n| `Threads/` | One folder per thread |\n| `Deliverables/` | Made for the project |\n"
            % (project, zone, party_line(party), (day - dt.timedelta(days=60)).isoformat(), day.isoformat(), project, links))


def question(title: str, zone: str, party: str, asked: dt.date) -> str:
    return ("---\ntype: question\nasked: %s\nstatus: open\n---\n\n**%s**\n\nThe call and the mail differ.\n"
            % (asked.isoformat(), title))


def make(target: Path, env: dict, today=None) -> dict:
    """Install the workspace into `target` and fill it. `env` carries a HOME and a git identity of its own."""
    today = today or dt.date.today()
    target = Path(target)
    cfg = target.parent / (target.name + "-config.json")
    cfg.write_text(json.dumps(CONFIG), encoding="utf-8")
    run([sys.executable, ROOT / "install.py", "--config", cfg, "--target", target], env)
    party = {"Work": "acme", "Birch": "birch", "Personal": ""}
    for i, (zone, project, names) in enumerate(layout()):
        base = target / "Zones" / zone / project
        for sub in ("Sources", "Deliverables"):
            (base / sub).mkdir(parents=True, exist_ok=True)
            (base / sub / ".gitkeep").write_text("", encoding="utf-8")
        (base / (project + ".md")).write_text(hub_note(project, zone, party[zone], names, today), encoding="utf-8")
        for k, name in enumerate(names):
            d = base / "Threads" / name
            d.mkdir(parents=True, exist_ok=True)
            (d / (name + ".md")).write_text(thread_note(name, project, party[zone], today, i + k), encoding="utf-8")
    # One row of late actions in each zone: the zone's Todo.md holds open lines with a past due date.
    for z, zone in enumerate(ZONES):
        mine = [(p, ns[0]) for (zz, p, ns) in layout() if zz == zone][:3]
        lines = "\n".join("- [ ] [[%s]]: Send the revised figures 📅 %s" % (name, (today - dt.timedelta(days=3 + z + k)).isoformat())
                          for k, (_, name) in enumerate(mine))
        path = target / "Zones" / zone / "Todo.md"
        text = path.read_text(encoding="utf-8")
        text = text.replace("- [ ] [[<Thread>]]: <action> 📅 <YYYY-MM-DD>", lines, 1)
        path.write_text(text, encoding="utf-8")
    # The questions: open, each in the `Needs you` folder of a thread, spread over the three zones (5, 5 and 4).
    homes = [(zz, ns[0], ns) for (zz, p, ns) in layout()]
    seen = {z: [h for h in homes if h[0] == z] for z in ZONES}
    for n in range(QUESTIONS):
        zone = ZONES[n % 3]
        _, name, _ = seen[zone][n // 3]
        project = next(p for (zz, p, ns) in layout() if zz == zone and ns[0] == name)
        box = target / "Zones" / zone / project / "Threads" / name / "Needs you"
        box.mkdir(parents=True, exist_ok=True)
        (box / ("2611%02d - question %d.md" % (n + 1, n + 1))).write_text(
            question("Which date holds for step %d?" % (n + 1), zone, "", today - dt.timedelta(days=10 + n)), encoding="utf-8")
    for zone in ZONES:
        z = target / "Zones" / zone
        run(["git", "add", "-A"], env, cwd=z)
        run(["git", "commit", "-q", "-m", "Overview seed", "--no-verify"], env, cwd=z)
    run([sys.executable, target / "System" / "status" / "status.py", "--workspace", target], env)
    return facts()


def seed_env(home: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GARRICK_", "CMUX_", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY", "GIT_CONFIG_VALUE"))}
    home.mkdir(parents=True, exist_ok=True)
    (home / ".gitconfig").write_text("[user]\n\tname = Fixture\n\temail = fixture@acme.example\n", encoding="utf-8")
    env.update(HOME=str(home), GARRICK_JOBS_DIR=str(home / "jobs"), GIT_CONFIG_GLOBAL=str(home / ".gitconfig"))
    return env


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Make the Overview seed workspace.")
    ap.add_argument("--target", required=True, help="the folder to make the workspace in (it must not exist)")
    ap.add_argument("--home", help="a home folder for the install (a temporary one by default)")
    args = ap.parse_args(argv)
    target = Path(args.target).resolve()
    if target.exists():
        print("app_seed_overview: %s exists already." % target, file=sys.stderr)
        return 2
    home = Path(args.home) if args.home else Path(tempfile.mkdtemp(prefix="garrick-seed-home-"))
    print(json.dumps(make(target, seed_env(home))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
