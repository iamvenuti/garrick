#!/usr/bin/env python3
"""The role of this machine: `solo`, `server` or `roaming`.

    python3 System/tools/machine.py            say the role, one line
    python3 System/tools/machine.py --json     the whole record, for a program
    python3 System/tools/machine.py set --role roaming --name laptop --server mini [--workspace PATH]
    python3 System/tools/machine.py set --role roaming --server-limit 48                   hours without a sign of the home server before this laptop warns (26)
    python3 System/tools/machine.py set --role roaming --server-silent-until 2026-12-01    no such warning before that day; `none` ends the silence

A workspace that lives on one machine needs none of this: with no file the role
is `solo`, and nothing changes. A workspace on more than one machine (a server
that holds it and runs the sessions and the jobs, and a laptop that keeps a
copy) says which machine is which in one small file outside the workspace,
`~/.config/garrick/machine.json`:

    {"role": "roaming", "name": "laptop", "server": "mini", "workspace": "/Users/jo/Garrick"}

`peers` may list the names of the other machines that sync with this one, so that a conflict copy a shared library
names after a machine is known (`Plan-laptop.docx`). `workspace` is where the workspace sits on this machine.

`server_limit` and `server_silent_until` are a laptop copy's own, for the warning that the home server left no sign of
life (server_sign.py): the hours it waits, 26 when there is none or it does not read, and the day its silence ends. A
change of role keeps both. Setting either beside the role the file already has, and no name, keeps the rest of the file.

The file is outside the workspace on purpose: the workspace is what a sync tool
copies to the other machine, and the role belongs to the machine. The
zone guard refuses a file-editing tool's write to it, a guard against a mistaken edit and no lock (a shell
command can still change the file); the person runs `set` themselves.

A missing file, one that cannot be read, or a role this file does not know all
mean `solo`. Everything else calls `role()`, which reads HOME when it is called,
so a test points it at a temporary folder. Standard library only.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, Optional

sys.dont_write_bytecode = True

ROLES = ("solo", "server", "roaming")
SOLO = "solo"
FILE = "machine.json"
FIELDS = ("role", "name", "server", "workspace")
LIMIT, LIMIT_MOST = 26, 24 * 366        # hours without a sign of the home server: a day's run, and two hours for a slow one; at most a year


def folder() -> Path:
    """~/.config/garrick, with HOME read now."""
    home = os.environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / ".config" / "garrick"


def path() -> Path:
    return folder() / FILE


ID_FILE = "computer-id"                 # this computer's own name for itself: 32 random hex digits, no person's name, never synced
ID = re.compile(r"[0-9a-f]{32}")


def computer_id(create: bool = False) -> Optional[str]:
    """This computer's random id, "" when it has none and `create` is not asked, None when the file is there and does not
    hold one, or one cannot be made: not knowing which computer this is. An update writes it into the workspace's version
    stamp (`updated_by`), and the app reads both to tell whether another computer ran the last update (#1056)."""
    target = folder() / ID_FILE
    for _ in range(2):
        try:
            found = target.read_text(encoding="ascii").strip()
            return found if ID.fullmatch(found) else None
        except FileNotFoundError:
            if not create:
                return ""
        except (OSError, UnicodeError):
            return None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="ascii") as f:
                f.write(os.urandom(16).hex() + "\n")
        except FileExistsError:
            pass                        # made by another process just now: read it
        except OSError:
            return None
    return None


def read() -> Dict[str, object]:
    """The record: the four fields as text, the role always one of ROLES, and `peers`, a list of names; `server_limit` and
    `server_silent_until` only when the file holds one that reads."""
    out: Dict[str, object] = {"role": SOLO, "name": "", "server": "", "workspace": "", "peers": []}
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    if not isinstance(data, dict):
        return out
    for key in FIELDS[1:]:
        value = data.get(key)
        if isinstance(value, str):
            out[key] = value.strip()
    peers = data.get("peers")
    if isinstance(peers, list):
        out["peers"] = [p.strip() for p in peers if isinstance(p, str) and p.strip()]
    if _limit_ok(data.get("server_limit")):
        out["server_limit"] = data["server_limit"]
    if _day_ok(data.get("server_silent_until")):
        out["server_silent_until"] = data["server_silent_until"]
    role = data.get("role")
    out["role"] = role.strip().lower() if isinstance(role, str) and role.strip().lower() in ROLES else SOLO
    return out


