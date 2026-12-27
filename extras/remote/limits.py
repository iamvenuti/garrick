#!/usr/bin/env python3
"""limits.py: how many times a caller may knock on the sign-in routes of remote access.

A sign-in page on the internet is open by nature: anyone can register a client and ask for the consent page. Each route has a
window and two thresholds. Over the first, a request is slowed. Over the second, it is refused until the window moves on. One
count is per caller, and one is for all callers together, because a relay may hide who is calling: then every caller is one.

Memory is bounded: a table that grows past its cap drops its oldest callers first, and a refused request is not counted twice.
Standard library only; runs on the Python that macOS ships (3.9) as well as on the extra's own runtime.
"""
from __future__ import annotations

import collections
import sys
import time
from typing import Any, Callable, Deque, Dict, Optional, Tuple

sys.dont_write_bytecode = True

OK, SLOW, REFUSE = "ok", "slow", "refuse"
MAX_CALLERS = 4096

# Wrong codes on the consent page. A code works only on the sign-in request it was made for, so a wrong try on any other request is a
# guess that cannot succeed. Each request has its own budget of tries: the fifth wrong code closes that request and the others stay open.
# The shared ceiling is only a stop for a flood across many requests: it counts wrong tries on requests that no code was made for, and
# when it is reached, such a request takes no code for a while. A request that a code was made for is outside the ceiling, and so is
# *Show a code*, so a flood cannot lock the owner out of the sign-in they started.
CONSENT_TRIES_PER_REQUEST = 5
CONSENT_FLOOD_CEILING = 30        # wrong tries on requests with no code, across all requests, inside the window below
CONSENT_FLOOD_WINDOW = 15 * 60    # seconds; a count older than this starts again
CONSENT_FLOOD_LOCK = 15 * 60      # seconds that requests with no code take no code once the ceiling is reached


class Limiter:
    """Counts hits in a sliding window. `soft` hits are free; up to `hard` are slowed; past that they are refused."""

    def __init__(self, soft: int, hard: int, window: float, shared_hard: int = 0):
        self.soft, self.hard, self.window = soft, hard, window
        self.shared_hard = shared_hard or hard * 8
        self.callers: "collections.OrderedDict[str, Deque[float]]" = collections.OrderedDict()
        self.everyone: Deque[float] = collections.deque()

    @staticmethod
    def _trim(q: Deque[float], now: float, window: float) -> None:
        while q and q[0] <= now - window:
            q.popleft()

    def hit(self, caller: str, now: float) -> Tuple[str, float]:
        """Count one request. Returns the verdict and the seconds until the window has room again."""
        self._trim(self.everyone, now, self.window)
        q = self.callers.pop(caller, None)
        if q is None:
            q = collections.deque()
        self._trim(q, now, self.window)
        self.callers[caller] = q
        while len(self.callers) > MAX_CALLERS:
            self.callers.popitem(last=False)
        if len(q) >= self.hard or len(self.everyone) >= self.shared_hard:
            oldest = min([x[0] for x in (q, self.everyone) if x] or [now])
            return REFUSE, max(1.0, oldest + self.window - now)
        q.append(now)
        self.everyone.append(now)
        return (SLOW if len(q) > self.soft else OK), 0.0


def routes() -> Dict[str, Limiter]:
    """The sign-in routes and their limits. Registration is the one anyone can reach, so it is the tightest."""
    return {
        "/register": Limiter(soft=3, hard=8, window=600, shared_hard=40),
        "/token": Limiter(soft=30, hard=5000, window=60, shared_hard=20000),   # a flood is slowed; refusing it would shut out every refresh
        "/consent": Limiter(soft=10, hard=30, window=600, shared_hard=120),
        "/authorize": Limiter(soft=20, hard=60, window=60, shared_hard=300),
        "/revoke": Limiter(soft=20, hard=60, window=60, shared_hard=300),
    }


FILE_PAGES = ("/file/", "/upload/")   # the pages of a link (#951, #1017): file_links' two kinds, held equal by a test


def file_pages() -> Limiter:
    """The requests for a link that is not there, counted together and apart from the sign-in and from the tools, so that a flood on one does not shut
    another. A secret cannot be guessed at any speed: this keeps the Mac free."""
    return Limiter(soft=30, hard=90, window=60, shared_hard=360)


def good_links() -> Limiter:
    """The requests for a link that is there, counted for each link: past the soft number they wait, and none is refused, so that no flood of others
    shuts the owner out of a link that works."""
    return Limiter(soft=30, hard=10 ** 9, window=60, shared_hard=10 ** 9)


