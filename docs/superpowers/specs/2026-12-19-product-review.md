# Product review: give it a video, get everything

Status: sections 5A, 5B and 5C are built and checked locally, not deployed. The evaluation below describes the app before that. Evidence comes from the saved run of the 28-second clip and from reading the code.

## 1. What the product is

**Problem.** Family recipes live in one person's hands. She says "thoda sa" and shows the rest. When she isn't there, the dish is lost. A video alone doesn't fix that: you can't cook from it without pausing, rewinding and guessing.

**Who it is for.** First the grandchild cooking it alone for the first time. Second the family member who films. Dadi never needs to use the app.

**The job.** "When I want to make her dish without her, give me everything I need to get it right, so I don't have to call, search or guess."

**The promise, in one line.** *Film her once. Get everything you need to cook it her way.*

**What makes it ours.** Any chatbot can write a gajar ka halwa recipe. Only this one is *hers*, and it can show the second where each line came from. A feature that weakens "hers" or "show me" is the wrong feature.

## 2. What we have, judged honestly

| Area | Verdict | Why |
|---|---|---|
| Amounts with a source | **Strong** | Heard, Seen, Confirmed and Unknown are kept apart. This is the core, and few recipe tools do it |
| Asking instead of guessing | **Strong** | One question at a time, most useful first |
| Jumping to the moment | **Strong** | Every ingredient and step plays its clip |
| Cook mode | **Good** | Timers, scaling, one step at a time |
| Making sense of what it saw | **Weak** | Shows raw detections, not what a cook would say happened |
| Completeness | **Weak** | No time, servings, preparation, tools, heat or tips. The user still has to search elsewhere |
| Correcting | **Weak** | Five ways to edit in one panel. Powerful, but it asks the user to think like our database |
| First look | **Weak** | The player, a track, a slider, chips, badges, a search box and a question compete. Nothing says "here is your recipe" |

**In one sentence:** the evidence is excellent, but we show the evidence where we should show the recipe.

### What the real clip shows

| On screen | In the video | Cause |
|---|---|---|
| Three carrot blocks on the track, "Pour 1, 2, 3" in the panel | One bowl tipped into the pan, from about 10.5 to 18.5 s | The engine already has **one** carrot addition. The screen draws each camera detection as its own event |
| 300-500 g carrot | Measured while the bowl was still being emptied. The engine's own note says "still more on the plate" | Frames are picked around the **first** detection, not after the last one. The amount is probably too low |
| 6.5-10 ml ghee | A spoonful of solid ghee | Nobody cooks in "6.5 ml". It should read "about 1½-2 tsp" |
| 2 ingredients | The opening shot lays out carrots, milk, sugar, ghee, cardamom, nuts and what looks like mawa | We only record what goes **into** the pan, so we miss the best frame in the video |
| A finished-looking recipe | The excerpt stops while the carrots are frying | We never say the video ends before the dish is done |

The last two matter most. A first-timer would fry some carrots and stop.

## 3. Principles we hold ourselves to

| Principle | What it decides here |
|---|---|
| **Jobs to be done** | The job is cooking it right alone. Editing, tracks and evidence only serve that |
| **Outcome over output** | Success is a first-timer finishing the dish without leaving the page, not the number of features |
| **One core value, reached fast** | The first screen after upload is the recipe, complete and readable. Evidence is one tap away |
| **Trust is the product** | Never mix her knowledge with general knowledge. Label both |
| **User's words, not the system's** | "Carrots, all at once" and not "3 events" |
| **Progressive disclosure** | Recipe, then why, then change. Never all three at once |
| **Good defaults over settings** | Decide for the user whenever the evidence is clear. Ask only if the answer changes the dish |
| **Tesler's law** | Complexity we can't remove belongs in the engine |
| **Kano** | Must work: correct ingredients, amounts, steps. Expected: time, servings, tools. Delight: her tips in her own voice |
| **80/20** | Most corrections will be "wrong amount", "wrong thing" or "didn't happen". Make those three instant |
| **Reach x impact x confidence / effort** | Used to order section 5 |
| **Kill criteria** | If a feature needs explaining in the demo, simplify it or cut it |
| **Scope discipline** | Use data we already pay for before collecting more |

## 4. What it should be

**One page with five parts, always in this order.** Nothing lives anywhere else.

1. **At a glance:** time, servings, how many ingredients, and whether the video covers the whole dish.
2. **Get ready:** each ingredient with amount and preparation ("grated"), tools, shopping list.
3. **Cook:** steps with heat, time, what to look for, and her tip for that step.
4. **Her way:** tips, warnings and reasons, in her words, each playable. The part no website has.
5. **If something goes wrong:** common problems and swaps. Clearly marked as general kitchen help, not hers.

The short film and Cook mode are two other ways to go through the same five parts, not extra places to look.

**Three kinds of information, never mixed:**

| Label | Meaning |
|---|---|
| **From her** | She said it or someone in the family confirmed it |
| **From the video** | We worked it out from what is visible |
| **Kitchen help** | General knowledge, added so you don't need to search. Never changes her recipe |

