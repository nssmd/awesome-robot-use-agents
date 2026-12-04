#!/usr/bin/env python3
"""Render the README figures in assets/ from data/*.json.

    python3 scripts/make_figures.py          # needs matplotlib and numpy

Every number, name and date drawn here is read from data/papers.json,
data/leaderboard.json or data/hand_labelled.json at build time; nothing is typed in.
Writes assets/<name>.svg (text converted to paths, so it looks the same everywhere)
and assets/<name>.png at 2x for places that do not show SVG.

All figures are drawn on one axes measured in inches (x to the right, y downwards),
so boxes, tags and text can be laid out and measured exactly.
"""
import json
import math
import os
import re
import sys
import textwrap
from collections import Counter, defaultdict
from urllib.parse import urlparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, PathPatch, Polygon, Arc
from matplotlib.path import Path
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_readme as B  # noqa: E402  (section groups, taxonomy orders, definition text, tag helpers)

ROOT = B.ROOT
OUT = os.path.join(ROOT, "assets")

# ---------------------------------------------------------------- type
_FONT_DIRS = ["/usr/share/texmf/fonts/opentype/public/tex-gyre", "/usr/share/fonts/opentype/tex-gyre",
              "/usr/share/texlive/texmf-dist/fonts/opentype/public/tex-gyre"]
for d in _FONT_DIRS:
    for f in ("texgyretermes-regular.otf", "texgyretermes-bold.otf", "texgyretermes-italic.otf", "texgyretermes-bolditalic.otf"):
        p = os.path.join(d, f)
        if os.path.exists(p):
            font_manager.fontManager.addfont(p)
FAMILY = ["TeX Gyre Termes", "STIXGeneral", "DejaVu Serif"]
plt.rcParams.update({
    "font.family": FAMILY,
    "svg.fonttype": "path",
    "svg.hashsalt": "awesome-rua",
})

# ---------------------------------------------------------------- colour
# (base, dark, tint): base for fills and strokes, dark for text on tint, tint for light fills
HUE = {
    "blue": ("#2f7fd0", "#1b5c9e", "#e0edfb"),
    "green": ("#23a35c", "#15773f", "#dcf3e5"),
    "orange": ("#f0951b", "#a9620a", "#fdecd2"),
    "purple": ("#8e4bb6", "#67308a", "#f0e3f7"),
    "pink": ("#e0457b", "#ad2a59", "#fbe1eb"),
    "teal": ("#12a19e", "#0b7371", "#d6f2f1"),
    "red": ("#d94a41", "#a5322b", "#fae0de"),
    "slate": ("#3c4f63", "#2a3949", "#e7ecf1"),
    "brown": ("#a37653", "#7a5537", "#f2e8df"),
}
INK, INK2, MUTED, RULE = "#1f2730", "#4d5864", "#8a949e", "#dfe3e8"
AXIS_HUE = {"A1": "blue", "A2": "green", "A3": "orange", "A4": "purple", "A5": "pink"}
SECTION_HUE = ["blue", "pink", "orange", "red", "teal", "green", "purple", "slate"]  # same order as B.SVG_CATS
SECTION_LABEL = {k: en for keys, en, _ in B.SVG_CATS for k in keys}


def base(h):
    return HUE[h][0]


def dark(h):
    return HUE[h][1]


def tint(h):
    return HUE[h][2]


# ---------------------------------------------------------------- drawing kit (inches, y down)
_R = RendererAgg(100, 100, 72)


def tw(s, size, weight="normal", style="normal"):
    """Rendered width of a string in inches."""
    prop = FontProperties(family=FAMILY, size=size, weight=weight, style=style)
    w, _, _ = _R.get_text_width_height_descent(s, prop, ismath=False)
    return w / 72


def canvas(W, H):
    fig = plt.figure(figsize=(W, H))
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.02, 0.02), W - 0.04, H - 0.04, boxstyle="round,pad=0,rounding_size=0.12",
                                facecolor="#ffffff", edgecolor="#dde2e7", linewidth=0.8, zorder=-10))
    ax._W, ax._H = W, H
    return fig, ax


def T(ax, x, y, s, size=9, color=INK, weight="normal", style="normal", ha="left", va="center_baseline", **kw):
    return ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, fontstyle=style, ha=ha, va=va, **kw)


_SMALL = {"▷": 0.72}  # STIX draws this glyph larger than the Termes letters around it


def T_code(ax, x, y, s, size, color, weight="bold", z=5):
    """Left-aligned label code; scales down glyphs that come from the fallback font. Returns the end x."""
    parts = re.split("(" + "|".join(map(re.escape, _SMALL)) + ")", s)
    for p in parts:
        if not p:
            continue
        fs = size * _SMALL.get(p, 1.0)
        T(ax, x, y, p, fs, color, weight, zorder=z)
        x += tw(p, fs, weight)
    return x


def wrap_w(s, size, maxw, weight="normal", style="normal"):
    """Greedy word wrap by rendered width (inches)."""
    out, cur = [], ""
    for wd in s.split():
        cand = (cur + " " + wd).strip()
        if cur and tw(cand, size, weight, style) > maxw:
            out.append(cur)
            cur = wd
        else:
            cur = cand
    if cur:
        out.append(cur)
    return out


def code_w(s, size, weight="bold"):
    parts = re.split("(" + "|".join(map(re.escape, _SMALL)) + ")", s)
    return sum(tw(p, size * _SMALL.get(p, 1.0), weight) for p in parts if p)


def rbox(ax, x, y, w, h, fc, ec="none", lw=1.0, r=0.06, ls="-", z=2, alpha=1.0):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={min(r, h / 2, w / 2)}",
                       facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=z, alpha=alpha)
    ax.add_patch(p)
    return p


def line(ax, xs, ys, c, lw=1.2, z=1, ls="-", cap="round", alpha=1.0):
    ax.plot(xs, ys, color=c, linewidth=lw, zorder=z, linestyle=ls, solid_capstyle=cap, dash_capstyle="butt", alpha=alpha)


def curve(ax, p0, p1, c, lw=1.2, z=1, alpha=1.0, k=0.5):
    """Horizontal-tangent cubic from p0 to p1."""
    dx = (p1[0] - p0[0]) * k
    path = Path([p0, (p0[0] + dx, p0[1]), (p1[0] - dx, p1[1]), p1], [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
    ax.add_patch(PathPatch(path, facecolor="none", edgecolor=c, linewidth=lw, capstyle="round", zorder=z, alpha=alpha))


def ribbon(ax, p0, p1, w0, w1, c, z=1, alpha=1.0):
    """Tapered band from p0 (width w0) to p1 (width w1), horizontal tangents."""
    n = 40
    t = np.linspace(0, 1, n)
    dx = p1[0] - p0[0]
    bx = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * (p0[0] + dx / 2) + 3 * (1 - t) * t ** 2 * (p1[0] - dx / 2) + t ** 3 * p1[0]
    by = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p0[1] + 3 * (1 - t) * t ** 2 * p1[1] + t ** 3 * p1[1]
    ww = (w0 + (w1 - w0) * t) / 2
    gx, gy = np.gradient(bx), np.gradient(by)
    nn = np.hypot(gx, gy)
    nx, ny = -gy / nn, gx / nn
    top = np.column_stack([bx + nx * ww, by + ny * ww])
    bot = np.column_stack([bx - nx * ww, by - ny * ww])[::-1]
    ax.add_patch(Polygon(np.vstack([top, bot]), closed=True, facecolor=c, edgecolor="none", zorder=z, alpha=alpha))


def arrow(ax, pts, c, lw=1.4, z=3, ls="-", head=0.075, r=0.08):
    """Orthogonal polyline with rounded elbows and a filled arrow head at the last point."""
    pts = [np.array(p, float) for p in pts]
    verts, codes = [pts[0]], [Path.MOVETO]
    for i in range(1, len(pts) - 1):
        a, b, cc = pts[i - 1], pts[i], pts[i + 1]
        d1 = (b - a) / (np.linalg.norm(b - a) or 1)
        d2 = (cc - b) / (np.linalg.norm(cc - b) or 1)
        rr = min(r, np.linalg.norm(b - a) / 2, np.linalg.norm(cc - b) / 2)
        verts += [b - d1 * rr, b, b + d2 * rr]
        codes += [Path.LINETO, Path.CURVE3, Path.CURVE3]
    end = pts[-1]
    d = (end - pts[-2]) / (np.linalg.norm(end - pts[-2]) or 1)
    verts.append(end - d * head * 0.9)
    codes.append(Path.LINETO)
    ax.add_patch(PathPatch(Path(verts, codes), facecolor="none", edgecolor=c, linewidth=lw, linestyle=ls,
                           capstyle="butt", joinstyle="round", zorder=z))
    nrm = np.array([-d[1], d[0]])
    tip = end
    ax.add_patch(Polygon([tip, tip - d * head + nrm * head * 0.5, tip - d * head - nrm * head * 0.5], closed=True,
                         facecolor=c, edgecolor=c, linewidth=0.5, zorder=z + 0.1))


def pill(ax, x, y, s, h, size, fc, tc, ec="none", lw=1.0, weight="bold", ha="center", padx=0.07, ls="-", z=4, style="normal"):
    """Rounded tag with text; x is the centre (ha=center) or left edge (ha=left). Returns (x0, x1)."""
    w = max(tw(s, size, weight, style) + 2 * padx, h)
    x0 = x - w / 2 if ha == "center" else (x - w if ha == "right" else x)
    rbox(ax, x0, y - h / 2, w, h, fc, ec, lw, r=h / 2, ls=ls, z=z)
    T(ax, x0 + w / 2, y, s, size, tc, weight, style=style, ha="center", zorder=z + 0.1)
    return x0, x0 + w


def title(ax, s, sub=None, x=0.32, y=0.42):
    T(ax, x, y, s, 15.5, INK, "bold")
    if sub:
        T(ax, x, y + 0.29, sub, 10, INK2, style="italic")


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, f"{name}.svg"), metadata={"Date": None, "Creator": None})
    fig.savefig(os.path.join(OUT, f"{name}.png"), dpi=200)
    plt.close(fig)
    print("wrote", f"assets/{name}.svg", f"assets/{name}.png")


