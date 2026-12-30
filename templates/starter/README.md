# Starter templates for HyperFrames

Six sample scenes and five transitions in plain CSS. All code was written from scratch: no GSAP and no Remotion code.

| Time | Scene | Enters with |
| --- | --- | --- |
| 0-5 s | Word-by-word captions and a name tag over video | none |
| 5-10 s | Animated bar chart | Clock wipe |
| 10-15 s | Kinetic type | Iris |
| 15-20 s | Code typing | Slide |
| 20-25 s | Audio waveform card (decorative, not yet driven by real sound) | Zoom blur |
| 25-30 s | Before / after | Stripes |

## Render it

Needs Node 22.19 or newer, FFmpeg and Chrome. Open PowerShell in this folder:

    $env:HYPERFRAMES_NO_TELEMETRY=1
    npx hyperframes@0.10.82 render . -o demo.mp4 --workers 2

On an 8 GB PC, replace `--workers 2` with `--low-memory-mode`.

`bg.mp4` is a generated colour background. Replace it with your own clip.
