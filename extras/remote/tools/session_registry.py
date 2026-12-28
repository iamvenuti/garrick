"""session_registry.py: the five tools of session_start.py and session_state.py, added to the MCP server (#952).

Imports the SDK, so it runs in the extra's runtime only. A connection that only reads is refused by WRITE_TOOLS (common.py, context.py), which
keeps the names off its list too. For one whose switch is off, service.py takes off the names that `session_start.unlisted` gives.
"""

import sys

from mcp.server.mcpserver import Context
from mcp_types import ToolAnnotations

from . import common, session_start, session_state

sys.dont_write_bytecode = True

# What a client may decide its own question from: a start is a new session each time, and an end stops work.
START = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
END = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)
NAMES = ("session_preview", "session_start", "session_list", "session_end", "session_status")


def register(server, run, data):
    """Add the five. `run` is the registry's Runner.run. Returns the tool names."""
    from .registry import WRITE_PREPARE, WRITE_STATUS

    def tool(name, annotations, description):
        return server.tool(name=name, description=description + common.NEEDS_HANDLE, annotations=annotations)

    @tool("session_preview", WRITE_PREPARE,
          "For work these tools cannot do, such as running a command: preview a Claude Code session on the Mac, in one zone, that the owner then uses in the "
          "Claude app. Name the zone, and a project and a thread as places gave them. It says the zone, the folder and the Mac, and gives a confirmation "
          "value. Nothing starts.")
    async def session_preview(ctx: Context, zone: str, project: str | None = None, thread: str | None = None, handle: str | None = None) -> dict:
        return await run(ctx, "session_preview", handle, lambda s: session_start.preview(s, zone, project, thread))

    @tool("session_start", START,
          "Start the session that session_preview showed, with the same names and its `confirmation`. Show the owner the preview, and start only after the "
          "owner says yes. Garrick cannot check that. The value proves only that it was issued with this preview, once, for an hour: you send it back "
          "yourself. It can take most of a minute. It reads nothing and waits: tell the owner its name, its link when there is one, and the words to say first. At most three are open at once.")
    async def session_start_(ctx: Context, zone: str, project: str | None = None, thread: str | None = None, confirmation: str | None = None,
                             handle: str | None = None) -> dict:
        return await run(ctx, "session_start", handle, lambda s: session_start.start(s, zone, project, thread, confirmation))

    @tool("session_list", WRITE_STATUS, "The Claude Code sessions this connection started that are still open, in the zones this chat works in.")
    async def session_list(ctx: Context, handle: str | None = None) -> dict:
        return await run(ctx, "session_list", handle, session_start.listing)

    @tool("session_end", END, "End one session that session_list gave, by its `session` id. What it was doing stops. Do it only when the owner asks.")
    async def session_end(ctx: Context, session: str, handle: str | None = None) -> dict:
        return await run(ctx, "session_end", handle, lambda s: session_start.end(s, session))

    @tool("session_status", WRITE_STATUS,
          "What one open session is doing: whether it waits for the owner and for what, and the name of the last tool it used. It gives no words of a "
          "prompt, a question or a command. Use it when the owner asks what a session is doing. `session` is an id that session_list gave; leave it "
          "out when one session is open.")
    async def session_status(ctx: Context, session: str | None = None, handle: str | None = None) -> dict:
        return await run(ctx, "session_status", handle, lambda s: session_state.answer(s, session))

    return list(NAMES)
