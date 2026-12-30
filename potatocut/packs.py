"""Template packs: folders of caption styles, titles, transitions and sounds. The format is in docs/packs.md.

Packs may come from strangers, so they hold data only. Scripts, web addresses and files outside the pack are refused.
"""
import html
import json
import os
import re
import shutil
import tempfile
import unicodedata
import zipfile
from pathlib import Path

from . import motion, rig
from .media import PotatoError

BUILT_IN = Path(__file__).parent / "packs"
TYPES = ("caption", "title", "transition", "scene", "layer", "figure")
ID = re.compile(r"[a-z0-9][a-z0-9-]*")
AUDIO = (".wav", ".mp3", ".ogg", ".m4a")
FONTS = (".ttf", ".otf", ".woff", ".woff2")
PREVIEWS = (".mp4", ".webm", ".jpg", ".jpeg", ".png", ".webp", ".gif")
OTHER = (".json", ".html", ".css", ".txt", ".md", ".pdf")
MAX_BYTES, MAX_FILES = 500 * 1024 * 1024, 2000
UNSAFE_HTML = re.compile(r"<\s*/?\s*(script|iframe|object|embed|link|meta|base|form|video|audio|img|image|style|foreignobject|animate\w*|set)\b|\son\w+\s*=|javascript:|\bsrcset\s*=|\bsrc\s*=", re.I)
UNSAFE_CSS = re.compile(r"@import|@font-face|@namespace|@charset|expression\s*\(|image-set\s*\(|</", re.I)


def folders() -> list[Path]:
    """Where installed packs are looked for. The user's own folder wins over the built-in pack."""
    return [Path(os.environ.get("POTATOCUT_PACKS") or "packs"), BUILT_IN]


def _number(x, low, high) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and low <= x <= high


def _links(text: str) -> list[str]:
    """Addresses that are neither inside the file (#id) nor data: images."""
    found = re.findall(r"""url\(\s*["']?([^"')]*)""", text, re.I) + re.findall(r"""\bhref\s*=\s*["']?([^"'\s>]*)""", text, re.I)
    return [x for x in found if not x.startswith("#") and not re.match(r"data:image/(svg\+xml|png|jpeg|webp|gif)[;,]", x, re.I)]


def _readings(text: str) -> list[str]:
    """The text as written and as a browser may read it, because codes such as \\72 or &#114; can hide a word."""
    plain = html.unescape(text)
    bare = re.sub(r"\\([0-9a-fA-F]{1,6})\s?", lambda m: chr(min(int(m[1], 16), 0x10FFFF)), plain).replace("\\", "")
    return [text, plain, re.sub(r"/\*.*?\*/", "", bare, flags=re.S)]


