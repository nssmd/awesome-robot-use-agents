#!/usr/bin/env python3
"""Render the README figures in assets/ from data/*.json.

    $VIZ_PYTHON scripts/make_figures.py [name ...]     # needs playwright (Chromium), fonttools, Pillow, numpy; pdftocairo

Every figure is hand-laid-out SVG in design units (scripts/figkit.py): exact coordinates, TeX Gyre Termes
loaded through @font-face, tinted rounded panels, ribbons, tags and stroked icons, rendered by headless
Chromium to assets/<name>.png (2x) and to assets/<name>.svg (glyphs as paths, so GitHub shows the same picture).

Every number, name and date drawn is read from data/papers.json, data/selected.json or data/leaderboard.json
at build time; nothing is typed in.
"""
import json
import math
import os
import random
import re
import sys
from collections import Counter, defaultdict
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_readme as B  # noqa: E402  (section groups, taxonomy orders, definition text, tag helpers)
from figkit import (C, Fig, GRID, HUE, INK, INK2, Renderer, YEAR_FILL, contrast, deepen, mix, spans_w, tw,  # noqa: E402
                    wrap)

ROOT = B.ROOT
OUT = os.path.join(ROOT, "assets")
BUILD = os.path.join(os.environ.get("AWESOME_RUA_CACHE", "/tmp/awesome-rua-cache"), "figbuild")
W = 500.0
MX = 6.0

AXIS_HUE = {"A1": "blue", "A2": "green", "A3": "orange", "A3g": "orange", "A4": "purple", "A5": "pink"}
SECTION_HUE = ["blue", "pink", "orange", "red", "teal", "green", "purple", "slate"]  # same order as B.SVG_CATS
GROUP_STYLE = [("purple", "code"), ("orange", "layers"), ("blue", "person"), ("pink", "cycle"), ("teal", "cube")]
AXES = [
    ("A1", "Action interface", "what is one decision?", "code",
     [("T", "tool call"), ("C", "code / program"), ("N", "native stack"), ("S", "learned skill (VLA)")]),
    ("A2", "Perception & grounding", "how do pixels become quantities?", "eye",
     [("I", "returned images"), ("P", "perception tools"), ("G", "metric geometry"), ("Tc", "touch")]),
    ("A3", "Control hierarchy", "who moves the robot now?", "layers",
     [("S2", "agent only"), ("S2→S1", "agent calls a skill"), ("S1→S2", "agent on demand"), ("S2▷S1", "agent reviews")]),
    ("A4", "Memory & context", "what persists?", "database",
     [("H", "episode history"), ("D", "demonstrations"), ("E", "experience"), ("L", "skill / code library")]),
    ("A5", "Improvement locus", "what changes with experience?", "cycle",
     [("∅", "nothing"), ("Ctx", "context / store"), ("Har", "harness"), ("W", "weights"), ("Co", "co-evolution")]),
]

# sub-axis of A3, drawn under it in the mind-map
A3G_AXIS = ("A3g", "Control granularity", "what one decision commands", "layers",
            [("Skill", "skills, subgoals, VLA"), ("Program", "code and specs"), ("Motion", "pose, waypoint, joint")])
TAX_AXES = AXES[:3] + [A3G_AXIS] + AXES[3:]


# ---------------------------------------------------------------- data helpers
def load():
    recs = json.load(open(os.path.join(B.DATA, "papers.json")))
    for r in recs:   # display form of TeX in titles ($π_0$)
        r["title"] = re.sub(r"\$([^$]*)\$", lambda m: re.sub(r"_\{?([^}]*)\}?", r"\1", m.group(1)), r["title"])
    lb = json.load(open(os.path.join(B.DATA, "leaderboard.json")))
    sel = json.load(open(os.path.join(B.DATA, "selected.json")))
    return recs, lb, sel


def data_date(recs):
    return max(r["date"] for r in recs if re.match(r"\d{4}-\d{2}-\d{2}$", r.get("date") or ""))


def selected(recs, sel):
    """Selected works: list of (record, short name, group) in data/selected.json order."""
    by_id = {r["id"]: r for r in recs}
    return [(by_id[w["id"]], w["name"], w["group"]) for w in sel["works"] if w["id"] in by_id]


def has_code(r):
    return bool(r.get("github") or r.get("links", {}).get("code"))


def stars_num(r):
    g = (r.get("github") or [{}])[0]
    if g.get("stars") is not None:
        return float(g["stars"])
    t = str(g.get("stars_text") or "0").lower().replace(",", "")
    try:
        return float(t[:-1]) * 1000 if t.endswith("k") else float(t)
    except ValueError:
        return 0.0


def tagged_papers(recs):
    return [r for r in recs if r["type"] in ("paper", "report") and r.get("tags")]


def nice_step(v, n=4):
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000):
        if v / s <= n:
            return s
    return 20000


def weights_list(recs):
    seen, out = set(), []
    for r in recs:
        for u in r.get("links", {}).get("weights", []):
            key = urlparse(u).path.strip("/").lower()
            if key not in seen:
                seen.add(key)
                out.append((key, r))
    return out


def papers_per_month(recs, y0):
    ps = [r for r in recs if r["type"] == "paper" and re.match(r"\d{4}-\d{2}", r.get("date") or "") and int(r["date"][:4]) >= y0]
    return ps, Counter(r["date"][:7] for r in ps)


def ink_on(bg):
    """White or ink text, whichever reads better on bg."""
    return "#FFFFFF" if contrast("#FFFFFF", bg) >= contrast(INK, bg) else INK


def badge(f, x, y, s, hue, size=6.0, h=8.0):
    """Small solid pill such as P1 (vertical centre y)."""
    return f.chip(x, y, s, h=h, size=size, fill=C(hue, "solid"), color="#FFFFFF", weight=700, padx=2.4, anchor="middle")


def year_tag(d):
    return "’" + d[2:4] if re.match(r"\d{4}", d or "") else ""


# ---------------------------------------------------------------- 1 banner
def fig_banner(recs, today):
    sec = Counter(r["section"] for r in recs)
    n_papers = sum(1 for r in recs if r["type"] == "paper")
    n_weights = len(weights_list(recs))
    f = Fig("banner", 150)
    f.text(MX + 2, 31, "Awesome Robot-Use Agents", 21, INK, 700)
    f.text(MX + 3, 45.5, "Foundation-model agents that operate robots through tools, programs and feedback", 6.9, INK2, 400, "italic")
    # right: the loop, harness (model inside) -> interface -> world, returns back
    y0, bh = 10.0, 44.0
    hx, hw = 300.0, 66.0
    f.rect(hx, y0, hw, bh, C("purple", "wash"), C("purple"), 0.8, rx=4)
    f.text(hx + hw / 2, y0 + 8.6, "harness H", 6.0, C("purple", "ink"), 700, "italic", "middle", bg=C("purple", "wash"))
    f.rect(hx + 6, y0 + 13, hw - 12, 25, C("blue", "solid"), rx=3)
    f.icon("person", hx + 10, y0 + 18.5, 11, "#FFFFFF", 2.0)
    f.text(hx + 24, y0 + 24, "model M", 6.6, "#FFFFFF", 700, bg=C("blue", "solid"))
    f.text(hx + 24, y0 + 32, "LLM / VLM", 5.6, "#FFFFFF", 400, "italic", bg=C("blue", "solid"))
    ix, iw = 384.0, 52.0
    f.rect(ix, y0, iw, bh, C("orange", "wash"), C("orange"), 0.8, rx=4)
    f.text(ix + iw / 2, y0 + 8.6, "interface I", 6.0, C("orange", "ink"), 700, "italic", "middle", bg=C("orange", "wash"))
    for k, s in enumerate(("tool calls", "programs", "skills")):
        f.chip(ix + iw / 2, y0 + 17 + k * 9, s, h=7.4, size=5.6, fill="#FFFFFF", stroke=C("orange"), sw=0.5,
               color=C("orange", "ink"), anchor="middle")
    wx, ww = 454.0, 40.0
    f.rect(wx, y0, ww, bh, C("slate", "solid"), rx=4)
    f.icon("arm", wx + ww / 2 - 9, y0 + 9, 18, "#FFFFFF", 1.9)
    f.text(wx + ww / 2, y0 + 36, "world W", 6.0, "#FFFFFF", 700, "italic", "middle", bg=C("slate", "solid"))
    ya = y0 + bh / 2
    f.line(hx + hw + 0.5, ya, ix - 1.2, ya, C("blue"), 1.1, marker=C("blue"))
    f.line(ix + iw + 0.5, ya, wx - 1.2, ya, C("blue"), 1.1, marker=C("blue"))
    yr = y0 + bh + 9
    f.poly([(wx + ww / 2, y0 + bh + 0.5), (wx + ww / 2, yr), (hx + hw / 2, yr), (hx + hw / 2, y0 + bh + 1.4)], C("green"), 1.1,
           marker=C("green"), r=3)
    lab = "tool returns and observations"
    lw = tw(lab, 5.8, 400, "italic") + 6
    xm = (wx + ww / 2 + hx + hw / 2) / 2
    f.rect(xm - lw / 2, yr - 4, lw, 8, "#FFFFFF")
    f.text(xm, yr + 2, lab, 5.8, C("green", "ink"), 400, "italic", "middle")
    # stat tiles; the paper tile carries cumulative papers per month since 2022
    ps, per_m = papers_per_month(recs, 2022)
    last = data_date(recs)[:7]
    months = [f"{y}-{m:02d}" for y in range(2022, int(last[:4]) + 1) for m in range(1, 13) if f"{y}-{m:02d}" <= last]
    cum, t = [], 0
    for k in months:
        t += per_m.get(k, 0)
        cum.append(t)
    tiles = [(f"{n_papers}", "papers", "blue", "doc"), (f"{sec['tools']}", "projects", "brown", "wrench"),
             (f"{sec['benchmarks']}", "benchmarks", "green", "flag"), (f"{n_weights}", "open checkpoints", "orange", "database"),
             (today, "updated", "slate", "clock")]
    ty, th = 80.0, 34.0
    gap = 6.0
    need = [30 + max(tw(n, 12.5 if len(n) < 6 else 9.5, 700), tw(l, 6.2)) + 6 for n, l, _, _ in tiles]
    need[0] += 78     # room for the sparkline
    extra = (W - 2 * MX - 2 - gap * (len(tiles) - 1) - sum(need)) / len(tiles)
    x = MX + 1
    for (num, lab, h, ic), nw in zip(tiles, need):
        w = nw + extra
        f.rect(x, ty, w, th, C(h, "wash"), C(h), 0.7, rx=4)
        f.rect(x + 6, ty + th / 2 - 9, 18, 18, C(h, "solid"), rx=3)
        f.icon(ic, x + 8.5, ty + th / 2 - 6.5, 13, "#FFFFFF", 1.9)
        sz = 12.5 if len(num) < 6 else 9.5
        f.text(x + 30, ty + th / 2 + 1.5, num, sz, C(h, "ink"), 700, bg=C(h, "wash"))
        f.text(x + 30.5, ty + th / 2 + 10, lab, 6.2, INK2, bg=C(h, "wash"))
        if lab == "papers":
            sx0, sx1 = x + w - 82, x + w - 7
            sy0, sy1 = ty + 6, ty + th - 9
            pts = [(sx0 + (sx1 - sx0) * i / (len(cum) - 1), sy1 - (sy1 - sy0) * v / cum[-1]) for i, v in enumerate(cum)]
            d = f"M{sx0:.2f},{sy1:.2f} " + " ".join(f"L{px:.2f},{py:.2f}" for px, py in pts) + f" L{sx1:.2f},{sy1:.2f} Z"
            f.path(d, fill=C("blue", "tint"))
            f.path("M" + " L".join(f"{px:.2f},{py:.2f}" for px, py in pts), C("blue"), 1.0, join="round")
            f.line(sx0, sy1, sx1, sy1, "#AEB6BF", 0.4)
            for yy in range(2022, int(last[:4]) + 1):
                i = months.index(f"{yy}-01")
                xx = sx0 + (sx1 - sx0) * i / (len(cum) - 1)
                f.text(xx, sy1 + 6, f"’{str(yy)[2:]}", 4.8, INK2, anchor="start" if yy == 2022 else "middle", bg=C(h, "wash"))
            f.text(sx0 + 1, sy0 + 3, "cumulative", 4.8, INK2, 400, "italic", bg=C(h, "wash"))
        x += w + gap
    f.H = ty + th + 5
    return f


