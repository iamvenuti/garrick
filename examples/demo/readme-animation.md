# The README's animation: how to record it

A loop of about 13 seconds at the top of the README, on this demo workspace. It shows one thing: a piece of work left yesterday is picked up again with one press.

## What it shows

| Seconds | On screen |
|---|---|
| 0 to 2 | The Garrick app, on the Overview. The rows of *Your work*, each with its next step |
| 2 to 3 | The pointer goes to *Freight Terms* and presses *Resume* |
| 3 to 5 | A new session, with the request already typed. Enter is pressed |
| 5 to 8 | The assistant answers: where the work stands, and what comes next |
| 8 to 13 | The whole answer, still, for at least four seconds. Then the loop starts again |

Nothing else moves. The answer is whole by second 8, so that a reader has time to read it.

## Before you record

1. Build the demo into a new folder on the day you record, so that its dates are fresh: `python3 examples/demo/build.py --target ~/Garrick-demo`.
2. Open the Garrick app on that folder, and *Resume* set to the assistant you will show. Only the demo's invented names may be on screen: no other window, no notification, no account name.
3. Do the whole loop once, and read the answer. If it holds anything but the demo's own facts, do it again.
4. Set the window to 1280 by 800 points.

## Record and cut

Record light and dark, one after the other, with the same steps. Cut the wait before the answer, and nothing else: the words on screen are the ones the assistant gave. If a part is drawn again, say so in the caption under the picture.

Make an animated WebP of each, 1280 pixels wide, 12 frames a second, that loops for ever. With `ffmpeg`, which must have been built with `libwebp`:

```sh
ffmpeg -i light.mov -vf "fps=12,scale=1280:-1:flags=lanczos" -c:v libwebp_anim -q:v 60 -loop 0 readme-resume.webp
ffmpeg -i dark.mov -vf "fps=12,scale=1280:-1:flags=lanczos" -c:v libwebp_anim -q:v 60 -loop 0 readme-resume-dark.webp
```

Then the still, for a reader who asked for less motion: the frame at second 9, when the answer is whole.

```sh
ffmpeg -ss 9 -i light.mov -frames:v 1 -vf "scale=1280:-1" readme-resume-still.png
ffmpeg -ss 9 -i dark.mov -frames:v 1 -vf "scale=1280:-1" readme-resume-still-dark.png
```

Each animation is under 3 MB. If one is larger, lower `-q:v` to 50, then the frames to 10 a second. Do not make it narrower: the words must stay readable.

## Put it in place

The four files go in `docs/assets/`, and the README's `<picture>` names them in place of the picture of the Overview. The words for a reader who cannot see it tell the steps and give the assistant's answer in full. Write them again when the answer on screen changes.

Look at the README on GitHub in light, in dark, on a phone's width, and with *Reduce motion* on in macOS, before you merge.
