# Nurture: clear what the checks found

Say "nurture the context", or name a part: "nurture Work", "nurture Acme", "nurture the meetings". Your assistant gathers every finding for it and works through them with you.

## What happens to each kind?

| Kind | For example | What happens |
|---|---|---|
| Mechanical | a link broken by a rename, with one candidate; a deliverable with no date; a thread missing from its hub; an old way to write a link | Listed, then applied on one yes, one commit for each repository. The night does these too |
| Attribution | a meeting with no zone; a person under no party | One question each, with a proposed answer. Never a guess across a wall |
| Correction | a value that is wrong, which you correct as you go | Every copy listed, then fixed on one yes. See [Corrections](corrections.md) |
| Wall | a file that points into another walled zone | The file and the wall, never the material. Taken out only on your yes |
| Parked pointer | a parked thread still in your assistant's memory index | Moved to `parked/` on your yes; nothing is deleted |
| Judgment | a stale resume point; two pages that disagree | Named, with the page to open |
| Behind the share | a file whose shared copy is newer | Listed last; nothing to fix |
| Fading | pages old enough to leave working memory | How many. Nothing moves without a list and your yes: see [Fading](fading.md) |

Two mechanical fixes wait for your yes and never run at night: moving a thread's papers into a one-job project's, and rewriting links that open Obsidian as plain links to the file. The second never touches `raw/`, `archive/`, `Sources/` or `Deliverables/`.

## Which command does it?

```sh
python3 System/tools/nurture.py --scope "Zones/Work"          # list, change nothing
python3 System/tools/nurture.py fix --scope "Zones/Work"      # what the mechanical fixes would change
python3 System/tools/nurture.py fix --scope "Zones/Work" --yes
```

A scope is a path from the workspace's top; none means all of it. A fix leaves alone any file with changes not committed, and a commit that the wall check refuses is put back. Each run writes what it fixed, asked and left to `System/generated/nurture/<day>.md`.

"Lint the meetings" writes a report of its own and changes no page. It can turn the lines under a page's *Open* heading into questions for the Context tab, on one yes. A page with no zone gets no question.

## What is context debt?

One number for what is left: each finding counts by its kind.

| Wall | Attribution, correction | Judgment, mechanical | Behind the share, fading |
|---|---|---|---|
| 10 | 5 | 1 | 0 |

The [Context tab](../app/context.md) shows it. Over the threshold of 40, or rising for a week, the morning digest adds a line, such as `Context debt 42, up from 18 last week, mostly attribution in the Meetings wiki. Say "nurture the meetings".` A wall is in the digest whatever the total. The weights and the threshold are [settings](check-settings.md).

## How do I review what it leaves?

Say "review the context with me". The app opens the [Context tab](../app/context.md#the-context-tab), and *Go through them* asks one thing at a time. *Later* gives a day. To talk one through, type in its field and your words go to a session.