# ---------------------------------------------------------------- 2 loop (definition)
def definition_props():
    return [(m.group(1), m.group(2).strip(), m.group(3).strip())
            for m in re.finditer(r"^\| \*\*(P\d)\*\* \| ([^|]+) \| ([^|]+) \|$", B.DEF_EN, re.M)]


def fig_loop():
    f = Fig("rua_loop", 260)
    top = f.title("One Step of a Robot-Use Agent", "A = (M, H, I, W): a model in a harness acts through an interface on the world")
    props = definition_props()
    P_HUE = {"P1": "blue", "P2": "green", "P3": "teal", "P4": "pink"}
    P_ICON = {"P1": "code", "P2": "eye", "P3": "camera", "P4": "cycle"}
    labels = {a: dict(ls) for a, _, _, _, ls in AXES}
    y0, ph = top + 14, 94.0
    # harness H with model M and memory
    hx, hw = MX, 160.0
    f.rect(hx, y0, hw, ph, C("purple", "wash"), C("purple"), 0.9, rx=5)
    f.icon("layers", hx + 6, y0 + 4.5, 10, C("purple"), 2.0)
    f.text(hx + 19, y0 + 12.3, [("Harness ", {}), ("H", {"style": "italic"})], 7.6, C("purple", "ink"), 700, bg=C("purple", "wash"))
    mx_, my_, mw_, mh_ = hx + 8, y0 + 20, hw - 16, 32.0
    f.rect(mx_, my_, mw_, mh_, C("blue", "solid"), rx=4)
    f.icon("person", mx_ + 6, my_ + 8, 16, "#FFFFFF", 1.9)
    f.text(mx_ + 28, my_ + 13.5, [("Model ", {}), ("M", {"style": "italic"})], 7.6, "#FFFFFF", 700, bg=C("blue", "solid"))
    f.text(mx_ + 28, my_ + 24, "foundation model (LLM / VLM)", 6.0, "#FFFFFF", 400, "italic", bg=C("blue", "solid"))
    cy = my_ + mh_ + 6
    ch = ph - (cy - y0) - 8
    f.rect(mx_, cy, mw_, ch, "#FFFFFF", C("purple"), 0.6, rx=2.5)
    f.text(mx_ + 5, cy + 9, "memory & context (A4)", 6.3, C("purple", "ink"), 700)
    a4 = " · ".join(labels["A4"].values())
    for j, ln in enumerate(wrap(a4, 5.9, mw_ - 10)):
        f.text(mx_ + 5, cy + 17.5 + j * 7.4, ln, 5.9, INK2)
    # interface I
    ix, iw = 196.0, 132.0
    f.rect(ix, y0, iw, ph, C("orange", "wash"), C("orange"), 0.9, rx=5)
    f.icon("code", ix + 6, y0 + 4.5, 10, C("orange", "ink"), 2.0)
    f.text(ix + 19, y0 + 12.3, [("Interface ", {}), ("I", {"style": "italic"})], 7.6, C("orange", "ink"), 700, bg=C("orange", "wash"))
    f.text(ix + 8, y0 + 24, "one decision is (A1)", 6.0, INK2, 400, "italic", bg=C("orange", "wash"))
    for k, (code, desc) in enumerate(labels["A1"].items()):
        yy = y0 + 33 + k * 15
        f.rect(ix + 8, yy - 6, iw - 16, 12, "#FFFFFF", C("orange"), 0.6, rx=2.5)
        f.text(ix + 13, yy + 2.1, [(code, {"weight": 700, "fill": C("orange", "ink")}), ("  " + desc, {})], 6.3, INK)
    # world W
    wx, ww = 356.0, W - MX - 356.0
    f.rect(wx, y0, ww, ph, C("slate", "wash"), C("slate"), 0.9, rx=5)
    f.icon("cube", wx + 6, y0 + 4.5, 10, C("slate"), 2.0)
    f.text(wx + 19, y0 + 12.3, [("World ", {}), ("W", {"style": "italic"})], 7.6, C("slate", "ink"), 700, bg=C("slate", "wash"))
    f.text(wx + 8, y0 + 24, "simulator or real robot", 6.0, INK2, 400, "italic", bg=C("slate", "wash"))
    cx1, cx2 = wx + ww * 0.3, wx + ww * 0.72
    f.rect(wx + 8, y0 + 30, ww - 16, ph - 38, "#FFFFFF", C("slate"), 0.6, rx=2.5)
    f.icon("arm", cx1 - 13, y0 + 35, 26, C("slate"), 1.7)
    f.icon("camera", cx2 - 11, y0 + 38, 22, C("slate"), 1.7)
    f.text(cx1, y0 + 70, "robot", 6.0, INK2, 400, "italic", "middle")
    f.text(cx2, y0 + 70, "sensors", 6.0, INK2, 400, "italic", "middle")
    f.text(wx + ww / 2, y0 + 81, "actuators · cameras · state", 5.9, INK2, anchor="middle")
    # P1: harness -> interface -> world
    ya = my_ + mh_ / 2
    f.line(hx + hw + 0.6, ya, ix - 1.4, ya, C("blue", "solid"), 1.2, marker=C("blue", "solid"))
    badge(f, (hx + hw + ix) / 2, ya - 7.5, "P1", "blue")
    f.line(ix + iw + 0.6, ya, wx - 1.4, ya, C("blue", "solid"), 1.2, marker=C("blue", "solid"))
    f.text((ix + iw + wx) / 2, ya - 4, "acts", 5.8, C("blue", "ink"), 400, "italic", "middle")
    # P3: the agent asks for views (dashed, over the top of the interface)
    yq = y0 - 6.5
    f.poly([(mx_ + mw_ - 14, my_), (mx_ + mw_ - 14, yq), (cx2, yq), (cx2, y0 + 37.5)], C("teal", "solid"), 1.0, dash="3,2",
           marker=C("teal", "solid"), r=3)
    qlab = "requests views and perception on demand"
    qx = (ix + iw / 2)
    qw = tw(qlab, 5.9, 400, "italic") + 22
    f.rect(qx - qw / 2, yq - 4.2, qw, 8.4, "#FFFFFF")
    badge(f, qx - qw / 2 + 6.5, yq, "P3", "teal", size=5.6, h=7.4)
    f.text(qx - qw / 2 + 13.5, yq + 2.1, qlab, 5.9, C("teal", "ink"), 400, "italic")
    # P2: returns back into the harness
    yr = y0 + ph + 10
    f.poly([(wx + ww / 2, y0 + ph + 0.5), (wx + ww / 2, yr), (hx + hw * 0.72, yr), (hx + hw * 0.72, y0 + ph + 1.6)],
           C("green", "solid"), 1.2, marker=C("green", "solid"), r=3)
    rlab = "tool returns and new observations"
    rw = tw(rlab, 6.0, 400, "italic") + 22
    rx_ = (wx + ww / 2 + hx + hw * 0.72) / 2 + 20
    f.rect(rx_ - rw / 2, yr - 4.4, rw, 8.8, "#FFFFFF")
    badge(f, rx_ - rw / 2 + 6.5, yr, "P2", "green", size=5.6, h=7.4)
    f.text(rx_ - rw / 2 + 13.5, yr + 2.1, rlab, 6.0, C("green", "ink"), 400, "italic")
    # P4: improvement operator (dashed), feeding the harness
    iy = yr + 12
    iw2 = W - 2 * MX
    f.rect(MX, iy, iw2, 22, C("pink", "wash"), C("pink"), 0.9, rx=4, dash="3,2")
    f.icon("cycle", MX + 5, iy + 5, 12, C("pink", "ink"), 2.0)
    f.text(MX + 21, iy + 9.2, "improvement with experience (A5)", 6.6, C("pink", "ink"), 700, bg=C("pink", "wash"))
    a5 = " · ".join(v for k, v in labels["A5"].items() if k != "∅")
    f.text(MX + 21, iy + 17.6, a5, 6.0, INK2, bg=C("pink", "wash"))
    badge(f, MX + iw2 - 10, iy + 6.5, "P4", "pink", size=5.6, h=7.4)
    f.line(hx + hw * 0.3, iy - 0.4, hx + hw * 0.3, y0 + ph + 1.4, C("pink", "solid"), 1.0, dash="3,2", marker=C("pink", "solid"))
    ex = wx + ww * 0.25
    f.line(ex, yr + 1.4, ex, iy - 1.2, C("pink", "solid"), 1.0, dash="3,2", marker=C("pink", "solid"))
    f.text(ex + 3, yr + 8.6, "experience", 5.8, C("pink", "ink"), 400, "italic")
    # property cards
    py = iy + 30
    gx = 6.0
    cw = (W - 2 * MX - 3 * gx) / 4
    wraps = [wrap(m, 5.8, cw - 10) for _, _, m in props]
    nsz = 6.3
    while any(tw(nm_, nsz, 700) > cw - 10 for _, nm_, _ in props):
        nsz -= 0.1
    chh = 33.5 + 7.0 * (max(len(w_) for w_ in wraps) - 1)
    for k, ((p, name, _), lines) in enumerate(zip(props, wraps)):
        h = P_HUE.get(p, "slate")
        x = MX + k * (cw + gx)
        f.rect(x, py, cw, chh, C(h, "wash"), C(h), 0.8, rx=4)
        f.icon(P_ICON[p], x + 5, py + 4.5, 10, C(h, "ink"), 2.0)
        f.text(x + 18, py + 12, p, 7.0, C(h, "ink"), 700, bg=C(h, "wash"))
        f.text(x + 5, py + 21.5, name, nsz, INK, 700, bg=C(h, "wash"))
        for j, ln in enumerate(lines):
            f.text(x + 5, py + 29.5 + j * 7.0, ln, 5.8, INK2, bg=C(h, "wash"))
    f.H = py + chh + 4 + 8
    return f


