# Story mode

Story mode makes a narrated video from a script and pictures, with no footage. Open Claude Code in this folder and say, for example: "Make a 60 second reel on Krishna lifting Govardhan, in Hinglish."

Everything is in one file, `projects/<name>/story.json`. The narration and `timeline.json` are made again from it at every render, so edit only `story.json`.

```
potatocut story new "Govardhan" --lang hinglish    start a story
potatocut story check projects/Govardhan           find mistakes
potatocut story voice projects/Govardhan           make only the narration, to listen to
potatocut story pictures projects/Govardhan        list pictures still needed, with their prompts
potatocut render projects/Govardhan --draft        make the video
```

## story.json

```json
{
  "version": 1, "title": "Govardhan", "language": "hinglish", "format": "reel",
  "source": {"text": "Srimad Bhagavata Purana", "where": "Canto 10, chapter 25", "retelling": ""},
  "voice": {"name": "hindi-man", "speed": 0.9},
  "sayings": {"धृतराष्ट्र": "धृत राष्ट्र"},
  "music": "basic/tanpura", "music_volume": 0.35,
  "style": "pop", "caption_style": {"font": "baloo", "words": 4},
  "scenes": [
    {"id": 1, "say": "सात साल के बच्चे ने राजा को रोक दिया।", "caption": "Saat saal ke bachche ne raja ko *rok* diya.",
     "picture": "pictures/1.jpg", "move": "in", "origin": "10.26.3"}
  ],
  "end_card": {"text": "Agli kahani kiski?", "sub": "Source: Bhagavata Purana 10.25", "seconds": 3}
}
```

| Key | Meaning |
| --- | --- |
| `format` | `reel` (1080x1920), `wide` (1920x1080) or `square` |
| `source` | the text, the place in it, and how this telling differs |
| `voice` | `{"name", "speed"}` for a computer voice, or `{"file": "me.m4a"}` for one recording of the whole script |
| `sayings` | how to say a word the voice gets wrong |
| `music` | a sound from a pack or your own file. It repeats, stays low under the voice, and fades out |
| `shade` | `false` removes the soft dark edge behind captions |
| `style`, `caption_style`, `caption_sounds`, `sound_volume`, `progress_bar` | as in `timeline.json` |
| `end_card` | as in `graphics`, and it may use a pack's end screen with `template` |

## A scene

| Key | Meaning |
| --- | --- |
| `say` | what is spoken. Hindi in Devanagari, numbers as words |
| `caption` | what is shown, when it differs. `*stars*` mark a key word |
| `picture` | an image, SVG, video clip, or a pack scene such as `my-pack/village` |
| `cast` | characters and things placed in the scene, see below |
| `front` | a picture with a clear background that moves faster, for depth |
| `prompt` | what to draw. A draft shows it when the picture is missing |
| `move` | `in`, `out`, `left`, `right`, `up`, `down` or `still` |
| `focus` | the point the camera moves towards, in percent: `[50, 40]` |
| `layers` | up to 3 moving layers from a pack, such as rain or petals |
| `enter` | how the scene arrives: `fade` (normal), `cut`, or a pack transition |
| `graphics` | titles and so on, with `after` and `seconds` in place of `start` and `end` |
| `sounds` | `[{"sound": "basic/ding", "after": 0.5, "volume": 0.8}]` |
| `hush` | seconds of complete silence before this scene |
| `pause` | seconds after the words, 0.45 unless you change it |
| `seconds` | shortest length. Needed when nothing is said |
| `recording` | your own recording of this scene |
| `voice` | another computer voice for this scene, for a character who speaks |
| `origin`, `notes` | where the line comes from. Not shown |

### Characters in a place

```json
"picture": "my-pack/village",
"cast": [
  {"who": "my-pack/cow", "at": [25, 62], "size": 90},
  {"who": "my-pack/krishna", "pose": "flute", "at": [60, 65], "flip": true, "enter": "right", "after": 0.5}
]
```

`at` is where the feet stand, in percent from the left and the top. Later ones stand in front. `size` is in percent. Figures face right; `flip` turns them. `enter` is `left`, `right`, `rise` or `fade`; without it they are there from the start. `colors` changes colours that the figure allows. To change pose during the scene, give times in seconds: `"pose": [["stand", 0], ["lift", 2.5]]`. `potatocut packs` lists each figure's poses.

## Your own voice

This is the best choice for a story. Two ways:

- **Scene by scene:** record each line on your phone, put the files in the project, and name them in `recording`. If one goes wrong, record only that one again. Silence at both ends is removed.
- **In one go:** read the whole script and set `"voice": {"file": "me.m4a"}`. PotatoCut listens for each scene in it. Read what is written, or change the script to match.

Record in a quiet room with soft things around you, a hand's width from the phone.

## Computer voice

`potatocut story voices` lists them. They come from [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0) and run on the processor. The first use downloads about 350 MB. The Hindi voices are clear but plain, so treat them as a stand-in. Turning Hindi letters into sounds uses eSpeak NG (GPL 3), which setup installs as a separate package.
