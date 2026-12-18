# Product layer: from engine to user

> **For agentic workers:** execute section 10 in order, test first, one commit per item. Nothing here deploys or calls a paid model.

**Goal:** after one upload, the user can go to any moment, see what went in and why we believe it, settle anything unclear, undo it, and watch a short version with the exact amounts. It works locally first.

**The problem statement:** "thoda sa" is lost when Dadi is not there. Every feature below either recovers an amount, proves it, or helps a first-timer act on it. Anything else is out.

## 1. Where we are

The engine knows far more than the app shows. On the real clip it stores 11,150 bytes of timeline, and the screen receives 1,120.

| The engine has | The API sends | The user can do today |
|---|---|---|
| Every event with start, end, look and confidence | Nothing | Nothing |
| `find`, `next`, `previous`, `state_at`: jump to any ingredient | Nothing | Only play a step's clip, one at a time |
| Evidence: her words, frames, scale reference, plain reason | A one-word label | See "Seen", with no reason |
| Four kinds of question | `amount` only | Cannot answer "did she add this?", "which moment?" or "what was this?" |
| 8 corrections with undo, redo and history | Nothing | Fill an Unknown amount, permanently. A typing mistake cannot be fixed |
| Habits ("her thoda sa is 1-2 tbsp") | Nothing | Nothing. Answers are never learned |
| Short-video cut lists | Nothing | Nothing. **No short video exists yet** |
| What was not watched or heard | Nothing | Nothing. A partial recipe looks complete |

### Problems measured on the engine, offline

1. **The short video is not short.** `compact` keeps 19.8 s of 28 s as one uncut block, because it keeps whole pours and joins anything that touches.
2. **"2 spoons... no, 3"** becomes Unknown, and the question does not mention either number.
3. **A recap at the end with a different number** wipes out an amount that was clear when she poured.
4. **"1 litre milk" poured in two parts** becomes 1 litre plus a second, unknown milk.
5. **Ghee added three times** shows three lines and no total, so nobody knows how much to buy.
6. **A dropped connection** during an edit has no safe retry.

## 2. Layers

```
Engine      Timeline (facts) + log of corrections            exists
   |        view.py reads, corrections.py changes            exists, extended in section 4
Story       story.py: one screen-ready document              new, pure code
   |
API         GET story, POST edits. Permissions, versions     changed
   |
Client      story.ts: moves through the document instantly   new
   |
Screens     Recipe, Watch, Ask Dadi, Cook                    changed, basic styling
```

**Rules between layers**

- A layer only talks to the one below it. Screens never see engine types, and the API never decides anything about cooking.
- **Decisions are made in Python. Movement happens in the browser.** Jumping to ghee needs no request, so it takes no time.
- One document feeds every screen, so two screens can never disagree.
- Every change returns the whole new document. The client never patches a recipe by itself.
- The UI redesign later replaces only the last layer.

## 3. The contract

### `GET /recipes/{id}/story`

```
Story
  title, duration, version, mode, languages
  trust        {heard, seen, confirmed, unknown: counts, open: number of questions}
  ingredients  [{key, name, total, parts, optional, additions: [id]}]       one line per ingredient
  additions    [{id, name, start, end, amount, source, status, why, quotes, frames, step_id, typical, suggestion}]
  left_out     [{id, name, why}]        "She said not to add sugar", rejected and doubtful ones
  steps        [{id, text, look_for, start, end, frame, additions, timers: [{seconds, label}]}]
  chapters     [{start, end, kind, label, id}]      what the player's track shows
  questions    [{id, kind, prompt, why, options, suggestion, start, end, effect}]
  films        {short, full, additions, doneness: {cuts, seconds}}
  gaps, notes                                       what was not seen or heard, in plain words
  history      {applied, can_undo, can_redo, entries: [{n, text}]}
  media        {video, frames: {time: url}, expires_at}
```

`status` is one of `sure`, `check`, `ask`. It is the only thing a screen needs to decide how strongly to show something.

### `POST /recipes/{id}/edits`

`{version, key, action}` where action is one correction, an answer to a question, `undo`, `redo`, or `restore` to a version. Returns the new Story.

- **`version`** must match, otherwise 409 with the latest Story, so nobody overwrites a family member's change.
- **`key`** is made by the client per action. Sending the same one again returns the same result, so retrying after a dropped connection is safe.

### Storage

- The timeline in S3 never changes after publishing. Corrections are stored as a small log in the recipe's DynamoDB row, saved in one conditional write together with the version and the readable recipe.
- After 30 days the video and timeline expire. The recipe stays readable. Editing then says why it is closed.
- The existing `GET /recipes/{id}` and `/answers` keep working, and `/answers` goes through the same code.

## 4. Ambiguity: what we settle, what we ask, what we leave

**Order of trust:** a person's answer, then her words at the moment she pours, then her words elsewhere, then what the video shows, then a question. "Usual" amounts are never an answer.