# ---------------------------------------------------------------- 3 taxonomy mind-map
def label_counts(recs):
    t = tagged_papers(recs)
    cnt = {a: Counter() for a, *_ in TAX_AXES}
    for r in t:
        cnt["A3"][B.a3k(r)] += 1
        cnt["A5"][B.a5k(r)] += 1
        for a in ("A1", "A2", "A3g", "A4"):
            for v in set(x.split(" ")[0] for x in (r["tags"].get(a) or [])):
                cnt[a][v] += 1
    return t, cnt


def rec_labels(r, axis):
    out = set()
    for v in r["tags"].get(axis) or []:
        for part in v.split("/"):
            k = part.strip().split(" ")[0]
            if k:
                out.add(k)
    if axis == "A3":
        out &= set(B.A3_ORDER)
    return out


def fig_taxonomy(recs, sel):
    t, cnt = label_counts(recs)
    sw = selected(recs, sel)
    pitch, agap, sgap = 12.6, 6.4, 3.0
    top = 30.0
    rows = sum(len(a[4]) for a in TAX_AXES)
    body = rows * pitch + (len(AXES) - 1) * agap + sgap
    f = Fig("taxonomy_map", 10)
    f.title("A Five-Axis Taxonomy of Robot-Use Agents", f"{len(t)} tagged papers; tags name the {len(sw)} selected works")
    rx0, rw = MX, 64.0
    hx0, hw = 82.0, 104.0
    lx0, lw = 200.0, 84.0
    cx = lx0 + lw + 10.5
    tx0, tx1 = cx + 11, W - MX
    ymid = top + body / 2
    rh = 92.0
    # chips per label: every selected work is shown at least once where it fits
    shown = Counter()
    y = top
    layout = []
    for k, (a, name, q, ic, labels) in enumerate(TAX_AXES):
        if a == "A3g":
            y += sgap - agap
        ys = [y + pitch / 2 + i * pitch for i in range(len(labels))]
        layout.append((a, name, q, ic, labels, ys))
        y += len(labels) * pitch + agap
    chips = {}
    order_rows = [(a, lab) for a, *_r, labels, _ys in layout for lab, _ in labels]
    for a, lab in order_rows:
        cand = [(r, nm) for r, nm, _ in sw if lab in rec_labels(r, a)]
        cand.sort(key=lambda c: (shown[c[1]] > 0, -int(c[0]["date"][:4] if c[0].get("date") else 0), c[0]["date"] or ""))
        fit, x = [], tx0
        for k, (r, nm) in enumerate(cand):
            more = len(cand) - len(fit) - 1
            wt = tw(nm, 6.0, 700 if (r["date"] or "") >= "2026" else 400) + tw(" " + year_tag(r["date"]), 6.0) + 5.2
            res = (tw(f"+{more}", 6.0, 700) + 6.5) if more else 0
            if x + wt + res > tx1:
                break
            fit.append((r, nm))
            x += wt + 2.6
        for _, nm in fit:
            shown[nm] += 1
        chips[(a, lab)] = (sorted(fit, key=lambda c: c[0]["date"] or "9999"), len(cand) - len(fit))
    # root
    f.rect(rx0, ymid - rh / 2, rw, rh, C("slate", "solid"), rx=6)
    f.icon("arm", rx0 + rw / 2 - 11, ymid - rh / 2 + 9, 22, "#FFFFFF", 1.6)
    f.text(rx0 + rw / 2, ymid + 2, "Robot-Use", 8.8, "#FFFFFF", 700, anchor="middle", bg=C("slate", "solid"))
    f.text(rx0 + rw / 2, ymid + 12.6, "Agent", 8.8, "#FFFFFF", 700, anchor="middle", bg=C("slate", "solid"))
    f.text(rx0 + rw / 2, ymid + 25.5, [("A", {"style": "italic"}), (" = (", {}), ("M", {"style": "italic"}), (", ", {}),
                                       ("H", {"style": "italic"}), (", ", {}), ("I", {"style": "italic"}), (", ", {}),
                                       ("W", {"style": "italic"}), (")", {})], 6.5, "#FFFFFF", anchor="middle", bg=C("slate", "solid"))
    f.text(rx0 + rw / 2, ymid + 37, f"{len(AXES)} axes, {rows} labels", 6.0, "#FFFFFF", 400, "italic", "middle", bg=C("slate", "solid"))
    hub_box = {}
    for a, name, q, ic, labels, ys in layout:
        h = AXIS_HUE[a]
        ay = (ys[0] + ys[-1]) / 2
        if a == "A3g":   # sub-axis: a lighter hub hanging from the A3 hub
            sx0, sh = hx0 + 14, 26.0
            hub_r = hx0 + hw
            px, py = hub_box["A3"]
            f.path(f"M{px:.2f},{py:.2f} L{px:.2f},{ay - 3:.2f} Q{px:.2f},{ay:.2f} {px + 3:.2f},{ay:.2f} L{sx0:.2f},{ay:.2f}",
                   C(h), 1.3)
            f.rect(sx0, ay - sh / 2, hub_r - sx0, sh, C(h, "tint"), C(h, "solid"), 0.9, rx=5)
            f.icon(ic, sx0 + 3.5, ay - 5, 10, C(h, "ink"), 1.9)
            f.text(sx0 + 15.5, ay - 1.2, [(a, {}), ("  " + name, {})], 6.6, C(h, "ink"), 700, bg=C(h, "tint"))
            f.text(sx0 + 15.5, ay + 7.4, q, 5.6, C(h, "ink"), 400, "italic", bg=C(h, "tint"))
            assert tw(f"{a}  {name}", 6.6, 700) < hub_r - sx0 - 17 and tw(q, 5.6, 400, "italic") < hub_r - sx0 - 17
        else:
            hh = 30.0 if tw(f"{a}  {name}", 7.3, 700) < hw - 26 else 38.0
            hub_box[a] = (hx0 + 7, ay + hh / 2)
            hub_r = hx0 + hw
            # ribbon root -> hub
            oy = ymid - 3 + (["A1", "A2", "A3", "A4", "A5"].index(a) - 2) * 1.2
            f.path(f"M{rx0 + rw:.2f},{oy:.2f} C{rx0 + rw + 8:.2f},{oy:.2f} {hx0 - 8:.2f},{ay - 4:.2f} {hx0:.2f},{ay - 4:.2f} "
                   f"L{hx0:.2f},{ay + 4:.2f} C{hx0 - 8:.2f},{ay + 4:.2f} {rx0 + rw + 8:.2f},{oy + 1.8:.2f} {rx0 + rw:.2f},{oy + 1.8:.2f} Z",
                   fill=C(h), opacity=0.85)
            f.rect(hx0, ay - hh / 2, hw, hh, C(h, "solid"), rx=5)
            f.icon(ic, hx0 + 4.5, ay - 6.5, 13, "#FFFFFF", 1.9)
            if hh == 30.0:
                f.text(hx0 + 21, ay - 1.4, [(a, {}), ("  " + name, {})], 7.3, "#FFFFFF", 700, bg=C(h, "solid"))
                f.text(hx0 + 21, ay + 8.6, q, 5.9, "#FFFFFF", 400, "italic", bg=C(h, "solid"))
            else:
                w1 = wrap(f"{a}  {name}", 7.3, hw - 25, 700)
                for j, ln in enumerate(w1[:2]):
                    f.text(hx0 + 21, ay - 7.5 + j * 8.6, ln, 7.3, "#FFFFFF", 700, bg=C(h, "solid"))
                f.text(hx0 + 21, ay + 12.2, q, 5.9, "#FFFFFF", 400, "italic", bg=C(h, "solid"))
        for (lab, desc), yy in zip(labels, ys):
            f.path(f"M{hub_r:.2f},{ay:.2f} C{hub_r + 8:.2f},{ay:.2f} {lx0 - 8:.2f},{yy:.2f} {lx0:.2f},{yy:.2f}", C(h), 1.3)
            f.rect(lx0, yy - 5.2, lw, 10.4, C(h, "tint"), C(h), 0.8, rx=3)
            f.text(lx0 + 3.5, yy + 2.3, [(lab, {"weight": 700}), (" " + desc, {})], 6.4, C(h, "ink"), bg=C(h, "tint"))
            assert spans_w([(lab, {"weight": 700}), (" " + desc, {})], 6.4) < lw - 5, (lab, desc)
            fit, more = chips[(a, lab)]
            f.line(lx0 + lw, yy, tx0 if fit else cx, yy, C(h), 0.9)
            v = str(cnt[a].get(lab, 0))
            pw_ = max(9.4, tw(v, 6.0, 700) + 4.4)
            f.rect(cx - pw_ / 2, yy - 4.7, pw_, 9.4, C(h, "solid"), rx=4.7)
            f.text(cx, yy + 2.1, v, 6.0, "#FFFFFF", 700, anchor="middle", bg=C(h, "solid"))
            x = tx0
            for r, nm in fit:
                new = (r["date"] or "") >= "2026"
                lab_s = [(nm, {"weight": 700 if new else 400}), (" " + year_tag(r["date"]), {"fill": C(h, "ink")})]
                _, x1 = f.chip(x, yy, lab_s, h=9.4, size=6.0, fill=C(h, "wash") if new else "#FFFFFF", stroke=C(h),
                               sw=0.7 if new else 0.5, dash=None if new else "1.6,1.0", color=INK, padx=2.6, rx=4.2)
                x = x1 + 2.6
            if more:
                f.chip(x, yy, f"+{more}", h=9.4, size=6.0, fill=C(h, "solid"), color="#FFFFFF", weight=700, padx=2.6, rx=4.2)
    # legend, centred under the chips
    ly = top + body + 9
    years = sorted({r["date"][:4] for r, _, _ in sw if re.match(r"\d{4}", r.get("date") or "")})
    old = [y_ for y_ in years if y_ < "2026"]
    parts = [("pill", "n", "tagged papers with the label"), ("new", "2026", None), ("old", f"{old[0]}–{old[-1][2:]}",
             "selected works by year"), ("more", "+k", "more")]
    def legend(dry):
        x = 0.0
        for kind, sym, txt in parts:
            sw_ = tw(sym, 6.0, 700 if kind != "old" else 400, "italic" if kind == "pill" else "normal") + 5.2
            if not dry:
                if kind == "pill":
                    f.chip(x0 + x, ly, [(sym, {"style": "italic"})], h=8.6, size=6.0, fill=C("slate", "solid"), color="#FFFFFF", weight=700, rx=4.3)
                elif kind == "new":
                    f.chip(x0 + x, ly, sym, h=8.6, size=6.0, fill=C("slate", "wash"), stroke=C("slate"), sw=0.7, weight=700, rx=4.3)
                elif kind == "old":
                    f.chip(x0 + x, ly, sym, h=8.6, size=6.0, fill="#FFFFFF", stroke=C("slate"), sw=0.5, dash="1.6,1.0", rx=4.3)
                else:
                    f.chip(x0 + x, ly, sym, h=8.6, size=6.0, fill=C("slate", "solid"), color="#FFFFFF", weight=700, rx=4.3)
            x += sw_ + 3
            if txt:
                if not dry:
                    f.text(x0 + x, ly + 2.2, txt, 6.2, INK2, 400, "italic")
                x += tw(txt, 6.2, 400, "italic") + 12
        return x
    x0 = 0.0
    x0 = (tx0 + W - MX) / 2 - legend(True) / 2
    x0 = min(x0, W - MX - legend(True))
    legend(False)
    # band: the same papers by topic
    by = ly + 9
    topics = [("selfimprove", "self-improvement"), ("training", "training"), ("safety", "safety and recovery"),
              ("multirobot", "multi-robot and mobile"), ("benchmarks", "benchmarks")]
    sec = Counter(r["section"] for r in recs)
    f.rect(MX, by, W - 2 * MX, 13, C("slate", "wash"), C("slate"), 0.7, rx=4)
    f.icon("grid", MX + 4, by + 2.5, 8, C("slate"), 2.0)
    x = MX + 15
    x += f.text(x, by + 8.9, "Also organized by topic:", 6.6, C("slate", "ink"), 700, bg=C("slate", "wash")) + 6
    parts = []
    for k, (s, lab) in enumerate(topics):
        parts.append((lab + " ", {}))
        parts.append((str(sec[s]), {"weight": 700}))
        if k < len(topics) - 1:
            parts.append(("  ·  ", {}))
    f.text(x, by + 8.9, parts, 6.4, INK, bg=C("slate", "wash"))
    f.H = by + 13 + 3
    return f


