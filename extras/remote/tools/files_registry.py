"""files_registry.py: the three tools for a whole file, added to the MCP server (#1017, #951).

Imports the SDK, so it runs in the extra's runtime only. service.py keeps them off the list of a connection whose switch for files is off, and
each of them refuses there all the same.
"""

import sys

from mcp.server.mcpserver import Context
from mcp_types import ToolAnnotations

from . import common, files_in

sys.dont_write_bytecode = True

LINK = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)      # each call makes one more address
NOT_YOURS = " The link is a secret for ten minutes: give it to the owner in this chat and put it nowhere else."


def register(server, run, data):
    """Add the ones the manifest serves. `run` is the registry's Runner. Returns the tool names."""
    from .registry import WRITE_EXECUTE
    served = {r["name"] for r in data["rows"] if r.get("kind") == "file-tool" and r.get("disposition") == "served"}
    names = []

    def tool(name, annotations, description):
        names.append(name)
        return server.tool(name=name, description=description + common.NEEDS_HANDLE, annotations=annotations)

    if "save_file" in served:
        @tool("save_file", WRITE_EXECUTE,
              "Save a file you made, such as an Excel workbook, into a project or a thread. Not for a note or a to-do: use save. `content` is the whole file in base64, "
              "of " + files_in.HOW_LARGE + " at most; for a larger one call upload_link. `name` is its file name: .xlsx, .docx, .pptx, .png, .jpg, .csv or .txt; not a PDF, which the owner puts in the project's folder at the Mac. "
              "`place` is Project, Project/Thread or Zone/Project/Thread; Garrick chooses the folder and says it. A file that is there is never replaced: a name in use gets -v2. "
              "A file with a macro, an embedded program or a link to an outside file is refused. The wall check reads a .csv or .txt, and does not read inside any other kind: put nothing "
              "from another zone in it. `operation_id` is an id you make up, 8 to 64 letters and digits. When an "
              "answer did not arrive, send the same request with the same id again: it never saves twice. For the status, use the operation id that the answer gives.")
        async def save_file(ctx: Context, place: str, name: str, content: str, operation_id: str, handle: str | None = None) -> dict:
            return await run(ctx, "save_file", handle, lambda s: files_in.Coming(s).save(place, name, content, operation_id),
                             more=lambda s, last: files_in.Coming(s).look(last["operation_id"]))

    if "upload_link" in served:
        @tool("upload_link", LINK,
              "A page where the owner sends one file of up to 25 MB from their own device into a project or a thread: for a file that is too large for save_file, or one that "
              "you do not have. `place` is as for save_file. The page does not name the place: say it beside the link, as the answer gives it, with the project or the thread and the folder. It works for ten minutes and takes one file, of the kinds that save_file takes: no PDF. When you know the file's name, give it as `name`: one that cannot be saved is refused before there is a page. Ask for the status with the operation id to hear what arrived." + NOT_YOURS)
        async def upload_link(ctx: Context, place: str, name: str | None = None, handle: str | None = None) -> dict:
            return await run(ctx, "upload_link", handle, lambda s: files_in.Coming(s).page(place, name))

    if "file_link" in served:
        @tool("file_link", LINK,
              "A link that gives the owner one file whole, as it is, such as the original workbook. `id` is one that list_files returned. The answer has the file's size and "
              "SHA-256. The link works for ten minutes and five downloads, and the owner opens it: you do not." + NOT_YOURS)
        async def file_link(ctx: Context, id: str, handle: str | None = None) -> dict:
            return await run(ctx, "file_link", handle, lambda s: files_in.link_out(s, id))
    return names
