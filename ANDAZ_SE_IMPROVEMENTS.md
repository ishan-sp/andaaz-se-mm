# Andaaz Se: improvements

20 December 2026, branch `improvements/andaz-se-self-evaluation`, starting from `8132ec3`. The reasons are in
[ANDaz_SE_AUDIT.md](ANDaz_SE_AUDIT.md). No new service, library, screen or agent was added.

## What changed

| Audit | Change | Where | Commit |
|---|---|---|---|
| 10 | A free benchmark: spoken amounts in ten languages, and 14 scripted kitchens where the truth is known | `evals/bench.py`, `spoken.json`, `heldout.json` | `5d8984e`, `87521a4` |
| 1, 2 | Amounts are read in all ten languages offered, with split and borrowed spoon words, quarters, halves and ranges | `engine/numbers.py` | `87521a4` |
| 3 | A garbled number, or an amount over six times the usual for the dish, is kept, marked and asked about. It is never changed | `annotate`, `compose`, `reconcile`, `questions` | `ba7a951` |
| 4 | A failed request is tried once more. Long speech is retried in halves. A spent budget is never retried | `annotate`, `observe`, `compose` | `ba7a951` |
| 9 | "Cashew nuts", "desi ghee", "full fat milk" and similar join their plain names. Milk powder stays apart from milk | `engine/reconcile.py` | `ba7a951` |
| 7 | The open questions are written in the language she spoke, and sent to her as one message | `engine/guide.py`, `AskDadi.tsx` | `481f071`, `79690fb` |
| 6 | The ask box can look at the video, and plays the moment it found | `engine/assistant.py`, `handler.py`, `RecipePage.tsx` | `ef7399e`, `79690fb` |
| 5 | A learner's pan is placed along hers: what differs, which moment it is like, what she waited for | `agents/coach.py`, `CookTools.tsx` | `ef7399e`, `79690fb` |
| 8 | The timer rings three soft bells | `Cook.tsx` | `79690fb` |
| 11 | The box gets the last question and answer, and knows what is on screen while cooking | `OneBox.tsx`, `assistant.py` | `79690fb`, `ef7399e` |
| 10 | "How it was made" ends with what the run came to: amounts from her, judged and left open, estimates refused, drafts sent back, requests that failed | `lib/making.ts` | `79690fb` |

## How the new model calls are kept honest

- **Looking at the video.** A small model decides that it needs to look. Code picks up to nine frames, by frame search, by the step it
  named, or around the moment on screen. A stronger model reads them. If it points at no frame, the answer is "I couldn't tell".
  A number read off a picture is never repeated.
- **Comparing pans.** The model only says paler or darker, wetter or drier, and which of her frames is closest. Code
  decides what that means and writes the advice. It never judges food safety. The photo is not stored.
- **Her questions.** A line is dropped if it changed a number, is not in her script, or answers a question nobody asked.
- **The usual amount.** The writer is not told her amounts, so its opinion is independent. If most amounts are far above usual, she
  is cooking for a crowd and nothing is flagged.

## Before and after

Run `cd backend && .venv/Scripts/python ../evals/bench.py`. It is free. "Before" is the same script on `8132ec3`.

| | Before | After |
|---|---|---|
| Our 82 phrases, read right | 8 | **82** |
| Our 82 phrases, misread | 5 | **0** |
| 72 phrases written by a model that never saw our word lists, read right | 8 | **72** (67 at first sight) |
| The same 72, misread | 4 | **0** (1 at first sight) |
| Foods found in 14 kitchens | 20 of 21 | **21 of 21** |
| Amounts right in 14 kitchens | 8 of 17 | **15 of 17** |
| Wrong amounts shown as certain | 4 | **0** |
| Wrong amounts marked and asked about | 0 | **2** |
| Invented ingredients | 0 | 0 |
| Model requests in all 14 kitchens | 163 | 159 |

**How to read this.** The kitchens use scripted models, so they measure our code and not Claude. The same person wrote the code
and the first 82 phrases, so the 72 are the fairer test, and 67 of 72 is the fair score: the five misses were then fixed, so
that set is no longer unseen. The two amounts that are still wrong are the two that cannot be known from the recording. They are now questions.

### On the real models

Single small tries with the saved 28-second clip, about 13 cents in all for this round. They show that the requests work, not how often they are right.

| Request | Time | Cost | Result |
|---|---|---|---|
| "What kind of pan is she using?" | 4.2 s | $0.011 | A large black non-stick kadhai, with the right moment |
| "What colour is it now?" | 4.4 s | $0.011 | Bright orange, with the right moment |
| Her own last frame as the learner's photo | 4.6 s | $0.012 | Like hers |
| A pan with only ghee, against one full of carrots | 4.0 s | $0.011 | **Wrong: "like hers"** |
| Seven questions in Hindi and in Tamil | 3.0 to 4.8 s | $0.009 each | All kept |

Two faults came out of this and were fixed:

- The model called the ghee-only pan "the same", though it also pointed at her first frame. A pan like the first half of her step is now never
  "ready". The recorded answer is a test. Tried again on the model, that pan now gets "not yet".
- The first messages asked Dadi "what did *she* add?". They now say "you", and were tried again.

### One whole run on AWS

The same 28-second clip went through the deployed app: upload to recipe in **76 seconds**, 21 requests, **$0.22**, none failed. (The
earlier run took 68 seconds and $0.16.) Both real ingredients were found. Two faults showed that scripted tests could not:

- **Milk that was not there.** An emptied white bowl was "condensed milk or khoya" to one model and "white liquid (milk)" to the other, and
  that counted as agreement. Both must now give the same name.
- **Descriptions used as names**, such as "ghee clarified butter". Only the food is kept now.

Replaying that run's saved answers through the fixed code gives ghee and carrot, and asks about the milk. The fixed engine
has not read the clip again on AWS.

The deployed pan comparison failed at first, because the model ran out of room before answering. It now has more room, and was
checked again on AWS, together with the ask box.

## Time and cost

- One more request per recipe, for her questions: about $0.009 and 3 to 5 seconds. None is made if she spoke
  English or nothing is open.
- A question that needs a look costs about $0.011, and at most $0.05. Others stay free or cost about $0.003. The limit
  of 100 questions for each recipe stands. The limit of five photos a day stands.
- Nothing here bills while idle.

## Tests

All run on 20 December, offline. The backend ran again after the last engine fix, the others on `79690fb`.

| Suite | Result |
|---|---|
| Backend | 347 passed, 1 paid test left out |
| Infrastructure | 16 passed |
| Web units | 57 passed |
| Browser (Playwright) | 17 passed |
| Type check, production build | Clean |

## Deployment

Deployed on 20 December. The update held new code for the existing functions and one added permission: the API may call Titan embeddings, to find a moment
by its description. No new resource. Recipes already made keep working; frame search starts with recipes made after the update,
and older ones are looked at where the video is paused.

## What is still open

- The new engine has read one real clip. The check for unusual amounts found nothing to flag there, so a real catch is still unproven.
- The languages were checked as text. Real speech in seven of them has not been through Transcribe and the engine.
- The messages to Dadi were not read by a native Tamil speaker.
- Estimated amounts have never been checked against a kitchen scale.
- The pan comparison has been tried a few times on one dish, and can't tell apart moments a few seconds from each other. Treat it as a hint.
- The bells were not heard on a real phone.
- The failure alarm notifies nobody until an address is chosen.
