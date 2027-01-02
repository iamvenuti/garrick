"""Public names (#873). Regenerate with python3 tests/test_public_surface.py --write.

The regular suite compares the list to the code, including in an archive. CI
also runs --check-release with tags present. A change to the list itself then
needs a warning in the *previous release*, while the old item still worked.

To retire an item, use its exact key in deprecations. Give it "warning"
(the sentence in docs/updating.md with its replacement) and "test"
(test_module.Class.test_method exercising the old form and the warning).
Keep the old form and its test for that release. Only a later release can
drop the old form and its notice together. Review keys that the tools read
indirectly when adding a parser, a field list or a skill.
"""

import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest import mock
import os

os.environ.setdefault("GARRICK_INSTALL_APP", "off")   # no run from here builds the app (test_install_app.py)

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "template/System"
LIST = ROOT / "tests/public_surface.json"


def commands(tree, tool, items, shared):
    """Read parser declarations, never run a tool. Follow the short loops
    which declare several commands or put one flag on several parsers."""
    constants = {n.targets[0].id: n.value for n in tree.body if isinstance(n, ast.Assign)
                 and isinstance(n.targets[0], ast.Name)}

    def spelling(node):
        if isinstance(node, ast.Call) and ast.unparse(node) == "sorted(CLI_FIELDS)":
            return repr(sorted(key.value for key in constants["CLI_FIELDS"].keys))
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        if name and name not in constants and name in shared:      # agent.TIERS: the values, not the name
            return shared[name]
        if isinstance(node, ast.Name) and node.id in constants:
            if node.id in ("PERIOD_KEYS", "EVENT_NAMES"):
                rows = constants[{"PERIOD_KEYS": "PERIODS", "EVENT_NAMES": "EVENTS"}[node.id]]
                return repr(tuple(row[0] for row in ast.literal_eval(rows)))
            node = constants[node.id]
        return ast.unparse(node)

    def visit(body, names):
        for line in body:
            if (isinstance(line, ast.For) and isinstance(line.iter, ast.Tuple)
                    and any(isinstance(n, ast.Attribute) and n.attr in ("add_argument", "add_parser")
                            for n in ast.walk(line))):
                for part in line.iter.elts:
                    local = dict(names)
                    if isinstance(line.target, ast.Tuple):
                        local.update((k.id, v.value) for k, v in zip(line.target.elts, part.elts))
                    elif isinstance(part, ast.Subscript):  # sub.choices["flush"]
                        local[line.target.id] = names[part.value.value.id] + " " + part.slice.value
                    else:
                        local[line.target.id] = names[part.id] if isinstance(part, ast.Name) else part.value
                    visit(line.body, local)
            elif isinstance(line, ast.If) and isinstance(line.test, ast.Compare):
                # history.py adds --commit only on apply.
                test = line.test
                if isinstance(test.left, ast.Name) and test.left.id in names and isinstance(test.ops[0], ast.Eq):
                    if names[test.left.id] == test.comparators[0].value:
                        visit(line.body, names)
            if not isinstance(line, (ast.Assign, ast.Expr)):
                continue
            call = line.value
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            method = call.func.attr
            if method == "ArgumentParser":
                command = next((kw.value.value for kw in call.keywords if kw.arg == "prog"), tool)
            elif method in ("add_subparsers", "add_mutually_exclusive_group", "add_parser", "add_argument"):
                command = names[call.func.value.id]
                if method == "add_parser":
                    arg = call.args[0]
                    command += " " + (names[arg.id] if isinstance(arg, ast.Name) else arg.value)
                elif method == "add_argument":
                    if any(kw.arg == "help" and ast.unparse(kw.value) == "argparse.SUPPRESS" for kw in call.keywords):
                        continue    # a flag the help hides is Garrick's own, not a promise
                    spec = sorted(kw.arg + "=" + spelling(kw.value) for kw in call.keywords
                                  if kw.arg in ("type", "required", "action", "nargs", "choices", "default", "const"))
                    for arg in call.args:
                        if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add):
                            flag = arg.left.value + names[arg.right.id]
                        else:
                            flag = names[arg.id] if isinstance(arg, ast.Name) else arg.value
                        items["cli " + command + " " + flag] = " ".join(spec) or "value"
                        if not flag.startswith("-") or "required=True" in spec:
                            # A new required argument or reordered positional
                            # arguments change old invocations, too.
                            items["cli " + command] += " " + flag
                    continue
            else:
                continue
            items.setdefault("cli " + command, "command")
            if isinstance(line, ast.Assign):
                names[line.targets[0].id] = command

    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and any(isinstance(n, ast.Attribute) and n.attr == "ArgumentParser"
                                                  for n in ast.walk(fn)):
            visit(fn.body, {})