| What happens naturally | Decision |
|---|---|
| Same ingredient, same amount, said twice | One addition. Built |
| Added at different times | Separate additions, plus a **total**. Units are added only when they convert exactly; otherwise "2 tbsp + 1 unknown" |
| "2... no, 3", both near the pour | **Ask, with both numbers as buttons.** We do not guess which she meant |
| Amount at the pour, different number in a recap | Keep the one at the pour, mark it `check`, and show both quotes |
| "1 litre", poured in parts | **Ask:** "Is this part of the 1 litre, or more?" One tap merges or separates |
| Said, never seen | Included as `check`. "She said it, the video does not show it" |
| Seen, never said | Included if two models agree independently, otherwise asked. Built |
| "Cheeni mat daalna" | Never in the recipe. Listed under "Left out", so it is visible |
| Optional | Labelled optional, not counted in totals |
| Words and video disagree about when | `check`, with both moments playable |
| Unknown ingredient | Asked, with the clip |
| Her katori | Converted to ml only if the user saved its size. The original stays visible |
| "Thoda sa" with two earlier answers | Pre-filled and labelled "she usually means". Never applied by itself. Built, now connected |
| Part of the video dark, silent or not watched | A visible gap on the track, and a note above the recipe |

**Not handled, and we will say so:** two dishes in one video, "ghee ya tel" as a real alternative (we keep the first one heard), percentages of an earlier amount ("half of the rest"), and whether a recipe is safe to eat.

**Questions are limited to 7 and sorted by how much they change the recipe.** Amounts already settled are never asked again.

## 5. What the user can do

**First** = built now. **Next** = after the UI redesign, or needs a paid check.

| Job | Features | |
|---|---|---|
| **Find a moment** | Tap an ingredient, step or chapter to go there. Next and previous addition. Type "doodh" or "milk" to filter. What is in the pan right now | First |
| | Find by picture: "when it turns golden" (engine ready, a small model cost per search) | Next |
| **Believe it** | Tap any amount: her words, the frames, what it was measured against, and the clip | First |
| **Settle it** | All question kinds, one at a time, with the clip playing. Skip is always allowed | First |
| **Fix it** | Change an amount, rename, wrong moment, not added, add a missing one, merge two. Undo, redo, history | First |
| **Watch it short** | A short film that plays only the moments that matter, with the amount on screen, always using the latest corrections | First |
| | Save it as an MP4 | Next |
| **Cook it** | One step at a time, timers pre-set from her words, "look for" cue with her pan as the picture, scale 1/2x to 4x, screen stays awake | First |
| **Keep it** | Shopping list with totals, copy and print | First |
| | Share link for family | Next |
| **Trust the wait** | Real stage names, time passed, safe to leave the page, plain reason if it fails, retry without uploading again | First |

### The short film

It is a list of cuts over the original, played one after another. It costs nothing to make, and a corrected amount shows up immediately. Saving an MP4 later uses the same list.

- **Order:** steps in cooking order, not the order she remembered them. Within a step: what goes in, the action, then the sign that it is done. An addition she forgot to mention until later is shown where it went in.
- **Length:** an addition gets at most 6 s. A long pour keeps its first 3.5 s and last 2 s. Waiting is cut and replaced by a caption such as "5 min later". Nothing cuts through a word of a doneness cue.
- **Target:** at most 90 s, or half of the original if that is shorter. If it does not fit, `check` items are never the ones dropped silently: the film says how many moments it left out.
- **On screen:** amount and name. Unknown amounts say "amount not known", never a guess.

## 6. Screens

Basic styling now. The structure is what we are designing.

- **Recipe** (the hub). Player on top, with a track of chapters under it. Ingredients with totals, steps, then the rest. On a phone the player shrinks and sticks while scrolling.
- **Moment sheet.** Opens over the recipe from whatever was tapped: clip, evidence, and edit actions. The recipe behind it keeps its place.
- **Ask Dadi.** One question at a time, "2 of 5", with the clip. Ends with what the answers changed.
- **Cook.** Full screen, large targets for messy hands.
- **Processing.** A list of stages, filled in as they finish.

## 7. UX principles, as decisions

Grouped, because many of them lead to the same decision. Each one can be checked on the finished screen.

