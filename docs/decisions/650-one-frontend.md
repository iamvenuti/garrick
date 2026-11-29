---
concept: The Garrick App
issue: https://github.com/iamvenuti/garrick/issues/650
---

# The Garrick App

**The concept.** The Garrick App is the one frontend of a workspace: the control panel over your zones, projects and threads, shown in the Mac app, which is the only place its buttons act.

**What it touches.** It touches the page, the Mac app and setup. The page no longer draws a browser's version of itself: no copy-only twin of a button, no rule for a window with no app behind it, and no command to rebuild it by hand. It still asks the app what it can answer, so an old app with a new page, and a new app with an old `page_action.py`, keep working. Every action still goes through the app to `page_action.py`, so no write moves. A Mac with no Apple command line tools cannot build the app and so has no front door: setup says what to install and that Garrick works in the assistant meanwhile, and names no browser. This changes the first sentence under the heading in `docs/concepts.md`, which until now said the page is shown in the Mac app, in Obsidian or in a browser.

**What was measured.** Tests: the page carries no rule or markup that exists only for a window with no app; `--open` is read and ignored and starts no program; the cmux sidebar opens no page file; setup's failure path and `make-app.sh` with no compiler name what to install and no browser; every page of the 22 gate seeds is the same as before except where a browser region stood.

**What would show it is wrong.** A path that still needs a browser to finish a task, an old app that breaks on the new page, or a page that writes without going through the app.