def keys(tree):
    """Frontmatter read by name or via one of the shared field lists."""
    for node in ast.walk(tree):
        loops = [node] if isinstance(node, ast.For) else getattr(node, "generators", [])
        for loop in loops:
            if isinstance(loop.iter, ast.Tuple) and isinstance(loop.target, ast.Name):
                if any(isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                       and ast.unparse(c.func) == "fm.get" and c.args and isinstance(c.args[0], ast.Name)
                       and c.args[0].id == loop.target.id for c in ast.walk(node)):
                    yield from ast.literal_eval(loop.iter)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant)):
            owner = node.func.value
            if ((isinstance(owner, ast.Name) and (owner.id.endswith("fm") or owner.id == "front"))
                    or (isinstance(owner, ast.Attribute) and owner.attr == "fm")
                    or (isinstance(owner, ast.Call) and "parse_frontmatter" in ast.unparse(owner.func))):
                yield node.args[0].value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_has_key":
            if len(node.args) == 2 and isinstance(node.args[1], ast.Constant):
                yield node.args[1].value
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == "MEMORY_METADATA":
                yield ast.literal_eval(node.value)
            if name in ("RAW_FIELDS", "ORIGIN_KEYS", "REVIEW_COUNTS"):
                yield from ast.literal_eval(node.value)
            if name == "DATE_FIELDS":
                for fields in ast.literal_eval(node.value).values():
                    yield from fields


def shared_constants(trees):
    """The literal constants a parser may name from another module, by name. A name with two values is left out."""
    found = {}
    for tree in trees:
        for n in tree.body:
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
                try:
                    found.setdefault(n.targets[0].id, set()).add(repr(ast.literal_eval(n.value)))
                except ValueError:
                    pass
    return {name: next(iter(values)) for name, values in found.items() if len(values) == 1}


UPDATE = ("update.py", "update_jobs.py", "update_walls.py")         # one program, in three files


def inventory():
    items = {}
    files = [ROOT / "install.py", *(ROOT / name for name in UPDATE), *SYSTEM.glob("tools/*.py"), *SYSTEM.glob("skills/*/*.py")]
    files += list((ROOT / "extras").glob("*/*.py"))
    trees = {path: ast.parse(path.read_text(encoding="utf-8")) for path in files}
    shared = shared_constants(trees.values())
    for path in files:
        tree = trees[path]
        # A part is read as the file that loads it: what it holds is that file's, as before it had parts.
        tool = {**{name: "install.py --update" for name in UPDATE}, "check_more.py": "check.py"}.get(path.name, path.name)
        commands(tree, tool, items, shared)
        for key in keys(tree):
            items["frontmatter " + tool + " " + key] = "key"
        if path.name == "recall.py":
            for cls in tree.body:
                if isinstance(cls, ast.ClassDef) and cls.name in ("Result", "Neighbour", "Related"):
                    for field in cls.body:
                        if isinstance(field, ast.AnnAssign):
                            items["recall " + cls.name + " " + field.target.id] = ast.unparse(field.annotation)
    for path in SYSTEM.glob("skills/*/SKILL.md"):
        header = " ".join(path.read_text(encoding="utf-8").split("---", 2)[1].split())
        for phrase in re.findall(r'"([^"]+)"', header):
            items["trigger " + path.parent.name + " " + phrase] = "phrase"
    remote = ROOT / "extras/remote"
    data = json.loads((remote / "manifest.json").read_text(encoding="utf-8"))
    for row in data["rows"]:
        if row["disposition"] == "served" and row["kind"] in ("read-tool", "verb"):
            items[row["kind"] + " " + row["name"]] = "served"
    for path in (remote / "tools").glob("*registry.py"):
        for fn in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(fn, ast.AsyncFunctionDef):
                for call in fn.decorator_list:
                    if isinstance(call, ast.Call) and ast.unparse(call.func) in ("add", "tool"):
                        command = "remote " + call.args[0].value
                        params = fn.args.args
                        defaults = [None] * (len(params) - len(fn.args.defaults)) + list(fn.args.defaults)
                        required = []
                        for param, default in zip(params, defaults):
                            if param.arg == "ctx":  # supplied by the server, not a tool parameter
                                continue
                            spec = ast.unparse(param.annotation)
                            if default is not None:
                                spec += " = " + ast.unparse(default)
                            else:
                                required.append(param.arg)
                            items[command + " " + param.arg] = spec
                        items[command] = "required: " + ", ".join(sorted(required))
    return public(items)