# ---------------------------------------------------------------- line icons (centre cx, cy; size s)
def _ln(ax, pts, c, lw, z=6, closed=False):
    pts = list(pts) + ([pts[0]] if closed else [])
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=c, linewidth=lw, zorder=z, solid_capstyle="round", solid_joinstyle="round")


def icon(ax, kind, cx, cy, s, c, lw=1.5, z=6):
    h = s / 2
    if kind == "code":
        _ln(ax, [(cx - h * 0.35, cy - h * 0.6), (cx - h, cy), (cx - h * 0.35, cy + h * 0.6)], c, lw, z)
        _ln(ax, [(cx + h * 0.35, cy - h * 0.6), (cx + h, cy), (cx + h * 0.35, cy + h * 0.6)], c, lw, z)
        _ln(ax, [(cx + h * 0.18, cy - h * 0.85), (cx - h * 0.18, cy + h * 0.85)], c, lw, z)
    elif kind == "eye":
        t = np.linspace(0, np.pi, 30)
        _ln(ax, list(zip(cx - h * np.cos(t), cy - h * 0.62 * np.sin(t))), c, lw, z)
        _ln(ax, list(zip(cx - h * np.cos(t), cy + h * 0.62 * np.sin(t))), c, lw, z)
        ax.add_patch(Circle((cx, cy), h * 0.3, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
    elif kind == "layers":
        for k, dy in enumerate((-0.42, 0.0, 0.42)):
            yy = cy + dy * h
            pts = [(cx - h, yy), (cx, yy - h * 0.42), (cx + h, yy), (cx, yy + h * 0.42)]
            if k == 0:
                _ln(ax, pts, c, lw, z, closed=True)
            else:
                _ln(ax, [(cx - h, yy), (cx, yy + h * 0.42), (cx + h, yy)], c, lw, z)
    elif kind == "database":
        rx, ry = h * 0.8, h * 0.28
        ax.add_patch(Ellipse((cx, cy - h * 0.62), 2 * rx, 2 * ry, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
        for yy in (cy, cy + h * 0.62):
            ax.add_patch(Arc((cx, yy), 2 * rx, 2 * ry, theta1=0, theta2=180, edgecolor=c, linewidth=lw, zorder=z))
        _ln(ax, [(cx - rx, cy - h * 0.62), (cx - rx, cy + h * 0.62)], c, lw, z)
        _ln(ax, [(cx + rx, cy - h * 0.62), (cx + rx, cy + h * 0.62)], c, lw, z)
    elif kind == "cycle":
        r = h * 0.78
        t = np.radians(np.linspace(110, 400, 50))
        xs, ys = cx + r * np.cos(t), cy - r * np.sin(t)
        _ln(ax, list(zip(xs, ys)), c, lw, z)
        d = np.array([xs[-1] - xs[-3], ys[-1] - ys[-3]])
        d /= np.linalg.norm(d)
        nrm = np.array([-d[1], d[0]])
        tip = np.array([xs[-1], ys[-1]]) + d * h * 0.22
        hl = h * 0.5
        ax.add_patch(Polygon([tip, tip - d * hl + nrm * hl * 0.55, tip - d * hl - nrm * hl * 0.55], closed=True,
                             facecolor=c, edgecolor=c, linewidth=0.5, zorder=z))
    elif kind == "arm":
        _ln(ax, [(cx - h * 0.8, cy + h * 0.9), (cx + h * 0.1, cy + h * 0.9)], c, lw, z)
        _ln(ax, [(cx - h * 0.35, cy + h * 0.9), (cx - h * 0.35, cy + h * 0.55)], c, lw, z)
        _ln(ax, [(cx - h * 0.35, cy + h * 0.45), (cx - h * 0.05, cy - h * 0.3), (cx + h * 0.55, cy - h * 0.62)], c, lw, z)
        ax.add_patch(Circle((cx - h * 0.35, cy + h * 0.45), h * 0.14, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
        ax.add_patch(Circle((cx - h * 0.05, cy - h * 0.3), h * 0.12, facecolor=c, edgecolor=c, linewidth=lw * 0.6, zorder=z))
        _ln(ax, [(cx + h * 0.4, cy - h * 0.95), (cx + h * 0.62, cy - h * 0.6), (cx + h * 0.95, cy - h * 0.72)], c, lw, z)
    elif kind == "camera":
        rbox(ax, cx - h, cy - h * 0.5, 2 * h, h * 1.3, "none", c, lw, r=h * 0.2, z=z)
        _ln(ax, [(cx - h * 0.35, cy - h * 0.5), (cx - h * 0.2, cy - h * 0.8), (cx + h * 0.2, cy - h * 0.8), (cx + h * 0.35, cy - h * 0.5)], c, lw, z)
        ax.add_patch(Circle((cx, cy + h * 0.15), h * 0.36, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
    elif kind == "person":
        ax.add_patch(Circle((cx, cy - h * 0.42), h * 0.36, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
        t = np.linspace(0, np.pi, 30)
        _ln(ax, list(zip(cx - h * 0.78 * np.cos(t), cy + h * 0.95 - h * 0.85 * np.sin(t))), c, lw, z)
    elif kind == "flag":
        _ln(ax, [(cx - h * 0.6, cy + h), (cx - h * 0.6, cy - h)], c, lw, z)
        _ln(ax, [(cx - h * 0.6, cy - h * 0.9), (cx + h * 0.8, cy - h * 0.9), (cx + h * 0.4, cy - h * 0.45),
                 (cx + h * 0.8, cy), (cx - h * 0.6, cy)], c, lw, z)
    elif kind == "star":
        pts = []
        for k in range(10):
            ang = np.pi / 2 + k * np.pi / 5
            rr = h if k % 2 == 0 else h * 0.42
            pts.append((cx + rr * np.cos(ang), cy - rr * np.sin(ang)))
        _ln(ax, pts, c, lw, z, closed=True)
    elif kind == "cube":
        a = h * 0.9
        top = [(cx, cy - a), (cx + a * 0.87, cy - a * 0.5), (cx, cy), (cx - a * 0.87, cy - a * 0.5)]
        _ln(ax, top, c, lw, z, closed=True)
        _ln(ax, [(cx - a * 0.87, cy - a * 0.5), (cx - a * 0.87, cy + a * 0.5), (cx, cy + a), (cx + a * 0.87, cy + a * 0.5),
                 (cx + a * 0.87, cy - a * 0.5)], c, lw, z)
        _ln(ax, [(cx, cy), (cx, cy + a)], c, lw, z)
    elif kind == "podium":
        for dx, hh in ((-0.62, 0.9), (0.0, 1.5), (0.62, 0.6)):
            rbox(ax, cx + dx * h - h * 0.27, cy + h - hh * h, h * 0.54, hh * h, "none", c, lw, r=0.01, z=z)
    elif kind == "clock":
        ax.add_patch(Circle((cx, cy), h * 0.9, facecolor="none", edgecolor=c, linewidth=lw, zorder=z))
        _ln(ax, [(cx, cy - h * 0.55), (cx, cy), (cx + h * 0.4, cy + h * 0.25)], c, lw, z)


# ---------------------------------------------------------------- data helpers
def load():
    recs = json.load(open(os.path.join(B.DATA, "papers.json")))
    lb = json.load(open(os.path.join(B.DATA, "leaderboard.json")))
    hand = json.load(open(os.path.join(B.DATA, "hand_labelled.json")))
    return recs, lb, hand


def data_date(recs):
    ds = [r["date"] for r in recs if re.match(r"\d{4}-\d{2}-\d{2}$", r.get("date") or "")]
    return max(ds)


def paper_url(r):
    u = r.get("links", {}).get("paper") or ""
    if isinstance(u, list):
        u = u[0] if u else ""
    return u.rstrip("/")


def hand_records(recs, hand):
    """Hand-checked core systems: list of (record, short name, group) in data/hand_labelled.json order."""
    by_url = {}
    for r in recs:
        if r.get("tag_source") != "hand":
            continue
        for u in [paper_url(r)] + [c.rstrip("/") for c in r.get("links", {}).get("code") or []]:
            if u:
                by_url.setdefault(u.lower(), r)
    out = []
    for h in hand:
        r = by_url.get(h["url"].rstrip("/").lower())
        if r:
            out.append((r, h["name"], h["group"]))
    return out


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


# ---------------------------------------------------------------- 1 banner
def weights_list(recs):
    seen, out = set(), []
    for r in recs:
        for u in r.get("links", {}).get("weights", []):
            key = urlparse(u).path.strip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append((key, r))
    return out


def fig_banner(recs, today):
    sec = Counter(r["section"] for r in recs)
    n_papers = sum(1 for r in recs if r["type"] == "paper")
    n_weights = len(weights_list(recs))
    W, H = 9.0, 2.45
    fig, ax = canvas(W, H)
    # thin multi-hue rule along the top edge, one segment per taxonomy axis
    segw = (W - 0.6) / 5
    for i, a in enumerate(("A1", "A2", "A3", "A4", "A5")):
        rbox(ax, 0.3 + i * segw + 0.02, 0.16, segw - 0.04, 0.055, base(AXIS_HUE[a]), r=0.027)
    T(ax, 0.42, 0.78, "Awesome Robot-Use Agents", 27, INK, "bold")
    T(ax, 0.44, 1.14, "Papers, code and benchmarks on foundation-model agents", 11.5, INK2, style="italic")
    T(ax, 0.44, 1.36, "that operate robots through tools, programs and feedback.", 11.5, INK2, style="italic")
    chips = [(f"{n_papers}", "papers", "blue"), (f"{sec['tools']}", "projects", "brown"), (f"{sec['benchmarks']}", "benchmarks", "green"),
             (f"{n_weights}", "open checkpoints", "orange"), (today, "", "slate")]
    x, y = 0.44, 1.86
    for num, lab, hname in chips:
        s1, s2 = num, (" " + lab if lab else "")
        w = tw(s1, 10, "bold") + tw(s2, 10) + 0.22
        rbox(ax, x, y - 0.15, w, 0.3, tint(hname), base(hname), 1.0, r=0.15)
        T(ax, x + 0.11, y, s1, 10, dark(hname), "bold")
        T(ax, x + 0.11 + tw(s1, 10, "bold"), y, s2, 10, dark(hname))
        x += w + 0.1
    # right: agent -> interface -> robot, returns back to the agent
    boxes = [("Agent", "model + harness", "slate", "person"), ("Interface", "tools, code, skills", "blue", "code"),
             ("Robot", "sensors, actuators", "orange", "arm")]
    bw, bh, gap = 0.98, 0.78, 0.26
    x0 = W - 0.38 - (3 * bw + 2 * gap)
    y0 = 0.5
    for i, (nm, sub, hname, ic) in enumerate(boxes):
        bx = x0 + i * (bw + gap)
        rbox(ax, bx, y0, bw, bh, base(hname), r=0.09, z=3)
        icon(ax, ic, bx + bw / 2, y0 + 0.2, 0.2, "#ffffff", lw=1.5, z=4)
        T(ax, bx + bw / 2, y0 + 0.49, nm, 11, "#ffffff", "bold", ha="center", zorder=4)
        T(ax, bx + bw / 2, y0 + 0.66, sub, 8, "#ffffff", style="italic", ha="center", zorder=4)
        if i < 2:
            arrow(ax, [(bx + bw + 0.03, y0 + bh / 2), (bx + bw + gap - 0.03, y0 + bh / 2)], INK2, lw=1.4, head=0.07)
    gx = base("green")
    xa = x0 + bw / 2
    xr = x0 + 2 * (bw + gap) + bw / 2
    yb = y0 + bh + 0.42
    arrow(ax, [(xr, y0 + bh + 0.03), (xr, yb), (xa, yb), (xa, y0 + bh + 0.04)], gx, lw=1.6, head=0.075, r=0.12)
    lab = "tool returns, observations"
    lw_ = tw(lab, 9, style="italic") + 0.16
    rbox(ax, (xa + xr) / 2 - lw_ / 2, yb - 0.12, lw_, 0.24, "#ffffff", z=3.5)
    T(ax, (xa + xr) / 2, yb, lab, 9, dark("green"), style="italic", ha="center", zorder=4)
    save(fig, "banner")


# ---------------------------------------------------------------- 2 loop (definition)
def definition_props():
    """(code, name, meaning) for P1..P4, parsed from the definition table in build_readme.py."""
    out = []
    for m in re.finditer(r"^\| \*\*(P\d)\*\* \| ([^|]+) \| ([^|]+) \|$", B.DEF_EN, re.M):
        out.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    return out


def fig_loop():
    W, H = 9.0, 4.55
    fig, ax = canvas(W, H)
    title(ax, "One step of a robot-use agent", "A = (M, H, I, W): model, harness, interface, world")
    props = definition_props()
    P_HUE = {"P1": "blue", "P2": "green", "P3": "teal", "P4": "pink"}
    P_ICON = {"P1": "code", "P2": "eye", "P3": "camera", "P4": "cycle"}

    def badge(x, y, p):
        ax.add_patch(Circle((x, y), 0.125, facecolor=base(P_HUE[p]), edgecolor="#ffffff", linewidth=1.2, zorder=8))
        T(ax, x, y, p, 7.5, "#ffffff", "bold", ha="center", zorder=8.1)

    yT, hB = 1.0, 1.22
    ym = yT + hB / 2
    # harness H containing model M
    hx, hw = 0.4, 2.55
    rbox(ax, hx, yT, hw, hB, tint("slate"), base("slate"), 1.4, r=0.1)
    T(ax, hx + 0.16, yT + 0.24, "harness H", 11, dark("slate"), "bold")
    rbox(ax, hx + 0.32, yT + 0.46, hw - 0.64, 0.58, base("slate"), r=0.08, z=3)
    icon(ax, "person", hx + 0.6, yT + 0.75, 0.24, "#ffffff", lw=1.5, z=4)
    T(ax, hx + 0.85, yT + 0.7, "model M", 11, "#ffffff", "bold", zorder=4)
    T(ax, hx + 0.85, yT + 0.89, "foundation model", 8.5, "#ffffff", style="italic", zorder=4)
    # interface I
    ix, iw = 3.72, 1.95
    rbox(ax, ix, yT, iw, hB, tint("blue"), base("blue"), 1.4, r=0.1)
    icon(ax, "code", ix + 0.27, yT + 0.25, 0.22, base("blue"), lw=1.6)
    T(ax, ix + 0.48, yT + 0.25, "interface I", 11, dark("blue"), "bold")
    for k, s in enumerate(("tool calls", "programs", "skills")):
        yy = yT + 0.56 + k * 0.21
        ax.add_patch(Circle((ix + 0.3, yy), 0.03, facecolor=base("blue"), edgecolor="none", zorder=4))
        T(ax, ix + 0.42, yy, s, 9.5, INK)
    # world W
    wx, ww = 6.45, 2.15
    rbox(ax, wx, yT, ww, hB, tint("orange"), base("orange"), 1.4, r=0.1)
    T(ax, wx + 0.16, yT + 0.25, "world W", 11, dark("orange"), "bold")
    icon(ax, "arm", wx + 0.62, yT + 0.78, 0.5, dark("orange"), lw=1.8)
    icon(ax, "camera", wx + 1.52, yT + 0.8, 0.36, dark("orange"), lw=1.6)
    T(ax, wx + 0.62, yT + 1.11, "robot", 8.5, dark("orange"), style="italic", ha="center")
    T(ax, wx + 1.52, yT + 1.11, "sensors", 8.5, dark("orange"), style="italic", ha="center")
    # P1: harness -> interface -> world
    ya = ym - 0.2
    arrow(ax, [(hx + hw + 0.02, ya), (ix - 0.03, ya)], base("blue"), lw=1.8)
    badge((hx + hw + ix) / 2, ya - 0.22, "P1")
    arrow(ax, [(ix + iw + 0.02, ya), (wx - 0.03, ya)], base("blue"), lw=1.8)
    # P3: the agent asks the world what to look at (dashed, through the interface)
    yq = ym + 0.28
    arrow(ax, [(ix + iw + 0.02, yq), (wx - 0.03, yq)], base("teal"), lw=1.5, ls=(0, (3, 2)))
    badge((ix + iw + wx) / 2, yq + 0.2, "P3")
    # P2: returns come back to the harness
    yr = yT + hB + 0.32
    arrow(ax, [(wx + ww / 2, yT + hB + 0.02), (wx + ww / 2, yr), (hx + hw / 2, yr), (hx + hw / 2, yT + hB + 0.03)],
          base("green"), lw=1.8, r=0.12)
    lab = "tool returns and new observations"
    lw_ = tw(lab, 9, style="italic") + 0.5
    xm = (wx + ww / 2 + hx + hw / 2) / 2
    rbox(ax, xm - lw_ / 2, yr - 0.12, lw_, 0.24, "#ffffff", z=5)
    badge(xm - lw_ / 2 + 0.16, yr, "P2")
    T(ax, xm - lw_ / 2 + 0.34, yr, lab, 9, dark("green"), style="italic", zorder=6)
    # P4: the harness itself can improve
    icon(ax, "cycle", hx + hw - 0.24, yT + 0.24, 0.24, base("pink"), lw=1.7)
    badge(hx + hw - 0.55, yT + 0.24, "P4")
    # property cards, 2 x 2
    cy0, gx_, gy_ = 2.78, 0.16, 0.12
    cw = (W - 0.8 - gx_) / 2
    wraps = [wrap_w(m, 9, cw - 0.78) for _, _, m in props]
    ch = 0.38 + 0.17 * max(len(w) for w in wraps)
    for k, ((p, name, meaning), wrap) in enumerate(zip(props, wraps)):
        hname = P_HUE.get(p, "slate")
        cx = 0.4 + (k % 2) * (cw + gx_)
        cy = cy0 + (k // 2) * (ch + gy_)
        rbox(ax, cx, cy, cw, ch, tint(hname), base(hname), 1.2, r=0.08)
        icon(ax, P_ICON.get(p, "code"), cx + 0.3, cy + ch / 2, 0.3, base(hname), lw=1.7)
        T(ax, cx + 0.62, cy + 0.22, p, 10.5, dark(hname), "bold")
        T(ax, cx + 0.62 + tw(p, 10.5, "bold") + 0.08, cy + 0.22, name, 10.5, dark(hname), "bold")
        for j, ln in enumerate(wrap):
            T(ax, cx + 0.62, cy + 0.42 + j * 0.17, ln, 9, INK2)
    save(fig, "rua_loop")


# ---------------------------------------------------------------- 3 taxonomy mind-map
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


def label_counts(recs):
    t = tagged_papers(recs)
    cnt = {a: Counter() for a, *_ in AXES}
    for r in t:
        cnt["A3"][B.a3k(r)] += 1
        cnt["A5"][B.a5k(r)] += 1
        for a in ("A1", "A2", "A4"):
            for v in set(x.split(" ")[0] for x in (r["tags"].get(a) or [])):
                cnt[a][v] += 1
    return t, cnt


def hand_labels(r, axis):
    """Labels of a hand-checked record on one axis, read from its tags as written."""
    out = set()
    for v in r["tags"].get(axis) or []:
        for part in v.split("/"):
            k = part.strip().split(" ")[0]
            if k:
                out.add(k)
    if axis == "A3":
        out &= set(B.A3_ORDER)
    return out


def fig_taxonomy(recs, hand):
    t, cnt = label_counts(recs)
    hs = hand_records(recs, hand)
    W = 9.6
    rows = sum(len(a[4]) for a in AXES)
    pitch, gap = 0.285, 0.17
    top = 0.95
    body = rows * pitch + (len(AXES) - 1) * gap
    H = top + body + 0.62
    fig, ax = canvas(W, H)
    title(ax, "A five-axis taxonomy of robot-use agents",
          f"{len(t)} tagged papers; tags name the {len(hs)} hand-checked core systems")
    # columns
    rx0, rw = 0.32, 1.28
    ax0, aw = 1.93, 2.1
    lx0, lw_ = 4.4, 1.6
    cx = lx0 + lw_ + 0.27
    tx0, tx1 = cx + 0.3, W - 0.25
    ymid = top + body / 2
    # root
    rh = 1.55
    rbox(ax, rx0, ymid - rh / 2, rw, rh, base("slate"), r=0.12, z=4)
    icon(ax, "arm", rx0 + rw / 2, ymid - 0.42, 0.42, "#ffffff", lw=1.8, z=5)
    T(ax, rx0 + rw / 2, ymid + 0.04, "Robot-Use", 12, "#ffffff", "bold", ha="center", zorder=5)
    T(ax, rx0 + rw / 2, ymid + 0.25, "Agent", 12, "#ffffff", "bold", ha="center", zorder=5)
    T(ax, rx0 + rw / 2, ymid + 0.5, "A = (M, H, I, W)", 9.5, "#ffffff", style="italic", ha="center", zorder=5)
    old_years = sorted({r["date"][:4] for r, _, _ in hs if r["date"] < "2026"})
    y = top
    for a, name, q, ic, labels in AXES:
        hname = AXIS_HUE[a]
        n = len(labels)
        ys = [y + pitch / 2 + i * pitch for i in range(n)]
        ay = (ys[0] + ys[-1]) / 2
        # ribbon root -> axis
        ribbon(ax, (rx0 + rw - 0.02, ymid), (ax0 + 0.02, ay), 0.04, 0.13, base(hname), z=1, alpha=0.85)
        # axis box (solid)
        nm = f"{a} {name}"
        lines_ = [nm] if tw(nm, 10.5, "bold") < aw - 0.6 else textwrap.wrap(nm, len(nm) // 2 + 4)
        ah = 0.5 + 0.2 * len(lines_)
        rbox(ax, ax0, ay - ah / 2, aw, ah, base(hname), r=0.09, z=4)
        icon(ax, ic, ax0 + 0.25, ay, 0.24, "#ffffff", lw=1.6, z=5)
        y_l = ay - ah / 2 + 0.25
        for ln in lines_:
            T(ax, ax0 + 0.5, y_l, ln, 10.5, "#ffffff", "bold", zorder=5)
            y_l += 0.2
        T(ax, ax0 + 0.5, y_l + 0.02, q, 8.1, "#ffffff", style="italic", zorder=5)
        for (lab, desc), yy in zip(labels, ys):
            curve(ax, (ax0 + aw - 0.02, ay), (lx0 + 0.01, yy), base(hname), lw=1.4, z=2)
            rbox(ax, lx0, yy - 0.115, lw_, 0.23, tint(hname), base(hname), 1.1, r=0.06, z=4)
            xe = T_code(ax, lx0 + 0.09, yy, lab, 9.5, dark(hname))
            T(ax, xe + 0.07, yy, desc, 9, dark(hname), zorder=5)
            # count
            v = cnt[a].get(lab, 0)
            line(ax, [lx0 + lw_, cx], [yy, yy], base(hname), lw=1.1, z=3)
            pill(ax, cx, yy, str(v), 0.22, 8.5, base(hname), "#ffffff", padx=0.06, z=5)
            # representative works: hand-checked systems with this label
            sys_ = [(r, nm_) for r, nm_, _ in hs if lab in hand_labels(r, a)]
            old = sorted([s for s in sys_ if s[0]["date"] < "2026"], key=lambda s: s[0]["date"])
            new = sorted([s for s in sys_ if s[0]["date"] >= "2026"], key=lambda s: s[0]["date"], reverse=True)
            order = old[:1] + new + old[1:]
            x = tx0
            shown = 0
            for k, (r, nm_) in enumerate(order):
                more = len(order) - k - 1
                wtag = tw(nm_, 8.8, "bold" if r["date"] >= "2026" else "normal") + 0.16
                reserve = (tw(f"+{more}", 8.5, "bold") + 0.2) if more else 0
                if x + wtag + reserve > tx1:
                    break
                is_new = r["date"] >= "2026"
                pill(ax, x, yy, nm_, 0.215, 8.8, "#ffffff", dark(hname), base(hname), lw=1.0, ha="left",
                     weight="bold" if is_new else "normal", ls="-" if is_new else (0, (2.2, 1.6)), padx=0.08)
                x += wtag + 0.06
                shown += 1
            if shown < len(order):
                pill(ax, x, yy, f"+{len(order) - shown}", 0.215, 8.5, base(hname), "#ffffff", ha="left", padx=0.07)
        y += n * pitch + gap
    # legend
    ly = H - 0.33
    x = 2.0
    pill(ax, x, ly, "n", 0.2, 8.5, base("slate"), "#ffffff", ha="left", padx=0.06, style="italic")
    x += 0.3
    T(ax, x, ly, "tagged papers with the label", 9, INK2, style="italic")
    x += tw("tagged papers with the label", 9, style="italic") + 0.3
    x0, x1 = pill(ax, x, ly, "2026", 0.2, 8.8, "#ffffff", INK, base("slate"), ha="left")
    x = x1 + 0.08
    x0, x1 = pill(ax, x, ly, f"{old_years[0]}–{old_years[-1][2:]}", 0.2, 8.8, "#ffffff", INK, base("slate"), ha="left", weight="normal", ls=(0, (2.2, 1.6)))
    x = x1 + 0.1
    T(ax, x, ly, "hand-checked core systems, by first version", 9, INK2, style="italic")
    x += tw("hand-checked core systems, by first version", 9, style="italic") + 0.3
    x0, x1 = pill(ax, x, ly, "+k", 0.2, 8.5, base("slate"), "#ffffff", ha="left")
    T(ax, x1 + 0.08, ly, "more", 9, INK2, style="italic")
    save(fig, "taxonomy_map")


# ---------------------------------------------------------------- 4 timeline (swim lanes)
GROUP_STYLE = [("purple", "code"), ("orange", "layers"), ("blue", "person"), ("teal", "cube"), ("pink", "cycle")]


def display_name(title, maxlen=24):
    head = re.split(r":\s", title)[0].strip()
    return head if len(head) <= maxlen else None


def _hit(a, b, m=0.03):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


def _place_in_order(order, line_y, dy, th, x_max, x_min, gap, max_lev):
    rects, segs, out = [], [], []
    for x, items, size in order:
        ws = [tw(n, size, "bold" if f else "normal") + 0.16 for n, f in items]
        cw = sum(ws) + gap * (len(ws) - 1)
        x0 = x - 0.05 if x - 0.05 + cw <= x_max else x + 0.05 - cw   # hang left of the date near the right edge
        x0 = max(x0, x_min)
        for lev in [k * sgn for k in range(1, max_lev + 1) for sgn in (1, -1)]:
            ly = line_y - lev * dy
            seg = (x - 0.004, ly + th / 2, x + 0.004, line_y) if lev > 0 else (x - 0.004, line_y, x + 0.004, ly - th / 2)
            rect = (x0, ly - th / 2, x0 + cw, ly + th / 2)
            if any(_hit(seg, r, 0.01) or _hit(rect, r) for r in rects) or any(_hit(rect, s_, 0.01) for s_ in segs):
                continue
            rects.append(rect)
            segs.append(seg)
            out.append((x, ly, x0, ws, items, lev))
            break
        else:
            return None
    return out


def place_tags(groups, line_y, dy, th, x_max, gap=0.05, x_min=0.0, max_lev=4):
    """Place tag chains above/below a lane line without overlaps or leaders running through tags.
    groups: list of (x, [(name, filled)], size). Tries several orders (fixed seed) and keeps the
    most compact layout. Returns list of (x, level_y, x0, widths, items, level)."""
    import random
    rnd = random.Random(7)
    orders = [sorted(groups, key=lambda g: -g[0]), sorted(groups, key=lambda g: g[0])]
    for _ in range(400):
        o = list(groups)
        rnd.shuffle(o)
        orders.append(o)
    best = None
    for o in orders:
        res = _place_in_order(o, line_y, dy, th, x_max, x_min, gap, max_lev)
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


def fig_timeline(recs, hand):
    hs = hand_records(recs, hand)
    groups = []
    for _, _, g in hs:
        if g not in groups:
            groups.append(g)
    hand_ids = {r["id"] for r, _, _ in hs}
    y_first = min(r["date"][:4] for r, _, _ in hs)
    bench = [r for r in recs if r["section"] == "benchmarks" and r["id"] not in hand_ids and r.get("github")
             and re.match(r"\d{4}-\d{2}", r.get("date") or "") and r["date"][:4] >= y_first and display_name(r["title"])]
    bench = sorted(bench, key=lambda r: -stars_num(r))[:8]
    lanes = []
    for i, g in enumerate(groups):
        hname, ic = GROUP_STYLE[i % len(GROUP_STYLE)]
        lanes.append((g, hname, ic, [(r, nm) for r, nm, gg in hs if gg == g]))
    lanes.append((f"Most-starred benchmarks (top {len(bench)})", "green", "flag", [(r, display_name(r["title"])) for r in bench]))
    # time axis: whole years, then the last year one month at a time, then a slot for year-only dates
    dated = [r["date"] for _, _, _, its in lanes for r, _ in its if re.match(r"\d{4}-\d{2}", r["date"])]
    last = data_date(recs)
    y0, yl = int(min(dated)[:4]), int(last[:4])
    W = 9.0
    xa, xb = 1.98, W - 0.3
    slot = 0.62
    wy = 0.7
    seg_gap = 0.05
    nY = yl - y0
    xL = xa + nY * wy + seg_gap
    wm = (xb - slot - seg_gap - xL) / 12

    def xpos(d):
        y = int(d[:4])
        if not re.match(r"\d{4}-\d{2}", d):
            return xb - slot / 2
        m = int(d[5:7])
        day = int(d[8:10]) if len(d) >= 10 else 15
        f = (m - 1 + (day - 1) / 31)
        return xa + (y - y0) * wy + f / 12 * wy if y < yl else xL + f * wm

    # papers per month
    papers = [r for r in recs if r["type"] == "paper" and re.match(r"\d{4}-\d{2}", r.get("date") or "") and int(r["date"][:4]) >= y0]
    per_m = Counter(r["date"][:7] for r in papers)
    # lay out lanes
    dy, th, size = 0.225, 0.19, 8.3
    laid = []
    for name, hname, ic, its in lanes:
        bym = defaultdict(list)
        for r, nm in sorted(its, key=lambda t: t[0]["date"]):
            key = r["date"][:7] if re.match(r"\d{4}-\d{2}", r["date"]) else "nm"
            bym[key].append((r, nm))
        gl = []
        for key, lst in bym.items():
            gl.append((xpos(lst[0][0]["date"]), [(nm, has_code(r)) for r, nm in lst], size))
        placed = place_tags(gl, 0.0, dy, th, xb - 0.02, x_min=xa - 0.02)
        up = max([p[5] for p in placed if p[5] > 0] or [0])
        dn = max([-p[5] for p in placed if p[5] < 0] or [0])
        lbl = wrap_w(name, 9.2, 1.28, "bold", "italic")
        need = max(len(lbl) * 0.17 + 0.25, 0.5)
        h_up = max(up * dy + th / 2 + 0.08, need / 2)
        h_dn = max(dn * dy + th / 2 + 0.08, need / 2)
        laid.append((name, hname, ic, its, placed, h_up, h_dn, lbl))
    top = 0.95
    lane_gap = 0.08
    strip_h = 0.95
    H = top + sum(l[5] + l[6] for l in laid) + lane_gap * (len(laid) - 1) + 0.12 + strip_h + 0.62
    fig, ax = canvas(W, H)
    title(ax, "Robot-use agents over time",
          f"The {len(hs)} hand-checked core systems by group and the most-starred benchmarks, with papers per month")
    # year boundaries
    bounds = [xa + k * wy for k in range(nY + 1)] + [xL + 12 * wm + seg_gap / 2]
    y = top
    lane_boxes = []
    for name, hname, ic, its, placed, h_up, h_dn, lbl in laid:
        ly = y + h_up
        rbox(ax, 0.3, y, W - 0.6, h_up + h_dn, tint(hname), r=0.08, z=0, alpha=0.55)
        lane_boxes.append((y, y + h_up + h_dn))
        # label column
        icon(ax, ic, 0.5, ly - (len(lbl) - 1) * 0.085, 0.2, base(hname), lw=1.5)
        for j, t_ in enumerate(lbl):
            T(ax, 0.68, ly - (len(lbl) - 1) * 0.085 + j * 0.17, t_, 9.2, dark(hname), "bold", "italic")
        # lane line, dotted into the year-only slot
        line(ax, [xa, xb - slot - seg_gap / 2], [ly, ly], base(hname), lw=3.2, z=2, cap="butt")
        line(ax, [xb - slot - seg_gap / 2 + 0.06, xb], [ly, ly], base(hname), lw=2.2, z=2, ls=(0, (1.2, 1.2)), cap="butt")
        for x, lyy, x0, ws, items, lev in placed:
            yy = ly + lyy
            line(ax, [x, x], [ly, yy + (th / 2 if lev > 0 else -th / 2)], base(hname), lw=1.0, z=3)
            xx = x0
            for (nm, filled), w in zip(items, ws):
                if filled:
                    pill(ax, xx, yy, nm, th, size, base(hname), "#ffffff", ha="left", padx=0.08, z=5)
                else:
                    pill(ax, xx, yy, nm, th, size, "#ffffff", dark(hname), base(hname), lw=1.0, ha="left", weight="normal", padx=0.08, z=5)
                xx += w + 0.05
        for r, nm in its:
            x = xpos(r["date"])
            if hname == "green":
                ax.add_patch(Polygon([(x, ly - 0.07), (x + 0.07, ly), (x, ly + 0.07), (x - 0.07, ly)], closed=True,
                                     facecolor="#ffffff", edgecolor=base(hname), linewidth=1.4, zorder=6))
            else:
                ax.add_patch(Circle((x, ly), 0.05, facecolor="#ffffff", edgecolor=base(hname), linewidth=1.5, zorder=6))
        y += h_up + h_dn + lane_gap
    for bx in bounds[1:-1]:
        line(ax, [bx - seg_gap / 2 if bx > xL - 0.01 else bx, bx - seg_gap / 2 if bx > xL - 0.01 else bx], [top, y - lane_gap],
             "#ffffff", lw=1.6, z=0.5)
    # papers per month strip
    sy = y + 0.12
    base_y = sy + strip_h - 0.12
    vmax = max(per_m.values())
    T(ax, 0.5, sy + strip_h / 2 - 0.08, "Papers per month", 9.2, INK, "bold", "italic")
    T(ax, 0.5, sy + strip_h / 2 + 0.1, f"{len(papers)} since {y0}", 8.6, INK2, style="italic")
    hmax = strip_h - 0.3
    for yr in range(y0, yl + 1):
        for m in range(1, 13):
            key = f"{yr}-{m:02d}"
            if key > last[:7]:
                continue
            v = per_m.get(key, 0)
            if yr < yl:
                xc, bw = xa + (yr - y0) * wy + (m - 0.5) / 12 * wy, wy / 12 * 0.72
            else:
                xc, bw = xL + (m - 0.5) * wm, wm * 0.62
            if v:
                hh = max(hmax * v / vmax, 0.012)
                rbox(ax, xc - bw / 2, base_y - hh, bw, hh, base("slate"), r=min(0.02, bw / 2), z=3)
            if yr == yl:
                T(ax, xc, base_y - hmax * v / vmax - 0.07, str(v), 7.8, INK2, ha="center")
    line(ax, [xa, xb - slot - seg_gap / 2], [base_y, base_y], RULE, lw=0.8, z=2)
    # axis pills
    ay = base_y + 0.2
    for k in range(nY):
        pill_x0 = xa + k * wy + 0.02
        rbox(ax, pill_x0, ay - 0.11, wy - 0.04, 0.22, base("slate"), r=0.05, z=3)
        T(ax, pill_x0 + (wy - 0.04) / 2, ay, str(y0 + k), 9.5, "#ffffff", "bold", ha="center", zorder=4)
    rbox(ax, xL, ay - 0.11, 12 * wm, 0.22, base("blue"), r=0.05, z=3)
    for m in range(12):
        T(ax, xL + (m + 0.5) * wm, ay, "JFMAMJJASOND"[m], 8.5, "#ffffff", "bold", ha="center", zorder=4)
    rbox(ax, xb - slot + 0.02, ay - 0.11, slot - 0.02, 0.22, "#ffffff", base("slate"), 1.0, r=0.05, ls=(0, (2, 1.5)), z=3)
    T(ax, xb - slot / 2 + 0.01, ay, "no month", 8.3, INK2, style="italic", ha="center", zorder=4)
    T(ax, xL + 6 * wm, ay + 0.24, str(yl), 9.5, dark("blue"), "bold", ha="center")
    # legend
    lx = xa
    pill(ax, lx, ay + 0.24, "code released", 0.19, 8.3, base("slate"), "#ffffff", ha="left", padx=0.08)
    x1 = pill(ax, lx + tw("code released", 8.3, "bold") + 0.26, ay + 0.24, "no code link", 0.19, 8.3, "#ffffff", INK2,
              base("slate"), ha="left", weight="normal", padx=0.08)[1]
    save(fig, "timeline")


# ---------------------------------------------------------------- 5 A3 x A5 matrix
def ramp(v, vmax):
    """Sequential indigo ramp, square-root scaled."""
    from matplotlib.colors import LinearSegmentedColormap
    cm = LinearSegmentedColormap.from_list("ind", ["#eeedf9", "#c4c0ec", "#8b84d6", "#5a4fb8", "#3a2f8c", "#261d63"])
    return cm((v / vmax) ** 0.5 if vmax else 0)


def fig_heatmap(recs):
    t = tagged_papers(recs)
    rows = [a for a in B.A5_ORDER if any(B.a5k(r) == a for r in t)]
    cols = B.A3_ORDER
    Mx = np.array([[sum(1 for r in t if B.a5k(r) == a5 and B.a3k(r) == a3) for a3 in cols] for a5 in rows])
    rname = {"∅": "nothing", "Ctx": "context / store", "Har": "harness", "W": "weights", "Co": "co-evolution",
             "?": "not determinable", "n/a": "does not apply"}
    cname = {"S2": "agent only", "S2→S1": "agent calls a skill", "S1→S2": "agent on demand", "S2▷S1": "agent reviews",
             "n/a": "does not apply"}
    W = 9.0
    lx, lw_ = 0.35, 2.02
    cw, ch, g = 0.98, 0.44, 0.06
    gx = lx + lw_ + 0.12
    top = 1.0
    hy = top + 0.42          # column header row
    gy = hy + 0.62           # first cell row
    n_r, n_c = len(rows), len(cols)
    H = gy + (n_r + 1) * (ch + g) + 0.35
    fig, ax = canvas(W, H)
    title(ax, "Who moves the robot (A3) and what improves (A5)", f"Paper counts over {len(t)} tagged papers")
    # axis chips
    a3w = n_c * (cw + g) - g
    rbox(ax, gx, top, a3w, 0.3, base("orange"), r=0.08, z=3)
    icon(ax, "layers", gx + 0.2, top + 0.15, 0.18, "#ffffff", lw=1.4)
    T(ax, gx + 0.38, top + 0.15, "A3 Control hierarchy", 10.5, "#ffffff", "bold", zorder=4)
    T(ax, gx + 0.38 + tw("A3 Control hierarchy", 10.5, "bold") + 0.12, top + 0.15, "who moves the robot now?", 9, "#ffffff",
      style="italic", zorder=4)
    rbox(ax, lx, top, lw_, 0.3, base("pink"), r=0.08, z=3)
    icon(ax, "cycle", lx + 0.2, top + 0.15, 0.18, "#ffffff", lw=1.4)
    T(ax, lx + 0.38, top + 0.15, "A5 Improvement locus", 10.5, "#ffffff", "bold", zorder=4)
    # column headers
    for j, a3 in enumerate(cols):
        x = gx + j * (cw + g)
        rbox(ax, x, hy, cw, 0.5, tint("orange"), base("orange"), 1.0, r=0.06)
        wcode = code_w(a3, 10)
        T_code(ax, x + cw / 2 - wcode / 2, hy + 0.17, a3, 10, dark("orange"))
        T(ax, x + cw / 2, hy + 0.37, cname[a3], 8.3, dark("orange"), ha="center", zorder=5)
    # totals column header
    xs_ = gx + n_c * (cw + g)
    rbox(ax, xs_, hy, 0.9, 0.5, tint("slate"), base("slate"), 1.0, r=0.06)
    T(ax, xs_ + 0.45, hy + 0.26, "total", 9.5, dark("slate"), "bold", ha="center", zorder=5)
    vmax = Mx.max()
    for i, a5 in enumerate(rows):
        y = gy + i * (ch + g)
        rbox(ax, lx, y, lw_, ch, tint("pink"), base("pink"), 1.0, r=0.06)
        xe = T_code(ax, lx + 0.12, y + ch / 2, a5, 10, dark("pink"))
        T(ax, xe + 0.1, y + ch / 2, rname[a5], 9, dark("pink"), zorder=5)
        for j in range(n_c):
            v = int(Mx[i, j])
            x = gx + j * (cw + g)
            fc = "#f4f5f7" if v == 0 else ramp(v, vmax)
            rbox(ax, x, y, cw, ch, fc, r=0.06)
            light = v == 0 or (v / vmax) ** 0.5 < 0.45
            T(ax, x + cw / 2, y + ch / 2, str(v) if v else "·", 10.5 if v else 11, (INK if light else "#ffffff") if v else MUTED,
              "bold" if v else "normal", ha="center", zorder=5)
        rt = int(Mx[i].sum())
        rbox(ax, xs_, y, 0.9, ch, tint("pink"), r=0.06)
        T(ax, xs_ + 0.45, y + ch / 2, str(rt), 10.5, dark("pink"), "bold", ha="center", zorder=5)
    # totals row
    y = gy + n_r * (ch + g)
    rbox(ax, lx, y, lw_, ch, tint("slate"), base("slate"), 1.0, r=0.06)
    T(ax, lx + 0.12, y + ch / 2, "total", 9.5, dark("slate"), "bold", zorder=5)
    for j in range(n_c):
        x = gx + j * (cw + g)
        rbox(ax, x, y, cw, ch, tint("orange"), r=0.06)
        T(ax, x + cw / 2, y + ch / 2, str(int(Mx[:, j].sum())), 10.5, dark("orange"), "bold", ha="center", zorder=5)
    rbox(ax, xs_, y, 0.9, ch, base("slate"), r=0.06)
    T(ax, xs_ + 0.45, y + ch / 2, str(int(Mx.sum())), 10.5, "#ffffff", "bold", ha="center", zorder=5)
    save(fig, "a3_a5_heatmap")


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
        p = period(r.get("date"))
        for t_ in r.get("topics", []):
            if t_ != "benchmark":
                cnt[t_][p] += 1
    W = 9.0
    lx, lw_ = 0.35, 2.0
    gx = lx + lw_ + 0.2
    cw = 0.7
    xt = gx + len(cols) * cw + 0.15
    top = 1.0
    bar_h = 1.15
    rh = 0.42
    hdr = top + bar_h + 0.42
    H = hdr + 0.12 + rh * len(topics) + 0.3
    fig, ax = canvas(W, H)
    title(ax, "Benchmarks by release date and co-occurring topic", f"{len(bs)} benchmarks; circle area = number of benchmarks")
    # top: all benchmarks per period
    vmax = max(per[c] for c in cols)
    base_y = top + bar_h
    rbox(ax, lx, base_y - 0.42, lw_, 0.34, base("green"), r=0.08, z=3)
    icon(ax, "flag", lx + 0.2, base_y - 0.25, 0.18, "#ffffff", lw=1.4)
    T(ax, lx + 0.38, base_y - 0.25, "All benchmarks", 10.5, "#ffffff", "bold", zorder=4)
    for j, c in enumerate(cols):
        x = gx + j * cw + cw / 2
        v = per[c]
        hh = (bar_h - 0.3) * v / vmax
        if v:
            rbox(ax, x - cw * 0.3, base_y - hh, cw * 0.6, hh, base("green"), r=0.04, z=3)
        T(ax, x, base_y - hh - 0.09, str(v), 9.5, dark("green"), "bold", ha="center")
    line(ax, [gx, gx + len(cols) * cw], [base_y, base_y], RULE, lw=0.9, z=2)
    T(ax, xt + 0.1, base_y - 0.25, str(len(bs)), 11, dark("green"), "bold")
    # period labels
    for j, c in enumerate(cols):
        x = gx + j * cw + cw / 2
        is26 = c.startswith("2026")
        pill_c = base("blue") if is26 else base("slate")
        rbox(ax, x - cw / 2 + 0.03, base_y + 0.08, cw - 0.06, 0.24, pill_c, r=0.05, z=3)
        T(ax, x, base_y + 0.2, c.replace("2026 ", "'26 "), 8.8, "#ffffff", "bold", ha="center", zorder=4)
    T(ax, xt + 0.1, base_y + 0.2, "total", 9, INK2, style="italic")
    # topic rows
    vmax_t = max(max(c.values()) for c in cnt.values())
    for i, t_ in enumerate(topics):
        hname = TOPIC_HUE.get(t_, "slate")
        y = hdr + 0.12 + i * rh + rh / 2
        if i % 2 == 0:
            rbox(ax, gx, y - rh / 2 + 0.02, len(cols) * cw, rh - 0.04, "#f6f7f9", r=0.06, z=0.5)
        rbox(ax, lx, y - 0.15, lw_, 0.3, tint(hname), base(hname), 1.0, r=0.08)
        T(ax, lx + 0.12, y, "also " + TOPIC_NAME.get(t_, t_), 9.3, dark(hname), "bold", zorder=5)
        for j, c in enumerate(cols):
            v = cnt[t_][c]
            x = gx + j * cw + cw / 2
            if not v:
                ax.add_patch(Circle((x, y), 0.012, facecolor=MUTED, edgecolor="none", zorder=3))
                continue
            rad = 0.17 * math.sqrt(v / vmax_t)
            rad = max(rad, 0.045)
            ax.add_patch(Circle((x, y), rad, facecolor=tint(hname), edgecolor=base(hname), linewidth=1.2, zorder=3))
            if rad > 0.1:
                T(ax, x, y, str(v), 8.8, dark(hname), "bold", ha="center", zorder=4)
            else:
                T(ax, x + rad + 0.04, y, str(v), 8.5, dark(hname), zorder=4)
        T(ax, xt + 0.1, y, str(sum(cnt[t_].values())), 10, dark(hname), "bold")
    save(fig, "benchmarks")


# ---------------------------------------------------------------- 7 leaderboard
def num_pair(s):
    v = [float(x) for x in re.findall(r"\d*\.\d+|\d+", s)]
    return v[0], (v[1] if len(v) > 1 else None)


def fig_leaderboard(lb):
    bench = next(b for b in lb["benchmarks"] if b["name"].startswith("RoboDojo (official"))
    es = bench["entries"]
    n = len(es)
    W = 9.0
    rh = 0.3
    top = 1.25
    H = top + n * rh + 0.55
    fig, ax = canvas(W, H)
    metric = es[0].get("metric", "")
    title(ax, "RoboDojo official leaderboard: agent entries", f"{es[0]['subset']}; board order")
    nx0 = 0.35
    px0, px1 = 3.55, W - 0.85
    sx = lambda v: px0 + (px1 - px0) * v / 100
    hg = "green"
    # grid + top axis
    for v in (0, 25, 50, 75, 100):
        line(ax, [sx(v), sx(v)], [top - 0.08, top + n * rh], RULE, lw=0.8, z=0.6)
        T(ax, sx(v), top - 0.2, str(v), 8.8, INK2, ha="center")
    # legend
    ly = top - 0.5
    lab1 = metric.split("/")[0].strip() if "/" in metric else "score"
    lab2_ = metric.split("/")[1].strip() if "/" in metric else ""
    lgx = W - 0.4 - (0.18 + tw(lab1, 9, style="italic") + 0.35 + (0.18 + tw(lab2_, 9, style="italic") if lab2_ else 0))
    ax.add_patch(Circle((lgx + 0.06, ly), 0.06, facecolor=base(hg), edgecolor="#ffffff", linewidth=1, zorder=5))
    T(ax, lgx + 0.18, ly, lab1, 9, INK2, style="italic")
    lgx2 = lgx + 0.18 + tw(lab1, 9, style="italic") + 0.35
    ax.add_patch(Circle((lgx2 + 0.06, ly), 0.055, facecolor="#ffffff", edgecolor=base(hg), linewidth=1.5, zorder=5))
    lab2 = metric.split("/")[1].strip() if "/" in metric else ""
    if lab2:
        T(ax, lgx2 + 0.18, ly, lab2, 9, INK2, style="italic")
    for i, e in enumerate(es):
        y = top + i * rh + rh / 2
        if i % 2 == 0:
            rbox(ax, nx0 - 0.05, y - rh / 2 + 0.015, W - 0.6, rh - 0.03, "#f5f7f8", r=0.06, z=0.4)
        sc, sr = num_pair(e["score"])
        ax.add_patch(Circle((nx0 + 0.13, y), 0.1, facecolor=base(hg) if i < 3 else tint(hg), edgecolor="none", zorder=3))
        T(ax, nx0 + 0.13, y, str(i + 1), 8, "#ffffff" if i < 3 else dark(hg), "bold", ha="center", zorder=4)
        m = re.match(r"(.+?)\s*\((.+)\)\s*$", e["system"])
        nm, org = (m.group(1), m.group(2)) if m else (e["system"], "")
        T(ax, nx0 + 0.32, y, nm, 9.5, INK, "bold")
        if org:
            T(ax, nx0 + 0.32 + tw(nm, 9.5, "bold") + 0.07, y, org, 8.8, MUTED, style="italic")
        lo, hi = (min(sc, sr), max(sc, sr)) if sr is not None else (sc, sc)
        line(ax, [sx(0), sx(100)], [y, y], tint(hg), lw=4.5, z=1)
        line(ax, [sx(0), sx(hi)], [y, y], "#bfe6cf", lw=4.5, z=1.2)
        if sr is not None:
            line(ax, [sx(lo), sx(hi)], [y, y], base(hg), lw=2.2, z=2)
            ax.add_patch(Circle((sx(sr), y), 0.055, facecolor="#ffffff", edgecolor=base(hg), linewidth=1.5, zorder=4))
        ax.add_patch(Circle((sx(sc), y), 0.065, facecolor=base(hg), edgecolor="#ffffff", linewidth=1.0, zorder=5))
        T(ax, sx(max(sc, sr or 0)) + 0.12, y, e["score"].split("/")[0].strip(), 9.3, dark(hg), "bold")
    save(fig, "leaderboard_robodojo")


# ---------------------------------------------------------------- 8 repos by stars
def fig_repos(recs, k=15):
    tools = [r for r in recs if r["section"] == "tools" and r.get("github")]
    top_ = sorted(tools, key=stars_num, reverse=True)[:k]
    kinds = [("project", "harness / framework", "blue"), ("tool", "tool / utility", "orange"), ("environment", "environment / sandbox", "green")]
    kc = {a: h for a, _, h in kinds}
    W = 9.0
    rh = 0.29
    top = 1.42
    H = top + rh * len(top_) + 0.5
    fig, ax = canvas(W, H)
    title(ax, f"Most-starred open-source projects in the list (top {len(top_)})", "GitHub stars, coloured by kind")
    x = 0.35
    ly = top - 0.3
    for a, lab, h in kinds:
        n_ = sum(1 for r in top_ if r["type"] == a)
        s_ = f"{lab} ({n_})"
        x0, x1 = pill(ax, x, ly, s_, 0.24, 9, tint(h), dark(h), base(h), lw=1.0, ha="left", padx=0.1)
        x = x1 + 0.12
    nx1 = 2.55
    px0, px1 = nx1 + 0.15, W - 1.1
    vals = [stars_num(r) for r in top_]
    vmax = max(vals)
    st = nice_step(vmax)
    for v in np.arange(0, vmax + 1, st):
        xg = px0 + (px1 - px0) * v / vmax
        line(ax, [xg, xg], [top - 0.05, top + rh * len(top_)], RULE, lw=0.8, z=0.5)
        T(ax, xg, top + rh * len(top_) + 0.14, f"{v / 1000:g}k" if v else "0", 8.5, MUTED, ha="center")
    for i, r in enumerate(top_):
        y = top + i * rh + rh / 2
        h = kc.get(r["type"], "slate")
        T(ax, nx1, y, r["title"], 9.5, INK, "bold" if i < 3 else "normal", ha="right")
        w = (px1 - px0) * vals[i] / vmax
        rbox(ax, px0, y - 0.095, max(w, 0.02), 0.19, base(h), r=0.05, z=3)
        g_ = r["github"][0]
        s_ = f"{int(g_['stars']):,}" if g_.get("stars") is not None else str(g_.get("stars_text"))
        icon(ax, "star", px0 + w + 0.15, y - 0.005, 0.15, dark(h), lw=1.1)
        T(ax, px0 + w + 0.27, y, s_, 9.3, dark(h), "bold")
    line(ax, [px0, px0], [top - 0.05, top + rh * len(top_)], BASE_RULE, lw=1.0, z=4)
    save(fig, "top_repos")


BASE_RULE = "#b8c0c8"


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
    ncol = 5
    sq, gp = 0.2, 0.05
    rows_max = max((len(v) + ncol - 1) // ncol for v in per.values())
    gc = Counter(g for v in per.values() for g in v)
    used = sorted(gc)
    W = 9.0
    # legend layout first, to know its height
    items, lx, ly, lrows = [], 0.35, 0, 1
    for g in used:
        s_ = f"{groups[g][1]} {gc[g]}"
        wv = tw(s_, 9) + 0.42
        if lx + wv > W - 0.35:
            lx, ly, lrows = 0.35, ly + 0.3, lrows + 1
        items.append((lx, ly, g, s_))
        lx += wv + 0.08
    top = 1.0
    leg_h = lrows * 0.3
    body_top = top + leg_h + 0.35
    H = body_top + rows_max * (sq + gp) + 0.75
    fig, ax = canvas(W, H)
    title(ax, "Open checkpoints linked from the list, by year",
          f"{len(ws)} Hugging Face checkpoints or collections; one square each, coloured by section")
    for lx, ly, g, s_ in items:
        h = groups[g][2]
        rbox(ax, lx, top + ly, tw(s_, 9) + 0.42, 0.24, tint(h), base(h), 1.0, r=0.12)
        rbox(ax, lx + 0.09, top + ly + 0.06, 0.12, 0.12, base(h), r=0.025, z=3)
        T(ax, lx + 0.28, top + ly + 0.12, s_, 9, dark(h), zorder=4)
    cgap = 0.42
    colw = ncol * (sq + gp) - gp + cgap
    x0 = (W - (colw * len(cols) - cgap)) / 2
    base_y = body_top + rows_max * (sq + gp)
    for j, c in enumerate(cols):
        xs_ = x0 + j * colw
        for k, g in enumerate(per[c]):
            rr, cc = divmod(k, ncol)
            in_row = min(ncol, len(per[c]) - rr * ncol)
            off = (ncol - in_row) * (sq + gp) / 2
            rbox(ax, xs_ + off + cc * (sq + gp), base_y - (rr + 1) * (sq + gp) + gp, sq, sq, base(groups[g][2]), r=0.04, z=3)
        cx = xs_ + (ncol * (sq + gp) - gp) / 2
        nrow = (len(per[c]) + ncol - 1) // ncol
        T(ax, cx, base_y - nrow * (sq + gp) - 0.08, str(len(per[c])), 11, INK, "bold", ha="center")
        is_last = c == ys[-1]
        pill_c = base("blue") if is_last else (base("slate") if c != "n.d." else "#ffffff")
        rbox(ax, xs_ - 0.04, base_y + 0.1, ncol * (sq + gp) - gp + 0.08, 0.26, pill_c,
             "none" if c != "n.d." else base("slate"), 1.0, r=0.06, ls="-" if c != "n.d." else (0, (2, 1.5)), z=3)
        T(ax, cx, base_y + 0.23, c if c != "n.d." else "no date", 10, "#ffffff" if c != "n.d." else INK2,
          "bold" if c != "n.d." else "normal", style="normal" if c != "n.d." else "italic", ha="center", zorder=4)
    save(fig, "open_weights")


def main():
    recs, lb, hand = load()
    today = B.TODAY
    only = set(sys.argv[1:])
    jobs = [("banner", lambda: fig_banner(recs, today)), ("rua_loop", fig_loop),
            ("taxonomy_map", lambda: fig_taxonomy(recs, hand)), ("timeline", lambda: fig_timeline(recs, hand)),
            ("a3_a5_heatmap", lambda: fig_heatmap(recs)), ("benchmarks", lambda: fig_benchmarks(recs)),
            ("leaderboard_robodojo", lambda: fig_leaderboard(lb)), ("top_repos", lambda: fig_repos(recs)),
            ("open_weights", lambda: fig_weights(recs))]
    for name, fn in jobs:
        if not only or name in only:
            fn()


if __name__ == "__main__":
    main()