def _blocks(css: str) -> list[str]:
    """Split CSS into its top-level rules, ignoring braces inside quotes."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, depth, start, quote, i = [], 0, 0, "", 0
    while i < len(css):
        c = css[i]
        if c == "\\":
            i += 1
        elif quote:
            quote = "" if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("there is a } too many")
            if depth == 0:
                out.append(css[start:i + 1].strip())
                start = i + 1
        i += 1
    if depth or quote or css[start:].strip():
        raise ValueError("a { or a quote is never closed")
    return out


class Template:
    def __init__(self, pack: "Pack", id: str):
        self.pack, self.id, self.ref = pack, id, f"{pack.id}/{id}"
        folder = pack.folder / "templates" / id
        self.data = _read_json(folder / "template.json")
        self.html = _read(folder / "template.html")
        self.css = _read(folder / "style.css")
        self.type = self.data.get("type")
        self.name = str(self.data.get("name", id))
        self.sounds = self.data.get("sounds", [])

    def problems(self) -> list[str]:
        bad, d = [], self.data
        if not ID.fullmatch(self.id):
            bad.append("the folder name may only have small letters, numbers and dashes")
        if self.type not in TYPES:
            bad.append(f"type must be one of {', '.join(TYPES)}")
        if self.type == "transition":
            if not _number(d.get("seconds"), 0.1, 5):
                bad.append("seconds must be a number from 0.1 to 5")
            elif not _number(d.get("cut"), 0, d["seconds"]):
                bad.append("cut must be a number from 0 to seconds")
        for k in ("exit", "min_seconds"):
            if k in d and not _number(d[k], 0, 10):
                bad.append(f"{k} must be a number from 0 to 10")
        items = d.get("items")
        if items is not None and not (isinstance(items, dict) and _number(items.get("min"), 0, 5) and _number(items.get("max"), 1, 5) and items["min"] <= items["max"]):
            bad.append('items must look like {"min": 2, "max": 5}, with 5 as the highest')
        if not isinstance(d.get("end", False), bool) or (d.get("end") and self.type != "title"):
            bad.append("end must be true or false, and only a title can be an end screen")
        if self.type == "figure":
            box, poses, colors = d.get("box"), d.get("poses"), d.get("colors", {})
            if not (isinstance(box, list) and len(box) == 2 and all(_number(n, 10, 4000) for n in box)):
                bad.append("box must be the width and height in pixels, such as [400, 560]")
            if not (isinstance(poses, list) and poses and all(isinstance(x, str) and ID.fullmatch(x) for x in poses)):
                bad.append('poses must be a list of names, such as ["stand", "pray"]')
            if d.get("rig") is not None:
                bad += motion.rig_problems(d["rig"])
            if not (isinstance(colors, dict) and all(ID.fullmatch(k) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)) for k, v in colors.items())):
                bad.append('colors must look like {"cloth": "#c0392b"}')
        if d.get("face") is not None and not (self.type == "figure" and _number(d["face"], 0, 100)):
            bad.append("face is for a figure: how high the face is, in percent of its box")
        world = d.get("world")
        if world is not None and not (self.type == "scene" and isinstance(world, list) and len(world) == 2 and all(_number(n, 500, 8000) for n in world)):
            bad.append("world is for a scene, and must be the width and height of the whole place in pixels, such as [1920, 1920]")
        for k in ("ground", "ground_wide"):
            g = d.get(k)
            if g is not None and not (self.type == "scene" and isinstance(g, list) and len(g) == 2 and all(_number(n, 0, 100) for n in g) and g[0] <= g[1]):
                bad.append(f"{k} is for a scene, and must be two percentages from the top, such as [58, 66]")
        if not isinstance(d.get("frame", False), bool) or (d.get("frame") and self.type != "layer"):
            bad.append("frame must be true or false, and only a layer can be a frame")
        limits = d.get("max_chars", {})
        if not isinstance(limits, dict) or not all(_number(v, 1, 1000) for v in limits.values()):
            bad.append("max_chars must hold numbers")
        fits = d.get("fit", {})
        if not isinstance(fits, dict) or not all(
                isinstance(f, dict) and _number(f.get("max"), 1, 1000) and _number(f.get("width"), 1, 4000) and _number(f.get("default", 0.5), 0.01, 5)
                and isinstance(f.get("widths", {}), dict) and all(_number(v, 0, 5) for v in f.get("widths", {}).values()) for f in fits.values()):
            bad.append("fit needs max and width as numbers, and widths as letters with numbers")
        if not isinstance(self.sounds, list):
            bad.append("sounds must be a list")
        else:
            for s in self.sounds:
                if not isinstance(s, dict) or s.get("sound") not in self.pack.sounds:
                    bad.append(f"sound {s.get('sound') if isinstance(s, dict) else s!r} is not in pack.json")
                elif not _number(s.get("at", 0), 0, 60) or not _number(s.get("volume", 1), 0, 2):
                    bad.append(f"sound {s['sound']}: at must be 0 to 60 and volume 0 to 2")
                elif self.type == "caption" and s.get("on") not in ("word", "star", "caption"):
                    bad.append(f'sound {s["sound"]}: a caption needs "on": "word", "star" or "caption"')
        if any(UNSAFE_HTML.search(x) or _links(x) or "<!--" in x for x in _readings(self.html)):
            bad.append("template.html has a script, comment, link, picture file or other part that packs may not use")
        if re.search(r"""\bclass\s*=\s*["']?[^"'>]*\bclip(?![\w-])""", self.html):
            bad.append('template.html may not use the class name "clip", because the renderer uses it')
        if any(UNSAFE_CSS.search(x) or _links(x) for x in _readings(self.css)):
            bad.append("style.css may not use @import, @font-face or url() with a file or web address")
        try:
            for b in _blocks(self.css):
                m = re.match(r"@(?:-webkit-)?keyframes\s+([^\s{]+)", b)
                if m and not (m[1] == self.id or m[1].startswith(self.id + "-")):
                    bad.append(f'@keyframes {m[1]} must be named "{self.id}-{m[1]}"')
                elif b.startswith("@") and not m and not re.match(r"@(supports|media|container)\b", b):
                    bad.append(f"style.css may not use {b.split()[0]}")
        except ValueError as e:
            bad.append(f"style.css: {e}")
        return [f"{self.ref}: {x}." for x in bad]

    def actions(self) -> list[str]:
        """What a figure can do: its poses, and the actions of its rig."""
        return list(dict.fromkeys([*self.data.get("poses", []), *(rig.can(self.data["rig"]) if self.data.get("rig") else [])]))

    def ground(self, wide: bool) -> list | None:
        """Highest and lowest place for feet in a scene, in percent from the top."""
        return self.data.get("ground_wide" if wide else "ground") or self.data.get("ground")

    @property
    def css_class(self) -> str:
        return f"t-{self.pack.id}-{self.id}"

    def scoped_css(self) -> str:
        """The template's rules, kept inside its own wrapper. Animations get the pack's name so packs cannot clash."""
        names, inside, outside = [], [], []
        for b in _blocks(self.css):
            m = re.match(r"@(?:-webkit-)?keyframes\s+([^\s{]+)", b)
            (outside if m else inside).append(b)
            if m:
                names.append(m[1])
        text = f".{self.css_class}{{\n" + "\n".join(inside) + "\n}\n" + "\n".join(outside)
        for n in sorted(names, key=len, reverse=True):
            text = re.sub(rf"(?<![\w.#-]){re.escape(n)}(?![\w-])", f"{self.pack.id}__{n}", text)
        return text

    def fill(self, values: dict) -> str:
        # Every part is filled once, so {{...}} typed by the user stays plain text.
        parts = re.split(r"\{\{#items\}\}(.*?)\{\{/items\}\}", self.html, flags=re.S)
        for i, part in enumerate(parts):
            rows = [{**values, **item} for item in values.get("items", [])] if i % 2 else [values]
            parts[i] = "".join(_fill(part, row) for row in rows)
        return "".join(parts).strip()

    def size(self, key: str, text: str) -> float:
        """Biggest font size in pixels that keeps the text on one line."""
        f = self.data.get("fit", {}).get(key)
        if not f:
            return 0
        em = sum(f.get("widths", {}).get(c, 0 if unicodedata.category(c) in ("Mn", "Mc", "Cf") else f.get("default", 0.5)) for c in text)
        return round(min(f["max"], f["width"] / em) if em else f["max"], 1)


def _fill(text: str, values: dict) -> str:
    text = re.sub(r"\{\{#(\w+)\}\}(.*?)\{\{/\1\}\}", lambda m: m[2] if values.get(m[1]) else "", text, flags=re.S)
    return re.sub(r"\{\{(\w+)\}\}", lambda m: html.escape(str(values.get(m[1], ""))), text)


def item_problems(items) -> list[str]:
    if not isinstance(items, list):
        return ["items must be a list."]
    bad = []
    for i, x in enumerate(items, 1):
        d = x if isinstance(x, dict) else {"text": x}
        if not isinstance(d.get("text"), str) or not d["text"].strip("* "):
            bad.append(f"item {i} needs text.")
        v = d.get("value")
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float, str)) or _amount(v) is None):
            bad.append(f'item {i}: value must be a number, or text with a number in it, such as "22%".')
    return bad


