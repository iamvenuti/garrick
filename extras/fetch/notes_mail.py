#!/usr/bin/env python3
"""notes_mail.py: the notes you mail to yourself, saved as notes. An optional extra; it calls no assistant.

    python3 notes_mail.py --config ~/.config/garrick/notes-mail.json --workspace ~/Garrick

It reads one mailbox and writes into the workspace's own `Inbox/`. A note there counts as the owner's own words, so the
mail must prove who sent it:

- **Proved:** saved in the form the intake skill reads (*A note to yourself*) and entered in the notes ledger.
- **From one of the owner's addresses, not proved:** saved as an ordinary Markdown file that says why. Anybody can send
  such a mail, so its text is cut at `MOST_TEXT` characters, and no more than `MOST_FILES` of these files wait in the
  Inbox at once: the next ones stay in the mailbox until there is room. No limit holds a proved note back.
- **From anybody else:** nothing is saved.

**The proof** (`why_not`). The mail has exactly one From address, one of `owners`, and exactly one To address, this mailbox's. It
is not an automatic answer, a list's mail, a mail sent on, or one that holds somebody else's words. And one of these:

1. The server's own label says it was sent from this mailbox: Gmail's `\\Sent`, read in the server's answer and never in
   the mail.
2. The server's own `Authentication-Results` says that DMARC, SPF and DKIM all passed: DMARC and DKIM for the From
   domain, SPF for the From address itself. SPF for the whole address is what stops a mail of the owner's that somebody
   else sends again.

A sender can write any header, the one in point 2 included. What a sender cannot do is write above the `Received` line
that the receiving server puts on top of the mail. So a header counts by its place (`server_results`): above every
`Received` line; or, for Gmail, which writes its result just below its own `Received` line, only when Gmail's copy of
the same result stands above that line and says the same. A server that writes its result anywhere else gives no proof.
DMARC speaks for a domain: whoever can send as any address of the owner's domain can pass it.

**Keep the notes mailbox for delivered mail.** The place of a header says who wrote it only when this server took the mail
in. A mail put into the mailbox whole, by an import, a migration or a copy from another account, brings its sender's own
lines at the top, forged ones included, and nothing here can tell it from a delivered one.

The config is the mail fetcher's (imap_fetch.py, whose connection, login and Keychain code this uses), without `inbox`
and `reading`, and with:

    {
      "server": "imap.gmail.com",
      "user": "owner@birch.example",
      "mailbox": "Garrick/Notes",
      "owners": ["owner@birch.example", "owner@work.example"]
    }

`owners`: the addresses a note may come from. Optional: `to`, the addresses a note is sent to (default: `user`, with or
without a plus tag), and `authserv_id`, the name the server gives itself at the start of its `Authentication-Results`.
Gmail's is known. Any other server needs it, or nothing could ever be proved, and the fetcher says so and stops.

Every message is read once; the list is kept beside the config, as <config name>.state.json. No mail is ever deleted.
It prints counts only, then `ITEMS <n>`. Exit 0: the server answered. Exit 1: it did not, or a mail could not be saved
and is tried again next time. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import email
import email.message
import email.policy
import hashlib
import html
import imaplib
import importlib.util
import json
import os
import re
import socket
import ssl
import sys
import unicodedata
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from typing import Callable, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
GMAIL_SERVERS = ("imap.gmail.com", "imap.googlemail.com")
GMAIL_ID = "mx.google.com"
OWN_KEYS = ("owners", "to", "authserv_id")
NOT_HERE = ("inbox", "reading")             # the mail fetcher's keys that mean nothing for a note
MOST_TEXT = 50_000                          # characters of text in a file whose sender is not proved
MOST_LINE = 200                             # characters of its subject and of each name in its frontmatter
MOST_NAMES = 20                             # attachments it names
MOST_FILES = 20                             # such files waiting in the Inbox at once
TIMEOUT = 60                                # seconds the server may stay silent
ADDR = r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"

NO_PROOF = "nothing the mail server wrote proves who sent it"
UNCLEAR = "its headers are not clear about who sent what"
ELSEWHERE = "it was not addressed to the notes mailbox"
SENT_ON = "it was sent on, or came from a list or an automatic answer"
OTHER_WORDS = "it holds somebody else's words, or an earlier mail"
NO_TEXT = "it has no text that can be read"


class NotesError(Exception):
    """A failure in one line. It never holds an address, a subject or a password."""


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- the server's answer


def fetch_answers(data) -> List[dict]:
    """A FETCH answer as imaplib gives it, one dict for each message: item name -> its token. A token is ("atom", text),
    ("quoted", text), ("literal", bytes) or a list. The names are read outside the literals, so no mail and no label can
    pass for one."""
    tokens: list = []
    for part in data or []:
        text, literal = part if isinstance(part, tuple) else (part, None)
        if text is None:
            continue
        if literal is not None:
            text = re.sub(rb"\{\d+\}\s*\Z", b"", text)
        at = 0
        for m in re.finditer(rb'\s*(?:([()])|"((?:[^"\\]|\\.)*)"|([^\s()"]+))\s*', text):
            if m.start() != at:
                raise ValueError("an answer that cannot be read")
            at = m.end()
            if m.group(1):
                tokens.append(m.group(1).decode())
            elif m.group(2) is not None:
                tokens.append(("quoted", re.sub(rb"\\(.)", rb"\1", m.group(2)).decode("latin-1")))
            else:
                tokens.append(("atom", m.group(3).decode("latin-1")))
        if at != len(text):
            raise ValueError("an answer that cannot be read")
        if literal is not None:
            tokens.append(("literal", bytes(literal)))
    top: list = []
    stack = [top]
    for token in tokens:
        if token == "(":
            stack[-1].append([])
            stack.append(stack[-1][-1])
        elif token == ")":
            if len(stack) == 1:
                raise ValueError("an answer that cannot be read")
            stack.pop()
        else:
            stack[-1].append(token)
    if len(stack) != 1:
        raise ValueError("an answer that cannot be read")
    out = []
    for item in top:
        if isinstance(item, list):
            names = item[0::2]
            if len(item) % 2 or any(not isinstance(n, tuple) or n[0] != "atom" for n in names):
                raise ValueError("an answer that cannot be read")
            out.append({n[1].upper(): v for n, v in zip(names, item[1::2])})
    return out


def answer_for(data, uid: str) -> Optional[dict]:
    """The one answer about `uid` that holds the mail. A server may send news of another message in between."""
    found = [a for a in fetch_answers(data) if a.get("UID") == ("atom", uid) and "BODY[]" in a]
    return found[0] if len(found) == 1 and found[0]["BODY[]"][0] in ("literal", "quoted") else None


def sent_label(labels) -> bool:
    """Whether Gmail's own label for sent mail is there, as Google documents it: the bare word `\\Sent`. A label in quotes
    or sent as a literal is one that somebody named."""
    return isinstance(labels, list) and ("atom", "\\Sent") in labels


# --------------------------------------------------------------------------- the headers, as they came


def raw_headers(raw: bytes) -> Optional[List[Tuple[str, str]]]:
    """The mail's headers in order, (lower-case name, unfolded value). None when any line is not a plain header line: two
    readers could then see two different mails."""
    head = raw.partition(b"\r\n\r\n")[0]
    if b"\0" in head or re.search(rb"\r(?!\n)|(?<!\r)\n", head):
        return None
    out: List[Tuple[str, str]] = []
    for line in head.decode("latin-1").split("\r\n"):
        if line[:1] in (" ", "\t"):
            if not out:
                return None
            out[-1] = (out[-1][0], out[-1][1] + " " + line.strip(" \t"))
            continue
        m = re.match(r"([!-9;-~]+):(.*)\Z", line, re.S)
        if not m:
            return None
        out.append((m.group(1).lower(), m.group(2).strip(" \t")))
    return out


def values(headers, name: str) -> List[str]:
    return [v for n, v in headers if n == name]


def one_address(value: str) -> str:
    """The one plain address in a header's value, in lower case. Nothing for a group, a list, a comment, a quoted local
    part or anything else that leaves a choice."""
    m = re.fullmatch(r'(?:(?:"(?:[^"\\]|\\.)*"|[^"\\<>@,;:()]*)\s*<(%s)>|(%s))' % (ADDR, ADDR), value)
    return (m.group(1) or m.group(2)).lower() if m else ""


def from_address(headers) -> str:
    found = values(headers, "from")
    return one_address(found[0]) if len(found) == 1 else ""


def without_comments(value: str) -> Optional[str]:
    """`value` with each (comment) as a space. None when it is not plain: a backslash, a character outside printable
    ASCII, or brackets that do not pair, each a way to make a reader see a comment end where it does not."""
    if "\\" in value or re.search(r"[^\t -~]", value):
        return None
    out, depth = [], 0
    for ch in value:
        if ch == "(":
            depth += 1
            out.append(" ")
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return None
        elif not depth:
            out.append(ch)
    return "".join(out) if depth == 0 else None


def results(value: str, server: str) -> Optional[List[Tuple[str, str, dict]]]:
    """An Authentication-Results value as [(method, result, {property: value})]. None unless it starts with exactly
    `server` and every word of it is in the header's grammar."""
    text = without_comments(value)
    if text is None:
        return None
    parts: List[list] = [[]]
    at = 0
    for m in re.finditer(r'\s*(?:(;)|(=)|"([A-Za-z0-9+/=]*)"|([^\s;="]+))\s*', text):
        if m.start() != at:
            return None
        at = m.end()
        if m.group(1):
            parts.append([])
        elif m.group(2):
            parts[-1].append(("=", ""))
        else:
            parts[-1].append(("word", m.group(3) if m.group(3) is not None else m.group(4)))
    if at != len(text) or parts[0] != [("word", server)]:
        return None
    out = []
    for n, part in enumerate(parts[1:], 1):
        if not part and n == len(parts) - 1:
            break                                   # a semicolon at the end
        if not part or len(part) % 3 or any([k for k, _ in part[i:i + 3]] != ["word", "=", "word"] for i in range(0, len(part), 3)):
            return None
        pairs = [(part[i][1].lower(), part[i + 2][1]) for i in range(0, len(part), 3)]
        props = dict(pairs[1:])
        if len(props) != len(pairs) - 1:
            return None                             # one property said twice
        out.append((pairs[0][0], pairs[0][1].lower(), props))
    return out


