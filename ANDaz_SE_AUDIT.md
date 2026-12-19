# Andaaz Se: audit

20 December 2026, on commit `8132ec3`, before any change on this branch. What was then changed is in
[ANDAZ_SE_IMPROVEMENTS.md](ANDAZ_SE_IMPROVEMENTS.md).

**Method.** Read every backend and infrastructure module and the cooking, question, ask-box and "How it was made" screens.
Traced one video from upload to recipe, and one correction back. Then tested each suspicion against the running code
(`evals/bench.py`, free) instead of trusting the reading.

## The problem, and how well this solved it

> Film dadi cooking. Get a recipe a first-timer can follow, where every line can be traced to the moment she said or showed it.

The promise has three parts: **her** (any Indian language, her words, her habits), **true** (never invent, show doubt), and
**followable** (by someone standing at a stove).

| Part | Before this round |
|---|---|
| Her | Hindi and English only, in practice. The upload form offers ten languages. |
| True | Strong design: code decides, models propose. But two doubts were never voiced: a garbled number and an impossible one. |
| Followable | Strong cook mode. The photo comparison gave no useful advice, the timer made no sound, and the box could not look at the video. |

## What was already strong, and was left alone

- The video is watched without the words, and the words are read without the video. Code matches the two.
- The writer model can only place slots. Code fills in amounts and refuses numbers of its own.
- Each stage saves its result and has a spending cap, so a retry never pays twice.
- Corrections are a replayable log. Undo, redo and history come free.
- The agent has real choices: four tools, five uses, and it may answer "can't tell". Two models must agree on an unspoken food.

## Findings

Evidence marked *bench* is from `evals/bench.py` on the code as it was.

### Critical

| # | Gap | Evidence | Why it matters | Fix | Size, risk |
|---|---|---|---|---|---|
| 1 | Amounts are read in two of the ten languages offered | *bench*: 0/8 right in Tamil, Telugu, Bengali, Gujarati, Kannada, Malayalam and Punjabi, 1/8 in Marathi. `numbers.py` held only Hindi and English words, and split words at non-Hindi vowel signs | A Tamil grandmother who says "two spoons" gets a recipe with no amounts | Number and unit words for all ten | Medium. New words could clash; the old tests guard that |
| 2 | Common amounts are misread and labelled "She said it" | "दो टेबलस्पून" (2 tbsp) became **2 pieces**. "two table spoon" too. *bench*: 5 of 82 misread | A wrong amount with the highest trust label is the worst thing this product can do | Read split and borrowed spoon words; a unit we don't know is no longer "pieces" | Small |
| 3 | A garbled or impossible amount is shown as certain | *bench*: 4 wrong amounts shown as sure. Transcribe's confidence was stored on every word and never read. "1 cup salt" passed without comment | Same as above | Question it when the number itself was unclear, or far from usual for the dish. Never change it silently | Small |

### High impact

| # | Gap | Evidence | Why it matters | Fix | Size, risk |
|---|---|---|---|---|---|
| 4 | One failed request loses part of the recipe | *bench*: a single failure lost every amount she said in one kitchen and an ingredient in another. `annotate` and `observe` never asked twice; `compose` gave up on the first error | A passing fault should cost a second, not an ingredient | Ask once more; split long speech in two | Small. At most one extra call each, inside the cap |
| 5 | "Compare my pan" does not help | `coach.py` returned one of three fixed sentences: "Compare the color and texture with the reference" | It hands the question back to the person who asked | Place their pan along *her* pan: which moment it matches, how it differs, what she waited for next | Medium |
| 6 | The box can't look at the video | It saw only the finished recipe. Frame search (`stages.search`) was built and tested, and nothing called it | "Show me when the carrots change colour" had no answer, though the engine has every frame | The small model may say "I need to look". Code picks nine frames, the stronger model reads them | Medium. Paid, so capped and counted |
| 7 | Dadi can't read her own questions | All questions are in English, inside the app. She is neither | The one person who knows is the one person we don't reach | Her questions, in the language she spoke, ready to send | Small |

### Medium

| # | Gap | Evidence | Fix |
|---|---|---|---|
| 8 | The timer is silent | `RunningTimer` only vibrates, and iPhones ignore that | A short chime |
| 9 | One food can appear under two names | "cashew nuts" and "cashew", "desi ghee" and "ghee" stayed apart in `canonical` | More everyday names |
| 10 | No repeatable measure of the engine | One real clip with three checks | `evals/bench.py`, and a score for every real recipe |
| 11 | Follow-up questions lose the thread | Each question was asked on its own | Send the last question and answer along |
| 12 | README and handoff describe an older app | "The deployed app does not have this version yet", removed sections | Rewrite |

## Looked at, and left unchanged on purpose

- **More agents.** One agent with tools does the one job that needs judgement. A planner or a critic agent would add cost and
  delay; the checks they would do are done by code, which is right every time.
- **AgentCore Runtime.** The entry point exists (`runtime.py`) but Step Functions runs the stages. Moving now risks a working
  pipeline for a name on a diagram.
- **CloudWatch custom metrics.** They bill every month. Each recipe keeps its own numbers instead.
- **Weighing accuracy.** Estimated amounts have never been checked against a scale. That needs a kitchen, not code.
- **Speech control and reading aloud.** Her own voice is already playing.
- **Alarm with no action.** A pipeline failure raises an alarm nobody is sent. An address is the owner's choice.
