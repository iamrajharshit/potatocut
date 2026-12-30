"""The automatic camera. It reads a scene the way a film director does: who speaks, who is named, who walks, what big thing happens and how it feels.

It only fills in what the story leaves open. Shots written in story.json always win. Everything here is gentle on purpose: long glides,
few shots, small zooms, soft light. A quiet camera lets people listen."""
import re

from . import motion

# Seconds for a glide, how fast a shot slowly closes in (percent of zoom a second), the light, and how strong it is.
MOODS = {
    "calm": (1.6, 0.9, None, 0),
    "tender": (1.9, 1.5, "radial-gradient(ellipse 75% 55% at 50% 42%,rgba(255,206,130,.9),rgba(255,170,90,.25) 60%,transparent)", 0.2),
    "sad": (2.1, 1.1, "linear-gradient(rgba(38,54,104,.9),rgba(24,30,62,.9))", 0.2),
    "tense": (1.2, 1.7, "radial-gradient(ellipse 80% 65% at 50% 42%,transparent 45%,rgba(12,6,18,.95))", 0.42),
    "joy": (1.5, 0.8, "linear-gradient(rgba(255,214,120,.9),rgba(255,160,90,.35) 60%,transparent)", 0.17),
    "awe": (2.0, 1.0, "radial-gradient(ellipse 90% 60% at 50% 8%,rgba(255,236,180,.95),rgba(255,210,120,.2) 65%,transparent)", 0.24),
}
# Words that carry a feeling, in Hindi, Hinglish and English. A whole word, or the start of one if it ends in *.
HINTS = {
    "sad": "रो* आँसू दुख* दुःख* अकेल* मृत्यु विदा* खो वियोग शोक aansu dukh* akela akeli mrityu rona cry* cried tears sad* alone death died grief lost goodbye",
    "tense": "गुस्सा क्रोध* युद्ध डर* प्रलय आँधी ओले बिजली राक्षस हमला काँपते खतर* श्राप gussa krodh* yudh* dar darr* pralay aandhi toofan rakshas hamla khatra shraap anger angry war fear* storm demon attack* danger* curse*",
    "awe": "चमत्कार विराट दिव्य उठा प्रकट अवतार भगवान* अद्भुत chamatkar virat divya utha prakat avtaar adbhut miracle divine lifted appeared gigantic wonder*",
    "joy": "खुश* नाच* उत्सव हँस* जीत* धूप त्योहार khush* naach* utsav hans* jeet* dhoop tyohar happy joy* danc* laugh* festival won celebrat*",
    "tender": "प्रेम प्यार* माँ मित्र* दोस्त* गले माफ़ी क्षमा करुणा बचाने सुरक्षित आशीर्वाद prem pyaar* maa dost* mitr* maafi kshama bachane surakshit ashirwad love* mother friend* forgive* safe kind* bless*",
}
BIG = {"lift", "strike", "shoot", "fall", "fly"}  # actions that need room around them


def norm(word: str) -> str:
    return re.sub(r"[^\w\u0900-\u097f]", "", word).lower().replace("ड़", "ड़").replace("फ़", "फ़")


def feel(said: str) -> str:
    """A guess at the mood of a line. The story can say it itself with "mood", which is better."""
    words = [norm(w) for w in said.split()]
    score = {}
    for mood, hints in HINTS.items():
        for h in hints.split():
            hit = sum(w.startswith(norm(h)) if h.endswith("*") else w == norm(h) for w in words)
            score[mood] = score.get(mood, 0) + hit
    best = max(score, key=score.get)
    return best if score[best] else "calm"


