"""Turns a figure's rig and a list of actions into smooth CSS motion. No scripts: only @keyframes, so every frame renders exactly.

css(selector, rig, acts, seconds, prefix="m", mouth=(), seed=0, size=100, flip=False) -> CSS text for the inside of one figure
  selector  one copy of the figure, such as "#scene3-0"
  acts      sorted: [{"do": "walk", "start": 0, "seconds": 2.4, "distance": 520}, {"do": "lift", "start": 3}]
            distance is in canvas pixels, so the steps match the ground. "mouth": [[start, end], ...] opens the mouth only then
  size      the figure's size in percent
progress(kind, x) -> how far along its way a figure is (0 to 1) after the part x of the time. Use it for travel, so feet do not slide
can(rig) -> the actions a figure knows
travel(...) moves a figure as well. It is for tests without the editor
"""

import math, random

FPS = 15


def ease(x):
    x = min(1, max(0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


def soft(x):  # a small overshoot, as a real limb has
    x = min(1, max(0, x))
    return ease(x) + 0.07 * math.sin(math.pi * x) * math.sin(math.pi * x) * x


def noise(t, s):
    return (math.sin(t * 1.7 + s) + math.sin(t * 2.9 + s * 2.3) * 0.6 + math.sin(t * 4.3 + s * 3.1) * 0.3) / 1.9


def progress(kind, x):
    e = min(1, max(0, x))
    return e if kind == "run" else (0.5 - 0.5 * math.cos(math.pi * e)) * 0.35 + e * 0.65 if kind == "walk" else ease(e)


def can(rig):
    P = rig["poses"]
    return sorted(
        set(P) - {"windup", "hit", "shot"} | set(rig.get("loops", {})) | {"talk", "move"} | {q for q in SEQ if all(p in P for p, _, _ in SEQ[q])}
    )


GO = {"walk": 290, "run": 470, "fly": 0, "move": 0}
# several poses in a row: (pose, seconds to reach it, seconds to hold it)
SEQ = {
    "strike": [("windup", 0.4, 0.14), ("hit", 0.13, 0.32), ("stand", 0.5, 0)],
    "shoot": [("bow", 0.6, 0.5), ("shot", 0.05, 0.5)],
    "jump": [("crouch", 0.25, 0.05), ("leap", 0.3, 0.1), ("stand", 0.3, 0)],
    "nod": [("stand", 0.1, 0.5)],
    "greet": [("pray", 0.45, 0.9), ("stand", 0.45, 0)],
}


def plan(rig, acts, length, at, W, H, flip, k):
    """poses: (time, length, pose), trips: (t0,t1,(x0,y0),(x1,y1),kind), plus face changes and extra events"""
    P = rig["poses"]
    first = next(iter(P))
    base = first
    poses = [(-1, 0.01, first)]
    trips = []
    face = [(-1, -1 if flip else 1)]
    talk = []
    ev = []
    pos = [at[0] * W / 100, at[1] * H / 100]
    for n, a in enumerate(sorted(acts, key=lambda a: a.get("start", 0))):
        t = a.get("start", 0)
        do = a["do"]
        sec = a.get("seconds")
        nxt = min([b.get("start", 0) for b in acts if b.get("start", 0) > t] + [1e9])
        if a.get("face"):
            face.append((t, -1 if a["face"] == "left" else 1))
        if "to" in a:
            q = [a["to"][0] * W / 100, a["to"][1] * H / 100]
            d = math.dist(pos, q)
            sec = sec or max(0.6, d / (k * (260 if do != "run" else 560)))
            trips.append((t, t + sec, tuple(pos), tuple(q), do if do in ("walk", "run") else "glide", a.get("arc", 0) * H / 100))
            if do in ("walk", "run") and abs(q[0] - pos[0]) > 8:
                face.append((t, -1 if q[0] < pos[0] else 1))
            pos = q
            if do in P and do not in ("walk", "run"):
                poses.append((t, min(0.45, sec / 2), do))
            elif do in ("walk", "run") and do in P:
                poses += [(t, 0.3, do)] + ([(t + sec - 0.22, 0.36, base)] if nxt >= t + sec - 0.05 else [])
        elif do == "talk":
            talk += [tuple(m) for m in a["mouth"]] if "mouth" in a else [(t, t + (sec or 2))]
            if poses[-1][2] in (first, "talk") and "talk" in P:
                poses.append((t, 0.4, "talk"))
                if nxt >= t + (sec or 2) - 0.05:
                    poses.append((t + (sec or 2), 0.45, base))
        elif do == "face":
            pass
        elif do in SEQ and all(p in P for p, _, _ in SEQ[do]):
            u = t
            z = (sec or 0) / sum(x + y for _, x, y in SEQ[do]) or 1
            for p, x, y in SEQ[do]:
                poses.append((u, x * z, p))
                if p == "shot":
                    ev.append(("shot", u))
                if p == "hit":
                    ev.append(("hit", u + x * z))
                u += (x + y) * z
        elif do in P:
            poses.append((t, min(sec or 0.5, 1.6), do))
            if a.get("until"):
                poses.append((a["until"], 0.5, base))
        elif do in rig.get("loops", {}):
            ev.append((do, t, t + (sec or length)))
        else:
            raise ValueError(
                f'This figure cannot "{do}". It can: '
                + ", ".join(
                    sorted(
                        set(P) - {"windup", "hit", "shot"}
                        | set(rig.get("loops", {}))
                        | {"talk", "move"}
                        | {s for s in SEQ if all(p in P for p, _, _ in SEQ[s])}
                    )
                )
            )
    poses.sort(key=lambda p: p[0])
    return poses, trips, face, talk, ev


def css(selector, rig, acts, seconds, prefix="m", mouth=(), seed=0, size=100, flip=False):
    x = 0
    A = []
    for a in acts:
        a = dict(a)
        if a["do"] in ("walk", "run") and "to" not in a:
            x += a.get("distance") or (260 if a["do"] == "walk" else 560) * size / 100 * rig.get("scale", 1) * a.get("seconds", 1)
            a["to"] = [x, 0]
        elif a["do"] not in ("walk", "run"):
            a.pop("to", None)
        A.append(a)
    return _motion(selector, rig, A, seconds, (0, 0), (100, 100), size, flip, mouth, seed, prefix, False)


def travel(scope, rig, acts, length, at, frame, size=100, flip=False, speak=(), seed=0):
    return _motion(scope, rig, acts, length, at, frame, size, flip, speak, seed, "m" + "".join(c for c in scope if c.isalnum()), True)


def _motion(scope, rig, acts, length, at, frame, size, flip, speak, seed, nm, wrap):
    W, H = frame
    k = size / 100 * rig.get("scale", 1)
    poses, trips, face, talk, ev = plan(rig, acts, length, at, W, H, flip, k)
    talk = talk + [tuple(x) for x in speak]
    P = rig["poses"]
    J = [j for j in next(iter(P.values()))]
    N = int(length * FPS) + 2
    R = random.Random(seed * 7 + 3)
    s = R.uniform(0, 9)
    T = [i / FPS for i in range(N)]
    tr = {j: [] for j in J}
    body = []
    turn = []
    jw = []
    loops = rig.get("loops", {})
    person = rig.get("kind") == "person"
    phase = 0
    last = None
    # an earlier pose is frozen where the next one starts, so quick changes never jump
    seg = []
    cur = dict(P[poses[0][2]])
    val = lambda a, b, x: [u + (v - u) * x for u, v in zip(a, b)] if isinstance(a, list) else a + (b - a) * x
    frm = cur
    for i, (t0, d, p) in enumerate(poses):
        if i:
            pt, pd, pp = poses[i - 1]
            x = soft((t0 - pt) / pd)
            frm = {j: val(frm[j], P[pp].get(j, 0) if j != "up" else P[pp].get("up", [0, 0]), x) for j in J}
        seg.append((t0, d, p, frm))
    for t in T:
        i = max(n for n, q in enumerate(seg) if q[0] <= t)
        t0, d, p, fr = seg[i]
        x = soft((t - t0) / d)
        v = {j: val(fr[j], P[p].get(j, [0, 0] if j == "up" else 0), x) for j in J}
        v["up"] = list(v.get("up", [0, 0]))
        # where the feet are
        pos = [at[0] * W / 100, at[1] * H / 100]
        go = None
        w = 0
        for a, b, p0, p1, kind, arc in trips:
            if t >= a:
                r = (t - a) / (b - a)
                e = min(1, max(0, r))
                q = progress(kind, e)
                pos = [p0[0] + (p1[0] - p0[0]) * q, p0[1] + (p1[1] - p0[1]) * q - 4 * arc * q * (1 - q)]
                if r < 1 and kind != "glide":
                    go = kind
                    w = min(1, (t - a) / 0.22, (b - t) / 0.22 + 0.0)
        if last:
            phase += math.dist(pos, last) / (GO.get(go, 290) * k * rig.get("stride", 1)) if go else 0
        last = pos
        c = 2 * math.pi * phase
        # legs and arms step with the distance covered, so feet do not slide
        for lp, q in (
            ((go, w),)
            + tuple((l[0], min(1, (t - l[1]) / 0.3, (l[2] - t) / 0.3)) for l in ev if len(l) == 3 and l[1] <= t < l[2])
            + (((p, x),) if p in loops and p not in ("walk", "run") else ())
        ):
            if lp and lp in loops:
                L = loops[lp]
                cc = c if lp == go else 2 * math.pi * (t / L.get("seconds", 1))
                q = max(0, q)
                for j, (b, a, f, ph, m) in L["joints"].items():
                    y = b + a * (math.cos(f * cc + 2 * math.pi * ph) if m == "s" else max(0, math.sin(f * cc + 2 * math.pi * ph)))
                    if j == "bob":
                        v["up"][1] += q * y
                    elif j in v:
                        v[j] += q * y
                for j, deg in L.get("turn", {}).items():
                    v[j] += deg * (cc / 2 / math.pi) * (1 if lp == go else 0)
        # never quite still
        calm = 1 - 0.6 * max(0, w)
        if person:
            v["hd"] += calm * 2.2 * noise(t * 0.8, s)
            v["ln"] += calm * 1.1 * noise(t * 0.6, s + 2)
            v["fa"] += calm * 2 * noise(t * 0.7, s + 4)
            v["ba"] += calm * 1.6 * noise(t * 0.7, s + 5)
            v["fl"] += calm * 2.6 * noise(t * 0.9, s + 6)
            v["sk"] += 2.4 * noise(t * 1.3, s + 1)
        else:
            for j, a in rig.get("idle", {}).items():
                v[j] += a * noise(t * rig.get("calm", 0.9), s + len(j) + a)
        sp = [z for z in talk if z[0] <= t < z[1]]
        m = 0
        if sp:
            e = min(1, (t - sp[0][0]) / 0.12, (sp[0][1] - t) / 0.12)
            m = e * max(0, 8 + 9 * math.sin(t * 27 + s) * math.sin(t * 7.3 + s) + 5 * math.sin(t * 17))
            v["hd"] = v.get("hd", 0) + e * 3.4 * math.sin(t * 5.1 + s)
            if p == "talk":
                v["fl"] += e * 15 * math.sin(t * 4.3 + s)
                v["fa"] += e * 7 * math.sin(t * 2.6 + s)
        for z in ev:
            if z[0] == "hit" and z[1] <= t < z[1] + 0.3:
                v["up"][0] += 4 * math.sin(t * 70) * (1 - (t - z[1]) / 0.3)
        jw.append(m)
        for j in J:
            tr[j].append(v[j])
        f = 1
        for q0, q1 in face:
            if t >= q0:
                prev = f
                f = q1
                tt = q0
        prev = 1
        for qa, fa_ in face:
            if qa <= tt - 1e-6:
                prev = fa_
        y = ease((t - tt) / 0.24)
        turn.append(prev + (f - prev) * y)
        body.append((pos[0] - at[0] * W / 100, pos[1] - at[1] * H / 100))
    if person:  # hair follows the head late, and swings back
        h = [tr["hd"][i] + tr["ln"][i] for i in range(N)]
        g = 0
        vel = 0
        hr = []
        for i in range(N):
            g_t = -h[i] * 0.75 - (body[i][0] - body[max(0, i - 1)][0]) * 0.55 * (1 if turn[i] > 0 else -1)
            vel += (g_t - g) * 0.34
            vel *= 0.72
            g += vel
            hr.append(max(-40, min(40, g)))
        tr["hr"] = hr
        tr["jw"] = jw
    elif "jw" in tr:
        tr["jw"] = jw
    moods = rig.get("moods")
    if moods:
        tr.pop("jw", None)
    out = []

    def thin(Y, tol):  # keep only the moments a straight line cannot explain
        keep = [0, N - 1]
        st = [(0, N - 1)]
        while st:
            a, b = st.pop()
            if b - a < 2:
                continue
            w, i = max(
                (max(abs(Y[q][c] - (Y[a][c] + (Y[b][c] - Y[a][c]) * (q - a) / (b - a))) for c in range(len(Y[0]))), q) for q in range(a + 1, b)
            )
            if w > tol:
                keep.append(i)
                st += [(a, i), (i, b)]
        return sorted(keep)

    D = (N - 1) / FPS
    pc = lambda i: f"{100*i/(N-1):.2f}%"

    def emit(sel, name, prop, Y, fmt, tol):
        K = thin(Y, tol)
        if len(K) == 2 and Y[0] == Y[-1]:
            out.append(f"{scope} {sel}{{{prop}:{fmt(Y[0])}}}")
            return
        out.append(
            f"@keyframes {nm}{name}{{"
            + "".join(f"{pc(i)}{{{prop}:{fmt(Y[i])}}}" for i in K)
            + f"}}\n{scope} {sel}{{animation:{nm}{name} {D:.3f}s linear both}}"
        )

    for j, Y in tr.items():
        if j == "up":
            emit(".up", "up", "translate", Y, lambda y: f"{y[0]:.1f}px {y[1]:.1f}px", 0.4)
        elif Y:
            emit("." + j, j, "rotate", [(y,) for y in Y], lambda y: f"{y[0]:.1f}deg", 0.35)
    if moods:
        # the face: the act's own mood, or the one that suits the pose
        said = sorted((a.get("start", 0), a["mood"]) for a in acts if a.get("mood") in moods)
        of = rig.get("mood_of", {})
        marks = []
        for t, q in sorted([(t0, ("p", p)) for t0, d, p, _ in seg] + [(t, ("a", m)) for t, m in said], key=lambda z: z[0]):
            if q[0] == "a" or not any(x <= t for x, _ in said):
                marks.append((max(0, t), q[1] if q[0] == "a" else of.get(q[1], "calm")))
        F = []
        step = []
        now = marks[0][1]
        was = now
        at0 = -9
        for t in T:
            m = [k for x, k in marks if x <= t][-1]
            if m != now:
                was, now, at0 = now, m, t
            y = ease((t - at0) / 0.28)
            F.append([u + (w_ - u) * y for u, w_ in zip(moods[was], moods[now])])
            step.append(now if y > 0.4 else was)
        look = [(1.6 * noise(t * 0.5, s + 8) if abs(noise(t * 0.5, s + 8)) > 0.35 else 0) for t in T]
        emit(".bw", "bw", "translate", [(q[0],) for q in F], lambda y: f"0 {y[0]:.1f}px", 0.3)
        emit(".bn", "bn", "rotate", [(q[1],) for q in F], lambda y: f"{y[0]:.1f}deg", 0.5)
        emit(".bf", "bf", "rotate", [(q[2],) for q in F], lambda y: f"{y[0]:.1f}deg", 0.5)
        emit(".ed", "ed", "translate", [(q[3] * 25,) for q in F], lambda y: f"0 {y[0]:.1f}px", 0.3)
        emit(".ir", "ir", "translate", [(q[4] + z, q[5]) for q, z in zip(F, look)], lambda y: f"{y[0]:.1f}px {y[1]:.1f}px", 0.3)
        op = [min(1, m / 18) for m in jw]
        emit(".jw", "jw", "scale", [(y,) for y in op], lambda y: f"1 {y[0]:.2f}", 0.05)

        def steps(sel, name, Y):
            K = [(i, y) for i, y in enumerate(Y) if i == 0 or y != Y[i - 1]]
            if len(K) == 1:
                out.append(f"{scope} {sel}{{opacity:{K[0][1]}}}")
                return
            out.append(
                f"@keyframes {nm}{name}{{"
                + "".join(f"{pc(i)}{{opacity:{y}}}" for i, y in K)
                + f"}}\n{scope} {sel}{{animation:{nm}{name} {D:.3f}s step-end both}}"
            )

        steps(".mm", "mm", [int(y < 0.12) for y in op])
        steps(".ec", "ec", [int(m == "closed") for m in step])
        steps(".ey", "ey", [int(any(0 <= t - (b * 3.4 + 1.1 * math.sin(b * 2.3 + s) + 1.2) < 0.13 for b in range(int(D / 3.4) + 2))) for t in T])
        for m in moods:
            steps(".m-" + m, "m" + m, [int(m == x) for x in step])
        tears = [int(any(a.get("tear") and a.get("start", 0) <= t < a.get("start", 0) + a.get("seconds", 3) for a in acts)) for t in T]
        steps(".te", "te", tears)
    # parts that appear only in some poses change half way into the new pose
    for part, ok in rig.get("show", {}).items():
        st = [(t0 + (d * 0.5 if i else 0), int(p in ok)) for i, (t0, d, p, _) in enumerate(seg)]
        o = []
        for t, x in st:
            if not o or o[-1][1] != x:
                o.append((max(0, t), x))
        if len(o) == 1:
            out.append(f"{scope} .{part}{{opacity:{o[0][1]}}}")
            continue
        ks = "".join(f"{min(100,100*t/D):.2f}%{{opacity:{x}}}" for t, x in o if t < D)
        out.append(f"@keyframes {nm}{part}{{{ks}}}\n{scope} .{part}{{animation:{nm}{part} {D:.3f}s step-end both}}")
    for z in ev:
        if z[0] == "shot" and z[1] < D:
            a = 100 * z[1] / D
            b = min(100, 100 * (z[1] + 0.5) / D)
            out.append(
                f"@keyframes {nm}ar{{0%,{a:.2f}%{{opacity:0;translate:0 0;animation-timing-function:step-end}}{a+.01:.2f}%{{opacity:1;translate:0 0}}{b:.2f}%{{opacity:1;translate:{1500/k:.0f}px 0}}100%{{opacity:0;translate:{1500/k:.0f}px 0}}}}\n{scope} .ar{{animation:{nm}ar {D:.3f}s linear both}}"
            )
    if not wrap:
        return "\n".join(out)
    out.append(f"{scope}{{transform-origin:50% 100%}}")
    emit("", "go", "translate", body, lambda y: f"{y[0]:.1f}px {y[1]:.1f}px", 0.6)
    g = out.pop()
    emit("", "tn", "scale", [(y * size / 100, size / 100) for y in turn], lambda y: f"{y[0]:.3f} {y[1]:.3f}", 0.004)
    h = out.pop()
    # both belong to the wrapper, so they share one animation line
    fr = [x.split("\n")[0] for x in (g, h) if x.startswith("@")]
    st = "".join(x[x.index("{") + 1 : -1] + ";" for x in (g, h) if not x.startswith("@"))
    an = ",".join(f'{f.split("{")[0][11:]} {D:.3f}s linear both' for f in fr)
    out += fr + [f'{scope}{{{st}{"animation:"+an if an else ""}}}']
    return "\n".join(out)
