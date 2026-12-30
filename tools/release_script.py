#!/usr/bin/env python3
"""Make the install.sh a release publishes: the one inside its garrick.zip, with the release's version and the zip's
SHA-256 filled in (#1065).

    python3 tools/release_script.py 0.115.0 garrick.zip install.sh           write install.sh for that zip
    python3 tools/release_script.py 0.115.0 garrick.zip install.sh --check   say whether that install.sh is the one

It refuses a zip that is not a release's (its VERSION filled in, everything under garrick/), a script where a
placeholder is not there exactly once, and a zip whose size is not the one the script names. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

VERSION_LINE = "  version='{{VERSION}}'\n"
SHA_LINE = "  sha256='{{SHA256}}'\n"
SIZE = re.compile(r"about (\d+) MB")


class Refused(Exception):
    """Why no script was made, in a line."""


def filled(version, zpath):
    """The text of install.sh for the release `version` whose garrick.zip is at `zpath`."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise Refused("%r is no version: give it as 0.115.0, without the v" % version)
    data = Path(zpath).read_bytes()
    try:
        with zipfile.ZipFile(zpath) as z:
            names = z.namelist()
            text = z.read("garrick/install.sh").decode("utf-8")
            stamp = z.read("garrick/VERSION").decode("utf-8")
            z.getinfo("garrick/install.py")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise Refused("%s is not a release's zip: %s" % (zpath, exc)) from None
    if any(not n.startswith("garrick/") or ".." in n.split("/") for n in names):
        raise Refused("%s holds a file outside garrick/" % zpath)
    if not re.search(r"(?m)^commit: *[0-9a-f]{7,40}$", stamp):
        raise Refused("%s was not made with git archive: its VERSION names no commit" % zpath)
    for word, line in (("{{VERSION}}", VERSION_LINE), ("{{SHA256}}", SHA_LINE)):
        if text.count(word) != 1 or text.count(line) != 1:
            raise Refused("install.sh does not hold %s exactly once, on its own line" % word)
    said = SIZE.findall(text)
    if len(said) != 1 or abs(len(data) / 1e6 - int(said[0])) > 2:
        raise Refused("install.sh says about %s MB, and the zip is %.1f MB" % (" and ".join(said) or "no", len(data) / 1e6))
    text = text.replace(VERSION_LINE, "  version='%s'\n" % version).replace(SHA_LINE, "  sha256='%s'\n" % hashlib.sha256(data).hexdigest())
    if "{{" in text or "\r" in text:
        raise Refused("install.sh holds another placeholder or a carriage return")
    r = subprocess.run(["/bin/bash", "-n"], input=text, capture_output=True, text=True)
    if r.returncode != 0:
        raise Refused("bash does not read install.sh: %s" % r.stderr.strip())
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make, or check, the install.sh of a release.")
    ap.add_argument("version")
    ap.add_argument("zip")
    ap.add_argument("script")
    ap.add_argument("--check", action="store_true", help="compare the script with the one this zip needs, and write nothing")
    args = ap.parse_args(argv)
    try:
        text = filled(args.version, args.zip)
        if args.check:
            if Path(args.script).read_bytes() != text.encode("utf-8"):
                raise Refused("%s is not the install.sh of %s %s" % (args.script, args.zip, args.version))
            print("%s is the install.sh of Garrick %s" % (args.script, args.version))
            return 0
        with open(args.script, "x", encoding="utf-8", newline="") as f:      # never over a file, the repository's own least of all
            f.write(text)
    except (Refused, OSError) as exc:
        print("release_script: %s" % exc, file=sys.stderr)
        return 1
    print("wrote %s, for Garrick %s" % (args.script, args.version))
    return 0


if __name__ == "__main__":
    sys.exit(main())
