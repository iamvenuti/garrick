"""checkpoint_shape.py: what a checkpoint item looks like, in the words the tool text and a refusal give (#833).

The table is a copy of scaffold.py's CHECKPOINT_ITEM_FIELDS, CHECKPOINT_NEEDS and CHECKPOINT_DATED, which the core keeps and enforces; a test holds the two
equal. This module only lets the assistant see the shape at prepare, where a second try costs nothing. It reads nothing outside the request.
"""

import datetime
import re

KINDS = {                 # kind: (the fields it takes, the sources it needs: a name, or a tuple of names for one of several)
    "made": (("path", "at"), ("path",)),
    "decided": (("said", "by", "at"), ("said",)),
    "considering": (("text", "said", "at"), (("text", "said"),)),
    "next": (("text", "said", "by", "at"), ("text",)),
    "action": (("text", "said", "date", "at"), ("text",)),
    "deadline": (("date", "said", "at"), ("date",)),
    "incomplete": (("text", "at"), ("text",)),
}
DATED = {"action": "said", "deadline": "said"}        # a kind that carries a date, and the field the date is sourced from
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
TEXT_MAX = 400            # the core's CHECKPOINT_TEXT_MAX: a field is one line of at most this many characters (a test holds the two equal)
ITEM_ID = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,15}\Z")      # the core's ITEM_ID: what an item's id may be (a test holds the two equal)
LIST_MARK = re.compile(r"^(?:[-*+]\s*(?:\[[ xX]\]\s*)?|#{1,6}\s+|>\s*)+")      # the core's _LIST_RE: the marker its one_line takes off the front
EXAMPLE = '{"kind": "decided", "said": "Act six is done", "by": "user"}'
KIND_WORDS = ", ".join(KINDS)

# One line for the tool's description. `said` is the words someone said, `by` who said them, `at` when; `date` is YYYY-MM-DD.
DESCRIPTION = (
    "Each item of a checkpoint is an object {kind, ...}, and kind is one of seven: "
    "made (path of a file that exists; at), decided (said; by, at), considering (text or said; at), "
    "next (text; said, by, at), action (text; said, date as YYYY-MM-DD, at), deadline (date as YYYY-MM-DD; said, at), "
    "incomplete (text; at). The field before the semicolon is the one the kind needs. Every field is one line of text, at most 400 characters, with no HTML comment in it. "
    "A date must be a real day as YYYY-MM-DD, and an item with a date also carries `said`, the words the date was given in. "
    "Example: %s." % EXAMPLE)


def _needs(kind: str) -> str:
    return " and ".join(" or ".join(n) if isinstance(n, tuple) else n for n in KINDS[kind][1])


def _one_line(value) -> str:
    """The core's one_line: the field as one line with no list or heading marker in front."""
    return LIST_MARK.sub("", " ".join(str(value).split())).strip()


def _day(text: str) -> bool:
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def refusal(items) -> str:
    """The sentence for the first item that does not fit, or "" when each item has a kind, only that kind's fields and what it needs.
    It names the kinds and the fields of the kind in question, and nothing of the item's own words."""
    for n, item in enumerate(items, 1):
        kind = str(item.get("kind") or "").strip().lower() if isinstance(item.get("kind"), (str, type(None))) else ""
        if kind not in KINDS:
            return ("Item %d has no kind that Garrick knows. Give each item a `kind`, one of %s. Example: %s."
                    % (n, KIND_WORDS, EXAMPLE))
        takes = KINDS[kind][0]
        given = _one_line(item.get("id") or "")
        if given and not ITEM_ID.fullmatch(given):            # as the core (L3): an id is one a block can carry back, or none
            return "Item %d is a %s item: its id is not an id Garrick gave. Leave `id` out to add a new item." % (n, kind)
        extra = sorted(str(k)[:20] for k in item if k not in takes and k not in ("kind", "id"))
        if extra:
            return "Item %d is a %s item, which takes %s, and it was sent %s." % (n, kind, ", ".join(takes), ", ".join(extra))
        for need in KINDS[kind][1]:
            names = (need,) if isinstance(need, str) else need
            if not any(isinstance(item.get(k), str) and _one_line(item.get(k)) for k in names):   # a list marker alone is nothing (L3)
                return "Item %d is a %s item, which needs %s and takes %s." % (n, kind, _needs(kind), ", ".join(takes))
        for name in takes:                                  # the core's three rules for the words of a field (N6)
            value = item.get(name)
            if value is None:
                continue
            if not isinstance(value, str):
                return "Item %d is a %s item: its %s must be text." % (n, kind, name)
            if "<!--" in value or "-->" in value:
                return "Item %d is a %s item: its %s must hold no HTML comment, which is where an item keeps its id." % (n, kind, name)
            if len(_one_line(value)) > TEXT_MAX:
                return "Item %d is a %s item: its %s is more than %d characters." % (n, kind, name, TEXT_MAX)
        date = str(item.get("date") or "").strip() if isinstance(item.get("date"), (str, type(None))) else "?"
        if kind in DATED and (date or kind == "deadline"):
            if not ISO_DATE.match(date) or not _day(date):
                return "Item %d is a %s item: its date must be a real day as YYYY-MM-DD." % (n, kind)
            said = item.get(DATED[kind])
            if not (isinstance(said, str) and _one_line(said)):
                return "Item %d is a %s item with a date, so it also needs %s, the words the date was given in." % (n, kind, DATED[kind])
    return ""
