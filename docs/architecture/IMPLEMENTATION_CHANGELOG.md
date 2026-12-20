# What changed

## Engine (`backend/src/andaaz/engine/`)

| File | Change |
|---|---|
| `scan.py` | New. Watches the whole video without knowing the recipe. Also holds the tile-by-tile close look |
| `read.py` | New. One reading of words, pictures and pours into steps. Keeps finished parts across retries |
| `align.py` | New. Checks the reading against real words and moments, reads amounts, finds step boundaries |
| `settle.py` | New. Finds the foods nobody placed, or that were placed on top of each other |
| `annotate.py`, `observe.py`, `investigate.py` | Removed. They read words and pictures apart, and an agent guessed at the rest |
| `stages.py` | New order, new spending limits. What a failed try cost counts towards the limit |
| `reconcile.py` | Follows the links the reading made. Words she took back no longer claim another moment |
| `audit.py`, `compose.py` | The writer edits real sentences. One bad number costs a sentence, not the recipe |
| `view.py` | Clips of whole sentences that never overlap. The short film covers every step, up to 2 minutes |
| `questions.py` | Never asks whether she added something she says she added. Can ask for a food whose name was lost |
| `making.py` | "How it was made" follows the new stages |
| `contracts.py` | Version 4 of the saved document. Versions 2 and 3 are still read, and can be read again |

Fixed after the Kannada video: "one five kilo" means about five, a step's clip shows the work and not the talk, no weight is
guessed from part of a heap, a quarter of an hour reads as 15 min, and questions reach her in her language even when only one
language was spoken. The list and the step now show an amount in the same words.

## Around it

- `transcript.py`: languages that Transcribe cannot mix are sent one at a time.
- `workflow.py`, `api/handler.py`: recipes from the older engine offer "Read it again". A new reading starts without old corrections.
- `infra/stack.py`: each stage may call only the models it uses. The speech stage calls none.
- `evals/bench.py`: scripted kitchens for the new engine, with two new ones (pinches the scan missed, a name that was lost).

## Website

- The method is on the recipe page: number, title, sentence, flame, sign of readiness, and the clip. No menu to open. It prints in full.
- Cooking: one clip fades into the next, with no repeats and no words cut.
- Plurals ("2 spoons"), and preparation in the name ("grated carrot").
- The upload button lines up with the drop area.
- "How it was made": Watch, Match and Look again show the new stages.
- "See an example" opens two ready recipes for guests: gongura pulihora, from a real video, and gajar ka halwa, now with a voice.
- Gone: notes about the engine's insides, and the line about things on the counter.

## Not changed

Sign-in, uploads, storage, the user pool, the table, other people's recipes, and the corrections and undo.
