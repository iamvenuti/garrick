# Buttons, receipts and Undo

A button that changes something writes in one zone, makes one commit through that zone's wall check, and keeps a record. [The actions an assistant can call](../app/actions.md) are the same ones.

## Which buttons write?

| Writes in your workspace | Writes nothing there |
|---|---|
| Tick, date or add an action. Park and wake. Make, rename, move, delete, split and join. *Fix* on a finding, *Commit them*, an answer to a question | *Copy*, *Open*, *Resume*, *Refresh*, moving or hiding a card |

*Run now* runs a job, and the job writes what it writes. What you copy does nothing until you paste it. [Ask](../app/ask.md) can press the same buttons, unless you switch that off.

## What do I see while it runs?

- **The time so far**: *Making Acme… 40 s*. After ten seconds it says why: *Committing: the wall check can take a minute.*
- **The zone is busy.** Its other buttons wait until the reply comes, and other zones stay usable. A tick is kept and sent when the zone is free.
- **A reply that took more than four seconds** stays as a card, so you see it when you come back. One that was refused stays until you close it.
- **No reply after sixteen minutes** counts as lost.

## Was it saved?

*Saved* shows only when Garrick's own record says so. Otherwise you read one sentence and one button, with the tool's own words under *Details*:

| It says | What it means | Press |
|---|---|---|
| *This was not saved: the check refused it.* | The file is as it was | *Show why* |
| *This was not saved: the action stopped before it finished.* | The same | *Try again* |
| *Not saved: another program was using this zone's history.* | Git was busy | *Try again*, in a moment |
| *We cannot tell whether this went through.* | No record of the end | *Refresh*, then look before you try again |
| The fixed sentence about a wall | The wall check refused. Nothing was written, a new project or thread is taken away again, and no detail is given | |

[When something fails](../when-something-fails.md) has every sentence.

## How do I take it back?

*Undo* stands for a minute after a rename, a move, a delete, a split, a join and *Commit them*, while that change is the last commit in the zone. After that, ask your assistant to undo the commit: the zone's history holds it. A new project or thread has no *Undo*; delete it.
