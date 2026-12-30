"""How captions look. Everything here can be changed in timeline.json under "caption_style"."""
import re
import shutil
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"

# name: (file, weight, line height, note). All are free (SIL Open Font License) and cover Hindi and English.
FONTS = {
    "poppins": ("Poppins-ExtraBold.ttf", 400, 1.3, "bold and modern (default)"),
    "baloo": ("Baloo2.ttf", 800, 1.2, "round and friendly"),
    "mukta": ("Mukta-ExtraBold.ttf", 400, 1.3, "clean and easy to read"),
    "khand": ("Khand-Bold.ttf", 400, 1.2, "narrow, fits long words"),
    "teko": ("Teko.ttf", 700, 1.05, "tall and sporty"),
    "rozha": ("RozhaOne.ttf", 400, 1.3, "heavy and dramatic"),
    "tiro": ("TiroDevanagariHindi.ttf", 400, 1.35, "classic, like a book"),
    "kalam": ("Kalam-Bold.ttf", 400, 1.35, "handwritten"),
}
FONT_FILES = (".ttf", ".otf", ".woff", ".woff2")
POSITIONS = ("bottom", "middle", "top")

DEFAULTS = {
    "font": "poppins", "size": 100, "color": "#ffffff", "highlight": "#f3c766",
    "outline": 0, "outline_color": "#000000", "background": "none",
    "position": "bottom", "uppercase": False, "words": 4,
}
LIMITS = {"size": (40, 250), "outline": (0, 12), "words": (1, 8)}


def marked(text: str) -> list[tuple[str, bool]]:
    """Words, and whether each was marked for emphasis like *this*."""
    text = re.sub(r"\*([^\s*](?:[^*]*[^\s*])?)\*", lambda m: " ".join("\0" + w for w in m[1].split()), text)
    return [(w.replace("\0", ""), "\0" in w) for w in text.split()]


def settings(t: dict) -> dict:
    return {**DEFAULTS, **(t.get("caption_style") or {})}


def check(t: dict) -> list[str]:
    c, bad = settings(t), []
    for k in c:
        if k not in DEFAULTS:
            bad.append(f'caption_style: "{k}" is not a setting. Use {", ".join(DEFAULTS)}.')
    if c["font"] not in FONTS:
        p = Path(str(c["font"]))
        if p.suffix.lower() not in FONT_FILES:
            bad.append(f'caption_style: font must be one of {", ".join(FONTS)}, or the path of a font file.')
        elif not p.is_file():
            bad.append(f"caption_style: font file not found: {p}")
    for k, (lo, hi) in LIMITS.items():
        if isinstance(c[k], bool) or not isinstance(c[k], (int, float)) or not lo <= c[k] <= hi:
            bad.append(f"caption_style: {k} must be a number from {lo} to {hi}.")
    for k in ("color", "highlight", "outline_color", "background"):
        if not (k == "background" and c[k] == "none") and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(c[k])):
            bad.append(f'caption_style: {k} must be a colour like "#ffcc00"' + (' or "none".' if k == "background" else "."))
    if c["position"] not in POSITIONS:
        bad.append(f"caption_style: position must be {', '.join(POSITIONS)}.")
    return bad


def place(t: dict, w: int, h: int) -> str:
    tall = h > w
    return {"bottom": f"bottom:{24 if tall else 9}%", "top": f"top:{12 if tall else 8}%", "middle": "top:50%"}[settings(t)["position"]]


def css(t: dict, w: int, h: int, fonts: Path) -> str:
    """CSS for the captions. Copies the chosen font next to the composition."""
    c = settings(t)
    file, weight, line, _ = FONTS.get(c["font"], (None, 400, 1.3, ""))
    source = ASSETS / file if file else Path(c["font"])
    name = "caption" + source.suffix.lower()
    shutil.copyfile(source, fonts / name)
    if file:
        licence = "OFL-" + re.split(r"[-.]", file)[0]
        shutil.copyfile(ASSETS / f"{licence[4:]}-OFL.txt", fonts / f"{licence}.txt")
    size = min(w * 0.088, h * 0.075) * c["size"] / 100
    middle = "translate:0 -50%;" if c["position"] == "middle" else ""
    edge = f"-webkit-text-stroke:{c['outline'] * size / 50:.2f}px {c['outline_color']};paint-order:stroke fill;" if c["outline"] else ""
    plain = c["background"] == "none"
    shadow = "text-shadow:0 .05em .2em #000c" + ("" if c["outline"] else ",0 0 .06em #000") + ";" if plain else ""
    box = "" if plain else f"background:{c['background']};border-radius:.35em;padding:.12em .35em;"
    return f"""
@font-face{{font-family:"Caption";src:url(fonts/{name});font-weight:100 900}}
.clip.cap{{position:absolute;left:6%;right:6%;{place(t, w, h)};{middle}text-align:center;font-family:"Caption",sans-serif;font-weight:{weight};color:{c['color']};font-size:{size:.1f}px;line-height:{line};{shadow}{edge}{'text-transform:uppercase;' if c['uppercase'] else ''}}}
.clip.cap div{{display:inline-block;max-width:100%;{box}}}
.clip.cap span{{display:inline-block;margin:0 .13em}}
{".cap.pop span" if plain else ".cap.pop div"}{{animation:pop .22s cubic-bezier(.2,1.5,.4,1) var(--d,0s) both}}
.cap.highlight span{{animation:hot var(--l) steps(1,end) var(--d)}}
.clip.cap .star{{color:{c['highlight']}}}
@keyframes pop{{from{{opacity:0;transform:translateY(.35em) scale(.75)}}}}
@keyframes hot{{0%{{color:{c['highlight']}}}100%{{color:{c['color']}}}}}
"""
