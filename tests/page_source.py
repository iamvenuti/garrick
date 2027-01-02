"""page_action.py's source as the tests read it: the file, and the parts it loads from beside itself (its PARTS).

A part writes what stayed in the main file as `core.<name>`. Both readers here take that `core.` away, so a test that asks what the code
does, and not where it stands, reads one program. A name that a test replaces is another matter: replace() does it where it is read."""
import ast
import re
from pathlib import Path
from unittest import mock

STATUS = Path(__file__).resolve().parent.parent / "extras" / "status"


def parts(status=STATUS):
    """The file names in PARTS, as page_action.py gives them."""
    tree = ast.parse((Path(status) / "page_action.py").read_text(encoding="utf-8"))
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PARTS")


def read(status=STATUS, only=None):
    """The whole source, the main file first, or the one file named by `only`."""
    names = [only] if only else ["page_action.py", *parts(status)]
    return "\n".join(re.sub(r"\bcore\.(?=[A-Za-z_])", "", (Path(status) / n).read_text(encoding="utf-8")) for n in names)


def functions(status=STATUS):
    """{name: its definition}. A name with a thin call in the main file is the function in the part."""
    found = {}
    for name in ["page_action.py", *parts(status)]:
        found.update({n.name: n for n in ast.parse(read(status, only=name)).body if isinstance(n, ast.FunctionDef)})
    return found


def replace(pa, name, *args, **kwargs):
    """mock.patch.object for a name of page_action.py that moved into a part: replaced there, where the part's own code reads it. A name
    that no part has is an error, and never a replacement that reaches nothing."""
    homes = [m for m in pa._PARTS.values() if name in vars(m)]
    if len(homes) != 1:
        raise AttributeError("%d parts of page_action.py have %s" % (len(homes), name))
    return mock.patch.object(homes[0], name, *args, **kwargs)
