---
concept: Live view
issue: https://github.com/iamvenuti/garrick/issues/650
---

# Live view

**The concept.** Live view is one small process the Mac app starts to read your workspace while its window is closed, so the menu bar icon and the panel stay current without the page.

**What it touches.** It sits beside *View model*, whose menu and Todo readers it calls, and *The Mac app*, which starts it, ends it by closing its input, and passes in what only the app knows: the open sessions, the apps that work and whether the desk can act. The Status warning is the core's own verdict (`view_status.py`), which the page and the helper both call, so the menu's dot and the page's agree. It never writes a file, never runs the page's own build, never opens a socket and never reads across a wall that the readers do not already cross. An action never goes through it, so a missing helper costs freshness and nothing else.

**What was measured.** Tests at the helper's pipe: a note edited in a workspace with no window gives a new menu document in under two seconds; a change in the jobs folder, a new waiting session and a new check result each give a new document; a helper killed in the middle of a document, killed while starting, or with its input closed is replaced and the next documents are applied; a late older document is dropped; at midnight a line turns late; after a wake everything is read again. An audit hook and a before and after listing show that no file is written while all of that runs. On 22 seeds and on odd workspaces, the helper's menu and Todo documents equal the page's rows on the same clock.

**What would show it is wrong.** A file written while the helper runs, a document that differs from the page's rows on the same workspace, a stale menu after a note changes, or a start of the helper that blocks the app.
