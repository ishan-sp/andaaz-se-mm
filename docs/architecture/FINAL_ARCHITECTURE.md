# How a video becomes a recipe

```
 phone -> S3 -> Prepare (ffmpeg) -+-> Transcribe -> sentences ----------------+
                                  |                                           v
                                  +-> Scan: told nothing, finds every pour -> Read: words + pictures + pours -> steps
                                                                              |
                                                          Check in code: does each food have its own pour?
                                                                              |  no
                                                          Close look: that stretch only, told nothing
                                                                              v
                                              Measure -> Write -> Check every number -> Publish
```

Step Functions runs it. Every box is a Lambda function; nothing runs when nobody uploads. Each stage saves its result in S3,
so a retry pays only for what is missing.

## The one idea

A model that knows the recipe sees what it expects. A model that knows nothing sees what is there, but not what it is
called. So **one watches without knowing, one reads with everything, and plain code checks that they agree.**

| Stage | File in `backend/src/andaaz/engine/` | Model | What it decides |
|---|---|---|---|
| Scan | `scan.py` | Haiku 4.5 | When something lands in a vessel. Two frames a second, nine large tiles a picture. Not told the dish, her words, or what to expect |
| Read | `read.py` | Sonnet 4.6 | Steps in order, each food and which pour is its own, amounts, signs of readiness, flame. About five minutes of video at a time, cut at a pause |
| Align | `align.py` | none | Drops anything that points at words or moments that do not exist. Reads amounts from her words. Finds where one step ends: never inside a word, rarely inside a sentence, never between a food and its pour |
| Settle | `settle.py` | Sonnet 4.6, at most 3 calls | A food with no pour, or two foods on one pour, gets a tile-by-tile look between its neighbours. Moments found are given out in the order she names the foods |
| Reconcile | `reconcile.py` | none | Corrections she makes, repeats, two different amounts for one food |
| Measure | `measure.py` | Sonnet 4.6 | Amounts she never said, only against something of known size |
| Write | `compose.py`, `audit.py` | Sonnet 4.6 | Plain sentences with empty slots. Code fills in the amounts. A sentence with a number she never said is dropped |
| Cut | `view.py` | none | Clips of whole sentences with the whole pour, no second shown twice. The short film gives every step a share |

## How sure we are

Confidence never comes from a model's own number.

| Evidence | Confidence | What the cook sees |
|---|---|---|
| The reader and the scan agree, and no other food claims that pour | 0.95 | Stated |
| Found by the close look | 0.85 | Stated |
| She said it, nobody saw it | 0.6 | In the recipe, at the moment she says it |
| The reader thinks it saw a food nobody named and the scan did not | 0.55 | Left out, and asked about |

A question is asked only when the answer is in neither the words nor the pictures: an amount nobody can judge, a pour with no
name, two amounts for one food.

## What is not special-cased

No food, creator, dish, timestamp or clip boundary appears in a prompt or a rule. Two tables are general: Indian-language
number and measure words (`numbers.py`), and common second names for the same food (`reconcile.py`), such as gajar and carrot. The tests
use made-up kitchens, so the recordings we looked at cannot leak in.

## Languages

Hindi, English, Tamil, Telugu, Kannada, Malayalam, Marathi, Bengali, Gujarati, Punjabi.

- Amazon Transcribe can follow a cook who switches inside a sentence only between Hindi, English, Tamil and Telugu.
- For the other six, the recording is sent as that one language. English words in it usually survive, spelled in that script.
- Amounts are read by code in all ten. The reading itself does not depend on the language.
- Really tried on recordings: see [EVALUATION_REPORT.md](EVALUATION_REPORT.md). The rest are supported, not proven.

## When things fail

| Failure | What happens |
|---|---|
| Part of the scan fails | Tried again, then shown as a gap |
| The whole scan fails | The reader still has pictures of its own. Its times count as less sure |
| Transcribe fails, or nobody speaks | The recipe comes from the pictures |
| A part of the reading fails | Tried again. Parts already read are kept and not paid for twice |
| The writer or its check fails | The reader's own sentences are used, made to pass the same check |
| The spending limit is reached | The stage stops, and what is missing is shown as a gap or a question |
| There is no cooking in it | Turned down in plain words |

## Decided against

An agent with tools in production, voting between runs, embeddings for matching, native video models, hand tracking, sound classes.
Reasons and measurements: [AGENT_DELIBERATION.md](AGENT_DELIBERATION.md).