def shots(cast: list[dict], length: float, words: list[str], times: list[float], mood: str, talks: list | None = None,
          moment: float | None = None, new_place: bool = True, last: bool = False, kinds: dict | None = None) -> list[dict]:
    """The shots of a scene that has none. cast has its times in seconds already. kinds: who in the cast is a person."""
    kinds = kinds or {}
    people = [i for i, c in enumerate(cast) if kinds.get(c["who"], True)]
    if not cast:
        return []
    glide, drift, *_ = MOODS[mood]
    # What asks for attention: (second, importance, shot)
    wants = []
    talks = talks or []
    talk = talks[0][1] if talks else None
    trips = [(a["start"], i, a) for i, c in enumerate(cast) for a in c.get("acts", []) if a["do"] in ("walk", "run") and i in people]
    big = [(a["start"], i, a) for i, c in enumerate(cast) for a in c.get("acts", []) if a["do"] in BIG and i in people]
    huge = [(a["start"], i, a) for i, c in enumerate(cast) for a in c.get("acts", []) if i not in people and a["do"] in ("move", "grow") and a["seconds"] < 4]
    alone = len(people) == 1
    # Someone in the script who is named by the narrator, or who acts, is who we look at.
    named = [(times[k], i) for i, c in enumerate(cast) for k, w in enumerate(words) if k < len(times) and norm(w) in {norm(n) for n in c.get("called", [])}]

    early = [t for t in trips if t[0] < 0.6]
    if early:  # walk with them, seen whole
        lead = next((t for t in early if t[1] == talk), early[0])
        first = {"at": 0, "on": lead[1], "zoom": 122}
    elif new_place or not people:
        first = {"at": 0, "on": people[0], "zoom": 116} if alone else {"at": 0, "view": "wide"}
    else:
        first = {"at": 0, "on": people[0], "zoom": 135}
    for t, i in talks:  # the face of whoever speaks, once they stand still
        ready = max([a["start"] + a["seconds"] for q, k, a in trips if k == i and q < length * 0.5], default=0)
        wants.append((max(t - 0.2, ready, 0), 3, {"on": i, "zoom": 205}))
    for t, i in named:
        if i != talk:
            wants.append((max(0, t - 0.25), 3 if t < 1 and not early else 2, {"on": i, "zoom": 160 if i in people else 118}))
    for t, i, a in big:
        # Start near, so we see who does it, then make room for it.
        wants.append((max(0, t - 0.15), 4, {"on": i, "zoom": 128}))
    for t, i, a in huge:
        wants.append((max(0, t - 0.1), 5, {"view": "wide"}))
    if moment is not None:
        who = talk if talk is not None else (big[0][1] if big else next((i for t, i in named if i in people), people[0] if people else None))
        roomy = any(abs(t - moment) < 1.5 for t, *_ in huge + big)
        if not roomy and who is not None:
            wants.append((max(0, moment - 0.5), 6, {"on": who, "zoom": 215}))
    elif not wants and length > 5 and people and len(people) <= 3 and mood in ("tender", "sad"):
        wants.append((length * 0.45, 1, {"on": people[0], "zoom": 165}))
    if not wants and first.get("view") != "wide" and len(cast) > 2:
        settled = max(a["start"] + a["seconds"] for t, i, a in early) if early else length * 0.4
        wants.append((min(settled - 0.6, length * 0.6), 1, {"view": "wide"}))

    if last and length > 5 and len(cast) > 1:  # a story ends by stepping back
        wants.append((length - max(2.2, glide + 0.8), 4, {"view": "wide"}))

    # Fewer is better: when two shots are too close in time, the more important one stays.
    rest = max(2.0, glide + 0.4)
    kept = []
    for t, rank, shot in sorted(wants, key=lambda w: (-w[1], w[0])):
        if (t >= 1.0 or rank >= 3) and length - t > 0.9 and all(abs(t - k[0]) >= rest for k in kept) and len(kept) < 3:
            kept.append((t, shot))
    kept.sort(key=lambda k: k[0])
    if kept and kept[0][0] < 1.0:  # no time for an opening shot
        first = kept.pop(0)[1]
    out = [{**first, "at": 0}]
    for t, shot in kept:
        same = {k: v for k, v in out[-1].items() if k in ("on", "view", "zoom")} == shot
        if not same:
            out.append({**shot, "at": round(t, 3), "seconds": glide})
    for s, nxt in zip(out, [*[s["at"] for s in out[1:]], length]):
        s["drift"] = round(min(drift, 14 / max(1, nxt - s["at"])), 2)
    return out


def phrases(words: list[str], times: list[float], shortest: float = 1.3) -> list[float]:
    """When each phrase begins: after a stop or comma, or after a pause of the voice."""
    out = [0.0]
    for k in range(1, min(len(words), len(times))):
        stop = words[k - 1].rstrip("\"'”’)*")[-1:] in tuple(".!?।…,;:—")
        if (stop or times[k] - times[k - 1] > 1.0) and times[k] - out[-1] >= shortest:
            out.append(max(0.0, times[k] - 0.08))  # the picture comes a blink before the word
    return out