# ---------------------------------------------------------------- 4 timeline (swim lanes)
def display_name(title, maxlen=24):
    head = re.split(r":\s", title)[0].strip()
    return head if len(head) <= maxlen else None


def _hit(a, b, m=0.6):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


CH_H, CH_DY, CH_SZ, HOOK = 7.8, 9.0, 6.1, 2.4


def _chip_w(nm, filled):
    return tw(nm, CH_SZ, 700 if filled else 400) + 5.2


def _place(order, x_max, x_min, max_lev, gap=2.2):
    rects, segs, out = [], [], []
    for x, items in order:
        ws = [_chip_w(n, fl) for n, fl in items]
        cw = sum(ws) + gap * (len(ws) - 1)
        right = x + HOOK + cw <= x_max
        x0 = x + HOOK if right else x - HOOK - cw
        x0 = max(x0, x_min)
        for lev in [k * s for k in range(1, max_lev + 1) for s in (1, -1)]:
            ly = -lev * CH_DY
            seg = (x - 0.3, min(0, ly), x + 0.3, max(0, ly))
            rect = (x0, ly - CH_H / 2, x0 + cw, ly + CH_H / 2)
            if any(_hit(seg, r, 0.4) or _hit(rect, r) for r in rects) or any(_hit(rect, s_, 0.4) for s_ in segs):
                continue
            rects.append(rect)
            segs.append(seg)
            out.append((x, ly, x0, ws, items, lev, right))
            break
        else:
            return None
    return out


def place_tags(groups, x_max, x_min, max_lev=5):
    rnd = random.Random(7)
    orders = [sorted(groups, key=lambda g: -g[0]), sorted(groups, key=lambda g: g[0])]
    for _ in range(300):
        o = list(groups)
        rnd.shuffle(o)
        orders.append(o)
    best = None
    for o in orders:
        res = _place(o, x_max, x_min, max_lev)
        if res is None:
            continue
        up = max([p[5] for p in res if p[5] > 0] or [0])
        dn = max([-p[5] for p in res if p[5] < 0] or [0])
        score = (up + dn, sum(abs(p[5]) for p in res))
        if best is None or score < best[0]:
            best = (score, res)
    if best is None:
        raise RuntimeError("no room for the tags of one lane")
    return best[1]


