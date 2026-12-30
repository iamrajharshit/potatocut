---
name: potatocut-story
description: Make a narrated story video on this PC from only a topic - write the script, name its source, plan the scenes and pictures, add a voice, captions and music. Use for tales such as Krishna, Ramayan, Mahabharat, folk tales or history, or whenever the user wants a video but has no footage.
---

# Making a story video with PotatoCut

Run commands from the repository folder. On Windows use `.venv\Scripts\potatocut`, elsewhere `.venv/bin/potatocut`. All settings are explained in `docs/story.md`: read it before writing a story file.

## Steps

1. **Agree on the story.** One incident, not a whole epic. Ask only what you cannot decide: the language if unclear, and whether they will record their own voice. Suggest recording; a real voice sounds better than the computer voice.
2. **Find the source first.** Look the story up and note the scripture, chapter and verses. Do not rely on memory. If the popular version differs from the scripture, say so to the user and write it in `source.retelling`. If you cannot find a source, tell the user it is a folk telling and label it that way.
3. **Start:** `potatocut story new "TITLE" --lang hi|en|hinglish [--format reel|wide]`
4. **Write story.json** with the rules below. Show the user the script and its sources before going further, because everything else depends on it.
5. **Check:** `potatocut story check projects/<name>`, and fix every note.
6. **Voice:** if the user records, give them the script scene by scene and put the files in `recording`. Otherwise run `potatocut story voice projects/<name>` and ask them to listen for wrong pronunciation. Fix it in `sayings`.
7. **Pictures:** see below. `potatocut story pictures projects/<name>` lists what is missing.
8. **Draft:** `potatocut render projects/<name> --draft`. Add `--low-memory` with 8 GB RAM. Look at `review.jpg`.
9. **Final:** `potatocut render projects/<name>`, after the user is happy.
10. **Before posting,** remind the user to turn on the platform's AI label if pictures or voice look or sound real, and to put the source in the post.

## The script

- 45 to 90 seconds, 8 to 13 scenes, 110 to 170 words. One idea per sentence, short sentences, spoken language.
- **Scene 1 is the hook:** the strangest moment or question, in one line under 16 words. No greeting, no "today I will tell you".
- Then who, where and what is at stake. **The first big reveal comes before 25 seconds.**
- Give one line to a character in the first person, with another `voice` in that scene.
- Put `"hush": 0.6` on the scene of the big moment. Use it once.
- End with one line of meaning and the source. Mark the meaning as yours in `origin`.
- Write in your own words. Do not copy modern translations, TV dialogue or bhajan lyrics: they belong to someone. Old verses themselves may be quoted; check each word.
- Fill `origin` in every scene: the verse it comes from, or "ours" or "later telling".
- Vary the opening, order and look between stories. Platforms may refuse to pay for videos that look mass-produced.

## Respect and accuracy

- Treat every faith and its figures with dignity. No jokes about deities, no modern clothes or objects, no romance or violence that the source does not have.
- Do not claim a miracle or date as proven history, and do not use a story to run down a community.
- Keep the figure's own signs right, for example Krishna's peacock feather, flute and yellow cloth.

## Writing for the voice

- `say` is what is spoken. For Hindi and Hinglish write it in **Devanagari**, with numbers as words.
- `caption` is what is shown. For Hinglish write it in Roman letters. Leave it out when it is the same as `say`.
- Put stars around one key word per sentence: `ek *haath* se`.
- Commas make small pauses. Use them where a storyteller would breathe.

## Pictures

Pick one look and keep it for the whole story. In this order:

1. **An installed pack.** `potatocut packs` lists each `scene` (a place) and `figure` (a character or thing, with its poses). Put figures into places with `cast`. The same figure keeps the same face in every scene.
2. **The user's own pictures or clips.** Any size works.
3. **Pictures from an image tool the user has.** Write a full `prompt` for each scene: same art style sentence every time, same description of each character, tall 9:16, main subject in the middle, lower third empty, no text. The user saves them under the names from `story pictures`.
4. **Draw them yourself as SVG** in `pictures/1.svg`. This is free and needs no tool. Draw 1080x1920, simple bold shapes with one palette. Put near things in a second file with a clear background and name it in `front`: it moves faster than the back, which gives depth.

Rules for all: feet and faces above 66% of the height, because captions sit below. Nothing important in the outer 8%, because the camera moves. Look at every picture for modern objects, wrong symbols, extra fingers and changed faces before the draft. Never use pictures found on the web unless the licence allows it.

## What you cannot judge

You cannot hear the result. Ask the user to listen to the voice, the pronunciation of names, and how loud the music is.
