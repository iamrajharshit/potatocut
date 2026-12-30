# PotatoCut

A local video editor for low-end PCs. To edit a video for the user, follow `.claude/skills/potatocut/SKILL.md`. To make a story video from a topic, follow `.claude/skills/potatocut-story/SKILL.md`.

## Working on the code

- `potatocut/`: `transcribe.py` (speech to words), `plan.py` (words to timeline.json), `render.py` (timeline.json to video), `packs.py` (loads and checks template packs), `effects.py` (pack templates, transitions, sounds), `story.py` (story.json to timeline.json), `voice.py` (narration), `storyteller.py` (the voice that takes directions), `scenes.py` (moving pictures and characters), `motion.py` (acts and camera), `director.py` (the automatic camera and mood light), `rig.py` (limbs), `cli.py`
- Times in timeline.json are always seconds in the original video.
- Tests: `uv pip install -e ".[dev]"`, then `python -m pytest`
- Keep it usable with 8 GB RAM: run one heavy job at a time.
- Do not use GSAP or Remotion, and do not copy code, text or designs from paid editors.
- Every feature must work with Hindi, English and Hinglish.
- Packs come from strangers. Keep every check in `packs.py`, and add a test for each new thing a pack may do.
- Never commit files from a paid pack. Installed packs live in `packs/`, which Git ignores.