def fig_timeline(recs, sel):
    sw = selected(recs, sel)
    sel_ids = {r["id"] for r, _, _ in sw}
    y_first = min(r["date"][:4] for r, _, _ in sw if r.get("date"))
    bench = [r for r in recs if r["section"] == "benchmarks" and r["id"] not in sel_ids and r.get("github")
             and re.match(r"\d{4}-\d{2}", r.get("date") or "") and r["date"][:4] >= y_first and display_name(r["title"])]
    bench = sorted(bench, key=lambda r: -stars_num(r))[:8]
    lanes = []
    for i, g in enumerate(sel["groups"]):
        hname, ic = GROUP_STYLE[i % len(GROUP_STYLE)]
        its = [(r, nm) for r, nm, gg in sw if gg == g]
        if its:
            lanes.append((g, hname, ic, its, "node"))
    lanes.append((f"Most-starred benchmarks (top {len(bench)})", "green", "flag", [(r, display_name(r["title"])) for r in bench], "diamond"))
    dated = [r["date"] for *_, its, _k in lanes for r, _ in its if re.match(r"\d{4}-\d{2}", r.get("date") or "")]
    last = data_date(recs)
    y0, yl = int(min(dated)[:4]), int(last[:4])
    xa, xb = 10.0, W - MX
    slot = 36.0
    xe = xb - slot - 4         # end of the dated axis
    wy = 60.0
    nY = yl - y0
    xL = xa + nY * wy
    wm = (xe - xL) / 12

    def xpos(d):
        if not re.match(r"\d{4}-\d{2}", d or ""):
            return xb - slot / 2
        y, m = int(d[:4]), int(d[5:7])
        day = int(d[8:10]) if len(d) >= 10 else 15
        fr = m - 1 + (day - 1) / 31
        return xa + (y - y0) * wy + fr / 12 * wy if y < yl else xL + fr * wm

    f = Fig("timeline", 10)
    top = f.title("Robot-Use Agents over Time",
                  f"The {len(sw)} selected works by group and the most-starred benchmarks, with papers per month") + 4
    # legend at the top right
    lx = W - MX
    items = [("diamond", "benchmark"), ("node", "work"), ("open", "no code link"), ("filled", "code released")]
    ly = 18.0
    for kind, lab in items:
        lw_ = tw(lab, 6.0, 400, "italic")
        lx -= lw_
        f.text(lx, ly + 2.1, lab, 6.0, INK2, 400, "italic")
        lx -= 3
        if kind == "filled":
            lx -= 12
            f.rect(lx, ly - 3.9, 12, 7.8, C("slate", "solid"), rx=3.9)
        elif kind == "open":
            lx -= 12
            f.rect(lx, ly - 3.9, 12, 7.8, "#FFFFFF", C("slate"), 0.6, rx=3.9)
        elif kind == "node":
            lx -= 3
            f.circle(lx, ly, 2.4, "#FFFFFF", C("slate"), 1.2)
            f.circle(lx, ly, 1.1, C("slate"))
            lx -= 3
        else:
            lx -= 3.4
            f.diamond(lx, ly, 3.2, "#FFFFFF", C("slate"), 1.1)
            lx -= 3.4
        lx -= 9
    # lanes
    laid = []
    for name, hname, ic, its, kind in lanes:
        bym = defaultdict(list)
        for r, nm in sorted(its, key=lambda t: t[0].get("date") or "9999"):
            key = r["date"][:7] if re.match(r"\d{4}-\d{2}", r.get("date") or "") else "nm"
            bym[key].append((r, nm))
        groups = [(xpos(lst[0][0].get("date")), [(nm, has_code(r)) for r, nm in lst]) for lst in bym.values()]
        placed = place_tags(groups, xb - 1, xa)
        rects = [(x0, ly_ - CH_H / 2, x0 + sum(ws) + 2.2 * (len(ws) - 1), ly_ + CH_H / 2) for x, ly_, x0, ws, _, _, _ in placed]
        rects += [(x - 0.5, min(0, ly_), x + 0.5, max(0, ly_)) for x, ly_, *_ in placed]
        up = max([p[5] for p in placed if p[5] > 0] or [0])
        dn = max([-p[5] for p in placed if p[5] < 0] or [0])
        # lane label: bold italic with icon, in the first free spot just above the rail
        lw_ = tw(name, 7.0, 700, "italic") + 13
        spot = None
        for lev in (1, 2, -1, -2, 3, -3):
            ly_ = -lev * CH_DY
            for lx0 in (xa + 2, xe - lw_ - 2, xL + 4):
                rr = (lx0, ly_ - 4.5, lx0 + lw_, ly_ + 4.5)
                if not any(_hit(rr, q, 1.0) for q in rects):
                    spot = (lx0, ly_, lev)
                    break
            if spot:
                break
        up = max(up, spot[2] if spot[2] > 0 else 0)
        dn = max(dn, -spot[2] if spot[2] < 0 else 0)
        laid.append((name, hname, ic, its, kind, placed, up * CH_DY + 6, dn * CH_DY + 6, spot))
    lane_gap = 1.8
    y = top
    ys = []
    for name, hname, ic, its, kind, placed, h_up, h_dn, spot in laid:
        ys.append((y, y + h_up))
        y += h_up + h_dn + lane_gap
    strip_y = y
    strip_h = 44.0
    axis_y = strip_y + strip_h + 3
    f.H = axis_y + 23
    bounds = [xa + k * wy for k in range(1, nY + 1)]
    for (name, hname, ic, its, kind, placed, h_up, h_dn, spot), (ly0, rail) in zip(laid, ys):
        f.rect(MX - 2, ly0, W - 2 * MX + 4, h_up + h_dn, C(hname, "wash"), rx=4)
        for bx in bounds:
            f.line(bx, ly0, bx, ly0 + h_up + h_dn, "#FFFFFF", 1.0)
        lx0, lyy, _ = spot
        f.icon(ic, lx0, rail + lyy - 4.6, 9.2, C(hname, "ink"), 2.1)
        f.text(lx0 + 12, rail + lyy + 2.4, name, 7.0, C(hname, "ink"), 700, "italic", bg=C(hname, "wash"))
        f.line(xa, rail, xe, rail, C(hname), 2.6)
        f.line(xe + 3, rail, xb, rail, C(hname), 1.2, dash="2,1.6")
        for x, lyy, x0, ws, items_, lev, right in placed:
            yy = rail + lyy
            f.line(x, rail, x, yy, C(hname), 0.7)
            hx_ = x0 if right else x0 + sum(ws) + 2.2 * (len(ws) - 1)
            f.line(x, yy, hx_, yy, C(hname), 0.7)
            xx = x0
            for (nm, filled), w_ in zip(items_, ws):
                if filled:
                    f.chip(xx, yy, nm, h=CH_H, size=CH_SZ, fill=C(hname, "solid"), color="#FFFFFF", weight=700, padx=2.6)
                else:
                    f.chip(xx, yy, nm, h=CH_H, size=CH_SZ, fill="#FFFFFF", stroke=C(hname), sw=0.6, color=C(hname, "ink"), padx=2.6)
                xx += w_ + 2.2
        for r, nm in its:
            x = xpos(r.get("date"))
            if kind == "diamond":
                f.diamond(x, rail, 3.2, "#FFFFFF", C(hname), 1.1)
            else:
                f.circle(x, rail, 2.4, "#FFFFFF", C(hname), 1.2)
                f.circle(x, rail, 1.1, C(hname))
    # papers per month
    ps, per_m = papers_per_month(recs, y0)
    f.rect(MX - 2, strip_y, W - 2 * MX + 4, strip_h, C("slate", "wash"), rx=4)
    for bx in bounds:
        f.line(bx, strip_y, bx, strip_y + strip_h, "#FFFFFF", 1.0)
    base_y = strip_y + strip_h - 4
    vmax = max(per_m.values())
    hmax = strip_h - 14
    f.icon("doc", xa + 2, strip_y + 5, 9.2, C("slate", "ink"), 2.0)
    f.text(xa + 14, strip_y + 12, "Papers per month", 7.0, C("slate", "ink"), 700, "italic", bg=C("slate", "wash"))
    f.text(xa + 14, strip_y + 20, f"{len(ps)} since {y0}", 6.0, INK2, 400, "italic", bg=C("slate", "wash"))
    for yr in range(y0, yl + 1):
        tot = 0
        for m in range(1, 13):
            key = f"{yr}-{m:02d}"
            if key > last[:7]:
                continue
            v = per_m.get(key, 0)
            tot += v
            if yr < yl:
                xc, bw = xa + (yr - y0) * wy + (m - 0.5) / 12 * wy, wy / 12 * 0.62
            else:
                xc, bw = xL + (m - 0.5) * wm, wm * 0.56
            if v:
                hh = max(hmax * v / vmax, 0.8)
                f.rect(xc - bw / 2, base_y - hh, bw, hh, C("blue") if yr == yl else YEAR_FILL, rx=min(1.0, bw / 2))
            if yr == yl:
                f.text(xc, base_y - hmax * v / vmax - 2.2, str(v), 5.6, INK2, anchor="middle", bg=C("slate", "wash"))
        if yr < yl and yr > y0:
            f.text(xa + (yr - y0 + 0.5) * wy, base_y - 8, f"{tot} in {yr}", 5.6, INK2, 400, "italic", "middle", bg=C("slate", "wash"))
        elif yr == y0:
            f.text(xa + (yr - y0 + 0.5) * wy, base_y - 8, f"{tot} in {yr}", 5.6, INK2, 400, "italic", "middle", bg=C("slate", "wash"))
    f.line(xa, base_y, xe, base_y, "#AEB6BF", 0.5)
    # axis
    for k in range(nY):
        x0 = xa + k * wy + 0.6
        f.rect(x0, axis_y, wy - 1.2, 10, YEAR_FILL, rx=2)
        f.text(x0 + (wy - 1.2) / 2, axis_y + 7.3, str(y0 + k), 7.0, "#FFFFFF", 700, anchor="middle", bg=YEAR_FILL)
    f.rect(xL + 0.6, axis_y, 12 * wm - 1.2, 10, C("blue", "solid"), rx=2)
    for m in range(12):
        f.text(xL + (m + 0.5) * wm, axis_y + 7.2, "JFMAMJJASOND"[m], 6.2, "#FFFFFF", 700, anchor="middle", bg=C("blue", "solid"))
        if m:
            f.line(xL + m * wm, axis_y, xL + m * wm, axis_y + 2, "#FFFFFF", 0.6)
    f.text(xL + 6 * wm, axis_y + 18.5, f"{yl}, one tick per month", 6.4, C("blue", "ink"), 700, "italic", "middle")
    f.rect(xb - slot, axis_y, slot, 10, "#FFFFFF", YEAR_FILL, 0.6, rx=2, dash="1.5,1.2")
    f.text(xb - slot / 2, axis_y + 7, "no month", 6.2, INK2, 400, "italic", "middle")
    return f


# ---------------------------------------------------------------- 5 A3 x A5 matrix
RAMP = ["#E8F8F5", "#A3E4D7", "#48C9B0", "#17A589", "#117A65", "#0B5345"]


def ramp(t):
    t = max(0.0, min(1.0, t)) * (len(RAMP) - 1)
    i = min(int(t), len(RAMP) - 2)
    return mix(RAMP[i], RAMP[i + 1], t - i)


def cell_fill(v, vmax):
    """Ramp colour; mid-tones that would hold neither white nor ink text at 4.5:1 are darkened slightly."""
    fc = ramp(0.12 + 0.88 * (v / vmax) ** 0.5)
    if max(contrast("#FFFFFF", fc), contrast(INK, fc)) < 4.5:
        fc = deepen(fc, 4.5, ["#FFFFFF"])
    return fc


def fig_heatmap(recs):
    t = tagged_papers(recs)
    rows = [a for a in B.A5_ORDER if any(B.a5k(r) == a for r in t)]
    cols = B.A3_ORDER
    M = [[sum(1 for r in t if B.a5k(r) == a5 and B.a3k(r) == a3) for a3 in cols] for a5 in rows]
    rname = dict(AXES[4][4]) | {"?": "not determinable", "n/a": "does not apply"}
    cname = dict(AXES[2][4]) | {"n/a": "does not apply"}
    f = Fig("a3_a5_heatmap", 10)
    top = f.title("Who Moves the Robot (A3) and What Improves (A5)", f"Paper counts over {len(t)} tagged papers") + 3
    lx, lw = MX, 104.0
    g = 2.4
    tcw = 44.0
    gx = lx + lw + 6
    cw = (W - MX - tcw - 6 - gx - g * (len(cols) - 1)) / len(cols)
    for a3 in cols:   # header labels stay on one line
        assert tw(cname[a3], 6.1) < cw - 4, cname[a3]
    ch = 17.0
    # hub bars
    f.rect(lx, top, lw, 15, C("pink", "solid"), rx=4)
    f.icon("cycle", lx + 4, top + 2.5, 10, "#FFFFFF", 2.0)
    f.text(lx + 17, top + 10.2, "A5  Improvement locus", 7.0, "#FFFFFF", 700, bg=C("pink", "solid"))
    a3w = len(cols) * (cw + g) - g
    f.rect(gx, top, a3w, 15, C("orange", "solid"), rx=4)
    f.icon("layers", gx + 4, top + 2.5, 10, "#FFFFFF", 2.0)
    f.text(gx + 17, top + 10.2, [("A3  Control hierarchy", {"weight": 700}), ("    who moves the robot now?", {"style": "italic", "scale": 0.86})],
           7.0, "#FFFFFF", bg=C("orange", "solid"))
    hy = top + 19
    hh = 20.0
    for j, a3 in enumerate(cols):
        x = gx + j * (cw + g)
        f.rect(x, hy, cw, hh, C("orange", "tint"), C("orange"), 0.6, rx=3)
        f.text(x + cw / 2, hy + 8.4, a3, 7.0, C("orange", "ink"), 700, anchor="middle", bg=C("orange", "tint"))
        f.text(x + cw / 2, hy + 16.2, cname[a3], 6.1, INK, anchor="middle", bg=C("orange", "tint"))
    xs = gx + len(cols) * (cw + g) + 3.6
    f.rect(xs, hy, tcw, hh, C("slate", "tint"), C("slate"), 0.6, rx=3)
    f.text(xs + tcw / 2, hy + 12.4, "total", 6.8, C("slate", "ink"), 700, anchor="middle", bg=C("slate", "tint"))
    gy = hy + hh + 4
    vmax = max(max(r_) for r_ in M)
    rmax = max(sum(r_) for r_ in M)
    cmax = max(sum(M[i][j] for i in range(len(rows))) for j in range(len(cols)))
    for i, a5 in enumerate(rows):
        y = gy + i * (ch + g)
        f.rect(lx, y, lw, ch, C("pink", "tint"), C("pink"), 0.6, rx=3)
        f.text(lx + 6, y + ch / 2 + 2.4, [(a5, {"weight": 700, "fill": C("pink", "ink")}), ("  " + rname[a5], {})], 6.8, INK,
               bg=C("pink", "tint"))
        for j in range(len(cols)):
            v = M[i][j]
            x = gx + j * (cw + g)
            fc = "#F4F6F6" if v == 0 else cell_fill(v, vmax)
            f.rect(x, y, cw, ch, fc, rx=3)
            if v:
                f.text(x + cw / 2, y + ch / 2 + 2.6, str(v), 7.4, ink_on(fc), 700, anchor="middle", bg=fc)
            else:
                f.circle(x + cw / 2, y + ch / 2, 0.8, "#AEB6BF")
        rt = sum(M[i])
        f.rect(xs, y, tcw, ch, C("pink", "wash"), C("pink"), 0.5, rx=3)
        f.rect(xs + 5, y + ch - 4.6, tcw - 10, 1.8, "#FFFFFF", rx=0.9)
        if rt:
            f.rect(xs + 5, y + ch - 4.6, max((tcw - 10) * rt / rmax, 1.8), 1.8, C("pink"), rx=0.9)
        f.text(xs + tcw / 2, y + ch / 2 + 0.8, str(rt), 7.2, C("pink", "ink"), 700, anchor="middle", bg=C("pink", "wash"))
    y = gy + len(rows) * (ch + g) + 2
    f.rect(lx, y, lw, ch, C("slate", "tint"), C("slate"), 0.6, rx=3)
    f.text(lx + 6, y + ch / 2 + 2.4, "total", 6.8, C("slate", "ink"), 700, bg=C("slate", "tint"))
    for j in range(len(cols)):
        x = gx + j * (cw + g)
        cs = sum(M[i][j] for i in range(len(rows)))
        f.rect(x, y, cw, ch, C("orange", "wash"), C("orange"), 0.5, rx=3)
        f.rect(x + 5, y + ch - 4.6, cw - 10, 1.8, "#FFFFFF", rx=0.9)
        if cs:
            f.rect(x + 5, y + ch - 4.6, max((cw - 10) * cs / cmax, 1.8), 1.8, C("orange"), rx=0.9)
        f.text(x + cw / 2, y + ch / 2 + 0.8, str(cs), 7.2, C("orange", "ink"), 700, anchor="middle", bg=C("orange", "wash"))
    f.rect(xs, y, tcw, ch, C("slate", "solid"), rx=3)
    f.text(xs + tcw / 2, y + ch / 2 + 2.6, str(sum(map(sum, M))), 7.4, "#FFFFFF", 700, anchor="middle", bg=C("slate", "solid"))
    # colour key
    ky = y + ch + 7
    kx = gx
    f.text(kx, ky + 2.2, "papers per cell", 6.0, INK2, 400, "italic")
    kx += tw("papers per cell", 6.0, 400, "italic") + 5
    for v in sorted({1, max(1, vmax // 8), max(1, vmax // 3), vmax}):
        fc = cell_fill(v, vmax)
        f.rect(kx, ky - 3.8, 15, 7.6, fc, rx=1.5)
        f.text(kx + 7.5, ky + 2.1, str(v), 5.6, ink_on(fc), 700, anchor="middle", bg=fc)
        kx += 17
    f.H = ky + 8
    return f


# ---------------------------------------------------------------- 5c Defining RUA: granularity x feedback grid
def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def oklab(h):
    h = h.lstrip("#")
    r, g, b = [_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)]
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def from_oklab(L, a, b):
    l_, m_, s_ = [v ** 3 for v in (L + 0.3963377774 * a + 0.2158037573 * b, L - 0.1055613458 * a - 0.0638541728 * b,
                                   L - 0.0894841775 * a - 1.2914855480 * b)]
    rgb = [4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_, -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
           -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_]
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(_gam(max(0.0, x)) * 255))) for x in rgb)