def only(props: dict, *names: str) -> bool:
    """Whether a result has these properties and no other, and only the first holds an address. The address is the
    sender's to choose: printed as it came, `x header.d=<a domain> z=y@acme.example` would add properties of its own, and
    the end of it, with its @, would stand in one of them."""
    return set(props) <= set(names) and not any("@" in v for n, v in props.items() if n != names[0])


def dkim_for(props: dict, domain: str) -> bool:
    """Whether a DKIM result is about exactly this domain, in each property that names one."""
    said = [n for n in ("header.i", "header.d") if n in props]
    identity = props.get("header.i", "@" + domain).lower()
    return (bool(said) and only(props, "header.i", "header.d", "header.s", "header.a", "header.b")
            and (identity == "@" + domain or one_address(identity).endswith("@" + domain))
            and props.get("header.d", domain).lower() == domain)


def all_pass(value: str, server: str, address: str) -> bool:
    """Whether this result says that DMARC, SPF and DKIM passed for `address`. Two DMARC or two SPF results are no result:
    a sender chooses the text of some properties."""
    found = results(value, server)
    if found is None:
        return False
    domain = address.rpartition("@")[2]
    dmarc = [f for f in found if f[0] == "dmarc"]
    spf = [f for f in found if f[0] == "spf"]
    return (len(dmarc) == 1 and dmarc[0][1] == "pass" and dmarc[0][2].get("header.from", "").lower() == domain
            and len(spf) == 1 and spf[0][1] == "pass" and spf[0][2].get("smtp.mailfrom", "").lower() == address
            and only(spf[0][2], "smtp.mailfrom", "smtp.helo")
            and any(m == "dkim" and r == "pass" and dkim_for(p, domain) for m, r, p in found))