def _amount(value) -> float | None:
    m = re.search(r"-?\d+(\.\d+)?", str(value).replace(",", ""))
    return max(0.0, float(m[0])) if m else None


def rows(items: list) -> list[dict]:
    """The entries of a list, quiz or chart, ready for {{#items}}."""
    out = []
    for i, x in enumerate(items, 1):
        d = x if isinstance(x, dict) else {"text": x}
        text = d["text"].strip()
        star = len(text) > 2 and text[0] == text[-1] == "*"
        text = text[1:-1].strip() if star else text
        value = d.get("value")
        out.append({"item": text, "i": i, "item_lang": script(text), "star": "star" if star else "", "value": "" if value is None else str(value),
                    "share": 0.0 if value is None else _amount(value)})
    top = max((r["share"] for r in out), default=0)
    for r in out:
        r["number"] = f"{r['share']:.10g}"
        r["share"] = f"{r['share'] / top if top else 0:.2f}"
    return out


class Pack:
    def __init__(self, folder: Path):
        self.folder = folder
        self.data = _read_json(folder / "pack.json")
        self.id = str(self.data.get("id", ""))
        self.name = str(self.data.get("name", self.id))
        self.sounds = self.data.get("sounds", {})
        self.fonts = self.data.get("fonts", {})
        for x in ("sounds", "fonts"):
            if not isinstance(getattr(self, x), dict):
                raise PotatoError(f'{folder / "pack.json"}: "{x}" must be a list of names, each with its file. See docs/packs.md.')
        ids = sorted(p.name for p in (folder / "templates").iterdir() if p.is_dir()) if (folder / "templates").is_dir() else []
        self.templates = {i: Template(self, i) for i in ids}

    def file(self, item) -> Path | None:
        """The file of a font or sound, only if it is really inside the pack."""
        if not isinstance(item, dict) or not isinstance(item.get("file"), str):
            return None
        p = (self.folder / item["file"]).resolve()
        return p if p.is_file() and p.is_relative_to(self.folder.resolve()) else None

    def problems(self) -> list[str]:
        bad = []
        if self.data.get("format") != 1:
            bad.append('pack.json: format must be 1. A higher number needs a newer PotatoCut.')
        if not ID.fullmatch(self.id):
            bad.append("pack.json: id may only have small letters, numbers and dashes.")
        for kind, items, ends in (("font", self.fonts, FONTS), ("sound", self.sounds, AUDIO)):
            for k, v in items.items():
                f = self.file(v)
                if not re.fullmatch(r"[\w -]+" if kind == "font" else ID.pattern, k):
                    bad.append(f"pack.json: {kind} name {k!r} has letters that are not allowed.")
                if not f or f.suffix.lower() not in ends:
                    bad.append(f"pack.json: the file of {kind} {k!r} is missing, or is not {', '.join(ends)}.")
                if kind == "sound" and isinstance(v, dict) and (not isinstance(v.get("loop", False), bool) or v.get("kind", "effect") not in ("effect", "music")):
                    bad.append(f'pack.json: sound {k!r}: loop must be true or false, and kind "effect" or "music".')
                if kind == "font" and isinstance(v, dict) and not re.fullmatch(r"\d{1,4}( \d{1,4})?", str(v.get("weight", "400"))):
                    bad.append(f'pack.json: weight of font {k!r} must look like "700" or "300 700".')
        for p in self.folder.rglob("*"):
            if p.is_symlink() or (p.is_file() and p.suffix.lower() not in AUDIO + FONTS + PREVIEWS + OTHER and p.name.upper() not in ("LICENSE", "LICENCE")):
                bad.append(f"{p.relative_to(self.folder)}: this kind of file is not allowed in a pack.")
        for t in self.templates.values():
            bad += t.problems()
        return bad


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        raise PotatoError(f"Cannot read {p}. The pack is incomplete or damaged.") from e