GRID_COL_HUE, GRID_ROW_HUE, GRID_MARK_HUE = "orange", "teal", "pink"
PILL_STROKE = mix(C("slate"), "#FFFFFF", 0.3)


def grid_tone(i, j, depth=0.0):
    """Bivariate tint for cell (row i, column j) of the 3 x 3 grid: the column hue grows to the right, the row hue
    downwards, mixed in OKLab so the far corner stays light and clean. depth > 0 gives a deeper tone of the same mix."""
    def unit(h):
        _, a, b = oklab(C(h))
        n = math.hypot(a, b)
        return a / n, b / n
    (ca, cb), (ra, rb) = unit(GRID_COL_HUE), unit(GRID_ROW_HUE)
    k = 0.04
    a = k * (0.25 + 0.75 * j / 2) * ca + k * (0.25 + 0.75 * i / 2) * ra
    b = k * (0.25 + 0.75 * j / 2) * cb + k * (0.25 + 0.75 * i / 2) * rb
    L = 0.985 - 0.0115 * (i + j)
    if depth:
        return from_oklab(L - 0.22 * depth, a * (1 + 1.2 * depth), b * (1 + 1.2 * depth))
    return from_oklab(L, a, b)


def loop_glyph(f, x, y, w, kind, color):
    """Mini schematic of one row: four commands on a time line; an arc spans what runs between two agent calls."""
    n, sq = 4, 4.4
    step = (w - sq) / (n - 1)
    xs = [x + k * step for k in range(n)]
    f.line(x - 2, y, x + w + 3, y, mix(color, "#FFFFFF", 0.45), 0.6, marker=mix(color, "#FFFFFF", 0.45))
    for xx in xs:
        f.rect(xx, y - sq / 2, sq, sq, "#FFFFFF", color, 0.6, rx=1.0)
    spans = {"open": [], "checkpoint": [(0, 1), (2, 3)], "step": [(k, k) for k in range(n)]}[kind]
    mid = f.marker(color, 3.0)
    for a, b in spans:
        x0, x1 = xs[a] - 1.0, xs[b] + sq + 1.0
        hgt = 6.0 + 1.0 * (b - a)
        f.add(f'<path d="M{x1:.2f},{y - sq / 2 - 0.6:.2f} C{x1:.2f},{y - sq / 2 - hgt:.2f} {x0:.2f},{y - sq / 2 - hgt:.2f} '
              f'{x0:.2f},{y - sq / 2 - 0.9:.2f}" fill="none" stroke="{color}" stroke-width="0.7" stroke-linecap="round" '
              f'marker-end="url(#{mid})"/>')
    if kind == "open":
        f.text(x + w / 2 + 0.5, y - sq / 2 - 2.2, "no return", 5.0, mix(color, INK, 0.55), 400, "italic", "middle")


def wrap_even(s, size, maxw, weight=400, style="normal"):
    """wrap() with the same number of lines but the breaks placed so the lines are as even as possible."""
    n = len(wrap(s, size, maxw, weight, style))
    words = s.split()
    best, best_w = None, 1e9
    def splits(ws, k):
        if k == 1:
            yield [" ".join(ws)]
            return
        for i in range(1, len(ws) - k + 2):
            for rest in splits(ws[i:], k - 1):
                yield [" ".join(ws[:i])] + rest
    for cand in splits(words, n):
        w_ = max(tw(ln, size, weight, style) for ln in cand)
        if w_ < best_w:
            best, best_w = cand, w_
    return best


def mark_icon(f, x, y, s=5.0):
    """The improvement mark: the A5 cycle icon, top-left (x, y), size s."""
    f.icon("cycle", x, y, s, C(GRID_MARK_HUE, "ink"), sw=2.6)


def fig_rua_grid(recs, sel):
    g, ex = B.grid_examples(recs, sel)
    f = Fig("rua_grid", 10)
    top = f.title("Robot-Use Agent Paradigms: Control Granularity × Feedback Loop",
                  "Columns: what one agent decision commands (A3g). Rows: when the agent is called again with feedback.") + 4
    lx, lw, gap = MX, 100.0, 4.0
    gx = lx + lw + gap
    cw = (W - MX - gx - 2 * gap) / 3
    rowh = C(GRID_ROW_HUE)
    # axis banners
    bh = 13.0
    f.rect(gx, top, W - MX - gx, bh, C(GRID_COL_HUE, "solid"), rx=3.5)
    f.icon("layers", gx + 4.5, top + 2.5, 8, "#FFFFFF", sw=2.0)
    xx = gx + 16
    xx += f.text(xx, top + 9.0, "A3g Control granularity", 7.4, "#FFFFFF", 700, bg=C(GRID_COL_HUE, "solid"))
    f.text(xx + 4, top + 9.0, "what one decision commands", 6.2, "#FFFFFF", 400, "italic", bg=C(GRID_COL_HUE, "solid"))
    f.text(W - MX - 5, top + 9.0, "coarse → fine", 6.2, "#FFFFFF", 400, "italic", "end", bg=C(GRID_COL_HUE, "solid"))
    gsol = C(GRID_ROW_HUE, "solid")
    f.rect(lx, top, lw, bh, gsol, rx=3.5)
    f.icon("cycle", lx + 4.5, top + 2.5, 8, "#FFFFFF", sw=2.0)
    f.text(lx + 16, top + 9.0, "Feedback loop", 7.4, "#FFFFFF", 700, bg=gsol)
    # column headers
    y = top + bh + gap
    hh = 22.0
    f.rect(lx, y, lw, hh, "#FFFFFF", mix(rowh, "#FFFFFF", 0.5), 0.5, rx=4, dash="1.6,1.2")
    f.text(lx + lw / 2, y + 8.6, [("rows: loose → tight ↓", {"weight": 700, "style": "normal", "fill": C(GRID_ROW_HUE, "ink")})],
           6.0, INK2, 400, "italic", "middle")
    f.text(lx + lw / 2, y + 16.6, "arc: what runs between two agent calls", 5.6, INK2, 400, "italic", "middle")
    for j, c in enumerate(g["cols"]):
        x = gx + j * (cw + gap)
        fc = grid_tone(-0.6, j)
        st = grid_tone(-0.6, j, 0.8)
        f.rect(x, y, cw, hh, fc, st, 0.7, rx=4)
        name_w = tw(c["en"], 8.0, 700)
        ix = x + cw / 2 - (name_w + 11) / 2
        f.icon(c["icon"], ix, y + 2.6, 8.4, C(GRID_COL_HUE, "ink"), sw=2.1)
        f.text(ix + 11, y + 9.6, c["en"], 8.0, C(GRID_COL_HUE, "ink"), 700, bg=fc)
        f.text(x + cw / 2, y + 17.8, c["sub_en"], 6.0, INK2, 400, "italic", "middle", bg=fc)
    y += hh + gap
    # lay out every cell first, so all rows share one height
    pad, chip_h, cgap, lgap = 5.0, 9.4, 2.6, 2.8
    cells = {(c["row"], c["col"]): c for c in g["cells"]}
    lay, hmax = {}, 0.0
    for i, rw in enumerate(g["rows"]):
        for j, c in enumerate(g["cols"]):
            cell = cells[(rw["key"], c["key"])]
            chips, cx_, cy_ = [], 0.0, 0
            for r, nm, imp in ex[(rw["key"], c["key"])]:
                new = (r["date"] or "") >= "2026"
                lab = [(nm, {"weight": 700 if new else 400}), (" " + year_tag(r["date"]), {"fill": INK2})]
                wch = spans_w(lab, 6.1) + 2 * 3.0 + (6.4 if imp else 0)
                if cx_ and cx_ + wch > cw - 2 * pad:
                    cx_, cy_ = 0.0, cy_ + 1
                chips.append((cx_, cy_, lab, wch, new, imp))
                cx_ += wch + cgap
            nrow = max([cy for _, cy, *_ in chips], default=-1) + 1
            h = pad + 8.0 + 8.6 + 3.4 + nrow * chip_h + max(nrow - 1, 0) * lgap + pad + 0.6
            lay[(i, j)] = (cell, chips)
            hmax = max(hmax, h)
    for i, rw in enumerate(g["rows"]):
        # row header
        fr = grid_tone(i, -0.6)
        f.rect(lx, y, lw, hmax, fr, grid_tone(i, -0.6, 0.8), 0.7, rx=4)
        f.text(lx + 6, y + pad + 8.0, rw["en"], 7.8, C(GRID_ROW_HUE, "ink"), 700, bg=fr)
        for k, ln in enumerate(wrap_even(rw["sub_en"], 6.0, lw - 12, 400, "italic")):
            f.text(lx + 6, y + pad + 16.4 + k * 7.0, ln, 6.0, INK2, 400, "italic", bg=fr)
        loop_glyph(f, lx + 10, y + hmax - 8.0, lw - 28, rw["key"], C(GRID_ROW_HUE, "ink"))
        for j, c in enumerate(g["cols"]):
            cell, chips = lay[(i, j)]
            x = gx + j * (cw + gap)
            fc, st = grid_tone(i, j), grid_tone(i, j, 0.5)
            f.rect(x, y, cw, hmax, fc, st, 0.6, rx=4)
            f.text(x + pad, y + pad + 7.6, cell["en"], 7.4, INK, 700, bg=fc)
            assert tw(cell["def_en"], 6.0, 400, "italic") <= cw - 2 * pad, cell["def_en"]
            f.text(x + pad, y + pad + 16.0, cell["def_en"], 6.0, INK2, 400, "italic", bg=fc)
            yc = y + pad + 16.0 + 3.4 + 2.6 + chip_h / 2
            ps = PILL_STROKE
            for cx_, cy_, lab, wch, new, imp in chips:
                x0 = x + pad + cx_
                yy = yc + cy_ * (chip_h + lgap)
                f.rect(x0, yy - chip_h / 2, wch, chip_h, "#FFFFFF", ps, 0.75 if new else 0.6, rx=chip_h / 2,
                       dash=None if new else "1.6,1.0")
                f.text(x0 + 3.0, yy + 6.1 * 0.34, lab, 6.1, INK, 400)
                if imp:
                    mark_icon(f, x0 + wch - 8.0, yy - 2.6, 5.2)
        y += hmax + gap
    # legend
    y += 3
    x = gx
    _, x1 = f.chip(x, y, [("2026", {"weight": 700})], h=chip_h, size=6.1, fill="#FFFFFF", stroke=PILL_STROKE, sw=0.75, padx=3.0)
    x = x1 + 3
    _, x1 = f.chip(x, y, "2022–25", h=chip_h, size=6.1, fill="#FFFFFF", stroke=PILL_STROKE, sw=0.6, padx=3.0, dash="1.6,1.0")
    x = x1 + 10
    mark_icon(f, x, y - 2.8, 5.6)
    x += 8
    mk = g["improve_marker"]
    x += f.text(x, y + 2.1, [(mk["en"], {"fill": C(GRID_MARK_HUE, "ink"), "weight": 700}),
                             ("  (A5: " + ", ".join(mk["a5"]) + ")", {"fill": INK2})], 6.2, INK, 400)
    f.H = y + 8
    return f


