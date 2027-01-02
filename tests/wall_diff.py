"""Compare the wall check's verdicts with a release's: the gate for the way the check reads a reference.

    python3 tests/wall_diff.py v0.62.0

Takes `check.py` and `garrick_lib.py` of the tag with `git show` into a temporary
folder, runs the rows of `tests/walls_forms.py` (one for each link form and
page kind, and each case of `tests/walls/forms/`) through the tag's check and
through the working tree's, and prints the rows whose verdict changed. A
refused -> passed row is one of four kinds: *by design*, a row whose token does
not resolve (a case file says `far: by design`; see docs/principles.md);
*inside one zone*, both ends of the reference in one zone, which the zone wall
does not read; *name only*, a name hit with no link, embed, path or copy, since
no name is read any more; or *other*. A passed -> refused row is never by
design. Exits 1 when *other* is not 0 or a row went from passed to refused.
`diff(tag)` returns the same numbers as a dict, for a test or a session.

A second table (`walls_forms.ZoneTable`) reads the files of a zone that are in no project, as the file that uses and as
the file that is used, for a link, a path, copied words and a whole copy, through the commit check and the full one.
There, and in the first table:

- a row whose check crashes fails the run, on either side: a crash is no verdict;
- a row that one side has and the other does not fails the run, but for the rows of the first table whose name holds a
  temporary path, which are counted;
- a zone row that goes from refused to passed fails, whatever its kind;
- a row that goes from passed to refused fails, unless its whole key is a line of `tests/walls/intended.txt`, the rows
  this release adds to what the check refuses, on purpose. A listed row that did not change, or that no table has, fails too.

**After a release** the new tag refuses those rows itself, so the list must be emptied when LAST_TAG moves on
(`tools/app_check_nopage.py`): take out every line of `tests/walls/intended.txt` that is not a comment. Until that is
done this gate fails against the new tag, and says which lines are left over. `--changed` prints the keys that went
from passed to refused, one a line, as the list holds them: read each before you put it there.

Two files are enough: the wall check never opens check_more.py, the part that only a full
check runs (tests/test_check_more.py holds it to that).

Each side runs in a process of its own, so that two copies of `check` never
share a module table.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
TOOLS = REPO / "template" / "System" / "tools"
FILES = ("check.py", "garrick_lib.py")
INTENDED = HERE / "walls" / "intended.txt"


def intended(path: Path = INTENDED) -> set:
    """The keys of the rows that this release adds to what the check refuses, on purpose: a line each, `<where> | <what> | <row>`."""
    if not path.is_file():
        return set()
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    return {tuple(c.strip() for c in l.split(" | ")) for l in lines if l and not l.startswith("#")}


def key_line(key) -> str:
    return " | ".join(key)


PARTS = 3          # processes one side's rows are read in: most of a commit row's time is git's own


def verdicts(tools: Path, full: bool = False, part: int = 0) -> dict:
    """{"rows": {(project, party, label): "refused" | "passed"}, "by_design": [label, ...]} for the rows run through
    the check in `tools`; the labels are those the working tree's case files call by design. Runs in this process:
    the check in `tools` must be the first one imported (`worker` arranges that). Every part has its share of the zone
    rows, and part 0 the first table."""
    import tempfile as _tempfile
    import check  # the check in `tools`, already first on the path
    import walls_forms as forms

    assert Path(check.__file__).resolve().parent == Path(tools).resolve(), check.__file__
    with _tempfile.TemporaryDirectory() as tmp:
        zone_rows = forms.ZoneTable(tools=check, root=Path(tmp).resolve() / "Zone workspace").run(part, PARTS)
        if part:
            return {"rows": {}, "zone_rows": zone_rows, "by_design": []}
        root = Path(tmp).resolve() / "Workspace"
        table = forms.Table(tools=check, root=root)
        real = table.verdict

        def verdict(project_name, text):
            try:
                return real(project_name, text)
            except Exception:                     # no verdict: diff() fails on it
                return "crashed"

        table.verdict = verdict
        out = table.run(full=full)
        design = sorted(k[2] for k, v in table.expected().items() if v == "by design")
    # A warning is not a refusal.
    return {"rows": {k: (v if v in ("refused", "crashed") else "passed") for k, v in out.items()}, "zone_rows": zone_rows,
            "by_design": design}


def worker(tools: Path, full: bool, part: int = 0) -> None:
    """Child process: the check in `tools` first, then the rows; JSON on stdout."""
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(tools))
    if Path(tools).resolve() == TOOLS.resolve():
        os.environ["GARRICK_ZONE_FLAGS_FINAL"] = "1"
    out = verdicts(tools, full, part)
    json.dump({"rows": [[*k, v] for k, v in sorted(out["rows"].items())], "by_design": out["by_design"],
               "zone_rows": [[*k, v] for k, v in sorted(out["zone_rows"].items())]}, sys.stdout)


def start(tools: Path, full: bool) -> list:
    cmd = [sys.executable, "-I", str(Path(__file__).resolve()), "--worker", str(tools)] + (["--full"] if full else [])
    return [subprocess.Popen(cmd + ["--part", str(n)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(HERE))
            for n in range(PARTS)]


def temp_bases() -> list:
    """Every folder a run's temporary root may be under: the system's, `TMPDIR`, the folders every Mac and Linux
    keeps, and a pytest or tempfile root, each as written and as the disk resolves it."""
    found = {"/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp", tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir()),
             os.environ.get("TMPDIR", ""), os.path.realpath(os.environ.get("TMPDIR") or "/tmp")}
    return sorted((b.rstrip("/") for b in found if b.strip("/")), key=len, reverse=True)


# The fixture's root, as a run of the rows names it in a label: a path under any temporary folder, new each run.
TEMP_ROOT_RE = re.compile(r"(?:%s|(?:/private)?/var/folders/[^/\s]+/[^/\s]+/T|[^\s]*?/pytest-of-[^/\s]+)(?:/[^/\s]+)*?/Workspace"
                          % "|".join(re.escape(b) for b in temp_bases()))
TEMP = "<temp>/Workspace"


def finish(procs: list) -> dict:
    """One side's parts, as one."""
    with ThreadPoolExecutor(len(procs)) as pool:
        parts = list(pool.map(finish_part, procs))
    return {"rows": parts[0]["rows"], "by_design": parts[0]["by_design"],
            "zone_rows": {k: v for part in parts for k, v in part["zone_rows"].items()}}


