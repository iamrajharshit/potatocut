---
name: potatocut
description: Edit a raw talking video on this PC - cut silences and repeated takes, pick the best parts, add Hindi, English or Hinglish captions, make a reel. Use when the user gives a video file and asks to edit, clean up, shorten or caption it.
---

# Editing a video with PotatoCut

Run commands from the repository folder. On Windows use `.venv\Scripts\potatocut`, elsewhere `.venv/bin/potatocut`. If it is missing, run `scripts/setup.ps1` first, then `potatocut doctor`.

Never change, move or delete the user's original video.

## Steps

1. **Plan.** Pick the language the person speaks:
   `potatocut plan "VIDEO" --lang hi|en|hinglish [--format reel] [--style highlight]`
   This writes `projects/<name>/timeline.json`. It stops if a plan exists; use `--force` only if the user agrees to lose their edits.
2. **Read the whole timeline.json**, then improve it (rules below). Save it as UTF-8.
3. **Check:** `potatocut check projects/<name>`
4. **Draft:** `potatocut render projects/<name> --draft`. Add `--low-memory` on a PC with 8 GB RAM.
5. **Look at `review.jpg`.** Fix captions that cover a face, run off the screen or show the wrong text. Then tell the user what you cut and why, and ask for changes.
6. **Final:** `potatocut render projects/<name>`, only after the user is happy with the draft.

## Editing timeline.json

All times are seconds in the original video. Change only these:

- `segments[].keep`: `false` cuts that part. Say why in `reason`.
- `segments[].start` and `end`: trim or extend. Segments must stay in order and must not overlap.
- `captions[].text`: what appears on screen. Leave `start`, `end` and `times` alone.
- `format`: `original` or `reel` (1080x1920, cropped to the middle).
- `style`: `pop`, `highlight`, `clean` or `none`.

## Choosing what to keep

- Cut false starts, repeated takes, off-topic parts and anything said to the camera operator.
- For a short reel, open with the strongest line, keep one idea and finish on a complete sentence. The order of segments cannot change yet, so choose a run that makes sense in order.
- Never cut in a way that changes what the person meant.
- Segments marked "looks wrong" have unreliable text. Tell the user which seconds to listen to; do not guess.

## Captions

- **Hindi:** keep Devanagari. Fix spelling from context.
- **Hinglish:** write Hindi words in Roman letters the way people text ("aaj ka video bahut interesting hai") and keep English words in normal English spelling.
- **English:** fix names and punctuation.
- Fix only what was misheard. Do not reword the speaker. When unsure about a name or number, ask.
- Keep each caption to about 28 characters.

## What it cannot do yet

Reordering clips, zooms, transitions, music, sound effects, colour, background removal and the visual editor are planned, not built. Say so if asked.
