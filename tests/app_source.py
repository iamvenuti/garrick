"""The app's source as the tests read it: every file of extras/status/app/sources.txt, joined in the list's order.

Garrick.app is one program in many files, one for each concern (sources.txt names them). A test that asserts on what
the app does reads it whole through read(); one that needs a single file names it with read(only=...)."""
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "extras" / "status" / "app"


def names(app=APP):
    """The file names of the app, as make-app.sh compiles them: one a line in sources.txt."""
    return [n.strip() for n in (Path(app) / "sources.txt").read_text(encoding="utf-8").splitlines() if n.strip()]


def read(app=APP, only=None):
    """The whole source, or the one file named by `only`."""
    app = Path(app)
    if only:
        return (app / only).read_text(encoding="utf-8")
    return "\n".join((app / n).read_text(encoding="utf-8") for n in names(app))


def member(source, signature):
    """One member of StatusApp, from its signature to its closing brace (one tab in), for a test that reads a function
    where it used to read the stretch between two markers. The members are in different files now, so no marker ends it."""
    start = source.index(signature)
    return source[start:source.index("\n\t}\n", start) + 4]