def public(items):
    """Without the servers Garrick starts itself. A `serve` mode is started by another part of Garrick, never typed by a
    person: it is left out of a command's choices, and a tool that is nothing but `serve` is left out whole."""
    internal = {key.split()[1] for key, spec in items.items() if key.startswith("cli ") and "choices=('serve',)" in spec}
    return {key: spec.replace(", 'serve'", "") for key, spec in items.items()
            if not (key.startswith("cli ") and key.split()[1] in internal)}


def changed(before, after):
    return sorted(key for key, spec in before.items() if after.get(key) != spec)


def only_adds_choices(before, after):
    """True when the two specs differ only in that `after` accepts more choices: every old invocation still works."""
    found = [re.search(r"choices=([(\[][^)\]]*[)\]])", spec or "") for spec in (before, after)]
    if not all(found):
        return False
    if before[:found[0].start()] + before[found[0].end():] != after[:found[1].start()] + after[found[1].end():]:
        return False
    old, new = (ast.literal_eval(m.group(1)) for m in found)
    return set(old) <= set(new)


def only_asks_for_less(key, before, after):
    """True when a tool's parameter that had to be sent may now be left out, and nothing else of it changed: every old call still works. Of the tool
    itself, when what it requires is part of what it required."""
    if not key.startswith("remote ") or after is None:
        return False
    if before.startswith("required: ") and after.startswith("required: "):
        old, new = ({w for w in spec[len("required: "):].split(", ") if w} for spec in (before, after))
        return new < old
    return " = " not in before and after == before + " | None = None"


def unannounced(previous, candidate):
    return [key for key in changed(previous["items"], candidate["items"]) if key not in previous["deprecations"]
            and not only_adds_choices(previous["items"][key], candidate["items"].get(key))
            and not only_asks_for_less(key, previous["items"][key], candidate["items"].get(key))]


def bad_notices(saved, docs):
    """A warning ships beside the old spelling, its replacement and a test
    that exercises the old spelling and checks the warning."""
    bad = []
    for key, notice in saved["deprecations"].items():
        warning = notice.get("warning", "").strip()
        match = re.fullmatch(r"(test_\w+)\.(\w+)\.(test_\w+)", notice.get("test", ""))
        if key not in saved["items"] or not warning or warning not in docs or not match:
            bad.append(key)
            continue
        module, cls, method = match.groups()
        path = ROOT / "tests" / (module + ".py")
        if not path.is_file() or not any(isinstance(c, ast.ClassDef) and c.name == cls
                                         and any(isinstance(f, ast.FunctionDef) and f.name == method for f in c.body)
                                         for c in ast.parse(path.read_text(encoding="utf-8")).body):
            bad.append(key)
    return bad