## 5. What to build

### A. Make what we have right (first, and free to build)

1. **One action, one entry.** Pours of the same thing become one addition when nothing else goes in between and the pauses are short. The track shows one block, the panel one clip: "0:10-0:18, added in parts". If another ingredient or a long wait comes between, as with ghee at the start and again at the end, they stay separate.
2. **Measure the finished pour.** Look at the frames after the last part went in, and at the bowl before and after.
3. **Kitchen amounts.** "About 1½-2 tsp" instead of "6.5-10 ml". The exact estimate stays one tap away.
4. **Simple correcting.** Tap an amount and change it in place. Everything else sits behind one "Something's wrong" with three answers: *different ingredient*, *didn't happen*, *different time*. Joining is suggested by the app instead of being a tool to find.
5. **Calmer recipe.** An ingredient added once is one line with no chip. Only doubtful things get a colour.

### B. Make it complete (new content, little extra cost)

6. **Read the spread.** Recognise ingredients laid out before cooking. Use them to name unclear additions, to fill the shopping list, and to say "Sugar was on the counter, but we never see it go in".
7. **Her way.** The speech is already read for ingredients, times and signs of readiness. Also pick out tips, warnings, reasons, heat ("dheemi aanch"), preparation, tools and servings. Same model call, slightly longer answer. Code checks that each one points at words she really said.
8. **At a glance.** Total time from her spoken times, with gaps stated. Servings only if she says so, otherwise estimated and labelled.
9. **Does the video cover the whole dish?** If it starts late or stops early, say so at the top. This is the most important safety net for a first-timer.
10. **Kitchen help.** Per recipe: what can go wrong, how to rescue it, swaps, how to store it. One extra model call, always labelled, never mixed into steps.

### C. Make it intelligent (one feature, not five)

11. **One box: find, ask, fix.** It replaces the search field. The user types normally:
    - "when does the milk go in?" plays the moment
    - "can I use oil?" answers from her recipe first, then from kitchen help, labelled
    - "ghee was 3 spoons, not 2" shows the change and waits for one tap to accept

    It can only use actions the app already has, so it can't invent an edit. This answers the complexity of editing: say what is wrong and the app finds the right tool. Estimated at under 1 cent per question; not measured.

### Order

| | Value | Effort | Needs paid checks |
|---|---|---|---|
| 1 One action, one entry | High | Small | No |
| 3 Kitchen amounts | High | Small | No |
| 4, 5 Simple correcting, calmer recipe | High | Medium | No |
| 9 Whole-dish check | High | Small | Yes |
| 2 Measure the finished pour | High | Small | Yes |
| 6 Read the spread | High | Medium | Yes |
| 7, 8 Her way, at a glance | High | Medium | Yes |
| 10 Kitchen help | Medium | Small | Yes |
| 11 One box | High in a demo | Medium | Yes |

Items 2, 6, 7, 9 and 10 can share the same test run of the short clip, which cost about $0.16 last time.

**If time is short, stop after 9.** That already makes the recipe right, complete and easy to explain. Item 11 is the best extra for the demo. Item 10 is the first to drop.

## 6. What we will not build

| Idea | Why not |
|---|---|
| Nutrition, calories, allergen warnings | Estimated amounts make them wrong, and a wrong allergen claim can hurt someone |
| Meal planning, grocery delivery, social feed | A different product |
| Dadi's cloned voice or avatar | Her real clips are better and more honest |
| A general cooking chatbot | Removes the only thing that makes us different |
| A video editor | The short film makes itself |
| More edit tools | The goal is fewer |

**Later, when people use it:** family share link, comparing two recordings of one dish ("she used less sugar this time"), a family cookbook, saving the film as a file.

## 7. How we would know it works

| Question | Measure | Target to test |
|---|---|---|
| Is it complete? | A first-timer cooks without opening another app | 4 of 5 people |
| Is it right? | Corrections per recipe | 3 or fewer |
| Is it understandable? | A new person explains the page after 10 seconds | 4 of 5 people |
| Is correcting easy? | Time to fix a wrong amount | Under 10 seconds |
| Is it trusted? | People open the evidence at least once | More than half |

The targets are starting guesses, not data. Testing with even three people before the demo would teach more than another feature.

## 8. Risks

- **Grouping too much.** Two real additions could be joined. Rule: never across another ingredient or a long wait, and never when she says "aur" (more) with a new amount.
- **Laid out does not mean used.** Things from the spread never enter the steps by themselves. They are listed separately or asked about.
- **More content, more places to be wrong.** Every tip must point at her words. Kitchen help is always labelled.
- **Only one real clip has been tested.** It is 28 seconds long. Long videos, other dishes and other languages are unproven. This is the biggest open risk, above any missing feature.
- **Cost per recipe.** $0.16 for 28 seconds, capped at $2.50 per video. The price of a 20-minute video is not yet measured, so it is too early to set a price for customers.