# ---------------------------------------------------------------- 6 benchmarks
TOPIC_NAME = {"training": "training", "selfimprove": "self-improvement", "mobile": "mobile, legged, aerial", "safety": "safety",
              "multirobot": "multi-robot", "perspective": "perspective", "dataset": "dataset"}
TOPIC_HUE = {"training": "orange", "selfimprove": "pink", "mobile": "teal", "safety": "red", "multirobot": "teal",
             "perspective": "slate", "dataset": "purple"}


def fig_benchmarks(recs):
    bs = [r for r in recs if r["section"] == "benchmarks"]

    def period(d):
        if not re.match(r"\d{4}", d or ""):
            return "n.d."
        y = int(d[:4])
        if y < 2024:
            return "≤2023"
        if y < 2026:
            return str(y)
        if len(d) < 7:
            return "2026 n.m."
        return f"2026 Q{(int(d[5:7]) - 1) // 3 + 1}"
    cols_all = ["n.d.", "≤2023", "2024", "2025", "2026 Q1", "2026 Q2", "2026 Q3", "2026 Q4", "2026 n.m."]
    per = Counter(period(r.get("date")) for r in bs)
    cols = [c for c in cols_all if per[c] or c.startswith("2026 Q")]
    topics = [t_ for t_, _ in Counter(t_ for r in bs for t_ in r.get("topics", []) if t_ != "benchmark").most_common()]
    cnt = defaultdict(Counter)
    for r in bs:
        for t_ in r.get("topics", []):
            if t_ != "benchmark":
                cnt[t_][period(r.get("date"))] += 1
    f = Fig("benchmarks", 10)
    top = f.title("Benchmarks by Release Date and Shared Topic",
                  f"{len(bs)} benchmarks; bar height and circle area = number of benchmarks") + 3
    lx, lw = MX, 104.0
    gx = lx + lw + 8
    tcol = 34.0
    cw = (W - MX - gx - tcol - 4) / len(cols)
    xt = gx + len(cols) * cw + 4
    bar_h = 62.0
    base_y = top + bar_h
    vmax = max(per[c] for c in cols)
    f.rect(MX - 2, top, W - 2 * MX + 4, bar_h + 2, C("green", "wash"), rx=4)
    f.rect(lx + 2, base_y - 22, lw - 4, 15, C("green", "solid"), rx=4)
    f.icon("flag", lx + 6, base_y - 19.5, 10, "#FFFFFF", 2.0)
    f.text(lx + 19, base_y - 11.8, "All benchmarks", 7.0, "#FFFFFF", 700, bg=C("green", "solid"))
    for j, c in enumerate(cols):
        x = gx + j * cw + cw / 2
        v = per[c]
        hh = (bar_h - 16) * v / vmax
        if v:
            f.rect(x - cw * 0.26, base_y - hh, cw * 0.52, max(hh, 1.0), C("green"), rx=min(1.6, hh / 2))
        f.text(x, base_y - hh - 2.6, str(v), 6.8, C("green", "ink"), 700, anchor="middle", bg=C("green", "wash"))
    f.text(xt + tcol / 2, base_y - 11.8, str(len(bs)), 8.6, C("green", "ink"), 700, anchor="middle", bg=C("green", "wash"))
    ay = base_y + 5
    for j, c in enumerate(cols):
        x = gx + j * cw
        is26 = c.startswith("2026")
        fc = C("blue", "solid") if is26 else YEAR_FILL
        f.rect(x + 0.6, ay, cw - 1.2, 10, fc, rx=2)
        f.text(x + cw / 2, ay + 7.2, c.replace("2026 ", "’26 "), 6.4, "#FFFFFF", 700, anchor="middle", bg=fc)
    f.text(xt + tcol / 2, ay + 7.2, "total", 6.2, INK2, 400, "italic", "middle")
    rh = 17.0
    vmax_t = max(max(c_.values()) for c_ in cnt.values())
    y0 = ay + 16
    for i, t_ in enumerate(topics):
        h = TOPIC_HUE.get(t_, "slate")
        y = y0 + i * rh + rh / 2
        if i % 2 == 0:
            f.rect(gx, y - rh / 2 + 0.8, len(cols) * cw, rh - 1.6, "#F4F6F7", rx=3)
        f.rect(lx, y - 6.5, lw, 13, C(h, "tint"), C(h), 0.6, rx=3)
        f.rect(lx, y - 6.5, 3.2, 13, C(h), rx=1.2)
        f.text(lx + 8, y + 2.3, "also " + TOPIC_NAME.get(t_, t_), 6.6, C(h, "ink"), 700, bg=C(h, "tint"))
        for j, c in enumerate(cols):
            v = cnt[t_][c]
            x = gx + j * cw + cw / 2
            if not v:
                f.circle(x, y, 0.8, "#AEB6BF")
                continue
            rad = max(7.0 * math.sqrt(v / vmax_t), 2.0)
            f.circle(x - 3, y, rad, C(h), "#FFFFFF", 0.6)
            f.text(x - 3 + rad + 1.8, y + 2.2, str(v), 6.0, C(h, "ink"), 700, bg="#F4F6F7" if i % 2 == 0 else "#FFFFFF")
        f.text(xt + tcol / 2, y + 2.5, str(sum(cnt[t_].values())), 7.2, C(h, "ink"), 700, anchor="middle")
    f.H = y0 + len(topics) * rh + 4
    return f


# ---------------------------------------------------------------- 7 leaderboard
def num_pair(s):
    v = [float(x) for x in re.findall(r"\d*\.\d+|\d+", s)]
    return v[0], (v[1] if len(v) > 1 else None)


