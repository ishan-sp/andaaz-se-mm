# Interface

**Goal:** someone with a video and no cooking experience gets from upload to a cooked dish, with one thing to do on every screen.

## The journey

1. **Start page.** Five panels that move by themselves while the pan cooks beside them. They can be paused or chosen. The main action is uploading a video.
2. **Upload**, then progress.
3. **The recipe** (`/recipes/:id`). What we made, and how we helped: what she said, what we estimated from the video, what is missing. Then the ingredients with amounts, and Start cooking.
4. **Cooking** (`/recipes/:id/cook`). A guided video that fills the screen. Each step plays its own part of the short film with the amount shown as it goes in, then waits. Her tips, the flame, what to look for and timers appear with their step. With Keep playing (`?auto=1`) it is the short film.
5. **The full video** (`/recipes/:id/video`). The timeline and every correction. Most people never need it.
   **How it was made** (`/recipes/:id/making`), behind the Recipe / How it was made switch. Ten parts, one stage. The video's own frames fly from one arrangement to the next. Model answers are one tap away.

## Rules

- **Motion explains something.** An animation shows the ingredient going in or the action being done at that moment. All of it stops under reduced motion.
- **Any dish.** 151 rendered animations: whole and chopped food, pantry goods and kitchen actions. An ingredient we have no picture for pours out of a packet with its name printed on it. An action shows only when the words of the step and the food in the pan fit it; otherwise nothing does.
- **The colour comes from the dish.** Recipe cards and pages take their accent from it (`toneFor`).
- **The start page.** The pan cooks on its own loop, apart from the panels. Behind it is a jaali whose stars open near the pointer (`components/Jaali.tsx`)
- **Never skip the flame.** The short film keeps every change of heat. If she never said how high, the first cooking step says so.
- **Say where it came from.** Said, estimated and missing are always told apart. A usual amount is offered as a suggestion, never as hers.
- **Corrections stay out of the way**, but every amount can be tapped.

## Look

White, warm black, turmeric for large areas, chilli red for the main action. There is one theme. Type is Anek, drawn in India for Latin and Devanagari together. Colours are the variables at the top of `web/src/styles.css`.

## Pieces

| Part | File |
|---|---|
| The pan that cooks by itself | `components/Pan.tsx` |
| Which picture a name or an action gets | `lib/pantry.ts` |
| A movement, with the name printed on the packet | `components/Moving.tsx`, `lib/packet.json` |
| Guided video | `routes/Cook.tsx` |
| Timeline and corrections | `routes/FullVideo.tsx`, `components/Player.tsx` |
| How the pictures are made | `web/art/README.md` |

The start page and the example are public. Everything else asks for sign-in.
