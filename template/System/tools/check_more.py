"""The checks of check.py that are not the wall check, and what only they use.

check.py loads this file, from beside itself, the first time one of these
checks runs, and never for the wall check alone (--walls-only, --staged, the
commit hook). It is not run or imported on its own.

`core` is check.py: `core.name` is that name in the copy of check.py that
loaded this file, read when the line runs. It is set before this file runs, and
it is read only. Never `import check` here: that would be a second copy, with
caches and a Finding class of its own.

Standard library only, Python 3.9 or later.
"""

from __future__ import annotations