def server_results(headers, server: str) -> List[str]:
    """The result values that the receiving server itself wrote, all of which must pass; none when that cannot be told.
    See the top of this file for why the place decides."""
    own = [i for i, (n, _) in enumerate(headers) if n == "authentication-results"]
    received = [i for i, (n, _) in enumerate(headers) if n == "received"]
    named = [i for i in own if server.lower() in (without_comments(headers[i][1]) or headers[i][1]).split(";")[0].lower()]
    if len(named) != 1 or not received:             # a second one with the server's name came with the mail
        return []
    at = named[0]
    if server != GMAIL_ID:
        return [headers[at][1]] if at < received[0] and own[0] == at else []
    border = None
    for i in received:                              # Google's own hops, `by <number> with SMTP id`, then its border server
        text = " ".join((without_comments(headers[i][1]) or "").split())
        if re.match(r"by [0-9A-Fa-f.:]+ with SMTP id \S", text):
            continue
        if re.match(r"from \S+ by mx\.google\.com with E?SMTPS? id \S", text):
            border = i
        break
    if border is None or own[0] != at:
        return []
    between = [n for n, _ in headers[border + 1:at]]
    copies = [v for n, v in headers[:border] if n == "arc-authentication-results"]
    copy = re.fullmatch(r"i=\d+\s*;(.*)", copies[0], re.S) if len(copies) == 1 else None
    if at < border or between not in ([], ["received-spf"]) or not copy:
        return []
    return [copy.group(1), headers[at][1]]


