"""The tools the remote service offers a connected assistant.

`register(server, session_for, on_read)` is the one call the service makes; `on_read` is the service's log of a read, and may be left out. It adds the
read tools, the write tools (save, check_name, prepare, execute, status) and the four of a Claude Code session to the MCP
server, and nothing else. This file imports no third-party package, so the
manifest and the docs table can be read with the Python that macOS ships.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True


def register(server, session_for, on_read=None):
    """Add every tool to `server`. `session_for(ctx)` returns the Session of the grant that made
    the call, or raises."""
    from . import registry
    return registry.register(server, session_for, on_read)
