<p align="center"><img src="brand/banner.png" width="800" alt="PotatoCut: the free AI video editor that runs even on your potato PC"></p>

# PotatoCut

The free, open-source AI video editor that runs even on your potato PC. Give it a raw video, tell Claude Code what you want, and get back an edited one.

Made for **Hindi, English and Hinglish** creators first.

**Status: early test version.** Cutting silences and adding captions works. It has been tested with computer-generated voices on Linux, not yet with real recordings or on Windows. The visual editor is not built yet.

## What works now

- Cuts long pauses and repeated takes, and filler words such as "um" when the speech model gives exact word times
- Adds captions in Hindi, English and Hinglish, in three styles
- Lets you change the caption font, size, colours, outline, background, position and number of words. Eight Hindi and English fonts are included, or use your own
- Adds graphics: title, name tag, numbered points, counting number, label, progress bar and end card
- Adds transitions between parts and sound effects. Three transitions, four sounds and a tanpura loop are included
- Makes story videos from only a topic: script with its source, a storyteller voice that takes directions, characters that walk, talk and act, a camera that follows the story, captions and music. See [`docs/story.md`](docs/story.md)
- Loads template packs: folders of extra captions, titles, lists, quizzes, charts, end screens, transitions, sounds, places and characters
- Keeps the original shape or crops to a 1080x1920 reel
- Writes a plain edit plan (`timeline.json`) that you or Claude can change before rendering
- Has a low-memory mode for 8 GB PCs

**Next:** zooms on normal videos, colour and a visual editor.

## Try it on Windows

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Then open Claude Code in this folder and say: *"Edit my video D:\clips\raw.mp4 into a reel with Hinglish captions."* This needs your own Claude subscription.

To change the look, just say it: *"Make the captions bigger, yellow highlight, black outline, three words at a time."*

Or run it yourself without Claude:

```powershell
.venv\Scripts\potatocut edit "D:\clips\raw.mp4" --lang hi --format reel --style highlight
```

The first run downloads the speech model, about 1.6 GB (about 0.5 GB for English). If your graphics card cannot be used, it switches to the processor by itself.

Your videos never leave your PC. When Claude helps with an edit, it reads the transcript and the small review picture.

Change the captions afterwards, without losing your edits:

```powershell
.venv\Scripts\potatocut fonts
.venv\Scripts\potatocut style projects\raw --font baloo --size 125 --style highlight --highlight "#ffd60a" --outline 5 --words 3
```

## Template packs

```powershell
.venv\Scripts\potatocut packs
.venv\Scripts\potatocut packs add D:\Downloads\some-pack.zip
```

Then ask Claude Code to use something from the list. Anyone can make a pack with HTML and CSS: see [`docs/packs.md`](docs/packs.md). Packs cannot run scripts or go online.

## What is here

- [`potatocut`](potatocut): the editor
- [`.claude/skills/potatocut`](.claude/skills/potatocut/SKILL.md): instructions Claude Code follows
- [`templates/starter`](templates/starter): seven sample scenes and five transitions for HyperFrames, with render steps
- [`brand`](brand): logo, colours and font

## Licence

[Apache 2.0](LICENSE). The bundled fonts use the SIL Open Font License; each licence is in [`potatocut/assets`](potatocut/assets).
