# PotatoCut

A local video editor for low-end PCs. To edit a video for the user, follow `.claude/skills/potatocut/SKILL.md`.

## Working on the code

- `potatocut/`: `transcribe.py` (speech to words), `plan.py` (words to timeline.json), `render.py` (timeline.json to video), `cli.py`
- Times in timeline.json are always seconds in the original video.
- Tests: `uv pip install -e ".[dev]"`, then `python -m pytest`
- Keep it usable with 8 GB RAM: run one heavy job at a time.
- Do not use GSAP or Remotion, and do not copy code, text or designs from paid editors. See `docs/plan.md` for why.
- Every feature must work with Hindi, English and Hinglish.
