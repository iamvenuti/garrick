---
concept: The Garrick App
issue: https://github.com/iamvenuti/garrick/issues/650
---

# The Garrick App, with no page

**The concept.** Unchanged: the Garrick App is the one frontend of a workspace, shown in the Mac app. Its definition no longer says it is one HTML page built by `status.py` into `System/generated/status.html`, because since 0.98.0 no build writes that page and the first update removes the last one. It now says the Mac app draws every tab from the workspace's own files through its read helper.

**What it touches.** The second sentence under the heading in `docs/concepts.md`, and nothing else in that file. No wall, no rule and no flow changes: 0.97.0's app already read no page, and every action still goes through the app to `page_action.py`. `docs/enforced.md` and `garrick_lib.py` do not change.

**What was measured.** A run of `status.py` writes no `status.html`; a fresh install, an update from 0.97.0, an update from 0.96.0 in one step, an update with the app rebuild left for later, and an old builder that finishes late each end with no `status.html` and a working app; the read helper's documents equal 0.97.0's on the gate seeds, with one named difference.

**What would show it is wrong.** A task that still needs the page to finish, or a reader of the docs who looks for `System/generated/status.html` and is told it should be there.
