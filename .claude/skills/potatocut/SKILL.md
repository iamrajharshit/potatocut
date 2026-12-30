---
name: potatocut
description: Edit a raw talking video on this PC - cut silences and repeated takes, pick the best parts, add Hindi, English or Hinglish captions, add on-screen graphics, make a reel. Use when the user gives a video file and asks to edit, clean up, shorten or caption it.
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
- `graphics`: on-screen graphics, see below.
- `transitions`, `sounds`, `sound_volume`, `caption_sounds`: see Transitions and sounds.
- `progress_bar`: `true` shows a thin bar at the top.
- `style` and `caption_style`: how captions look, see below.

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

## Caption look

When the user asks to change how captions look, use this command. It keeps every other edit:

`potatocut style projects/<name> --font baloo --size 120 --color "#ffffff" --outline 4 --words 3`

| Option | Values |
| --- | --- |
| `--style` | `pop` (words appear one by one, or the whole box when there is a background), `highlight` (the spoken word changes colour), `clean`, `none` |
| `--font` | a name from `potatocut fonts`, or the path of the user's own font file |
| `--size` | percent of normal, 40 to 250 |
| `--color`, `--highlight`, `--outline-color` | colours such as `#ffcc00` |
| `--outline` | thickness, 0 to 12 |
| `--background` | box colour such as `#fff6e3`, or `none` |
| `--position` | `bottom`, `middle`, `top` |
| `--uppercase`, `--no-uppercase` | capital letters |
| `--words` | most words on screen at once, 1 to 8 |

- The same options work with `plan` and `edit`. The look applies to the whole video.
- `--highlight` only shows with the `highlight` style.
- `--words` splits the captions again. Corrected text is kept.
- `top` captions share space with graphics, so use it only when there are none.
- For Hindi, the user's own font must include Devanagari letters. Check `review.jpg`.
- After changing the look, render a draft and check that nothing runs off the screen or covers the face.

- To stress a word, put stars around it in the caption text: `yeh *galti* mat karna`. One word per caption at most.

## Packs, transitions and sounds

`potatocut packs` lists every caption style, title, transition and sound installed. Use only names from that list. If the user has a pack as a zip or folder: `potatocut packs add FILE`.

```json
"style": "my-pack/neon",
"graphics": [{"type": "title", "template": "my-pack/board", "start": 0.9, "end": 4.0, "text": "Slow laptop?", "sub": "3 aasan steps"}],
"transitions": [{"after": 3, "template": "basic/panels"}],
"sounds": [{"sound": "basic/ding", "at": 12.4, "volume": 0.8}],
"sound_volume": 0.5,
"caption_sounds": "all"
```

- **Caption style from a pack:** put its name in `style`, or use `--style`. `size`, `position`, `words` and `uppercase` still work. The pack decides the font and colours.
- **Title from a pack:** add `template` to a `title`. End one title before the next begins.
- **Lists, quizzes and charts:** titles marked with a number of items need `"items": ["Python", "*JavaScript*", {"text": "Rust", "value": "22%"}]`. Stars mark the right answer or the key line. Use only facts and numbers the speaker says or the user gives you. Give the viewer time to read: about 1 second per item, plus 1.
- **End screen from a pack:** `{"type": "end_card", "template": "my-pack/end", "text": "Follow for more", "sub": "@handle", "seconds": 4}`.
- **Transition:** `after` is the id of the kept segment before it. The clips do not move; the transition covers the join. Use one where the topic changes, about one every 10 seconds at most, and not on every silence that was cut.
- **Sound:** `at` is seconds in the original video. Titles, transitions and pack captions already bring their own sounds, so add extra ones only for a point worth marking.
- `sound_volume` changes all effects together, 0 to 2. The voice must stay easy to hear.
- `caption_sounds`: `all`, `star` (only starred words) or `none`. Use `star` or `none` for videos longer than about a minute, because a sound on every word gets tiring.
- **Music:** `"music": {"file": "D:/song.mp3", "volume": 0.35}`, or a pack's music such as `basic/tanpura`. It repeats, stays low under the voice and fades out. Use only music the user has the right to use.
- You cannot hear the result. Ask the user to listen to the draft.

## Graphics

Add these to `graphics`. `start` and `end` are seconds in the original video, inside a part that is kept.

```json
{"type": "title", "start": 0.9, "end": 4.0, "text": "Slow laptop?", "sub": "3 aasan steps"}
{"type": "name_tag", "start": 6.0, "end": 9.5, "name": "Name", "role": "What they do"}
{"type": "points", "start": 12.0, "end": 18.0, "title": "Kya karna hai", "items": ["First", "Second"]}
{"type": "number", "start": 20.0, "end": 23.0, "value": 16, "suffix": " GB", "label": "RAM"}
{"type": "label", "start": 24.0, "end": 26.0, "text": "Comment karo!"}
{"type": "end_card", "text": "Follow for more", "sub": "@handle"}
```

- Only show facts, names, numbers and handles the speaker says or the user gives you. Never invent them.
- Use a graphic when it makes a point clearer: a title in the first 3 seconds, points for a list, a number for a statistic. About one every 6 to 10 seconds is enough.
- Do not repeat the caption word for word. Keep titles under 30 characters and points under 28.
- `title`, `points`, `number` and `label` all sit at the top, so never show two of them at once. Check in `review.jpg` that they do not cover the face.
- Match the language of the captions.

## What it cannot do yet

Reordering clips, zooms, colour, background removal and the visual editor are planned, not built. Say so if asked.