# --------------------------------------------------------------------------- is it the owner's own note

ONCE = ("from", "sender", "to", "cc", "subject", "date", "message-id", "mime-version", "content-type", "content-transfer-encoding")
FORWARD_SUBJECT = re.compile(r"\s*(?:fwd?|fw|wg|tr|rv|rif|i|enc|vs|vb)\s*:", re.I)
DASHED = re.compile(r"\s*-{4,}\s*[^\W_].*?-{2,}\s*\Z")            # ---------- Forwarded message ---------
HEADER_LINE = re.compile(r"[\s*_]*([^\W\d_][^:\n]{0,20}?)[\s*_]*:[\s*_]*\S")


def sent_on(headers, msg) -> bool:
    """A redirected mail, a list's, or one that a machine wrote in the owner's name: an absence notice or an answer to an
    invitation repeats what an outsider wrote."""
    if any(n.startswith(("resent-", "list-", "x-autore")) or n == "precedence" for n, _ in headers):
        return True
    if any(v.lower() != "no" for v in values(headers, "auto-submitted")):
        return True
    return any(p.get_content_type() in ("text/calendar", "multipart/report") or p.get_content_maintype() == "message"
               for p in msg.walk())


def other_words(subject: str, text: str, msg) -> bool:
    """Whether the mail looks as if it holds more than the owner's own words: a forward, or a quoted mail."""
    if FORWARD_SUBJECT.match(subject):
        return True
    keys: set = set()
    address = False
    for line in text.split("\n"):
        if line.lstrip().startswith(">") or DASHED.match(line):
            return True
        m = HEADER_LINE.match(line)
        keys, address = (keys | {m.group(1).lower()}, address or "@" in line) if m else (set(), False)
        if len(keys) >= (3 if address else 4):
            return True
    return any(re.search(r"<blockquote|gmail_quote", p.get_content(), re.I) for p in msg.walk()
               if p.get_content_type() == "text/html" and not p.is_attachment())


def to_here(headers, cfg: dict) -> bool:
    """Whether the one To address is this mailbox's. Cc does not count: a sender can add one to an old mail, and its
    signature still holds."""
    found = values(headers, "to")
    address = one_address(found[0]) if len(found) == 1 else ""
    local, _, domain = address.rpartition("@")
    return bool(address) and (address in cfg["to"] or (not cfg["to"] and local.partition("+")[0] + "@" + domain == cfg["user"].lower()))


def why_not(headers, msg, subject: str, text: str, labels, cfg: dict) -> str:
    """Why this mail is not taken as the owner's note; nothing when it is. Every doubt is a reason."""
    if headers is None or any(len(values(headers, n)) > 1 for n in ONCE):
        return UNCLEAR
    address = from_address(headers)
    if address not in cfg["owners"]:
        return UNCLEAR
    if values(headers, "sender") and from_address([("from", values(headers, "sender")[0])]) != address:
        return UNCLEAR
    if not to_here(headers, cfg):
        return ELSEWHERE
    if sent_on(headers, msg):
        return SENT_ON
    if other_words(subject, text, msg):
        return OTHER_WORDS
    if not text:
        return NO_TEXT
    if sent_label(labels):
        return ""
    wrote = server_results(headers, cfg["authserv_id"]) if cfg["authserv_id"] else []
    return "" if wrote and all(all_pass(v, cfg["authserv_id"], address) for v in wrote) else NO_PROOF