# The tool endpoint (#736). The sign-in routes above count callers; these count connections, because a valid token reads as fast as the Mac
# answers. Each is a number the owner may change at the Mac (`state.limits()`); the defaults are far above what a voice session reaches.
CALLS_PER_MINUTE = 60            # tool calls of one connection in a minute
RECORDS_PER_DAY = 500            # records one connection reads in a day: one for each `read` and each `thread_state`
BODY_KB = 128                    # the most a request to the tool endpoint may carry, in kilobytes
BOUNDS = {"calls_per_minute": (5, 600), "records_per_day": (20, 20000), "body_kb": (16, 1024)}
DEFAULTS = {"calls_per_minute": CALLS_PER_MINUTE, "records_per_day": RECORDS_PER_DAY, "body_kb": BODY_KB}
MINUTE, DAY = 60.0, 86400.0
CALLS_SAY = "That is more requests than this connection may make in a minute. Wait a minute, then ask again."
RECORDS_SAY = ("This connection has read as many records as it may in one day. Ask again later, "
               "or ask the owner to raise the limit at the Mac.")
READ_TOOLS = ("read", "thread_state", "search", "owed")      # each call counts as one record (a search or an owed call may answer many: X1)


READ_TOOLS += ("list_files", "read_file")                    # and so does a list of files, and a read of one (#951)
READ_TOOLS += ("file_link",)                                 # and a link to one, which gives all of it
READ_TOOLS += ("browse",)                                    # and a list of names (#1019)
LIST_SAY = "That list holds more changes than this connection may make in a minute. Nothing was saved. Send fewer at once."
MOST_CHANGES = 10                # the most changes one `save` takes: saves.MOST, held equal by a test


def weight(name: str, arguments: Any) -> int:
    """How many calls a call counts as: a `save` counts each change it holds. A list that cannot be counted counts as a full one."""
    if name != "save":
        return 1
    changes = arguments.get("changes") if isinstance(arguments, dict) else None
    if isinstance(changes, dict):
        return 1
    return max(1, min(MOST_CHANGES, len(changes))) if isinstance(changes, list) else MOST_CHANGES


def clean_limits(given: Any) -> Dict[str, int]:
    """The three limits, each an int inside its bounds; one that is missing, not a number or out of bounds is the default."""
    given = given if isinstance(given, dict) else {}
    out = {}
    for key, (low, high) in BOUNDS.items():
        value = given.get(key)
        ok = isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
        out[key] = value if ok else DEFAULTS[key]
    return out


class Budget:
    """How many tool calls a minute and how many records a day each connection may use. A refusal gives the sentence to say aloud, and the
    seconds until the window has room. A window is a sliding one over the connection's own times, so many small requests count as many.
    Memory is bounded: the table drops the connections that have been quiet longest. `limits()` is read at each call, so the owner's
    change takes effect at the next one; `clock` is the test's."""

    def __init__(self, limits: Callable[[], Dict[str, int]] = lambda: dict(DEFAULTS), clock: Callable[[], float] = time.time):
        self.limits, self.clock = limits, clock
        self.calls: "collections.OrderedDict[str, Deque[float]]" = collections.OrderedDict()
        self.reads: "collections.OrderedDict[str, Deque[float]]" = collections.OrderedDict()

    @staticmethod
    def _window(table, key: str, now: float, span: float) -> Deque[float]:
        q = table.pop(key, None)
        if q is None:
            q = collections.deque()
        while q and q[0] <= now - span:
            q.popleft()
        table[key] = q
        while len(table) > MAX_CALLERS:
            table.popitem(last=False)
        return q

    def call(self, grant: str, count: int = 1) -> Optional[Tuple[str, str, int]]:
        """Count one tool call, or the `count` changes one call asks for: all of them or none. None when it may go on; else (code, sentence,
        seconds to wait)."""
        now, most = self.clock(), clean_limits(self.limits())["calls_per_minute"]
        q = self._window(self.calls, grant, now, MINUTE)
        if count > most:
            return "list_too_long", LIST_SAY, 0                          # waiting would never let it through
        if len(q) + count > most:
            return "slow_down", CALLS_SAY, max(1, int(q[len(q) + count - most - 1] + MINUTE - now) + 1)
        q.extend([now] * count)
        return None

    def reading(self, grant: str) -> Optional[Tuple[str, str, int]]:
        """Count one record against the day, now, or refuse: reads that arrive together cannot all pass a check made before any is counted
        (X2). `give_back` takes the entry back when the call did not answer."""
        now, most = self.clock(), clean_limits(self.limits())["records_per_day"]
        q = self._window(self.reads, grant, now, DAY)
        if len(q) >= most:
            return "daily_limit", RECORDS_SAY, max(1, int(q[0] + DAY - now) + 1)
        q.append(now)
        return None

    def give_back(self, grant: str) -> None:
        q = self.reads.get(grant)
        if q:
            q.pop()