def _read_json(p: Path) -> dict:
    try:
        d = json.loads(_read(p))
    except json.JSONDecodeError as e:
        raise PotatoError(f"{p} is not valid JSON: {e}") from e
    if not isinstance(d, dict):
        raise PotatoError(f"{p} must start with {{.")
    return d


def installed() -> tuple[dict[str, Pack], list[str]]:
    """Every usable pack by id, and a note for each broken one. One bad pack must not stop the others."""
    found, notes = {}, []
    for root in folders():
        for f in sorted(root.glob("*/pack.json")) if root.is_dir() else []:
            try:
                p = Pack(f.parent)
                bad = p.problems()
                if bad:
                    raise PotatoError(bad[0])
                found.setdefault(p.id, p)
            except PotatoError as e:
                notes.append(f"The pack in {f.parent} cannot be used. {e}")
    return found, notes


class Library:
    """Looks up names such as basic/pop. Packs are read from disk once, and only when a name needs them."""

    def __init__(self):
        self._packs, self.notes = None, []

    @property
    def packs(self) -> dict[str, Pack]:
        if self._packs is None:
            self._packs, self.notes = installed()
        return self._packs

    def _find(self, ref, what: str, items) -> tuple[Pack, str]:
        pack, _, name = str(ref).partition("/")
        p = self.packs.get(pack)
        if not p:
            broken = " " + " ".join(self.notes) if self.notes else ""
            raise PotatoError(f'the pack "{pack}" is not installed. Run: potatocut packs.{broken}')
        if name not in items(p):
            raise PotatoError(f'the pack "{pack}" has no {what} called "{name}". It has: {", ".join(items(p)) or "none"}.')
        return p, name

    def template(self, ref, kind: str) -> Template:
        p, name = self._find(ref, kind, lambda p: [k for k, t in p.templates.items() if t.type == kind])
        return p.templates[name]

    def sound(self, ref) -> Path:
        p, name = self._find(ref, "sound", lambda p: list(p.sounds))
        return p.file(p.sounds[name])

    def loops(self, ref) -> bool:
        """True when the end of a sound runs into its start without a gap."""
        p, name = self._find(ref, "sound", lambda p: list(p.sounds))
        return p.sounds[name].get("loop", False)


