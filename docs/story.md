# Story mode

Story mode makes a narrated video from a script and pictures, with no footage. Open Claude Code in this folder and say, for example: "Make a 60 second reel on Krishna lifting Govardhan, in Hindi."

Everything is in one file, `projects/<name>/story.json`. The narration and `timeline.json` are made again from it at every render, so edit only `story.json`.

```
potatocut story new "Govardhan" --lang hi          start a story, in Hindi or English (hi or en)
potatocut story check projects/Govardhan           find mistakes
potatocut story voice projects/Govardhan           make only the narration, to listen to
potatocut story pictures projects/Govardhan        list pictures still needed, with their prompts
potatocut render projects/Govardhan --draft        make the video
```

## story.json

```json
{
  "version": 1, "title": "Govardhan", "language": "hi", "format": "reel",
  "source": {"text": "Srimad Bhagavata Purana", "where": "Canto 10, chapter 25", "retelling": ""},
  "voice": {"name": "hindi-storyteller", "speed": 0.9},
  "voices": {"my-pack/krishna": {"name": "hindi-storyteller-woman", "deeper": -2}},
  "sayings": {"उज्जयिनी": "उज्जैनी"},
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
| `voices` | a voice for each character: `name`, and `deeper` from -8 (small, a child) to 8 (huge, a demon) |
| `sayings` | how to say a word the voice gets wrong, spelled the way it sounds. The storytellers already know a few hard names, such as धृतराष्ट्र and एकलव्य |
| `music` | a sound from a pack or your own file. It repeats, stays low under the voice, and fades out |
| `shade` | `false` removes the soft dark edge behind captions |
| `style`, `caption_style`, `caption_sounds`, `sound_volume`, `progress_bar` | as in `timeline.json` |
| `end_card` | as in `graphics`, and it may use a pack's end screen with `template` |

## A scene

| Key | Meaning |
| --- | --- |
| `say` | what is spoken. Hindi in Devanagari, numbers as words |
| `lines` | in place of `say`, when characters speak or the tone changes. See "Telling it well" |
| `tone` | how the scene is said |
| `mood` | how the scene feels: `calm`, `tender`, `sad`, `tense`, `joy` or `awe`. It guides the camera, the light and the tone |
| `moment` | the one word that matters most. The camera closes in and the light swells a little |
| `shots` | your own camera, see below. Without it the camera is automatic |
| `flash` | lightning at these times: `["गरजा", 3.2]` |
| `caption` | what is shown, when it differs. `*stars*` mark a key word |
| `picture` | an image, SVG, video clip, or a pack scene such as `my-pack/village` |
| `cast` | characters and things placed in the scene, see below |
| `front` | a picture with a clear background that moves faster, for depth |
| `prompt` | what to draw. A draft shows it when the picture is missing |
| `move` | `in`, `out`, `left`, `right`, `up`, `down` or `still` |
| `music` | other music from this scene on: a name, or `{"song": "my-pack/drums", "from": 20, "after": "word"}` to begin 20 seconds into the song, on that word |
| `focus` | the point the camera moves towards, in percent: `[50, 40]` |
| `layers` | up to 3 moving layers from a pack, such as rain or petals |
| `enter` | how the scene arrives: `cut` (normal), `fade` (normal with the calm camera), or a pack transition |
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

`at` is where the feet stand, in percent from the left and the top. Later ones stand in front. `size` is in percent. Figures face right; `flip` turns them. `enter` is `left`, `right`, `rise` or `fade`; without it they are there from the start. `colors` changes colours that the figure allows. `potatocut packs` lists each figure's actions, and where feet belong in each place.

### Making them move

```json
"cast": [
  {"who": "my-pack/krishna", "at": [-15, 64], "called": ["कृष्ण", "कान्हा"], "acts": [
    {"do": "walk", "start": 0, "seconds": 2.4, "to": [40, 64]},
    {"do": "lift", "start": "हाथ", "seconds": 1}]},
  {"who": "my-pack/hill", "at": [55, 62], "acts": [{"do": "move", "start": "पर्वत", "seconds": 1.4, "to": [52, 34]}]}
]
```

- `start` is in seconds, or a **spoken word**: `"पर्वत"`, `"पर्वत#2"` for the second time it is said, `"पर्वत+0.5"` to wait a little. Prefer words, because they stay right when the voice changes. `until` ends a pose.
- Every figure can `walk`, `run` and `move` (glide) `to` a place, `turn`, `jump` (`height`), `shake` (`strength`), `grow` (`size`), `show` and `hide`. People and animals with a rig also take their own poses.
- `at` and `to` may be outside the picture, from -50 to 150, to come in and leave.
- `mood` gives someone a face for the scene: `calm`, `happy`, `sad`, `angry`, `awe` or `closed` (eyes shut), if the pack's figure has moods. An act can change it: `{"do": "stand", "start": "word", "mood": "happy"}`. Add `"tear": true` for tears.
- `called` lists the names the script uses for someone. When the voice says one, the camera turns to them.
- Whoever speaks in `lines` moves the mouth in time with the words.

### The camera

Without `shots` the camera is automatic. There are two styles, set for the whole story with `"camera"`:

- `cuts` (normal): a hard cut for every phrase, always to another person or another size, from the whole place to a face. Each shot closes in slowly. This holds attention in short reels. It walks with people who walk, shows the face of whoever speaks, turns to someone who is named, makes room for something big, and ends on a wide view.
- `calm`: few shots and long glides, for bedtime stories and longer videos.

To take over: `"shots": [{"at": 0, "view": "wide"}, {"at": "कहा", "view": "close", "on": 1, "seconds": 1.5}]`. `view` is `wide`, `medium` or `close`, or give `zoom` from 100 to 400. `on` is someone in `cast` (1 is the first) or a point. `cut` jumps, `drift` closes in slowly (percent a second), `shake` trembles for some seconds.

## Telling it well

```json
"mood": "tense",
"lines": [
  {"text": "लोग और गायें, काँपते हुए कृष्ण के पास आए।", "tone": "fear", "pause": 0.5},
  {"text": "अब आप ही बचाइए।", "by": "my-pack/villager", "tone": "plead"}
]
```

Tones: `narrate`, `warm`, `tender`, `sad`, `tense`, `fear`, `angry`, `awe`, `joy`, `plead`, `whisper`. Without one, the tone follows the mood. `pause` is the rest after a line, 0 to 4 seconds. Leave it out unless you want an unusual rest: lines of the same voice are read together in one flow, so the voice carries over from one line to the next. A comma is a short breath (about 0.2 seconds), a full stop a rest (about 0.4) and `…` a longer one. Where there is no sign there is no pause, so put commas where a person telling the tale would breathe. Each sentence sinks softly at its end, and a little room sound fills the rests. `by` gives the line to a character, with the voice set in `voices`.

## Your own voice

This is the best choice for a story. Two ways:

- **Scene by scene:** record each line on your phone, put the files in the project, and name them in `recording`. If one goes wrong, record only that one again. Silence at both ends is removed.
- **In one go:** read the whole script and set `"voice": {"file": "me.m4a"}`. PotatoCut listens for each scene in it. Read what is written, or change the script to match.

Record in a quiet room with soft things around you, a hand's width from the phone.

## Computer voices

`potatocut story voices` lists them. All run on the processor.

- **Storytellers** take the tones above. Eight were made for PotatoCut from a written description, so they copy no real person: `vikram` (very deep), `rahas` (low and dark), `kabir` (young and warm), `dada` (older), `baba` (old), `josh` (young, quick), `amma` (woman) and `tara` (young woman). Each speaks both languages, such as `hindi-vikram` and `english-vikram`. `hindi-storyteller`, `hindi-storyteller-woman` and the same in English are ready-made. All are [ZONOS3-Mini](https://huggingface.co/Zyphra/ZONOS3-Mini) by Zyphra (Apache 2.0). The first use downloads about 1.1 GB, and they need about 2 GB of memory. PotatoCut listens to every passage with the speech recognizer and reads it again when a word is wrong or a pause is in the wrong place, up to 4 times. A one minute story takes about 4 minutes on 4 cores. It is kept, so only changed scenes are read again.
- **Quick voices** (`hindi-man` and others) are [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0), about 350 MB. They are clear but flat, and ignore tones. Turning Hindi letters into sounds uses eSpeak NG (GPL 3), which setup installs as a separate package.
