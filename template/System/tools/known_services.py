#!/usr/bin/env python3
"""known_services.py: the connected services Garrick knows by name, and what the check on mail results does with each (#1070).

Settings asks about a service only when Garrick does not know it. This is the list it knows, as data: `CHECK` holds mail, calendars
and chats, whose results are checked against the walls; `LEAVE` holds the tools that Garrick or an assistant ships, and tools that
hold nobody's messages, which are left alone and never asked about. Each name has the reason beside it.

A name is the server part of a tool's name, as `garrick_lib.service_name()` gives it, and it matches whole: "Gmail" is Gmail and
never "Acme Gmail". Case, dashes and underscores do not count. A service whose results can hold a person's words and that is neither
mail, a calendar nor a chat, such as a drive, a notes app or a meeting recorder, is on neither list: Settings asks.

The list stays right by failing on the safe side: a name that is missing is asked about, and never shown as checked.
`tests/test_known_services.py` holds every server Garrick itself ships, and the assistants' own ones, against `LEAVE`. Reads
nothing and writes nothing. Standard library only.
"""

from __future__ import annotations

from typing import Dict, List

MAIL, CALENDAR, CHAT = "mail", "calendar", "messages"
OWN, HARNESS, TOOL = "Garrick's own", "the assistant's own", "holds nobody's messages"

CHECK: Dict[str, str] = {
    "Gmail": MAIL, "Google Mail": MAIL, "Outlook": MAIL, "Microsoft Outlook": MAIL, "Microsoft 365": MAIL, "Apple Mail": MAIL,
    "Fastmail": MAIL, "Proton Mail": MAIL,
    "Google Calendar": CALENDAR, "Calendar": CALENDAR, "Apple Calendar": CALENDAR, "Outlook Calendar": CALENDAR,
    "Slack": CHAT, "Microsoft Teams": CHAT, "Google Chat": CHAT, "Discord": CHAT, "Telegram": CHAT, "WhatsApp": CHAT,
    "Signal": CHAT, "iMessage": CHAT,
}

LEAVE: Dict[str, str] = {
    "Garrick": OWN,
    # Claude Code, Claude Desktop and Cowork: the servers they start themselves.
    "Claude in Chrome": HARNESS, "Claude Browser": HARNESS, "Claude Preview": HARNESS, "Claude Code Remote": HARNESS,
    "Claude Docs": HARNESS, "Claude Artifacts": HARNESS, "computer use": HARNESS, "ide": HARNESS, "visualize": HARNESS,
    "scheduled tasks": HARNESS, "mcp registry": HARNESS, "remote devices": HARNESS, "workspace": HARNESS, "cowork": HARNESS,
    "session info": HARNESS, "plugins": HARNESS, "skills": HARNESS, "ccd session": HARNESS, "ccd session mgmt": HARNESS,
    "ccd directory": HARNESS, "plugin claude platform docs": HARNESS,
    # Codex: the servers it starts itself.
    "codex apps": HARNESS, "codex": HARNESS, "openaiDeveloperDocs": HARNESS, "node repl": HARNESS,
    # Tools for a browser, a screen, code or public documentation.
    "cmux cua": TOOL, "Playwright": TOOL, "plugin playwright playwright": TOOL, "Puppeteer": TOOL, "Chrome DevTools": TOOL,
    "Context7": TOOL, "plugin context7 context7": TOOL, "Microsoft Learn": TOOL, "Excalidraw": TOOL, "Mermaid Chart": TOOL,
    "Hugging Face": TOOL, "sequential thinking": TOOL, "time": TOOL,
}


def plain(name) -> str:
    """A service's name as the two lists compare it: lower case, with dashes and underscores read as spaces."""
    return " ".join(str(name or "").replace("_", " ").replace("-", " ").split()).casefold()


_CHECK = {plain(n) for n in CHECK}
_LEAVE = {plain(n) for n in LEAVE}


def kind(name) -> str:
    """`check` for a service whose results are checked, `leave` for one that is left alone, "" for one Garrick does not know."""
    key = plain(name)
    return "check" if key in _CHECK else "leave" if key in _LEAVE else ""


def checked() -> List[str]:
    """The names of `CHECK`, in order: what turning the check on puts on the list of tools it reads."""
    return list(CHECK)