def claims_owner(raw: bytes, owners) -> bool:
    """Whether any From address is an owner's: what decides that an unproved mail is kept as a file at all."""
    try:
        found = email.message_from_bytes(raw).get_all("From") or []
        return any(a.strip().lower() in owners for _, a in getaddresses([str(v) for v in found]))
    except Exception:                               # a stranger's broken mail must not fail every run
        return False


# --------------------------------------------------------------------------- the file


def one_line(value) -> str:
    """Text from a mail for one line of frontmatter: no line break of any kind, no control or invisible character, and
    nothing that ends a quoted value."""
    text = "".join(" " if unicodedata.category(c)[0] in "CZ" else c for c in str(value or ""))
    return " ".join(text.replace('"', "'").replace("\\", "/").split())


def text_of(msg) -> str:
    """The words of the mail: its plain part, else its HTML part without the tags. Nothing when neither can be read."""
    for kind in ("plain", "html"):
        try:
            part = msg.get_body(preferencelist=(kind,))
            text = part.get_content() if part is not None else ""
        except (LookupError, ValueError, AttributeError, TypeError):
            continue
        if kind == "html":
            text = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>|<!--.*?-->", "", text)
            text = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h\d|tr)\s*>", "\n", re.sub(r"\s*\n\s*", " ", text))
            text = html.unescape(re.sub(r"<[^>]+>", "", text))
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "").strip()
        if text:
            return text
    return ""


def date_of(msg, internal) -> Optional[datetime.datetime]:
    """When it was sent, else when the server says it arrived."""
    try:
        return parsedate_to_datetime(str(msg["Date"]))
    except (TypeError, ValueError, IndexError, OverflowError):
        pass
    try:
        return datetime.datetime.strptime(internal[1].strip(), "%d-%b-%Y %H:%M:%S %z")
    except (TypeError, ValueError, IndexError, AttributeError):
        return None


def file_text(msg, subject: str, text: str, when, reason: str) -> str:
    """The whole file. A note carries the two lines that intake asks for. Any other file carries neither, and each line
    of its text is quoted, so that no line of the mail reads as a key; what is too long is cut, and the file says so."""
    def quoted(value) -> str:
        return '"%s"' % (one_line(value)[:MOST_LINE] if reason else one_line(value))
    names = [one_line(p.get_filename()) or "unnamed" for p in msg.iter_attachments()] if msg.is_multipart() else []
    head = ["via: mail", "sender: not proved"] if reason else ["kind: note", "via: mail", "from-owner: true"]
    if subject:
        head.append("%s: %s" % ("subject" if reason else "destination", quoted(subject)))
    if when:
        head.append("date: %s" % quoted(when.isoformat()))
    if msg["Message-ID"]:
        head.append("message-id: %s" % quoted(msg["Message-ID"]))
    if reason:
        names = names[:MOST_NAMES]
    if names:
        head.append("attachments: [%s]" % ", ".join(quoted((n[:MOST_LINE - 20] if reason else n) + " (left in the mail)") for n in names))
    if reason:
        cut = len(text) > MOST_TEXT
        text = "\n".join(["This mail names one of your addresses as its sender. It is not taken as your own note: %s." % reason, ""]
                         + ["> " + line for line in re.split(r"[\n\v\f\x1c-\x1e\x85\u2028\u2029]", text[:MOST_TEXT])]
                         + ["", "The rest of the text is cut here. The whole mail is in the mailbox."] * cut)
    return "---\n%s\n---\n%s\n" % ("\n".join(head), text)


# --------------------------------------------------------------------------- saving, once


