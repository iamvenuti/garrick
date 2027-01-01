"""writes_registry.py: the write tools, save, prepare, execute and status, and the name check, added to the MCP server.

Imports the SDK, so it runs in the extra's runtime only. A tool that changes something is never marked read-only: a client
treats a save, a prepare and an execute as writes and asks the owner before it runs one, while status and check_name only read.
"""

import sys

from mcp.server.mcpserver import Context

from . import checkpoint_shape, common, manifest, revise, saves, writes

sys.dont_write_bytecode = True


def register(server, run, data):
    """Add save, check_name, prepare, execute and status. `run` is the registry's Runner. Returns the tool names."""
    from .registry import READ, WRITE_EXECUTE, WRITE_PREPARE, WRITE_STATUS
    verbs = ", ".join(v for v in manifest.served_verbs(data) if v not in revise.VERBS)

    def tool(name, annotations, description):
        return server.tool(name=name, description=description, annotations=annotations)

    small = ("note-add (project, thread, text, title), todo-add (text, target, date), todo-done and todo-undo (line), "
             "todo-date (line, date), todo-edit (line, text), todo-retire (line, reason), park and wake (project, thread), "
             "checkpoint (project, thread, items, drop)")
    todo_words = ("Todo words: `target` is \"Project\" or \"Project/Thread\"; `date` is YYYY-MM-DD. "
                  "todo-add adds a new line, to the Inbox unless it has a `date`, and with the thread as its prefix when it has a `target`. "
                  "`line` is the words of one open line; a part of them is enough when only one line matches. "
                  "A line is something only the user can do, or something a named person is waiting for. "
                  "An action already on the list, such as one a note filed, is dated with todo-date, never added again. ")

    note_words = ("To correct a note: `note` is its id from search or read. note-edit changes a note this connection made: `text_id` is what read gave with it, "
                  "and `text` replaces `passage`, which is in the note once, or all its words when there is no `passage`. "
                  "note-copy makes a draft of any other note, beside it, and gives the draft's id: read that, then use note-edit on it. "
                  "The original stays as it is, and only the owner settles the draft, at the Mac. ")

    @tool("save", WRITE_EXECUTE, (
          "A to-do, a task, a reminder or something to be done is a todo-add: save the owner's words as the line, and do not do the task yourself. "
          "A note-add is only for words to keep, when the owner asks for a note or to write down what was said, decided or learned. "
          "To remove a to-do, use todo-retire with `line`, the words of the to-do as you sent them, and a `reason`; it needs no search first. "
          "Save a small change, or several, in one call, and get the receipts. Use this for: %s. `changes` is a list of one to %d, all in `zone`, "
          "each with its `verb` and that verb's own fields, such as [{\"verb\": \"todo-add\", \"text\": \"Call Dana\"}]. "
          "When the owner asks for several things at once, send them as one list. They run in the order given. Every one is checked first, and if one is refused nothing is saved. "
          "One that fails while it runs stops the ones after it, and the answer says what was saved. "
          "`operation_id` is an id you make up, 8 to 64 letters and digits. Make a new one for each new request. When an answer did not arrive, send the same request "
          "with the same id again: it never saves twice. An answer with `repeated` is the receipt of the earlier save with that id: nothing was saved again, and a new request needs a new id. If the answer says it is still running, ask for the status with that id. "
          "A rename, a move, an undo, a wrap and a new project or thread go through prepare. %s%s%s")
          % (small + ", note-copy (note), note-edit (note, text_id, passage, text)", saves.MOST, todo_words, note_words, checkpoint_shape.DESCRIPTION) + common.NEEDS_HANDLE)
    async def save(ctx: Context, zone: str, changes: list[dict] | dict, operation_id: str, handle: str | None = None) -> dict:
        renew = run.renew(ctx, handle)
        return await run(ctx, "save", handle, lambda s: saves.Saves(writes.Writes(s)).save(zone, changes, operation_id, renew), more=look)

    def look(session, last):
        return writes.Writes(session).status(last["operation_id"])

    @tool("check_name", READ, "Whether a name is free and valid in a zone, for a new project (kind project: name), a new thread (kind thread: "
                              "project, name), a rename (kind rename: project, thread, to) or a move (kind move: project, thread, to). "
                              "It answers at once and changes nothing." + common.NEEDS_HANDLE)
    async def check_name(ctx: Context, zone: str, kind: str, project: str | None = None, thread: str | None = None, name: str | None = None,
                         to: str | None = None, party: str | None = None, handle: str | None = None) -> dict:
        given = dict(kind=kind, project=project, thread=thread, name=name, to=to, party=party)
        return await run(ctx, "check_name", handle, lambda s: writes.Writes(s).prepare("check-name", zone, **given))

    prepare_words = (
          "Prepare one change, and say what it would do. Nothing changes until execute. For a note, a Todo change, a park, a wake or a checkpoint use save instead: it is one call. "
          "Verbs: %s. Each takes `zone` and only its own fields: " + small + ", "
          "check-name (zone, kind, and the name's own fields: it answers at once and prepares nothing; the check_name tool does the same), new-project (zone, name, party, thread), "
          "new-thread (zone, project, name), rename (zone, project, thread, to), move (zone, project, thread, to), undo (zone, commit), "
          "wrap (zone, project, thread, resume with stands and all six rows, entry, message, todo, checkpoint, next). "
          "A wrap's `next` is the words of the one open line of that thread, or of one it adds, that is the owner's next step: send it when they would need a "
          "reminder if they never reopened the thread, with the Next action row empty or `Start: <small first step>`. Otherwise leave it out and write the step in that row. "
          + todo_words +
          "%s "
          "A rename and a move return a preview and a confirmation value: show the owner the preview, and run execute only after the owner says yes. Garrick cannot check that. "
          "The value proves only that it was issued with this preview, for this one change, once, for an hour. "
          "It is a check against a plan that has gone stale, not a sign that anyone looked at the preview: you send it back yourself. A wrap takes the words only: it never takes memory or lock. Returns an operation id.") % (verbs, checkpoint_shape.DESCRIPTION)

    @tool("prepare", WRITE_PREPARE, prepare_words + common.NEEDS_HANDLE)
    async def prepare(ctx: Context, verb: str, zone: str, project: str | None = None, thread: str | None = None,
                      text: str | None = None, title: str | None = None, line: str | None = None, date: str | None = None,
                      target: str | None = None, reason: str | None = None, items: list[dict] | None = None,
                      name: str | None = None, to: str | None = None, party: str | None = None, kind: str | None = None,
                      commit: str | None = None,
                      drop: list[str] | None = None, operation_id: str | None = None, handle: str | None = None,
                      resume: dict | None = None, entry: str | None = None, message: str | None = None, todo: dict | None = None,
                      checkpoint: str | None = None, next: str | None = None, memory: dict | None = None, lock: str | None = None) -> dict:
        given = dict(project=project, thread=thread, text=text, title=title, line=line, date=date, target=target,
                     reason=reason, items=items, drop=drop)
        given.update(name=name, to=to, party=party, kind=kind, commit=commit)
        given.update({k: v for k, v in dict(resume=resume, entry=entry, message=message, todo=todo, checkpoint=checkpoint, next=next,
                                            memory=memory, lock=lock).items() if v is not None})
        return await run(ctx, "prepare", handle, lambda s: writes.Writes(s).prepare(verb, zone, operation_id, **given))

    @tool("execute", WRITE_EXECUTE,
          "Carry out a prepared change, once. It waits a few seconds and gives the receipt; if the change still runs, ask for the status. Asking again with the same "
          "operation id never saves twice. A rename or a move needs `confirmation`, the value its preview gave. "
          "Show the owner the preview, and run execute only after the owner says yes. Garrick cannot check that. "
          "The value proves only that it was issued with this preview, for this one change, once, for an hour. "
          "It is a check that the change is still the one that was previewed, not a sign that anyone looked at the preview: you send it back yourself." + common.NEEDS_HANDLE)
    async def execute(ctx: Context, operation_id: str, confirmation: str | None = None, handle: str | None = None) -> dict:
        return await run(ctx, "execute", handle, lambda s: writes.Writes(s).execute(operation_id, confirmation), more=look)

    @tool("status", WRITE_STATUS, "With an `operation_id`: the receipt of that change, or of each change of a save. With none: what this connection really changed in the chat's zone, from Garrick's own record, the last ten. Ask it with none when the owner asks what was done, or whether something was saved, and answer from it, never from the chat. Safe to ask again." + common.NEEDS_HANDLE)
    async def status(ctx: Context, operation_id: str | None = None, handle: str | None = None) -> dict:
        return await run(ctx, "status", handle, lambda s: writes.Writes(s).status(operation_id))

    return ["save", "check_name", "prepare", "execute", "status"]
