# How well it works

Three recordings and a set of scripted kitchens. This shows the engine is much better than before. It does not show that it
is right on every video.

## The recordings

| Video | Length | Speech | Truth |
|---|---|---|---|
| Cucumber poha (the one that failed) | 3 min 48 s | Hindi, some English | Written by hand: 14 moments, amounts, actions, sentence ends |
| Gajar ka halwa | 28 s clip | No usable speech | Looked at by hand |
| Dragon fruit halwa, not used while building | 6 min 5 s | Kannada, two cooks, edited, with shots out of order | Pours noted from frames every 2.5 s before seeing the engine's answer |

## Cucumber poha: 18 checks

A run passes a check only at the mark in the second column.

| Check | Pass | Old engine | Version 3.1, live | Version 3.2, local | Version 3.2, live |
|---|---|---|---|---|---|
| Foods found | 100% | 100% | 100% | 100% | 100% |
| Foods that are really in it | 100% | 100% | 100% | 100% | 100% |
| Foods she forgot but told us to add | 100% | 0% | 100% | 100% | 100% |
| Foods placed at a real pour | 90% | 81.8% | 87.5% | 100% | 90% |
| Pours that did not happen | 0 | 2 | 1 | 0 | 1 |
| Pour time, mean error | 1 s | 4.73 s | 0.94 s | 0 s | 0.45 s |
| Amounts she said, right | 90% | 62.5% | 100% | 100% | 100% |
| Food in the right step | 100% | 81.8% | 100% | 100% | 100% |
| Clip shows its pours | 95% | 63.6% | 100% | 100% | 100% |
| Actions told and shown | 90% | 31.6% | 89.5% | 94.7% | 94.7% |
| Clips overlapping | 0 s | 6.3 | 0 | 0 | 0 |
| Words heard in two clips | 0 | 22 | 0 | 0 | 0 |
| Cuts inside a word | 0 | 2 | 0 | 0 | 0 |
| Cuts inside a sentence | 2 | 15 | 5 | 5 | 5 |
| Questions about foods that went in | 0 | 5 | 0 | 0 | 0 |
| Amount questions she had answered | 0 | 0 | 1 | 0 | 0 |
| Steps that need the video | 0 | 9 | 0 | 0 | 0 |
| Steps not in English | 0 | 3 | 0 | 0 | 0 |
| **Passed** | | **3** | **13** | **17** | **16** |

The same engine gives slightly different answers each time, because the models do. Earlier local runs passed 15 and 14 before the
last fixes. Judge by the spread, not the best run.

**Sentence cuts.** Her sentences often run from one step into the next. Giving both clips the whole sentence would repeat it, so
the clip stops between words. The short film uses whole sentences.

**What version 3.2 still gets wrong, live.** The dry poha is placed at 24 s, three seconds late, on the washing water. That one slip
is the pour that did not happen.

**Still asked, rightly.** At 178 s she adds a quarter spoon of something whose name the recording lost. That is the only question.

## The suite: 20 December 2026

`cd backend && .venv/Scripts/python ../evals/suite.py` lists 24 failure cases with a tick or a cross: she forgets a food, says it early, corrects
herself, gives two amounts, the number is garbled, two foods claim one pour, a model makes up an amount, a stage fails, and so on.
**24 of 24 pass** (51 checks, scripted models, free).

Cucumber poha, three more full runs on Bedrock (`evals/runs/poha.json`, scored by `evals/score.py` against `evals/truth-poha.json`):

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Foods found, foods really in it, forgotten foods kept | 100% | 100% | 100% |
| Amounts she said, right | 100% | 100% | 100% |
| Food in the right step | 100% | 100% | 100% |
| Foods placed at a real pour | 77.8% | 75% | 100% |
| Cuts inside a sentence | 8 | 4 | 4 |
| **Checks passed, of 18** | **12** | **14** | **17** |
| Cost | $0.52 | $0.51 | $0.45 |

What she makes and how much is steady. The exact second of a pour is not, and sentence cuts never pass.

**Does watching blind matter?** The same scan was run three times blind and three times with the recipe and her words added to the prompt. Told the
recipe, it missed the poha going into the bowl in all 3 runs (blind: found in all 3), and called an empty glass bowl "grated raw coconut" in 2 of 3
(blind: named no food). One video, so a sign and not a proof.

## Gajar ka halwa

Two steps, two foods (ghee, carrot), both at the right moment, both amounts given as ranges read from the pictures. No questions, no
invented food. The clip is too short to say more.

## Dragon fruit halwa, in Kannada

The first run was live, through the normal upload path, as a throwaway user whose recipe was then deleted. It found problems the Hindi
video could not show.

| | First run (3.1) | After the fixes (3.2) |
|---|---|---|
| Foods found, of 6 | 6 | 6 |
| Invented foods | 0 | 0 |
| Sugar: "ondu aidu kg", about five | 1 to 5 kg, **wrong** | 5 kg |
| Dragon fruit, never weighed on screen | 300 to 500 g, **wrong** | Asked |
| Quarter of an hour | "0.25 hr" | 15 min |
| Step clips | Several showed talk | Show the work |
| Ghee | At 101 s, **wrong** | At 101 s, **still wrong** |

- **Ghee is at the wrong moment.** The editor cut a shot of ghee into the talk at 101 s. It really goes in at about 136 s, after the pulp. The
  recipe says ghee first, then pulp.
- **The fruit's weight was missed.** He says 16½ kg of pulp while adding the sugar. The recipe asks for the amount of fruit instead.
- **Coconut** is an estimate from the pictures (3½ to 4 cups) and cannot be checked.

These fixes are general: none names a food, a dish or a language. But after them, this video no longer counts as unseen.

## Gongura pulihora, the public example

One live run on a 4 min 26 s Hindi video, shown as it came out. It is not scored: no truth was written for it. Read against her
words, it has 17 foods in 8 steps, and these flaws:

- She says 200 grams of gongura. The recipe shows an estimate of 4 to 6 cups instead.
- It asks about an unnamed food near 24 s, which is probably that same gongura.
- The short film cuts away before the rice goes in.

## Languages

| | |
|---|---|
| Tried on recordings | Hindi with English, Kannada |
| Amount words tested in code only | Tamil, Telugu, Malayalam, Marathi, Bengali, Gujarati, Punjabi, English |

## Scripted kitchens (`evals/bench.py`, free)

| Measure | Result |
|---|---|
| Amounts read from spoken words | 82 of 82, and 72 of 72 kept aside. None misread |
| Foods found | 24 of 24 |
| Amounts right | 17 of 19. The other 2 were marked as not sure |
| Wrong amounts shown as sure | 0 |

The models here are stand-ins, so this tests the code's decisions and not what a model sees.

## Automatic tests

- Backend: 358, four of them on random kitchens. Infrastructure: 16. Website: 60 unit tests.
- Browser: 19, on the final version.

## Known limits

- Edited videos with shots out of order can put a food at a preview instead of the real pour.
- A pinch that is neither named nor clearly shown can be missed.
- Two or three videos are too few for a percentage that means anything. The next step is ten more recordings with truth written by hand.