def fig_leaderboard(lb):
    bench = next(b for b in lb["benchmarks"] if b["name"].startswith("RoboDojo (official"))
    es = sorted(bench["entries"], key=lambda e: -num_pair(e["score"])[0])
    n = len(es)
    metric = es[0].get("metric", "")
    m1, m2 = [p.strip() for p in metric.split("/")] if "/" in metric else (metric.strip(), "")
    lab1, lab2 = m1[:1].upper() + m1[1:], m2[:1].upper() + m2[1:]
    url = es[0].get("source_url", "")
    src_name = f"{bench['name'].split(' (')[0]} {es[0].get('source_label', '')}".strip()
    c1, c2 = "blue", "orange"
    f = Fig("leaderboard_robodojo", 10)
    top = f.title("RoboDojo Official Leaderboard: Agent Entries", f"{es[0]['subset']}; {n} agent entries, sorted by {m1}") + 14
    rh = 15.0
    px0, px1 = 172.0, 410.0
    sx = lambda v: px0 + (px1 - px0) * v / 100   # noqa: E731
    vx1, vx2 = 446.0, W - MX - 2
    plot_b = top + n * rh

    def mark1(x, y):
        f.circle(x, y, 2.9, C(c1, "solid"), "#FFFFFF", 0.6)

    def mark2(x, y):
        f.diamond(x, y, 3.3, C(c2), "#FFFFFF", 0.6)
    # legend and value-column heads
    ly = top - 8
    x = px0
    mark1(x + 3, ly)
    x += 8 + f.text(x + 8, ly + 2.2, lab1 + " (0–100), upper row", 6.4, INK) + 12
    mark2(x + 3, ly)
    f.text(x + 8, ly + 2.2, lab2 + ", lower row", 6.4, INK)
    mark1(vx1 - 12, ly)
    mark2(vx2 - 12, ly)
    for i in range(n):
        y = top + i * rh
        if i % 2 == 0:
            f.rect(MX, y + 0.6, W - 2 * MX, rh - 1.2, "#F4F6F7", rx=3)
    for v in range(0, 101, 20):
        f.line(sx(v), top, sx(v), plot_b, GRID if v else "#7F8C8D", 0.4 if v else 0.6)
        f.text(sx(v), plot_b + 8, str(v), 6.2, INK2, anchor="middle")
    f.text((px0 + px1) / 2, plot_b + 17, f"{lab1} (0–100) and {m2}", 6.6, INK, anchor="middle")
    for i, e in enumerate(es):
        y = top + i * rh + rh / 2
        zb = "#F4F6F7" if i % 2 == 0 else "#FFFFFF"
        sc, sr = num_pair(e["score"])
        f.text(MX + 8, y + 2.3, str(i + 1), 6.4, INK2, 700, anchor="middle", bg=zb)
        m = re.match(r"(.+?)\s*\((.+)\)\s*$", e["system"])
        nm, org = (m.group(1), m.group(2)) if m else (e["system"], "")
        f.text(MX + 17, y + 2.3, nm, 6.9, INK, 700, bg=zb)
        if org:
            f.text(MX + 19 + tw(nm, 6.9, 700), y + 2.3, org, 6.0, INK2, 400, "italic", bg=zb)
        f.line(px0, y - 2.6, sx(sc), y - 2.6, mix(C(c1), "#FFFFFF", 0.55), 1.0)
        mark1(sx(sc), y - 2.6)
        if sr is not None:
            f.line(px0, y + 2.6, sx(sr), y + 2.6, mix(C(c2), "#FFFFFF", 0.5), 1.0)
            mark2(sx(sr), y + 2.6)
        f.text(vx1, y + 2.3, f"{sc:.2f}", 6.8, C(c1, "ink"), 700, anchor="end", bg=zb)
        if sr is not None:
            f.text(vx2, y + 2.3, f"{sr:.2f}", 6.8, C(c2, "ink"), 700, anchor="end", bg=zb)
    acc = lb.get("accessed", "")
    src = f"Source: {src_name}, {re.sub(r'^https?://', '', url).rstrip('/')}" + (f", accessed {acc}" if acc else "")
    f.text(MX, plot_b + 28, src, 5.8, INK2, 400, "italic")
    f.H = plot_b + 32
    return f


# ---------------------------------------------------------------- 8 repos by stars
def fig_repos(recs, k=15):
    tools = [r for r in recs if r["section"] == "tools" and r.get("github")]
    top_ = sorted(tools, key=stars_num, reverse=True)[:k]
    kinds = [("project", "harness / framework", "blue"), ("tool", "tool / utility", "brown"), ("environment", "environment / sandbox", "green")]
    kc = {a: h for a, _, h in kinds}
    f = Fig("top_repos", 10)
    top = f.title(f"Most-Starred Open-Source Projects in the List (Top {len(top_)})", "GitHub stars, coloured by kind") + 14
    x = W - MX
    for a, lab, h in reversed(kinds):
        s = f"{lab} ({sum(1 for r in top_ if r['type'] == a)})"
        x -= tw(s, 6.3)
        f.text(x, top - 8 + 2.2, s, 6.3, INK)
        x -= 13
        f.rect(x, top - 8 - 3.5, 10, 7, C(h), rx=1.5)
        x -= 10
    rh = 13.0
    nx1 = 132.0
    px0, px1 = nx1 + 6, W - 62
    vals = [stars_num(r) for r in top_]
    vmax = max(vals)
    st = nice_step(vmax)
    plot_b = top + rh * len(top_)
    for i in range(len(top_)):
        if i % 2 == 0:
            f.rect(MX, top + i * rh + 0.6, W - 2 * MX, rh - 1.2, "#F4F6F7", rx=3)
    v = 0
    while v <= vmax:
        xg = px0 + (px1 - px0) * v / vmax
        f.line(xg, top, xg, plot_b, GRID if v else "#7F8C8D", 0.4 if v else 0.6)
        f.text(xg, plot_b + 8, f"{v / 1000:g}k" if v else "0", 6.2, INK2, anchor="middle")
        v += st
    f.text((px0 + px1) / 2, plot_b + 17, "GitHub stars", 6.6, INK, anchor="middle")
    for i, r in enumerate(top_):
        y = top + i * rh + rh / 2
        zb = "#F4F6F7" if i % 2 == 0 else "#FFFFFF"
        h = kc.get(r["type"], "slate")
        f.text(MX + 8, y + 2.3, str(i + 1), 6.4, INK2, 700, anchor="middle", bg=zb)
        f.text(nx1, y + 2.3, r["title"], 6.7, INK, anchor="end", bg=zb)
        w = (px1 - px0) * vals[i] / vmax
        f.rect(px0, y - 4, max(w, 1), 8, C(h), rx=1.6)
        g_ = r["github"][0]
        s_ = f"{int(g_['stars']):,}" if g_.get("stars") is not None else str(g_.get("stars_text"))
        f.icon("star", px0 + w + 3, y - 3.6, 7.2, C(h, "ink"), 2.0)
        f.text(px0 + w + 12, y + 2.3, s_, 6.6, C(h, "ink"), 700, bg=zb)
    f.H = plot_b + 22
    return f


# ---------------------------------------------------------------- 9 open weights
def fig_weights(recs):
    ws = weights_list(recs)
    groups = [(keys, en, SECTION_HUE[i]) for i, (keys, en, _) in enumerate(B.SVG_CATS)]
    groups.append((("tools",), "Harnesses & tools", "brown"))

    def gidx(r):
        for i, (keys, _, _) in enumerate(groups):
            if r["section"] in keys:
                return i
        return len(groups) - 1

    def year(r):
        d = r.get("date") or ""
        return d[:4] if re.match(r"\d{4}", d) else "n.d."
    ys = sorted({year(r) for _, r in ws if year(r) != "n.d."})
    cols = ys + (["n.d."] if any(year(r) == "n.d." for _, r in ws) else [])
    per = defaultdict(list)
    for _, r in ws:
        per[year(r)].append(gidx(r))
    for c in per:
        per[c].sort()
    f = Fig("open_weights", 10)
    top = f.title("Open Checkpoints Linked from the List, by Year",
                  f"{len(ws)} Hugging Face checkpoints or collections; one square each, coloured by section") + 4
    gc = Counter(g for v in per.values() for g in v)
    x, ly = MX, top
    for g in sorted(gc):
        s = f"{groups[g][1]} ({gc[g]})"
        wv = 12 + tw(s, 6.3)
        if x + wv > W - MX:
            x, ly = MX, ly + 11
        f.rect(x, ly - 3.5, 8, 7, C(groups[g][2]), rx=1.5)
        f.text(x + 11, ly + 2.2, s, 6.3, INK)
        x += wv + 10
    ncol, sq, gp, pad, cg = 7, 9.0, 2.2, 6.0, 8.0
    inner = ncol * (sq + gp) - gp
    colw = inner + 2 * pad
    x0 = (W - (colw * len(cols) + cg * (len(cols) - 1))) / 2
    rows_max = max((len(v) + ncol - 1) // ncol for v in per.values())
    p_top = ly + 9
    base_y = p_top + 16 + rows_max * (sq + gp) - gp
    for j, c in enumerate(cols):
        xs = x0 + j * (colw + cg)
        is_last = c == ys[-1]
        nd = c == "n.d."
        f.rect(xs, p_top, colw, base_y + pad - p_top, C("blue", "wash") if is_last else C("slate", "wash"), rx=4)
        cx = xs + colw / 2
        if nd:
            f.rect(xs, base_y + pad + 2, colw, 11, "#FFFFFF", YEAR_FILL, 0.6, rx=2, dash="1.5,1.2")
            f.text(cx, base_y + pad + 9.8, "no date", 6.6, INK2, 400, "italic", "middle")
        else:
            fc = C("blue", "solid") if is_last else YEAR_FILL
            f.rect(xs, base_y + pad + 2, colw, 11, fc, rx=2)
            f.text(cx, base_y + pad + 10, c, 7.2, "#FFFFFF", 700, anchor="middle", bg=fc)
        for k, g in enumerate(per[c]):
            rr, cc = divmod(k, ncol)
            in_row = min(ncol, len(per[c]) - rr * ncol)
            off = (ncol - in_row) * (sq + gp) / 2
            f.rect(xs + pad + off + cc * (sq + gp), base_y - (rr + 1) * (sq + gp) + gp, sq, sq, C(groups[g][2]), rx=1.8)
        nrow = (len(per[c]) + ncol - 1) // ncol
        f.text(cx, base_y - nrow * (sq + gp) - 2.4, str(len(per[c])), 8.6, INK, 700, anchor="middle",
               bg=C("blue", "wash") if is_last else C("slate", "wash"))
    f.H = base_y + pad + 17
    return f


# ---------------------------------------------------------------- main
def main():
    recs, lb, sel = load()
    today = B.TODAY
    only = set(sys.argv[1:])
    jobs = [("banner", lambda: fig_banner(recs, today)), ("rua_loop", fig_loop),
            ("taxonomy_map", lambda: fig_taxonomy(recs, sel)), ("timeline", lambda: fig_timeline(recs, sel)),
            ("a3_a5_heatmap", lambda: fig_heatmap(recs)),
            ("rua_grid", lambda: fig_rua_grid(recs, sel)), ("benchmarks", lambda: fig_benchmarks(recs)),
            ("leaderboard_robodojo", lambda: fig_leaderboard(lb)), ("top_repos", lambda: fig_repos(recs)),
            ("open_weights", lambda: fig_weights(recs))]
    rd = Renderer(BUILD)
    try:
        for name, fn in jobs:
            if only and name not in only:
                continue
            fig = fn()
            bad = fig.check_contrast()
            for b in bad:
                print(f"  contrast {name}: {b}")
            png, svg, pw, ph = rd.render(fig, OUT)
            share, mad = rd.verify(png, svg, pw, ph)
            print(f"{name}: {pw}x{ph}px, svg {os.path.getsize(svg) // 1024} KB, png {os.path.getsize(png) // 1024} KB, "
                  f"svg vs png: {share * 100:.2f}% pixels differ, mean abs diff {mad:.2f}/255")
    finally:
        rd.close()


if __name__ == "__main__":
    main()