def check_release():
    """Only in the CI plan job. Its checkout has tags, unlike the shards."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

    saved = json.loads(LIST.read_text(encoding="utf-8"))
    actual = inventory()
    mismatch = changed(saved["items"], actual) + changed(actual, saved["items"])
    mismatch += bad_notices(saved, (ROOT / "docs/updating.md").read_text(encoding="utf-8"))
    if mismatch:
        raise SystemExit("Check public_surface.json and its notices:\n" + "\n".join(sorted(set(mismatch))))
    tag = git("describe", "--tags", "--match", "v[0-9]*", "--abbrev=0")
    if tag == "v0.102.0":  # last release before the promise
        return
    previous = json.loads(git("show", tag + ":tests/public_surface.json"))
    problems = unannounced(previous, saved)
    if problems:
        raise SystemExit("No notice in %s for these changes:\n%s" % (tag, "\n".join(problems)))


class PublicSurface(unittest.TestCase):
    def test_inventory_matches_the_code(self):
        self.assertTrue(LIST.is_file(), "No checked list of public names")
        saved = json.loads(LIST.read_text(encoding="utf-8"))
        actual = inventory()
        self.assertEqual([], changed(saved["items"], actual) + changed(actual, saved["items"]),
                         "Run python3 tests/test_public_surface.py --write and check the difference")
        self.assertEqual([], bad_notices(saved, (ROOT / "docs/updating.md").read_text(encoding="utf-8")))

    def test_each_family_has_a_real_example(self):
        items = inventory()
        for key in ("cli install.py --update --apply", "cli check.py allow --remove",
                    "cli scaffold.py park --thread", "cli scaffold.py move --plan",
                    "cli recall.py related --on-open", "frontmatter recall.py superseded",
                    "trigger threads open X", "recall Result score", "remote search",
                    "verb park", "remote prepare operation_id"):
            self.assertIn(key, items)
        self.assertNotIn("cli history.py dry-run --commit", items)
        self.assertIn("cli history.py apply --commit", items)

    def test_hidden_flags_and_servers_garrick_starts_itself_are_not_public(self):
        items = inventory()
        for key in ("cli work_in.py --today", "cli nightly.py --install-hooks-step", "cli status.py --reuse-check",
                    "cli scaffold.py layout --papers", "cli ask_tools.py", "cli ask_tools.py op"):
            self.assertNotIn(key, items)
        self.assertNotIn("'serve'", items["cli ask.py op"])
        self.assertIn("'ask'", items["cli ask.py op"])

    def test_choices_are_read_as_their_values(self):
        items = inventory()
        self.assertEqual("choices=('haiku', 'sonnet', 'opus') default='sonnet'", items["cli work_in.py --tier"])
        self.assertIn("choices=('claude', 'codex')", items["cli desk open --agent"])

    def test_an_added_choice_passes_and_a_removed_choice_or_a_new_default_needs_a_notice(self):
        key = "cli tool.py --tier"
        old = {"items": {key: "choices=('a', 'b') default='a'"}, "deprecations": {}}
        now = lambda spec: {"items": {key: spec}, "deprecations": {}}
        self.assertEqual([], unannounced(old, now("choices=('a', 'b', 'c') default='a'")))
        for spec in ("choices=('a',) default='a'", "choices=('a', 'b', 'c') default='b'", "choices=('b', 'c') default='a'",
                     "choices=('a', 'b')", "default='a'"):
            self.assertEqual([key], unannounced(old, now(spec)), spec)

    def test_a_parameter_that_may_be_left_out_now_passes_and_every_other_change_needs_a_notice(self):
        one = lambda key, spec: {"items": {key: spec}, "deprecations": {}}
        for key, before, after, passes in (
                ("remote status operation_id", "str", "str | None = None", True), ("remote status", "required: operation_id", "required: ", True),
                ("remote status operation_id", "str | None = None", "str", False), ("remote status", "required: ", "required: operation_id", False),
                ("remote status", "required: a, b", "required: b, c", False), ("remote status operation_id", "str", "int | None = None", False),
                ("remote status operation_id", "str = 'a'", "str = 'a' | None = None", False), ("cli tool.py --old", "str", "str | None = None", False)):
            self.assertEqual([] if passes else [key], unannounced(one(key, before), one(key, after)), (before, after))

    def test_a_warning_and_the_old_interface_must_ship_together(self):
        key = "cli tool.py --old"
        original = {"items": {key: "type=int"}, "deprecations": {}}
        notice = {"warning": "Use --new instead.", "test": "test_tool.Tool.test_old_still_runs"}
        warned = {"items": dict(original["items"]), "deprecations": {key: notice}}
        removed = {"items": {}, "deprecations": {}}
        rewritten = {"items": {key: "type=str"}, "deprecations": {}}
        self.assertEqual([], unannounced(original, warned))
        for candidate in (removed, rewritten, dict(removed, deprecations=warned["deprecations"])):
            self.assertEqual([key], unannounced(original, candidate))
            self.assertEqual([], unannounced(warned, candidate))
        self.assertTrue(bad_notices(warned, "No warning here."))
        self.assertTrue(bad_notices(warned, notice["warning"]))  # no compatibility test
        self.assertTrue(bad_notices(dict(removed, deprecations=warned["deprecations"]), notice["warning"]))

    def test_editing_the_list_alongside_the_code_cannot_hide_a_removal(self):
        old = {"items": {"cli tool.py --old": "value"}, "deprecations": {}}
        with mock.patch.object(subprocess, "check_output", side_effect=["v0.103.0", json.dumps(old)]):
            with self.assertRaisesRegex(SystemExit, "cli tool.py --old"):
                check_release()
        with mock.patch.object(subprocess, "check_output", side_effect=["v0.102.0"]):
            check_release()  # the release before the list existed
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn("python3 tests/test_public_surface.py --check-release", workflow)

    def test_the_update_skills_one_notice_and_the_promise(self):
        skill = (SYSTEM / "skills/update/SKILL.md").read_text(encoding="utf-8")
        promise = (ROOT / "docs/updating.md").read_text(encoding="utf-8")
        for words in ("**What changed for you.** After a successful update, say this once with the result.",
                      "what the user is known to rely on", "`System/garrick-changelog.md`", 'asks "what changed for me?"'):
            self.assertIn(words, " ".join(skill.split()))
        self.assertIn("the old form keeps working for at least one full release, and a warning here says what to use instead", promise)
        self.assertIn("`tests/public_surface.json`", promise)
        self.assertNotIn("](../tests/public_surface.json)", promise)


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        notices = json.loads(LIST.read_text(encoding="utf-8"))["deprecations"] if LIST.exists() else {}
        LIST.write_text(json.dumps({"items": inventory(), "deprecations": notices},
                                   indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    elif sys.argv[1:] == ["--check-release"]:
        check_release()
    else:
        unittest.main()
