# A session in the Claude app, started from a chat

A chat can start a Claude Code session on your Mac, in one zone. You go on with it in the Claude app on your phone, under *Code*. For work where the chat itself is the place you talk, see [Work given from the chat](remote-work.md).

## How do I turn it on?

In Settings, *Remote access*, tick *Open a Claude Code session that you continue in the Claude app* on the connection's card, read the warning, and press *Turn on*. It is off for every connection, and not for one that only reads. The chat may need to be a new one before it lists the tools.

The first time needs you at the Mac: run `claude --remote-control` in the zone's folder, and answer the two questions, if you trust the folder and if you want Remote Control. Garrick answers neither for you.

## How does it start?

1. You ask for a session on a project or a thread. The chat shows the zone, the folder, the Mac and the session's name.
2. After your yes it starts, and gives you the link and the words to say first.
3. It waits for your first message in the Claude app. A start alone acts on nothing.

**The assistant can start one without you.** It sends the value from the preview back itself, and Garrick cannot check that you said yes. Keep `session_start` on ask.

## What can it do?

- It runs in the mode that asks, whatever your default is. **What your own Claude Code settings allow, and your hooks, run without asking.**
- **The folder does not keep it inside the zone.** Claude Code can read and change files elsewhere when your answers or settings allow it.
- The chat cannot give it a folder, a command, a setting or a mode, and cannot open one from a project or a thread called *Claude* or *Agents*.
- Three sessions at once on this Mac, those of [the other kind](remote-work.md) included.

## What is it doing?

Ask "what is my session doing?" The answer is *working*, *idle*, *waiting*, *ended*, or that it cannot tell. When it waits for you, it says for what and since when. It never gives the words of a question or a command, or a file's name. An approval is seen only with [the waiting hook](../../extras/hooks/README.md#the-waiting-hook).

## How does it end?

| It ends | It goes on |
|---|---|
| You end it: in the chat, in the app, or with *End its sessions* on the card | You turn off remote access |
| You revoke the connection, or Garrick does | You turn the switch off |
| The Mac restarts | The service restarts |
| Garrick cannot read its list of connections for some seconds | |

*End its sessions* asks first, on the card: it names the connection and says how many sessions end, and that the work they are doing now stops. The number follows while the question is open. *Cancel* leaves them running. The yes ends the sessions of that connection only.

A program that it started in the background may go on after it. When Garrick cannot tell whether a session still runs, it stops nothing: *End its sessions* takes it off the list, and you look in the Claude app.