class Saver:
    """Writes each file once, whatever moment a run stops at. The file is whole under a hidden name first; the state then
    names it (`pending`); then it takes its own name and goes into the ledger. A run that starts with something pending
    finishes that: a hidden file gone means it was placed, and if intake has filed it since, it is not written again."""

    def __init__(self, fetcher, intake, root: Path, state_path: Path, mailbox: str):
        self.m, self.intake, self.root, self.inbox, self.path = fetcher, intake, root, root / "Inbox", state_path
        self.state = fetcher.load_state(state_path)
        box = self.state.get(mailbox)
        self.box = self.state[mailbox] = box if isinstance(box, dict) else {}
        for key in ("uids", "digests", "message_ids", "unproved", "waiting"):
            if not isinstance(self.box.get(key), list):
                self.box[key] = []

    def keep(self) -> None:
        self.m.save_state(self.path, self.state)

    def renumbered(self, validity: str) -> None:
        if self.box.get("uidvalidity") != validity:
            self.box["uidvalidity"], self.box["uids"], self.box["waiting"] = validity, [], []   # the digests still know each mail

    def room(self) -> bool:
        """Whether one more file without proof may be put in the Inbox."""
        self.box["unproved"] = [n for n in self.box["unproved"] if (self.inbox / n).is_file()]
        return len(self.box["unproved"]) < MOST_FILES

    def save(self, digest: str, base: str, text: str, message_id: str) -> None:
        """`message_id` is given for a proved note only: an unproved mail may name any."""
        data = text.encode("utf-8", "replace")
        part = ".notes-mail-%s.part" % digest[:12]
        with open(str(self.inbox / part), "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        self.box["pending"] = {"part": part, "name": base + ".md", "sha256": hashlib.sha256(data).hexdigest(),
                               "digest": digest, "note": bool(message_id), "message_id": message_id}
        self.keep()
        self.settle()

    def settle(self) -> None:
        p = self.box.get("pending")
        if not p:
            return
        part, path = self.inbox / p["part"], self.inbox / p["name"]
        if part.exists():
            n = 1
            while os.path.lexists(str(path)):       # another file at this name: this one takes the next
                n += 1
                path = self.inbox / ("%s-%d.md" % (p["name"][:-3], n))
            if path.name != p["name"]:
                p["name"] = path.name
                self.keep()
            os.rename(str(part), str(path))
        if p["note"] and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == p["sha256"]:
            self.intake.record_note(self.root, path, p["message_id"])
        self.box["digests"].append(p["digest"])
        if p["note"]:
            self.box["message_ids"].append(p["message_id"])
        else:
            self.box["unproved"].append(p["name"])
        self.box["pending"] = None
        self.keep()


def take(saver: Saver, raw: bytes, answer: dict, cfg: dict) -> str:
    """One mail: `saved`, `unproved`, `refused`, `again` for one already saved, or `waits` for one there is no room for."""
    digest = hashlib.sha256(raw).hexdigest()
    if digest in saver.box["digests"]:
        return "again"
    if not claims_owner(raw, cfg["owners"]):
        return "refused"
    try:
        what, base, text, message_id = read_mail(raw, answer, cfg)
    except Exception:                               # a mail that Python cannot take apart is kept as a file that says so
        what, base, message_id = "unproved", "undated-mail", ""
        text = file_text(email.message.EmailMessage(), "", "(%s.)" % NO_TEXT.capitalize(), None, UNCLEAR)
    if message_id and message_id in saver.box["message_ids"]:
        return "again"                              # the same note, delivered twice
    if what == "unproved" and not saver.room():
        return "waits"
    saver.save(digest, "%s-%s" % (base, digest[:12]), text, message_id)
    return what


