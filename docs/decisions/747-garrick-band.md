---
concept: The Garrick band
issue: https://github.com/iamvenuti/garrick/issues/747
---

# The Garrick band

**The concept.** The band is the Claude Code mod that shows the current thread above the prompt. Its *Obsidian* button is now *Note*: it opens the band's current note in the app macOS opens a `.md` file in, as the status page and the Mac app do.

**What it touches.** Only the band's button, its slash command and the Resume here pane's button. The band no longer looks for Obsidian or for a vault, and it builds no link that names Obsidian. The sentence in `docs/concepts.md` changes only to name the button as it is now.

**What was measured.** The band's tests: the button reads *Note*, answers to `n`, calls `open` with the note's path and nothing else, shows in a folder that is not a vault, and goes away when *Open the note* is switched off in Settings.

**What would show it is wrong.** A user who needs the band to open Obsidian directly, and cannot get that by making Obsidian the Mac's app for `.md` files.