def finish_part(proc: subprocess.Popen) -> dict:
    """{"rows": {key: verdict}, "by_design": set of labels}; a row whose label holds a temporary path has that path
    replaced by TEMP, so that the two runs' rows meet, and its label starts with TEMP_MARK."""
    out, err = proc.communicate()
    if proc.returncode:
        raise RuntimeError("the rows did not run:\n" + err[-2000:])
    loaded = json.loads(out)
    rows = {}
    for p, q, label, v in loaded["rows"]:
        if TEMP_ROOT_RE.search(label):
            label = TEMP_MARK + TEMP_ROOT_RE.sub(TEMP, label)
        rows[(p, q, label)] = v
    return {"rows": rows, "by_design": set(loaded["by_design"]), "zone_rows": {(a, b, c): v for a, b, c, v in loaded["zone_rows"]}}


TEMP_MARK = "[temp path] "


def tag_tools(tag: str, into: Path) -> Path:
    """The tag's check.py and garrick_lib.py, taken with `git show` into `into`."""
    into.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shown = subprocess.run(["git", "show", "%s:template/System/tools/%s" % (tag, name)], cwd=str(REPO),
                               capture_output=True)
        if shown.returncode:
            raise SystemExit("git show %s:%s failed: %s" % (tag, name, shown.stderr.decode(errors="replace").strip()))
        (into / name).write_bytes(shown.stdout)
    return into


