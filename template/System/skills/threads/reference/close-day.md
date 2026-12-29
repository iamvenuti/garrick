# Close for the day

Read after `SKILL.md`: the dispatcher's *Resolving a name* and *Listening mode* apply. This session's own wrap (step 3) follows `wrap.md`: read that too, when this session worked on a thread today.

## The rules behind this request

These are the rules in `System/rules.md` that this request carries out, word for word.

- **"Close for the day"**: every session used today wraps its own thread, one at a time.

## Close for the day: "close for the day", "I'm done for today"

Every session used today wraps its own thread, one at a time, wherever the
session runs. This session runs the procedure: it asks the others and waits.
It quits nothing: quitting cmux or an app stays the user's Cmd+Q. Never type
into an app's window, and never use computer use to reach a session.

1. **Find every live session used today**, merged by session id. Each source
   adds to the list and never replaces another.
   - **cmux tabs**, where the `desk` skill is installed:
     `desk status --today --json` gives each tab's session id, assistant,
     folder, state and thread note.
   - **Peer sessions outside cmux**, a desktop app's included, where this
     assistant can list its peer sessions and send one a message. A peer
     whose session id is already on the list is the same session. A peer list
     can leave out cmux tabs, so it is never the only source.
   - **Sessions of an app with no channel** to ask them: listed, not reached,
     by folder, from the app's own session files where `docs/extras/cmux.md`
     names them. Keep those whose id is not on the list already.
   - **This session**, if it worked on a thread today.
2. **Say the list before asking**, in one line: "Four today: two tabs, one
   app session, this one; one session I cannot reach." Go ahead unless the
   user stops you.
3. **Ask each one to wrap, one at a time**, and wait until its wrap has
   finished before the next, because two wraps at once collide on `Todo.md`
   and the hub. Finished means the wrap lock is gone and
   `System/generated/wrap-<note>.done` is newer than the request.
   - A cmux tab: `desk wrap --session <id> --yes` asks it, waits, and says
     whether the record was written. Exit 3 means the tab was mid-turn or
     waiting on a question: it was typed nothing.
   - A peer session: send it "Wrap it: close for the day, no question; this
     session stays open", then wait for the record.
   - A session that is mid-turn or waiting on a question is skipped and
     named. Do not ask it twice.
   - This session last, as Wrap does it (read `wrap.md` first), for the thread it worked on.
   - Skip threads marked done or parked: neither is live, and a wrap would
     rewrite what finishing or parking left in place.
4. **Report one line per session**: wrapped, with its thread and its next
   action (read from the thread note's Resume here block); skipped, with why;
   or not reachable, with its app and folder, so the user wraps it by hand.
   Then anything that failed. A thread with files changed today and no
   session on the list is named, not wrapped from the day's changes: its
   session is the one that knows.

Spoken, three sentences at most: "Wrapped three: Acme pricing, Birch launch
plan and roof repair. One app session in Birch is not reachable; wrap it
there. First thing tomorrow is the Acme second draft, due Friday."

Written: one line per session, as step 4 says.