def _limit_ok(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 1 <= value <= LIMIT_MOST


def _day_ok(value) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def server_limit(record: Optional[dict] = None):
    """The hours a laptop copy waits for a sign of the home server: the file's, else LIMIT."""
    return (read() if record is None else record).get("server_limit", LIMIT)


def server_silent_until(record: Optional[dict] = None) -> str:
    """The day the silence ends, YYYY-MM-DD, or "" for none."""
    return str((read() if record is None else record).get("server_silent_until", ""))


def role() -> str:
    return read()["role"]


def name() -> str:
    return read()["name"]


def is_roaming() -> bool:
    return role() == "roaming"


def is_server() -> bool:
    return role() == "server"


def known_names() -> set:
    """The machine names the file knows: this machine's, its server's and its peers', lower case."""
    rec = read()
    return {n.casefold() for n in [rec["name"], rec["server"]] + list(rec["peers"]) if n}


def write(role_: str, name_: str = "", server_: str = "", workspace_: str = "", peers_=(), watch_: Optional[dict] = None) -> Path:
    """The file, whole. `watch_` is the new `server_limit` and `server_silent_until`, each left out when None; without it the file's
    own stay, so a change of role never loses them."""
    if role_ not in ROLES:
        raise ValueError("The role is solo, server or roaming.")
    watch = read() if watch_ is None else watch_
    record = {"role": role_}
    for key, value in (("name", name_), ("server", server_), ("workspace", workspace_)):
        if value:
            record[key] = value
    if peers_:
        record["peers"] = list(peers_)
    record.update({k: watch[k] for k in ("server_limit", "server_silent_until") if watch.get(k)})
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(target))
    return target


def check_watch(limit=None, until: Optional[str] = None) -> None:
    """Raises ValueError, in words, for a limit or a day that cannot be kept."""
    if limit is not None and not _limit_ok(limit):
        raise ValueError("The limit is a number of hours from 1 to %d." % LIMIT_MOST)
    if until is not None and until != "none" and not _day_ok(until):
        raise ValueError('"%s" is not a day (YYYY-MM-DD), or none.' % until)


def set_watch(limit=None, until: Optional[str] = None) -> Path:
    """Set the limit, the day of silence, or both, and keep the rest of the file. "none" ends the silence. Raises ValueError."""
    check_watch(limit, until)
    check_file()
    rec = read()
    watch = {"server_limit": rec.get("server_limit") if limit is None else limit,
             "server_silent_until": rec.get("server_silent_until") if until is None else "" if until == "none" else until}
    return write(rec["role"], rec["name"], rec["server"], rec["workspace"], rec["peers"], watch)


def check_file() -> None:
    """Raises ValueError when the file is there and cannot be read: a setting is never written over it."""
    if path().exists():
        try:
            whole = isinstance(json.loads(path().read_text(encoding="utf-8")), dict)
        except (OSError, ValueError):
            whole = False
        if not whole:                   # it may hold this computer's role
            raise ValueError("%s cannot be read, so nothing was changed. Set the role again first." % path())


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Say or set this machine's role.")
    sub = parser.add_subparsers(dest="command")
    parser.add_argument("--json", action="store_true", help="the whole record, for a program")
    setter = sub.add_parser("set", help="write ~/.config/garrick/machine.json")
    setter.add_argument("--role", required=True, choices=ROLES)
    setter.add_argument("--name", default="", help="this machine's name, such as laptop")
    setter.add_argument("--server", default="", help="the server's name, such as mini")
    setter.add_argument("--peer", action="append", default=[], help="another machine that syncs with this one (repeat for more)")
    setter.add_argument("--workspace", default="", help="the workspace's absolute path on this machine")
    setter.add_argument("--server-limit", type=float, metavar="HOURS",
                        help="on a laptop copy: the hours without a sign of the home server before it warns (%d)" % LIMIT)
    setter.add_argument("--server-silent-until", metavar="YYYY-MM-DD",
                        help="on a laptop copy: no such warning before this day, for a planned stop; none ends the silence")
    args = parser.parse_args(argv)
    if args.command == "set":
        if args.server_limit is not None or args.server_silent_until is not None:
            limit = args.server_limit
            if limit is not None and limit.is_integer():
                limit = int(limit)
            try:
                check_watch(limit, args.server_silent_until)        # before anything is written
                named = args.name or args.server or args.peer or args.workspace
                if not named:
                    check_file()
                if named or args.role != read()["role"]:
                    write(args.role, args.name.strip(), args.server.strip(), args.workspace.strip(), [p.strip() for p in args.peer if p.strip()])
                target = set_watch(limit, args.server_silent_until)
            except ValueError as exc:
                print("machine: %s" % exc, file=sys.stderr)
                return 1
            rec = read()
            until = server_silent_until(rec)
            print("Wrote %s. This laptop warns after %g hours without a sign of the home server%s.%s"
                  % (target, server_limit(rec), ", and not before %s" % until if until else "",
                     "" if rec["role"] == "roaming" else " It counts on a laptop copy only, and this computer's role is %s." % rec["role"]))
            return 0
        target = write(args.role, args.name.strip(), args.server.strip(), args.workspace.strip(),
                       [p.strip() for p in args.peer if p.strip()])
        print("Wrote the role %s to %s." % (args.role, target))
        return 0
    rec = read()
    if args.json:
        print(json.dumps(rec))
    else:
        print(rec["role"] + (" (%s)" % rec["name"] if rec["name"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
