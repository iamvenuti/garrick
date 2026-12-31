# The app and its window

*Garrick.app* draws the window, the menu bar icon and [the panel](../app/menu-bar.md) from what a small program, the read helper, reads in your workspace.

## How fresh is what I see?

The helper watches your notes, your lists and the jobs, and the window follows within a moment. The head shows Garrick's mark, the name, and *Updated* with how long ago Garrick last read the workspace, and adds *may be old* when that may be so. *Refresh* (⌘R) reads everything again.

A launch opens on what the app last read. When there is nothing to show, it says *Garrick cannot read this workspace.*, with the reason, *Try again* and *Show the log*.

## How do I arrange the Overview?

- Drag a card by its grip, or use *Move to…*. Two columns show when the window is wide enough.
- *Hide* puts a card away; a hidden card is listed at the foot of the Overview, where one click brings it back.
- Moving stays on this tab: a card of the Overview cannot go to another tab.
- *Reset view*, in Settings, puts everything back, and keeps your theme and your apps. An update never moves a card that you placed.

The Overview needs the helper, and shows when the app has its Todo tab, which a workspace with no zone `Todo.md` does not. The graph button scrolls to the graph card, or opens [Explore](../app/explore.md) (⌘E) when there is no such card.

## The Guide

The *Guide* tab and *View*, *Guide* open Garrick's own pages in a window. They are the pages of the release you run. *Use Garrick* is for every day. *Reference* is folded: your assistant answers from it. *Search the Guide* looks in both. ⌘[ and ⌘] go back and forward. A link out of Garrick opens in your browser.

## Which sessions count as waiting?

<a id="waiting-on-you-now"></a>

The app looks once a minute at the sessions of the last 30 minutes, at the end of each one's record. No model is called. A waiting session stays listed for a day.

| Assistant | It waits when | What it cannot tell |
|---|---|---|
| Claude Code | It asked you something, or shows you a plan. An approval shows only with [the waiting hook](../../extras/hooks/README.md#the-waiting-hook) | Without the hook, a session on an approval shows as working |
| Codex | Its record holds an approval request with nothing after it | A Codex that writes no such record never shows as waiting |

`python3 System/status/agents_working.py --json` prints the list.

### Process the Inbox in the background

The button runs the `intake` skill with no session to watch. It reads *Processing…*, then says what came of it for each inbox: *Work: filed 4 · 1 question*. A question is a row of its own. An item that no zone may hold a question about stays where it is, with *Process it with my assistant*, which opens a session. So does a run that failed.

## What does it read, and what does it leave out?

| It reads | It leaves out |
|---|---|
| Names, tags, dates and counts. Open actions. The next action and who you wait on, from the *Resume here* block. Findings, in the check's words. Which note links to which, meeting titles included | The rest of a note's text, unless you press *Preview* on it. A session's question |

## Where does it keep things?

| Place | Holds |
|---|---|
| `~/Library/Application Support/local.garrick.status/kept/` | What it last read, readable by you alone. It stays on this Mac. Delete the folder when you remove the app |
| `System/generated/` | The check's last result, the effort record and the graph's page, for every zone at once. Never committed, and never counted as shared wording by the wall check. Delete it and the next run makes it again |

The app's code is `System/status/`; its older name was the status page. [Set up the app](../app/setup.md) builds it.
