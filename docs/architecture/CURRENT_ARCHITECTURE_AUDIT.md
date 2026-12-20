# What was there before, and what was wrong with it

State of the engine at commit `c93f181`, judged on one real recording: Cucumber poha, 228 s, Hindi, voice added mostly
while cooking. The truth was written by hand from full-size frames and the sound.

## How it worked

| Stage | What it did | Model |
|---|---|---|
| Prepare | ffmpeg: small video, sound, a frame every half second, motion and loudness | none |
| Transcribe | Her words with times | Amazon Transcribe |
| Speech | Read the words alone, in blocks of 500, for steps and foods | Haiku 4.5 |
| Vision | Looked at sheets of nine frames, one a second, then closer where something moved; named each food | Haiku 4.5 |
| Resolve | Scored every spoken food against every seen pour (name x time x confidence), then sent doubtful cases to an agent with tools | code, Sonnet 4.6 |
| Measure | Judged amounts she never said | Sonnet 4.6 |
| Compose | Wrote each step around checked amounts | Sonnet 4.6 |

## What went wrong, with the cause

| What the user saw | Cause |
|---|---|
| Foods placed at the wrong moment | Pictures were named without the words. Cucumber, chilli and curry leaves look alike when small and green. A name match counted for more than time, so "cucumber" said at 40 s took the chillies at 129 s |
| Questions about foods that clearly went in | A food the pictures missed became "Did she add this?", though she says she did |
| Steps and clips did not belong together | Steps were cut from the words only. The pictures followed other boundaries |
| Clips overlapped, repeated and cut sentences | Each clip was widened on its own, with no rule across clips and no notion of a sentence |
| "Cook as shown" instead of a recipe | The writer saw a list of foods per step and not what she does between them |
| The method was hidden behind a menu and missing from print | Page layout |
| Upload button out of line | Page layout |
| Cost $0.86 for 58 calls | Many small looks, each too small to show a pinch of salt |

Score against the truth: **3 of 18 checks passed** (the checks are in [EVALUATION_REPORT.md](EVALUATION_REPORT.md)).

## What was kept, because it works

Upload, sign-in, per-user storage, Step Functions, ffmpeg preparation, reading amounts from words in code (ten languages),
corrections with undo, amounts judged against things of known size, and the rule that a number in the recipe must come from her
words, from a checked estimate, or from a person.

## Found on the way

- Any two ticked languages were sent to Transcribe as a mixture. It can only mix Hindi, English, Tamil and Telugu of our
  ten, so Kannada with English could not work. Fixed.
- A finished recipe made by an older engine could not be read again. Fixed.
- Old corrections would have been applied to a new reading of the same video. Fixed.