| Principles | Decision here |
|---|---|
| Proximity, common region, chunking | An amount, its evidence label and its play button are one block. Steps hold their own ingredients |
| Hick, progressive disclosure, Tesler | Each addition shows name, amount and label. Evidence and editing are one tap deeper. The engine carries the complexity: it picks the order of questions |
| Jakob, recognition over recall | Standard video controls and keys (space, J, L, arrows). Frames beside names |
| Von Restorff, visual hierarchy | Only `ask` and `check` stand out. `sure` stays quiet. One primary button per screen |
| Signifiers, label clarity | Everything playable shows a play icon and its length. Buttons name the result: "Save 2 tbsp" |
| Feedforward | Questions say what will change: "Updates step 2 and the total" |
| Poka-yoke, inline validation, Postel | Accepts "1/2", "0.5", "aadha" and "2-3". Units are picked, not typed. Errors appear at the field once it is left, not while typing |
| Control and freedom, direct manipulation | Undo after every change, no "are you sure" except for deleting the recording. Drag on the track, drag its edges to fix a moment |
| Doherty, optimistic response | Moving is instant. Saving shows the new value at once and puts it back, with a reason, if it fails |
| Spinner delay, skeletons, visual stability | Nothing shown under 300 ms, then a skeleton of the real layout. Space for the player is reserved, so nothing jumps |
| System status, labour illusion | Real stages with real results ("Found 6 ingredients"). Never a fake progress bar |
| Goal gradient, peak-end | "2 of 5" in Ask Dadi. It ends on the finished recipe and the short film |
| Change blindness | A changed amount is marked briefly and announced to screen readers |
| Fitts, frequency of use | Targets of at least 44 px, 56 px in Cook. Next step sits under the thumb |
| Illusion of completeness, sticky headers | The next section always peeks in. Headings stick |
| Spatial model, shared element, origin awareness, object constancy | The moment sheet grows from the tapped row and closes back into it |
| Interruptible motion, fast closing, timing curves, stagger, common fate | 200 ms to open, 120 ms to close, transform and opacity only, can be reversed midway. Lists stagger once |
| Scroll snap, inertia, rubber banding, fling | Native scrolling. Snap only in Cook's steps. We never take over the page's scrolling |
| Menu aim, hover delay | No hover menus, because phones have no hover. Hover on the track previews a frame after 150 ms |
| Aesthetic usability, elevation, shape morphing | One elevation level, for the sheet. Saved for the UI redesign |
| Anticipation, follow through, arcs, squash and stretch, secondary action, solid drawing, exaggeration | Saved for the 3D redesign, and only there. A person cooking needs speed, not bounce |

With "reduce motion" on, all movement becomes a fade. Everything works by keyboard.

## 8. When something goes wrong

| What | The user sees |
|---|---|
| Offline while viewing | The recipe stays usable. "Changes will need a connection" |
| A save fails | The value goes back, the reason is shown, and their input is kept with "Try again" |
| Someone else changed it | Latest version loads, their edit is offered again |
| Video link expires (15 min) | A new one is fetched, and playback continues at the same second |
| Video or frame missing | The recipe works without it. Play buttons explain why they are off |
| Timeline missing or from an older engine | The old recipe view opens, read-only, from the saved recipe |
| A question or item no longer exists | "Already settled", and the next question opens |
| Not a cooking video | The engine's plain reason, instead of today's generic "couldn't be prepared" |
| Part of a screen crashes | Only that part is replaced by a message. The recipe stays |

## 9. Running it locally

One command starts the API and web app on this machine, with **no AWS and no cost**: `python -m andaaz.local`.

- It runs the real API code with a local database and a local folder instead of DynamoDB and S3. The video can be seeked like the real one.
- It opens with the saved real run of the 28 s clip. Footage stays in an ignored folder, never in Git.
- An upload runs the real video preparation, then stops and says the models are off. It never pretends to understand a new video. `--live` would turn on paid models, and needs approval each time.

## 10. Order of work

Each item ends with something usable. Tests are offline. Only tests for the part that changed run while building, and everything runs once at the end.

1. **Engine fixes** for section 1: totals, conflicting amounts, parts of one amount, a short film that is really short. Two new question kinds: `which_amount`, `same_or_more`.
2. **`engine/story.py`** and its contract. Checked against the 2,000 random kitchens: every id resolves, no amount without a source.
3. **API:** story, edits, safe retries, history, learning. Failure reason sent to the browser.
4. **Local server.**
5. **`story.ts`** with moving, filtering, scaling and film playback logic.
6. **Screens:** Recipe with track and moment sheet, then Ask Dadi, short film, Cook, processing.
7. **One walk through everything** in a real browser, on desktop and phone size, checked against sections 7 and 8.

**If time runs short,** items are dropped from the end of this list, in this order: adding by dragging on the track, history list, print. Feature freeze is 19 December, 23:59.

**Files.** Changed: `engine/{reconcile,questions,corrections,view,contracts}.py`, `api/{handler,store}.py`, `infra/stack.py` (two routes and read access to the timeline, not deployed), `web/src/`. New: `engine/story.py`, `local.py`, `web/src/lib/story.ts`, and the new components.

## 11. Cost

**$0.** No deploy and no model calls. When it works locally, one deploy puts it live, and that is asked for separately.

## 12. What was built differently

Items 1 to 7 are built and checked locally. Not deployed.

- **No `--live` flag.** The local app cannot call paid models at all, which is safer than a flag.
- **Moving an addition:** play or scrub to the moment and press "Use the moment on screen". Dragging the edges of a block on the track is not built, and neither is the hover preview.
- **Left for the UI redesign:** snapping between Cook steps, staggered lists, sticky section headings, results beside each processing stage ("Found 6 ingredients").
- **Added:** running timers survive a reload.