def add(source: Path) -> tuple[Pack, bool]:
    """Install a pack from a folder or zip. Returns the pack, and whether it replaced an older copy."""
    root = folders()[0]
    with tempfile.TemporaryDirectory() as tmp:
        if source.is_file():
            _unzip(source, Path(tmp))
            hits = sorted(Path(tmp).rglob("pack.json"), key=lambda p: len(p.parts))
            if not hits:
                raise PotatoError(f"{source.name} has no pack.json, so it is not a PotatoCut pack.")
            source = hits[0].parent
        p = Pack(source)
        bad = p.problems()
        if bad:
            raise PotatoError("This pack was not installed.\n- " + "\n- ".join(bad))
        target = root / p.id
        if target.exists() and target.resolve() == source.resolve():
            raise PotatoError("This pack is already installed.")
        root.mkdir(parents=True, exist_ok=True)
        # Copy first and swap last, so a failed copy never loses the pack that was there.
        fresh, old = root / f".{p.id}.new", root / f".{p.id}.old"
        for x in (fresh, old):
            shutil.rmtree(x, ignore_errors=True)
        shutil.copytree(source, fresh)
        replaced = target.exists()
        if replaced:
            target.rename(old)
        fresh.rename(target)
        shutil.rmtree(old, ignore_errors=True)
        return Pack(target), replaced


def _unzip(source: Path, out: Path) -> None:
    try:
        with zipfile.ZipFile(source) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            if len(files) > MAX_FILES or sum(i.file_size for i in files) > MAX_BYTES:
                raise PotatoError("This pack is too big to be a PotatoCut pack.")
            z.extractall(out)  # drops ../ and drive letters from names
    except zipfile.BadZipFile as e:
        raise PotatoError(f"{source.name} is not a zip file, or the download is damaged.") from e


def fonts_css(packs: list[Pack], out: Path) -> str:
    """Copies pack fonts next to the video page and returns their CSS. A font is named "<pack> <name>"."""
    css = ""
    for p in packs:
        for i, (name, v) in enumerate(p.fonts.items()):
            f = p.file(v)
            to = f"{p.id}-{i}{f.suffix.lower()}"
            shutil.copyfile(f, out / to)
            css += f'@font-face{{font-family:"{p.id} {name}";src:url(fonts/{to});font-weight:{v.get("weight", "400")}}}\n'
    return css


def script(text: str) -> str:
    return "hi" if re.search(r"[\u0900-\u097F]", text) else "en"


def letters(text: str) -> int:
    return sum(unicodedata.category(c) not in ("Mn", "Mc", "Cf") for c in text)
