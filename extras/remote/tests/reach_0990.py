"""How Garrick 0.99.0 read a connection's reach: its own functions, as tag v0.99.0 has them, for the tests of a carried-over connection and of a
return to that release (#908). Copied from extras/remote/context.py and store.py of that tag; what they call and did not change comes from the modules
under test, handed in as `ctx` and `store`. Never edit the rules here: they are the old ones on purpose.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sys
import time

sys.dont_write_bytecode = True

READER = "reader"


def fixed_zone(grant):
    if grant.get("kind") == READER:
        return ""
    if grant.get("walled_zone"):
        return str(grant["walled_zone"])
    held = [z for z, e in (grant.get("zones") or {}).items() if isinstance(e, dict) and e.get("marker")]
    return str(held[0]) if len(held) == 1 and len(grant.get("zones") or {}) == 1 else ""


def entry_holds(ctx, ws, zone, entry):
    if not isinstance(entry, dict):
        return False
    stored = entry.get("marker")
    if not isinstance(stored, str) or not stored:
        return False
    now = ctx.zone_marker(ws, zone)
    return bool(now) and hmac.compare_digest(stored, now)


def _live(ctx, ws, grant, known):
    out = {}
    for zone, entry in (grant.get("zones") or {}).items():
        if known.get(zone) and isinstance(entry, dict) and (entry.get("read") or entry.get("write")) and entry_holds(ctx, ws, zone, entry):
            out[zone] = entry
    return out


def reach_of(ctx, ws, grant):
    known = {z["zone"]: z["walled"] for z in ctx.zones(ws)}
    classes = frozenset(c for c in grant.get("classes", ()) if c in ("read", "write"))
    if grant.get("kind") == "reader":
        live = _live(ctx, ws, grant, known)
        readable = {z for z, walled in known.items() if not walled} | {z for z, e in live.items() if e.get("read")}
        marks = tuple(sorted((z.casefold(), str(e.get("marker"))) for z, e in live.items() if e.get("read")))
        return {"readable": frozenset(readable | {ctx.KNOWLEDGE, ctx.DOCS}), "writable": frozenset(), "classes": classes & frozenset(("read",)),
                "marks": marks}
    readable = {z for z, walled in known.items() if not walled}
    writable = set(readable)
    live = _live(ctx, ws, grant, known)
    for zone, entry in live.items():
        if entry.get("read"):
            readable.add(zone)
        if entry.get("write"):
            writable.add(zone)
    if len(live) > 1:
        readable = {z for z, walled in known.items() if not walled}
        writable = set(readable)
    readable |= {ctx.KNOWLEDGE, ctx.DOCS}
    marks = tuple(sorted((z.casefold(), str(e.get("marker"))) for z, e in live.items())) if len(live) == 1 else ()
    return {"readable": frozenset(readable), "writable": frozenset(writable), "classes": classes, "marks": marks}


def session_for(ctx, store, ws, gid):
    """The reach 0.99.0 gives a connection, from the store as it is, and whether it would have pinned a zone (which the tests do not write)."""
    grant = dict(store.peek()["grants"][gid], id=gid)
    return dict(reach_of(ctx, ws, grant), grant_id=gid, fixed=fixed_zone(grant))


def reach_id(session):
    text = json.dumps([sorted(session["classes"]), sorted(z.casefold() for z in session["readable"]),
                       sorted(z.casefold() for z in session["writable"]), [list(m) for m in session["marks"]]])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def new_handle(ctx, store, ws, gid):
    body = {"g": gid, "f": reach_id(session_for(ctx, store, ws, gid)), "e": int(time.time()) + 12 * 3600, "n": secrets.token_hex(4)}
    raw = base64.urlsafe_b64encode(json.dumps(body, sort_keys=True).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(store.handle_key(), raw.encode("ascii"), hashlib.sha256).hexdigest()[:32]
    return "h1.%s.%s" % (raw, sig)