def read_mail(raw: bytes, answer: dict, cfg: dict) -> Tuple[str, str, str, str]:
    """(`saved` or `unproved`, the start of the file's name, the file's text, the note's id when it is proved)."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    full, text = one_line(msg["Subject"]), text_of(msg)
    subject = full
    if not text:
        subject, text = "", full                    # a note that is all in its subject
    reason = why_not(raw_headers(raw), msg, full, text, answer.get("X-GM-LABELS"), cfg)
    if not reason:
        subject = re.sub(r"(?i)^(?:re\s*:\s*)+", "", subject)
    when = date_of(msg, answer.get("INTERNALDATE"))
    words = "-".join(re.findall(r"[a-z0-9]+", text.lower())[:6])[:48].strip("-")
    base = "-".join(x for x in (when.strftime("%Y-%m-%d-%H%M") if when else "undated", "mail", words) if x)
    return ("unproved" if reason else "saved", base, file_text(msg, subject, text or "(%s.)" % NO_TEXT.capitalize(), when, reason),
            "" if reason else one_line(msg["Message-ID"]) or hashlib.sha256(raw).hexdigest())


# --------------------------------------------------------------------------- the run


def load_config(path: Path, fetcher) -> dict:
    try:
        raw = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise NotesError("The config file could not be read as JSON.")
    if not isinstance(raw, dict):
        raise NotesError("The config file must hold one JSON object.")
    if fetcher.SECRET_KEYS & {k.lower() for k in raw}:
        raise NotesError("The config file has a password in it. Take it out: it lives in the macOS Keychain only.")
    known = (set(fetcher.KNOWN) | set(OWN_KEYS)) - set(NOT_HERE)
    unknown = sorted(set(raw) - known)
    if unknown:
        raise NotesError("The config file has %d key(s) this fetcher does not know. It knows: %s." % (len(unknown), ", ".join(sorted(known))))
    for key in ("server", "user", "mailbox"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise NotesError("The config file is missing %s." % key)
    cfg = dict(fetcher.DEFAULTS, to=[], authserv_id="", **{k: v for k, v in raw.items() if k not in ("to", "authserv_id")})
    for key in ("owners", "to"):
        got = raw.get(key, [])
        if not isinstance(got, list) or any(not isinstance(a, str) or not re.fullmatch(ADDR, a) for a in got) or (key == "owners" and not got):
            raise NotesError("`%s` in the config file must be a list of plain mail addresses." % key)
        cfg[key] = {a.lower() for a in got}
    gmail = cfg["server"].strip().lower() in GMAIL_SERVERS
    name = raw.get("authserv_id", GMAIL_ID if gmail else "")
    if not isinstance(name, str) or (name and not re.fullmatch(r"[A-Za-z0-9._-]+", name)) or (name == GMAIL_ID) != gmail:
        raise NotesError("`authserv_id` in the config file must be the name this mail server gives itself. For Gmail, leave it out.")
    cfg["authserv_id"] = name
    if cfg["starttls"] and "port" not in raw:
        cfg["port"] = fetcher.STARTTLS_PORT
    if cfg["cafile"]:
        cfg["cafile"] = Path(str(cfg["cafile"])).expanduser()
    cfg["state"] = Path(str(cfg.get("state") or Path(path).expanduser().with_suffix(".state.json"))).expanduser()
    return cfg


def workspace(path: Path) -> Path:
    root = Path(path).expanduser().resolve()
    if not (root / "System" / "rules.md").is_file():
        raise NotesError("--workspace does not name a Garrick workspace.")
    inbox = root / "Inbox"
    try:
        inbox.mkdir(exist_ok=True)
    except OSError:
        raise NotesError("The workspace's Inbox could not be made.")
    if inbox.resolve() != inbox:
        raise NotesError("The workspace's Inbox is a link to another folder. Notes are saved only inside the workspace.")
    return root


def open_mailbox(cfg: dict, fetcher, factory, password):
    """Signed in, with the mailbox open. The fetcher's own messages name the account, so none is passed on."""
    try:
        imap = fetcher.connect(cfg, factory)
    except fetcher.FetchError as exc:
        cert = isinstance(exc.__context__, ssl.SSLError)
        raise NotesError("The mail server's certificate was not accepted." if cert else "The mail server could not be reached.")
    try:
        try:
            secret = password() if password else fetcher.keychain_password(cfg["keychain_service"], cfg["user"])
        except fetcher.FetchError:
            raise NotesError("The Keychain has no password for this mailbox.")
        try:
            imap.login(cfg["user"], secret)
        except imaplib.IMAP4.abort:
            raise
        except imaplib.IMAP4.error:
            raise NotesError("The mail server refused the login.")
        labels = "X-GM-EXT-1" in b" ".join(x for x in imap.capability()[1] if x).decode("latin-1").upper().split()
        if not labels and not cfg["authserv_id"]:
            raise NotesError("This mail server has no label for sent mail, so nothing can prove who sent a note. It works with Gmail, "
                             "or with a server that writes its Authentication-Results at the top of each mail: give its name there "
                             "as `authserv_id` in the config file.")
        if imap.select(fetcher.quote_mailbox(cfg["mailbox"]), readonly=not cfg["mark_read"])[0] != "OK":
            raise NotesError("The mail server did not open the mailbox the config names.")
        return imap, labels
    except BaseException:
        leave(imap)
        raise


def leave(imap) -> None:
    try:
        imap.logout()
    except Exception:
        pass