def split(label: str):
    """(page kind, link form) of a row label `kind/grade/form`; a case file's row is `form/<round>/<n> <name>`."""
    parts = label.split("/", 2)
    return parts[0], parts[-1]


def zones() -> dict:
    """{tag: zone} of the table's fixture, as this tree reads it."""
    import tempfile as _tempfile
    sys.path.insert(0, str(TOOLS))
    sys.path.insert(0, str(HERE))
    import garrick_lib
    from fixtures import build_workspace
    with _tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "W"
        build_workspace(root)
        return {t: e["zone"] for t, e in garrick_lib.load_context(root)["parties"].items()}


def by_design(label: str, design: set) -> bool:
    """Is a refused -> passed row one whose token does not resolve? The case files say so: `far: by design`."""
    return label in design


# The one row that goes from passed to refused by design: an entity page with no zone and no party, which the
# release before read as nobody's and the zone wall refuses once the flags are final (#481). The new check runs with
# GARRICK_ZONE_FLAGS_FINAL=1, as the update's study does, so the row shows.
WORSE_BY_DESIGN = ("unplaced-entity/final",)
NAME_ONLY = ("cedar-zone/prose",)       # a party named in prose, with no link, embed, path or copy: no name is read


def inside_one_zone(project: str, party: str, where: dict) -> bool:
    """Is a refused -> passed row a reference with both ends in one zone: the project's zone is the zone of the page's
    party? The fixture's projects are all in the Work zone."""
    return where.get(party) == "Work"


def diff(tag: str, full: bool = False) -> dict:
    """The comparison, as numbers: {"tag", "rows", "refused_both", "passed_both", "changed",
    "refused_to_passed": {"total", "by_kind", "by_wrapper", "rows"}, "passed_to_refused": {...}, "zone": {...},
    "failures": [what fails the run, a line each]}."""
    with tempfile.TemporaryDirectory() as tmp:
        old_tools = tag_tools(tag, Path(tmp) / "tag")
        procs = (start(old_tools, full), start(TOOLS, full))
        old_run, now_run = finish(procs[0]), finish(procs[1])
    old, new, design = old_run["rows"], now_run["rows"], now_run["by_design"]
    temp = {k for k in new if k[2].startswith(TEMP_MARK)}
    result = {"tag": tag, "rows": len(new) - len(temp), "refused_both": 0, "passed_both": 0}
    moved = {"refused_to_passed": [], "passed_to_refused": []}
    group = {"rows": len(temp), "refused_both": 0, "passed_both": 0, "no_twin": 0,
             "refused_to_passed": [], "passed_to_refused": []}
    listed = intended()
    failures = judge(old_run["zone_rows"], now_run["zone_rows"], listed - set(new))
    result["zone"] = failures.pop("counts")
    result["zone"]["changed_keys"] = failures.pop("changed")
    failures = failures["said"]
    failures += ["crashed in %s: %s" % (side, key_line(k)) for side, rows in (("the release", old), ("this tree", new))
                 for k, v in sorted(rows.items()) if v == "crashed"]
    failures += ["a row of one side only: " + key_line(k) for k in sorted(set(old) ^ set(new)) if not k[2].startswith(TEMP_MARK)]
    for key, now in new.items():
        before = old.get(key)
        if before is None:
            if key in temp:
                group["no_twin"] += 1
            continue                                   # a row the tag has no twin for
        if before == now:
            target = group if key in temp else result
            target["refused_both" if now == "refused" else "passed_both"] += 1
        else:
            (group if key in temp else moved)["refused_to_passed" if before == "refused" else "passed_to_refused"].append(key)
    result["worse_by_design"] = sorted(k for k in moved["passed_to_refused"] if k[2] in WORSE_BY_DESIGN)
    moved["passed_to_refused"] = [k for k in moved["passed_to_refused"] if k[2] not in WORSE_BY_DESIGN]
    failures += ["listed as refused on purpose, and it did not change: " + key_line(k)
                 for k in sorted((listed & set(new)) - set(moved["passed_to_refused"]))]
    moved["passed_to_refused"] = [k for k in moved["passed_to_refused"] if k not in listed]
    for name, keys in moved.items():
        result[name] = {"total": len(keys),
                        "by_kind": dict(Counter(split(k[2])[0] for k in keys)),
                        "by_wrapper": dict(Counter(split(k[2])[1] for k in keys)),
                        "rows": ["%s reads %s: %s" % k for k in sorted(keys)]}
    result["changed"] = sum(result[n]["total"] for n in moved)
    where = zones()

    def sort(keys):
        kinds = {"by_design": [], "inside_one_zone": [], "name_only": [], "other": []}
        for key in keys:
            project, party, label = key
            kind = ("by_design" if by_design(label, design) else "name_only" if label in NAME_ONLY
                    else "inside_one_zone" if inside_one_zone(project, party, where) else "other")
            kinds[kind].append(key)
        return kinds

    kinds = sort(moved["refused_to_passed"])
    result["failures"] = failures
    result["refused_to_passed"]["kinds"] = {k: len(v) for k, v in kinds.items()}
    result["refused_to_passed"]["other_rows"] = ["%s reads %s: %s" % k for k in sorted(kinds["other"])]
    # The rows whose keys hold the temporary path: compared with that path taken out, and a group of their own.
    tkinds = sort(group["refused_to_passed"])
    result["temp_path"] = {
        "rows": group["rows"], "refused_both": group["refused_both"], "passed_both": group["passed_both"],
        "no_twin": group["no_twin"],
        "refused_to_passed": {"total": len(group["refused_to_passed"]), "kinds": {k: len(v) for k, v in tkinds.items()},
                              "other_rows": ["%s reads %s: %s" % k for k in sorted(tkinds["other"])]},
        "passed_to_refused": {"total": len(group["passed_to_refused"]),
                              "rows": ["%s reads %s: %s" % k for k in sorted(group["passed_to_refused"])]},
    }
    return result


