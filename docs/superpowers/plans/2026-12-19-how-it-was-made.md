# How it was made: the engine's work, shown on the real video

**Goal:** a switch on every recipe, "Recipe / How it was made". The second side shows what the engine did to *this* video: its own frames, her own words, the real model answers, the tools an agent used, what was refused, and how the short film was cut.

**Rule:** nothing on it is made up. Every number, line and answer is read from the run. What was not recorded is said to be missing.

## What has to be kept

Stages saved only their results. Now they also keep their work:

| Kept | Where it comes from |
|---|---|
| Every model call: purpose, model, start, seconds, tokens, cost, tools used with their inputs, the answer, or how it failed | `Models.ask`, the only door to the models |
| Which frames each contact sheet held | `about` on the call |
| How alike frames are (Titan vectors, drawn in two dimensions) | `index.npz` |
| Every pairing of words and moments with its score, not only the winners | `reconcile.score`, run again: pure code gives the same answer |
| Why an estimate was refused; what the check told the writer | `measure.refusal`, `audit` |
| One picture with up to 240 frames | `making.jpg`, about 600 KB, so the screen needs one request |

The last stage writes `making.json` and `making.jpg` next to `timeline.json`. Deleting a recipe deletes them. Failing to write them never fails a recipe. No clips are stored: the proxy has a keyframe every second, so any clip is already a place in it. Cost: a fraction of a cent per recipe, no extra model calls.

`GET /recipes/{id}/making` returns it. Recipes made before this show what can be worked out again, and say that calls were not recorded.

## Putting herself right

"Doodh... nahi, dahi daala tha" put both milk and curd in the recipe. `takes_back` on a mention names what she corrects. Code then lets the earlier words mean the new food, or drops the earlier amount. The item keeps a note of it. Engine 2.2.

## The screen

One stage, one sentence, one thing to play with at a time. The video's own frames never leave: they fly from one arrangement to the next (canvas, drawn from one picture, so weak laptops cope).

1. **Take it apart**: the video becomes pictures and sound
2. **Listen**: her words, the few that matter lit, with what each was read as
3. **Watch**: frames gather into contact sheets, then closer ones
4. **Remember**: frames that look alike move together
5. **Match**: words against moments, every score open to inspection
6. **Look again**: the agent's question, the tools it used lit and the rest grey, its answer
7. **Measure**: the frames, the thing it judged against, accepted or refused
8. **Write and check**: sentences with empty slots, filled by code; the loop if the check refused
9. **Cut the film**: unused frames fall away, the rest close up
10. **The whole run**: every call on one clock, with service, time and cost

Plays by itself, or with arrow keys, or by tapping the line at the bottom. Raw answers are one tap away, never in the way.

## Also

Dadi's measures: aligned, and each measure drawn at its real size next to a standard cup.
