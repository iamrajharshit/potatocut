# PotatoCut starter templates

Seven sample scenes and five transitions for HyperFrames in plain CSS. All code was written from scratch: no GSAP and no Remotion code.

| Time | Scene | Enters with |
| --- | --- | --- |
| 0-12 s | Word-by-word captions in English, Hindi and Hinglish, with name tags | none |
| 12-17 s | Animated bar chart | Clock wipe |
| 17-22 s | Kinetic type | Iris |
| 22-27 s | Code typing | Slide |
| 27-32 s | Audio waveform card (decorative, not yet driven by real sound) | Zoom blur |
| 32-37 s | Before / after | Stripes |
| 37-40 s | PotatoCut end card | Iris |

## Render it

Needs Node 22.19 or newer, FFmpeg and Chrome. Open PowerShell in this folder:

    $env:HYPERFRAMES_NO_TELEMETRY=1
    npx hyperframes@0.10.82 render . -o demo.mp4 --workers 2

On an 8 GB PC, replace `--workers 2` with `--low-memory-mode`.

`bg.mp4` is a generated colour background. Replace it with your own clip. To change the text, edit `build.py` and run `python build.py`, which rewrites `index.html`.

The font is Poppins, under the SIL Open Font License (`fonts/Poppins-OFL.txt`).