def judge(old: dict, new: dict, listed: set) -> dict:
    """The zone rows of the two sides, compared: {"said": [what fails, a line each], "counts": {...}, "changed": the
    keys that went from passed to refused}. `listed` holds the rows refused on purpose."""
    said = ["a row of one side only: " + key_line(k) for k in sorted(set(old) ^ set(new))]
    counts = Counter()
    changed = []
    for key in sorted(set(old) & set(new)):
        before, now = old[key], new[key]
        for side, v in (("the release", before), ("this tree", now)):
            if v not in ("refused", "passed"):
                said.append("%s in %s: %s" % (v, side, key_line(key)))
        counts["%s -> %s" % (before, now)] += 1
        if before != now and now == "passed":
            said.append("%s -> passed: %s" % (before, key_line(key)))
        elif before == "passed" and now == "refused":
            changed.append(key)
            if key not in listed:
                said.append("refused, and not in tests/walls/intended.txt: " + key_line(key))
    said += ["listed as refused on purpose, and %s: %s" % ("it did not change" if k in new else "no table has it", key_line(k))
             for k in sorted(listed - set(changed))]
    return {"said": said, "counts": {"rows": len(new), "intended": len(set(changed) & listed), **counts}, "changed": changed}


def report(result: dict, show: int = 20) -> str:
    lines = ["Wall check against %s, %d rows" % (result["tag"], result["rows"]),
             "refused in both:   %d" % result["refused_both"],
             "passed in both:    %d" % result["passed_both"],
             "changed:           %d" % result["changed"]]
    for name, arrow in (("refused_to_passed", "refused -> passed"), ("passed_to_refused", "passed -> refused")):
        part = result[name]
        lines.append("  %s: %d" % (arrow, part["total"]))
        if part["total"]:
            for title, counts in (("page kind", part["by_kind"]), ("wrapper", part["by_wrapper"])):
                lines.append("    by %s: %s" % (title, ", ".join("%s %d" % kv for kv in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))))
            if name == "refused_to_passed":
                kinds = part["kinds"]
                lines.append("    by design: %d, inside one zone: %d, name only: %d, other: %d"
                             % (kinds["by_design"], kinds["inside_one_zone"], kinds["name_only"], kinds["other"]))
                lines += ["    " + r[:200] for r in part["other_rows"][:show]]
                if kinds["other"] > show:
                    lines.append("    ... and %d more" % (kinds["other"] - show))
    lines.append("passed -> refused by design: %d (%s)" % (len(result["worse_by_design"]), ", ".join(k[2] for k in result["worse_by_design"])))
    t = result["temp_path"]
    lines.append("rows with a temporary path in the key, compared with it taken out: %d" % t["rows"])
    lines += ["  refused in both:   %d" % t["refused_both"], "  passed in both:    %d" % t["passed_both"],
              "  no twin in the release: %d" % t["no_twin"],
              "  refused -> passed: %d (by design: %d, inside one zone: %d, name only: %d, other: %d)"
              % (t["refused_to_passed"]["total"], t["refused_to_passed"]["kinds"]["by_design"],
                 t["refused_to_passed"]["kinds"]["inside_one_zone"], t["refused_to_passed"]["kinds"]["name_only"],
                 t["refused_to_passed"]["kinds"]["other"]),
              "  passed -> refused: %d" % t["passed_to_refused"]["total"]]
    lines += ["    " + r[:200] for r in t["refused_to_passed"]["other_rows"][:show]]
    lines += ["    " + r[:200] for r in t["passed_to_refused"]["rows"][:show]]
    zone = result["zone"]
    lines.append("files of a zone in no project, at the commit and in the full check: %d rows" % zone["rows"])
    lines += ["  %s: %d" % (k, v) for k, v in sorted(zone.items()) if " -> " in k]
    lines.append("  refused on purpose, by tests/walls/intended.txt: %d" % zone["intended"])
    if result["failures"]:
        lines.append("FAIL: %d row%s:" % (len(result["failures"]), "" if len(result["failures"]) == 1 else "s"))
        lines += ["  " + f for f in result["failures"][:show]]
        if len(result["failures"]) > show:
            lines.append("  ... and %d more" % (len(result["failures"]) - show))
    other = result["refused_to_passed"]["kinds"]["other"] + t["refused_to_passed"]["kinds"]["other"]
    worse = result["passed_to_refused"]["total"] + t["passed_to_refused"]["total"]
    lines.append("FAIL: %d rows the release refused now pass, and the design does not allow them." % other if other
                 else "FAIL: %d rows the release passed are now refused." % worse if worse
                 else "FAIL: the rows above." if result["failures"] else "OK: every row that goes from refused to passed is by design, inside one zone or name only.")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tag", nargs="?", help="the release tag to compare with, such as v0.60.1")
    ap.add_argument("--full", action="store_true", help="run every row, not the rows the test runs")
    ap.add_argument("--changed", action="store_true",
                    help="print only the keys of the zone rows that this release adds to what the check refuses, as tests/walls/intended.txt holds them")
    ap.add_argument("--worker", help=argparse.SUPPRESS)
    ap.add_argument("--part", type=int, default=0, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.worker:
        worker(Path(args.worker), args.full, args.part)
        return 0
    if not args.tag:
        ap.error("name a tag")
    result = diff(args.tag, args.full)
    if args.changed:
        print("\n".join(key_line(k) for k in result["zone"]["changed_keys"]))
        return 0
    print(report(result))
    worse = result["passed_to_refused"]["total"] + result["temp_path"]["passed_to_refused"]["total"]
    return 1 if worse or result["failures"] or result["refused_to_passed"]["kinds"]["other"] + result["temp_path"]["refused_to_passed"]["kinds"]["other"] else 0


if __name__ == "__main__":
    sys.exit(main())