def cuts(cast: list[dict], length: float, words: list[str], times: list[float], talks: list | None = None, moment: float | None = None,
         new_place: bool = True, last: bool = False, kinds: dict | None = None) -> list[dict]:
    """Shots with hard cuts, one for each phrase, and never the same size twice. Each one slowly closes in."""
    kinds, talks = kinds or {}, talks or []
    if not cast:
        return []
    people = [i for i, c in enumerate(cast) if kinds.get(c["who"], True)]
    acts = [(a["start"], i, a) for i, c in enumerate(cast) for a in c.get("acts", [])]
    named = [(times[k], i) for i, c in enumerate(cast) for k, w in enumerate(words) if k < len(times) and norm(w) in {norm(n) for n in c.get("called", [])}]
    beats = [t for t in phrases(words, times) if length - t > 0.9]
    if moment is not None and 0.8 < moment < length - 0.8:  # the word that matters gets its own shot
        beats = sorted([t for t in beats if t == 0 or abs(t - moment) > 1.0] + [max(0.0, moment - 0.08)])
    beats = [p for a, b in zip(beats, [*beats[1:], length]) for p in ([a, (a + b) / 2] if b - a > 4.5 else [a])]
    out, turn = [], 0
    for k, (a, b) in enumerate(zip(beats, [*beats[1:], length])):
        now = lambda t: a - 0.15 <= t < b - 0.3
        going = [(i, x) for t, i, x in acts if i in people and x["do"] in motion.TRAVEL and t < b - 0.5 and t + x["seconds"] > a + 0.5]
        huge = [i for t, i, x in acts if i not in people and x["do"] in ("move", "grow") and x["seconds"] < 4 and now(t)]
        big = [i for t, i, x in acts if i in people and x["do"] in BIG and now(t)]
        speaks = [i for t, i in talks if now(t) and i in people]
        said = [i for t, i in named if now(t)]
        key = moment is not None and now(moment)
        who = next(iter(speaks + [i for i in said if i in people] + big + ([] if key else [i for i, _ in going])), people[turn % len(people)] if people else 0)
        if huge or (k == 0 and new_place and len(cast) > 1 and not going) or (last and k and k == len(beats) - 1):
            want = [("wide", 100), (who, 128)]
        elif key and not big:
            want = [(who, 225), (who, 160)]
        elif big:
            want = [(big[0], 128), (big[0], 170)]
        elif going:  # someone who moves is seen whole
            want = [(who, 122), (who, 165), ("wide", 100)]
        elif speaks:
            want = [(who, 210), (who, 160)]
        elif said and said[0] not in people:
            want = [(said[0], 125), ("wide", 100)]
        elif not people:
            want = [("wide", 100), (0, 130)]
        else:
            sizes = [(who, 150), (who, 210), ("wide", 100)] if k == 0 and new_place else [(who, 210), (who, 150), ("wide", 100)]
            want = sizes[turn % 3:] + sizes[: turn % 3]
            turn += 1
        # A figure drawn large, such as on a poster, needs less zoom for the same shot.
        want = [(i, z if i == "wide" else max(100, round(z * min(1, 130 / cast[i].get("size", 100))))) for i, z in want]
        before = out[-1] if out else None
        size = lambda w: (before["zoom"] if "zoom" in before else 100) if w is None else w[1]
        fresh = [w for w in want if before is None or before.get("on", "wide") != w[0] or abs(size(None) - w[1]) >= 30]
        on, zoom = (fresh or want)[0]
        if before and not fresh:  # the same picture again would be a jump, so the shot stays
            continue
        out.append({"at": round(a, 3), **({"view": "wide"} if on == "wide" else {"on": on, "zoom": zoom}), "cut": True})
    for s, nxt in zip(out, [*[s["at"] for s in out[1:]], length]):
        s["drift"] = round(min(3.0, 12 / max(1, nxt - s["at"])), 2)
    return out


def light(uid: str, mood: str, length: float, moment: float | None) -> tuple[str, str]:
    """HTML and CSS for the light of a mood. It comes slowly, and swells a little at the moment that matters."""
    *_, paint, strong = MOODS[mood]
    if not paint:
        if moment is None:
            return "", ""
        paint, strong = MOODS["tender"][2], 0.0
    points = [(0, f"opacity:{strong * 0.4:.3f}", "ease-in-out"), (min(1.6, length * 0.4), f"opacity:{strong:.3f}", "ease-in-out")]
    if moment is not None and moment + 0.2 < length:
        points = [p for p in points if p[0] < moment - 0.4] or [(0, f"opacity:{strong:.3f}", "ease-in-out")]
        points += [(max(points[-1][0] + 0.05, moment - 0.3), f"opacity:{strong:.3f}", "ease-in-out"), (moment + 0.6, f"opacity:{strong + 0.12:.3f}", "ease-in-out"), (moment + 2.6, f"opacity:{strong:.3f}", "linear")]
    css = motion.track(f"{uid}-light", points, length)
    return f'<div class="light" style="background:{paint};{motion.play(uid + "-light", length)}"></div>', css
