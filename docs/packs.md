# Template packs

A pack is a folder of caption styles, titles, transitions, sounds, and places and characters for stories. It holds only HTML, CSS, fonts and audio. Packs cannot run scripts or load anything from the internet, and PotatoCut refuses ones that try.

```
my-pack/
  pack.json
  templates/<template-id>/template.json
  templates/<template-id>/template.html
  templates/<template-id>/style.css
  fonts/        font files and their licences
  sounds/       .wav, .mp3, .ogg or .m4a
  previews/     optional: <template-id>.mp4 or .jpg
```

Ids use small letters, numbers and dashes. In `timeline.json` everything is named `pack-id/template-id` or `pack-id/sound-id`.

## pack.json

```json
{
  "format": 1,
  "id": "my-pack",
  "name": "My Pack",
  "version": "1.0.0",
  "license": "Personal and commercial use in your own videos. Do not resell or share the files.",
  "fonts": {"Teko": {"file": "fonts/Teko.ttf", "weight": "300 700"}},
  "sounds": {"chime": {"file": "sounds/chime.wav", "name": "Chime"}}
}
```

A font is used in CSS as `"<pack-id> <name>"`, for example `font-family: "my-pack Teko"`.

## template.json

```json
{"type": "title", "name": "Board", "about": "A hanging sign", "exit": 0.25, "min_seconds": 1.5,
 "max_chars": {"text": 16, "sub": 24}, "sounds": [{"sound": "chime", "at": 0.05, "volume": 0.8}]}
```

| Key | For | Meaning |
| --- | --- | --- |
| `type` | all | `caption`, `title`, `transition`, `scene`, `layer` or `figure` |
| `name`, `about` | all | shown by `potatocut packs` |
| `sounds` | all | played with the template. `at` is seconds from its start |
| `exit` | title | length of the leaving animation, in seconds |
| `min_seconds` | title | shorter uses are skipped with a note |
| `max_chars` | title | longer text gives a note, not an error |
| `items` | title | for lists, quizzes and charts: `{"min": 2, "max": 5}`, 5 at most |
| `end` | title | `true` for an end screen: opaque, full frame, shown after the video |
| `fit` | title | shrinks long text to one line, see below |
| `seconds`, `cut` | transition | total length, and the moment inside it when the screen is fully covered |

| `ground` | scene | optional: highest and lowest place for feet, in percent from the top, such as `[58, 66]` |
| `ground_wide` | scene | optional: the same for wide videos, when it differs |
| `frame` | layer | `true` for a border. A scene can have only one |
| `box` | figure | its width and height in pixels, such as `[400, 560]`, with the feet at the bottom centre |
| `poses` | figure | names such as `["stand", "pray"]`. The first is used when none is asked for |
| `face` | figure | how high the face is, in percent of `box`. The camera looks there in close shots. 60 when left out |
| `rig` | figure | joints and poses for smooth movement, see "Rigs" |
| `world` | scene | width and height of the whole drawing in pixels, such as `[1920, 1920]`, when it is wider than a reel. The camera may then pan past the edges |
| `colors` | figure | colours the user may change: `{"cloth": "#c0392b"}` gives `--cloth` in CSS |

`fit` gives the biggest size in pixels, the space in pixels, and how wide letters are in em. Letters missing from `widths` use `default`; Hindi vowel signs missing from it count as 0. The result is `{{text_size}}`, a number of pixels.

```json
"fit": {"text": {"max": 178, "width": 860, "default": 0.5, "widths": {"i": 0.25, "म": 0.55}}}
```

For captions, each sound also needs `"on"`: `word` (every word except starred ones), `star` (starred words only) or `caption` (once per caption).

## style.css

PotatoCut puts every rule inside the template's own wrapper, so class names cannot clash with other templates. `box-sizing: border-box` is already set. Do not use the class name `clip`. Two more rules:

- `@keyframes` names must start with the template id: `@keyframes board-drop`.
- Do not use `@font-face`, `@import` or `url()` with a file or web address. `data:` images are fine.

Do not animate `::before` or `::after`: the renderer times them from the start of the video, not of the template. Animate real elements.

Use CSS animations only, and put a start delay on them where needed. Everything must work from a still frame at any moment.

## template.html

Placeholders are filled with the user's text, already made safe:

| Placeholder | For | Value |
| --- | --- | --- |
| `{{text}}`, `{{sub}}` | title | the user's text |
| `{{#sub}}...{{/sub}}` | title | kept only when there is a `sub` |
| `{{text_size}}`, `{{sub_size}}` | title | pixels, from `fit` |
| `{{lang}}` or `{{script}}` | title, caption | `hi` when the text has Devanagari letters, otherwise `en` |
| `{{sub_lang}}` | title | the same for `sub` |
| `{{#items}}...{{/items}}` | title | repeated for each item, see below |
| `{{word}}` | caption | one word |
| `{{n}}` | caption | 0 to 3, repeating across words |
| `{{uid}}` | all | unique each time, for SVG ids: `id="hole-{{uid}}"` |

