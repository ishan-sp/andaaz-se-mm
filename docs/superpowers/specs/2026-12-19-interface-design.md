# Interface

**Goal:** a first-time visitor understands the product in four screens of scrolling, and can then use a real recipe without an account.

## Rules

- **Motion explains something.** The pan cooks because you scroll. A bowl fills because you point at it, or because that ingredient is going in now. Nothing moves for decoration, nothing delays scrolling, and all of it is off under reduced motion.
- **One recipe page.** Order: get ready, cook, her way, if something goes wrong. The video stays in view and the recipe follows it.
- **Direct first, but never only.** Drag an ingredient along the timeline to correct its moment, or tap it and type. Every drag has a tap or keyboard equivalent.
- **Say where it came from.** From her, From the video and Kitchen help look different and are never mixed. An unknown amount says so.

## Look

Light is a cool milk white, dark a near-black green. Brass is for detail. Carrot orange means "do this" or "she needs to settle this". Type is Anek, drawn in India for Latin and Devanagari together. One jaali (lattice) line closes the page. Colours are the variables at the top of `web/src/styles.css`.

## Pieces

| Part | File |
|---|---|
| Scroll animation, one picture of the pan | `components/Pan.tsx` |
| Ingredient bowl, and which bowl a name gets | `components/Bowl.tsx`, `lib/pantry.ts` |
| Timeline: film strip, her voice, markers that drag | `components/Player.tsx`, `components/Filmstrip.tsx` |
| Editable sample, kept in the browser tab | `lib/sandbox.ts` |
| How the pictures are made | `web/art/README.md` |

The start page and the sample are public. Everything else asks for sign-in.

Pictures are pre-rendered because live 3D of shredded carrot and liquid would be heavy and look worse. The start page loads its text first, then at most 4.3 MB of pictures (1.5 MB on a phone), widely spaced ones first.
