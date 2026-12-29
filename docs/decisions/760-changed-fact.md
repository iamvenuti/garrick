---
concept: Changed fact
issue: https://github.com/iamvenuti/garrick/issues/760
---

# Changed fact

**The concept.** A changed fact is a value that was right until a day, and is another since; one note, the fact's home, keeps the earlier value with that day.

**What it touches.** It sits beside the correction, which is for a value that was never right and leaves only the new one. It uses the same tool, `correct.py`, and one more warning in `check.py`. It does not touch what the walls read, and a memory entry stays a pointer.

**What was measured.** Nothing on how often a value changes. The need was read from the tool: `correct.py` treated every new value as a correction, so a page that recorded an earlier price rightly was marked as superseded and faded, and only `git log` could still say what the price had been. That `check.py` reads zones as before was measured: `tests/wall_diff.py` against v0.112.0 shows no changed verdict.

**What would show it is wrong.** People who say "that's wrong" for a price that went up, or "it changed" for a misheard name, and get the other treatment: then two commands are one too many. So is a `## Changed facts` list that grows into a history nobody reads, which git already keeps.
