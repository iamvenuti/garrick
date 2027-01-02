#!/usr/bin/env python3
"""turn_guard.py: Garrick's read guard, on "enforce", for a session that Garrick drives (#1018).

    turn_guard.py HOOKS MARKER [JOBS]       one hook event of Claude Code on standard input, or the holder's own question about a list of files

HOOKS is the folder of Garrick's own `read_guard.py` and `zone_guard.py`. The guard there is not changed and not copied: this asks the same function
the same question, whatever `read-guard` in the workspace's settings says, and with its "ask about another zone" taken as a no. It also turns the way it
fails around. The guard lets a call through when it breaks, so that it never stops the owner's own work. Here nobody is at the screen, so what
cannot be judged does not run: any error, and no answer within LATE seconds, is a refusal (exit 2, which is what Claude Code stops a call for).

**A list of files** (`FILES`) is what a search of a whole folder would read (turn_look). The guard is asked about each, as for a read of that one file, and the
answer is the places in the list of those it lets through. A file that it would only ask about is left out.

MARKER is a file this writes at the start of a session: the holder knows by it that the start's settings, with this hook in them, were taken. JOBS is
the jobs folder when it is not in its usual place.

Standard library only: it runs on the Python macOS ships.
"""

import json
import os
import signal
import sys

sys.dont_write_bytecode = True

LATE = 6
FILES, LATE_FILES = "GarrickFiles", 25                              # the holder's own event, and the seconds it may take for a whole list
STOPPED = "Garrick could not check this call against the walls, so it did not run."


def stop(*_):
    sys.stderr.write(STOPPED + "\n")
    sys.stderr.flush()
    os._exit(2)


def let_through(guard, lib, root, event) -> list:
    """The places in the list of the files that the guard lets this session read, each asked about as `Read` is."""
    folder = str(lib.read_guard_dir())
    scope, ctx = guard.session_scope(lib, root, event, folder), lib.load_context(root)
    if scope is None or scope["kind"] != "zone":
        raise ValueError("no zone to judge by")
    return [n for n, path in enumerate(event["files"])
            if all(not guard.inside(folder, p) and guard.judge(lib, root, ctx, scope, p, s)[0] == guard.ALLOW for p, s in guard.both(os.path.join(event["cwd"], path), False))]


def main(hooks, marker, jobs="") -> int:
    signal.signal(signal.SIGALRM, stop)
    signal.alarm(LATE)
    try:
        event = json.load(sys.stdin)
        stage = event["hook_event_name"]
        if stage == FILES:
            signal.alarm(LATE_FILES)
        os.environ.pop("GARRICK_HEADLESS", None)                    # a scheduled job is never refused: this is not one
        if jobs:
            os.environ["GARRICK_JOBS_DIR"] = jobs
        sys.path.insert(0, hooks)
        import read_guard
        root, lib = read_guard.open_workspace(event)
        if root is None:
            return stop()
        lib.read_guard_mode = lambda _root: "enforce"
        lib.read_guard_cross = lambda _root: "deny"
        if stage == FILES:
            print(json.dumps(let_through(read_guard, lib, root, event)))
            signal.alarm(0)
            return 0
        reply = read_guard.handle(event)
        if stage == "SessionStart":
            if event.get("session_id"):
                fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                os.write(fd, str(event["session_id"]).encode("utf-8"))
                os.close(fd)
            return 0
        if reply:
            print(json.dumps(reply, ensure_ascii=False))
    except BaseException:
        return stop()
    signal.alarm(0)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]) if len(sys.argv) in (3, 4) else stop())
