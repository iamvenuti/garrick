# The README's animation: how to record it

A loop of about 13 seconds at the top of the README, on this demo workspace. It shows one thing: a piece of work left yesterday is picked up again with one press.

## What it shows

| Seconds | On screen |
|---|---|
| 0 to 2 | The Garrick app, on the Overview, cut to *Your work*: its rows, each with its next step |
| 2 to 3 | The pointer goes to *Freight Terms* and presses *Resume* |
| 3.5 to 6 | A new session, with the request already typed. Enter is pressed |
| 6 to 13 | The first part of the answer, still: where the work stands, what comes next and what to watch. Then the loop starts again |

Nothing else moves. The answer is there by second 8, so that a reader has time to read it. The table under it is outside the picture.

## Before you record

1. Build the demo into a new folder on the day you record, so that its dates are fresh: `python3 examples/demo/build.py --target ~/Garrick-demo`.
2. Open the Garrick app on that folder, and *Resume* set to the assistant you will show. Only the demo's invented names may be on screen: no other window, no notification, no account name.
3. Do the whole loop once, and read the answer. If it holds anything but the demo's own facts, do it again.
4. Make the Garrick window as narrow as it goes, 840 points, so that its words are readable at the README's width. Hide the sidebar in Claude: it lists your own sessions.

## Take the pictures and build the loop

The screen stands still except for the pointer, so the loop is made from full-resolution pictures of the real windows, not from a video. Take four in light and the same four in dark, with macOS switched between the two:

1. The Garrick window, with the pointer away from the rows.
2. The same, with the pointer on *Resume* beside *Freight Terms*, so that its row is marked.
3. The new session, with the request typed and not sent yet.
4. The answer, scrolled back to its start. Use one session for light and dark, so that the words under the picture fit both.

Cut each to the same shape, 1280 by 610 pixels. Cut picture 3 below the greeting, because the greeting has your name in it. Change no word: the words on screen are the ones the assistant gave. Lay the macOS pointer over pictures 1 and 2, in 26 steps of 42 milliseconds. The caption under the picture says that the wait is cut and the pointer is drawn in.

Then make an animated WebP of each set, which loops for ever. `img2webp` comes with `webp`, and `-d` is how long a picture stands, in milliseconds:

```sh
img2webp -loop 0 -lossy -q 88 -m 6 -d 2000 start.png -d 42 step-*.png -d 500 on-resume.png -d 2400 typed.png -d 7000 answer.png -o readme-resume.webp
```

The dark set gives `readme-resume-dark.webp`. The picture of the answer is also the still, for a reader who asked for less motion: `readme-resume-still.png` and `readme-resume-still-dark.png`. Each file is under 3 MB.

## Put it in place

The four files go in `docs/assets/`, and the README's `<picture>` names them in place of the picture of the Overview. The words for a reader who cannot see it tell the steps and give the part of the answer that is on screen, word for word. Write them again when the answer on screen changes.

Look at the README on GitHub in light, in dark, on a phone's width, and with *Reduce motion* on in macOS, before you merge.