def run(cfg: dict, root: Path, fetcher, intake, factory: Optional[Callable] = None, password: Optional[Callable[[], str]] = None) -> Tuple[dict, int]:
    """Fetch what is new. ({"saved", "unproved", "refused", "waits"}, how many are left to try again)."""
    try:
        saver = Saver(fetcher, intake, root, cfg["state"], cfg["mailbox"])
    except fetcher.FetchError:
        raise NotesError("The list of mails already read, beside the config, is damaged. Without it a note could be saved twice.")
    saver.settle()
    done, failed = {"saved": 0, "unproved": 0, "refused": 0, "waits": 0}, 0
    imap, labels = open_mailbox(cfg, fetcher, factory, password)
    try:
        saver.renumbered(((imap.response("UIDVALIDITY")[1] or [b""])[0] or b"").decode("latin-1"))
        typ, data = imap.uid("SEARCH", None, cfg["search"])
        if typ != "OK":
            raise NotesError("The mail server refused the search the config names.")
        for uid in sorted({int(u) for u in b" ".join(x for x in data if x).split()} - set(saver.box["uids"])):
            if uid in saver.box["waiting"] and not saver.room():
                done["waits"] += 1                          # known to have no proof: not read again until there is room
                continue
            typ, data = imap.uid("FETCH", str(uid), "(UID %sINTERNALDATE BODY.PEEK[])" % ("X-GM-LABELS " if labels else ""))
            try:
                answer = answer_for(data, str(uid)) if typ == "OK" else None
                if answer is None:
                    failed += typ != "OK" or any(data)      # an empty answer: the mail left the mailbox meanwhile
                    continue
                body = answer["BODY[]"][1]
                what = take(saver, body if isinstance(body, bytes) else body.encode("latin-1"), answer, cfg)
            except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
                failed += 1                                 # this mail only
                continue
            if what == "waits":
                done[what] += 1
                if uid not in saver.box["waiting"]:
                    saver.box["waiting"].append(uid)
                    saver.keep()
                continue
            if uid in saver.box["waiting"]:
                saver.box["waiting"].remove(uid)
            if what != "refused":
                done[what] = done.get(what, 0) + 1
                if cfg["copy_to"] and imap.uid("COPY", str(uid), fetcher.quote_mailbox(cfg["copy_to"]))[0] != "OK":
                    failed += 1                             # saved; only the copy is tried again
                    continue
                if cfg["mark_read"] and imap.uid("STORE", str(uid), "+FLAGS", "(\\Seen)")[0] != "OK":
                    failed += 1
                    continue
            else:
                done[what] += 1
            saver.box["uids"].append(uid)
            saver.keep()
    finally:
        leave(imap)
    return done, failed


def main(argv: Optional[List[str]] = None, factory: Optional[Callable] = None, password: Optional[Callable[[], str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Save the notes you mail to yourself into the workspace's Inbox. The password comes "
                                             "from the macOS Keychain.")
    ap.add_argument("--config", required=True, help="the JSON config file")
    ap.add_argument("--workspace", required=True, help="the Garrick workspace")
    args = ap.parse_args(argv)
    before = socket.getdefaulttimeout()
    socket.setdefaulttimeout(TIMEOUT)
    lock = None
    try:
        fetcher = load("garrick_notes_imap_fetch", HERE / "imap_fetch.py")
        cfg, root = load_config(Path(args.config), fetcher), workspace(Path(args.workspace))
        script = root / "System" / "skills" / "intake" / "intake.py"
        if not script.is_file():
            raise NotesError("The workspace has no intake skill, which keeps the notes ledger.")
        intake = load("garrick_notes_mail_intake", script)
        import fcntl
        cfg["state"].parent.mkdir(parents=True, exist_ok=True)
        lock = open(str(cfg["state"]) + ".lock", "a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise NotesError("Another run is reading this mailbox now.")
        done, failed = run(cfg, root, fetcher, intake, factory, password)
    except NotesError as exc:
        print("notes: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:                        # its text may name an address or a subject: only its type is said
        print("notes: stopped (%s). What was saved is kept; the rest is read next time." % type(exc).__name__, file=sys.stderr)
        return 1
    finally:
        socket.setdefaulttimeout(before)
        if lock:
            lock.close()
    print("notes: %d saved as notes, %d saved as ordinary files, %d from other senders left alone"
          % (done["saved"], done["unproved"], done["refused"]))
    if done["waits"]:
        print("notes: %d without proof wait in the mailbox: %d such files are in the Inbox, the most it takes" % (done["waits"], MOST_FILES))
    if failed:
        print("notes: %d could not be finished; tried again next time" % failed, file=sys.stderr)
    print("ITEMS %d" % (done["saved"] + done["unproved"]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
