# How the new engine was decided

Four agents worked apart first, then argued. A lead ran the tests that settled what they could not agree on. No engine
code was changed until this page was written. All times are seconds in the test video (Cucumber poha, 228 s, Hindi).

| Agent | Job | Starting position |
|---|---|---|
| Proposer | Design the engine | One strong reading of words and pictures, then a second look at the whole video, then plain code |
| Critic | Break it | The reading is right. The second look finds errors and the code throws them away |
| Vision | What can actually be seen | Cheap signals are no better than a clock. A blind look has the times, the reading has the names |
| Reliability | Scoring, cost, failure | Trust witnesses, not the model's own confidence. One spending limit per recipe |

## Round 1: what they found

- **Old engine:** named 36 small pictures without hearing her, then matched names to words. A name match beat time, so
  "cucumber" said at 40 took the green chillies at 129. Everything after that inherited the error.
- **First rebuild (one joint reading):** right foods, right steps, but four wrong pour times marked "sure".
- **Free measurements:** motion, colour change, shot cuts and sound found 2 to 7 of 13 pours in about 26 guesses. Guessing
  at even intervals finds 6.6. They are not evidence of a pour.
- **A lead's mistake, corrected:** the reference times said lemon went in at 178.5. Full-size frames show three pours: a
  pale powder (178.5, "a quarter spoon" of a food whose name the transcript lost), lemon off a spoon (180.5 to 183.5), and salt
  (184.5). Everyone, including the lead, had missed the first.

## Round 2: criticism, rebuttal, alternatives

| Question | Proposer | Critic | Outcome |
|---|---|---|---|
| Look everywhere, or only where in doubt? | Everywhere | Only in doubt | **Everywhere.** The critic conceded: nobody claimed the powder, so nothing marked it doubtful |
| Tell the second look which foods to expect? | Yes | No | **No.** The proposer conceded: with a list it "saw" mustard that was never added |
| Pair foods and pours strictly in order? | Yes | No, cooks narrate ahead | **Order is a preference, not a rule.** The proposer conceded |
| Hand-set matching weights? | Yes | They fit one video | See the third test below |
| A spoken amount with no food name? | Nameless slot, one question | Agreed | **Agreed** |
| Keep the tool-using case agent? | No | No | **Removed.** It chose a wrong pour with 0.9 confidence |
| Native video models, hand tracking, sound classes? | No | No | **No.** 1 frame a second, no Indian languages, or no better than chance here |

## Tests that decided it

| Test | Cost | Result |
|---|---|---|
| Blind scan of the whole video, Haiku, 9 large tiles a picture, 2 a second | $0.110 | 12 of 14 moments, start times within 1 s except one. Missed powder and lemon |
| Same, Sonnet, 16 smaller tiles | $0.174 | 10 of 14. Missed the first poha, powder and lemon |
| Sonnet told the three foods and her words, asked to find each | $0.041 | All three wrong: her words pulled the answer to 185 |
| Haiku, describing each tile of that stretch | $0.016 | Wrong |
| **Sonnet, told nothing, describing each tile of that stretch** | $0.050 | **All three: white food tipped in at 178.5, a steel spoon above the pan at 181.5 to 183.5, salt at 184.5** |

So: the cheap model with larger tiles for the whole video; the strong model, told nothing and made to go tile by tile, only
for the stretches where a food is still missing.

## Adjudication

1. **Evidence first, then reading.** The scan's pours are handed to the reader, which links each food to a pour. This
   replaces the hand-set matching weights both sides distrusted: the reader understands her language and the order she
   tells things in; the scan cannot be led, because it knows nothing.
2. **Code checks the links.** A food with no pour, or two foods claiming one pour, is unsettled.
3. **A close look settles them**, tile by tile, at most three stretches. Code hands the moments found to the waiting foods
   in the order she names them. If nothing is found, the food stays in the recipe at the moment she says it.
4. **Confidence comes from agreement**, never from a model's own number.
5. **A question is asked only when the answer is in neither** the words nor the pictures.

**Rejected, with reasons:** scan with Sonnet (more money, fewer found); matching by embeddings (it never changed an
answer); asking twice and voting (both runs agreed on the same wrong time); a multi-agent engine in production (more calls,
no measured gain). The agents were useful for the decision, not for the product.
