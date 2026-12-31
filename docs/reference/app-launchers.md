# Opening work: Claude, Codex, cmux and Finder

*Resume* opens your assistant on a project or a thread. *Open* shows its note or its folder. The wrench lists every other way that is installed and switched on. You choose what each button uses in Settings, [*Opening work*](../app/settings.md).

## What happens when I press *Resume*?

*Claude* and *Codex* open a new session in the desktop app, in the work's folder, with "open Pricing" typed in. Neither sends it: you press Enter. They need no command-line tool. [cmux](../extras/cmux.md) opens a tab. Opening parked work wakes it.

### What each launcher does, and what it tells you

| Launcher | Host state | What happens | What you are told |
|---|---|---|---|
| *Claude* | Installed, running, and its version takes the `claude` link | A new Claude Code session opens, in the folder, with "open Pricing" typed in and not sent | Opened a new session in Claude with "open Pricing" typed in. Press Enter to send it. |
| *Claude* | Not running | Claude is started, the link waits for its window, then goes. It waits for the `boot: done` line in Claude's own log, up to forty seconds, or a fixed fifteen seconds with no log to read | First: Starting Claude, then opening a new session. This takes a few seconds. Then the sentence above |
| *Claude* | Not running, from the app's menu or panel, and forty seconds pass with no `boot: done` | The link goes anyway | Claude did not say its window was ready within forty seconds. Opened Pricing anyway; if the session came up empty, the phrase that resumes it is "open Pricing". |
| *Codex* | Installed, and its version takes the `codex` link | A new thread opens in the Codex app, in the folder, with "open Pricing" typed in and not sent. The folder joins the app's Projects list | Opened a new session in Codex with "open Pricing" typed in. Press Enter to send it. |
| *Claude* or *Codex* | The app does not take the link | The app opens, and "open Pricing" is put on the clipboard | Claude did not open a new session. Opened Claude instead; the clipboard now holds "open Pricing". Paste it into a new session. |
| *Claude* or *Codex* | Installed, but too old to take the link | Never offered; Settings greys the row, *Installed, but this version cannot open a new session: update the Claude app* | The same sentence, with *Codex* for Codex |
| *Claude* or *Codex* | Not installed | Never offered; Settings greys the row, *Not installed on this computer*. A launcher left from before says so when clicked | Claude is not installed here any more. Garrick no longer offers it. |
| *Open in cmux* | Installed, no [cmux extra](../extras/cmux.md) | The folder opens, and only then is the phrase put on the clipboard | Opened cmux in Pricing. The clipboard now holds "open Pricing"; paste it to resume. |
| *Open in cmux* | Installed, with the cmux extra's desk ready | A tab for the thread, whose session starts on the phrase. Nothing is copied: there is nothing to paste | Opening Pricing in cmux…, then what the desk did |
| *Open in cmux* | Not installed | Never offered; Settings greys the row, *Not installed on this computer*. A launcher left from before says so when clicked | cmux is not installed here any more. Garrick no longer offers it. |
| *Open in cmux* | Will not open the folder | Nothing opens, and the clipboard is left alone | cmux did not open Pricing. The phrase that resumes it is "open Pricing". |
| *Reveal in Finder* | Always available | The folder is shown. Nothing is copied | Showed Pricing in Finder. Nothing was copied; the phrase that resumes it is "open Pricing". |
| Any | The folder is gone | Nothing opens, and the app reads the workspace again | That folder is not in this workspace any more. Reading the workspace again. |
| Any | No app is offered | No launcher is offered at all: *Copy "open Pricing"* stands in its place | Copied "open Pricing". Paste it to your assistant. |

The clipboard is replaced in two cases only, and the message says so: when cmux has opened the folder, and when Claude or Codex did not take the link. If a session opens empty, say the phrase in the message.

## Can it open the wrong thing?

- An app that is not installed is never offered. With none, the card has *Copy "open Pricing"*.
- A link outside the workspace, or through a symbolic link, does not open. A file that could run something is shown in Finder.
- A web link opens in your browser. No other kind of link opens anything.
- Without the cmux extra, Garrick hands cmux the folder and types nothing. With it, the desk opens the tab and types the phrase.