**Items:** inside `{{#items}}`, use `{{item}}`, `{{i}}` (from 1), `{{item_lang}}`, `{{star}}` (`star` when the user wrote `*like this*`: the right answer or the important line), `{{value}}` as typed, `{{number}}` (only its number: `₹1,500` gives 1500, nothing or a negative gives 0), and `{{share}}`, the value divided by the largest one, 0 to 1. `{{item_size}}` comes from `fit.item` and is the same for all items. `{{#value}}...{{/value}}` hides an empty value. The user writes:

```json
"items": ["Python", "*JavaScript*", {"text": "Rust", "value": "22%"}]
```

An end screen lasts 2.5 seconds unless `min_seconds` or the user asks for more.

**Caption:** the file is the inside of one word. PotatoCut adds the outside:

```html
<div class="line"><span class="word hi v0 star" data-w="बड़ी" style="--d:0.080s;--l:0.360s">...template.html...</span></div>
```

`v0` to `v3` repeat across words. `star` is on words the user marked like `*this*`. `--d` is when the word is spoken and `--l` how long until the next one.

## Places, layers and characters

These are for [story mode](story.md). They stay on screen for any length of time, so use endless CSS animations, with negative delays so the first frame is already full. Move only `transform` and `opacity`, and at most about 40 parts, or cheap PCs become slow.

- **scene:** an opaque picture of a place, with no people. PotatoCut moves the camera by up to 13%, so keep important things 8% from the edges.
- **layer:** clear, over the picture and under titles and captions: rain, petals, a border. PotatoCut fades it in and out.
- **figure:** a character or thing, facing right. The wrapper has the class `pose-<name>`, so show each pose with CSS: `&.pose-pray .praying { display: inline }`. `{{pose}}` has the name.

Sounds of a scene or layer repeat for as long as it is shown. In `pack.json`, `"loop": true` says the end of a sound runs into its start without a gap, and `"kind": "music"` marks music. Use `.wav` or `.ogg` for loops, because `.mp3` adds a gap.

## Size and position

Design in pixels on a canvas whose short side is 1080: 1080x1920 for a reel, 1920x1080 for a wide video. PotatoCut scales it to the real size. On wide videos the wrapper has the class `wide`, so a template can adjust: `&.wide .case { left: 480px }`.

- **Titles and transitions** get the whole canvas. Use `inset: 0` and percentages for transitions, and test both shapes.
- **Captions** get about 88% of the width and are as tall as their text. PotatoCut places them, so do not set a position. The user's caption size and position still work.

These CSS variables are set on the wrapper:

- `--len`: how long it is on screen. `--out`: when leaving should start (titles). Both in seconds.
- `--items`: how many items (titles).
- `--w`, `--h`: canvas size in pixels.
- `--text-len`, `--sub-len`: number of letters (titles).

## Check and install

```
potatocut packs check my-pack      find mistakes
potatocut packs add my-pack.zip    install a folder or zip into packs/
potatocut packs                    list everything installed
```

## Depth and rigs

**Depth:** in a `scene`, put the drawing in groups with the classes `far`, `mid` and `near`. When the camera moves, `far` moves less and `near` moves more. Draw them about 15% past every edge.

**Rigs:** a figure with a `rig` moves its limbs smoothly in place of swapping poses. Give each moving part of the drawing its joint name as a class (`fa` front arm, `fl` its forearm, `ba`, `bl` the back arm, `ft`, `fk`, `bt`, `bk` thighs and shins, `hd` head, `ln` upper body, `rt` the whole figure, `up` its place, `jw` jaw, `hr` hair) and set `transform-origin` at the joint. Then:

```json
"rig": {"kind": "person",
  "poses": {"stand": {"fa": 10, "hd": 0, "up": [0, 0]}, "lift": {"fa": -160, "hd": -8, "up": [0, 0]}},
  "loops": {"walk": {"seconds": 1, "joints": {"ft": [0, 25, 1, 0, "s"], "bt": [0, 25, 1, 0.5, "s"]}}}}
```

Poses are angles in degrees, and `up` is in pixels. A loop is `[middle, swing, times per step, delay, "s" for a swing or "p" for one side only]`. Steps follow the distance walked, so feet do not slide. A rig may hold only short names and numbers. `potatocut/rig.py` explains the rest.
