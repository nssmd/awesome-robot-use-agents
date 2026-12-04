#!/usr/bin/env python3
"""Render the README figures in assets/ from data/*.json.

    python3 scripts/make_figures.py          # needs matplotlib, numpy, scipy

Every number, name and date drawn here is read from data/papers.json,
data/leaderboard.json or data/hand_labelled.json at build time; nothing is typed in.
Writes assets/<name>.svg (text converted to paths, so it looks the same everywhere)
and assets/<name>.png at 2x for places that do not show SVG.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict
from urllib.parse import urlparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, PowerNorm
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle, Circle, Ellipse
import numpy as np
from scipy.interpolate import PchipInterpolator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_readme as B  # noqa: E402  (shared palette, section groups and tag helpers)

ROOT = B.ROOT
OUT = os.path.join(ROOT, "assets")

# ---------------------------------------------------------------- style
for f in ("Inter-Regular.otf", "Inter-Medium.otf", "Inter-SemiBold.otf", "Inter-Bold.otf"):
    p = os.path.join("/usr/share/fonts/opentype/inter", f)
    if os.path.exists(p):
        font_manager.fontManager.addfont(p)
plt.rcParams.update({
    "font.family": ["Inter", "DejaVu Sans"],
    "svg.fonttype": "path",
    "svg.hashsalt": "awesome-rua",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#c3c2b7", "axes.linewidth": 0.8,
    "xtick.color": "#898781", "ytick.color": "#898781",
    "xtick.labelcolor": "#52514e", "ytick.labelcolor": "#52514e",
    "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
    "xtick.major.size": 0, "ytick.major.size": 0,
})
INK, INK2, MUTED, GRID, BASE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
P = B.PALETTE  # blue, orange, aqua, yellow, magenta, green, violet, red
# one hue per taxonomy axis, used in every figure
AXIS_COLOR = {"A1": P[0], "A2": P[1], "A3": P[2], "A4": P[6], "A5": P[3]}
TINT = {P[0]: "#e3eefb", P[1]: "#fde9e0", P[2]: "#dcf4ea", P[3]: "#fdf0d2", P[6]: "#e8e5fa", P[5]: "#ddefdd"}
SECTION_COLOR = {k: P[i] for i, (keys, _, _) in enumerate(B.SVG_CATS) for k in keys}
SECTION_LABEL = {k: en for keys, en, _ in B.SVG_CATS for k in keys}
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#2a78d6", "#1c5cab", "#104281", "#0d366b"]


def load():
    recs = json.load(open(os.path.join(B.DATA, "papers.json")))
    lb = json.load(open(os.path.join(B.DATA, "leaderboard.json")))
    hand = json.load(open(os.path.join(B.DATA, "hand_labelled.json")))
    return recs, lb, hand


def fig_card(w, h):
    """A figure with a white rounded card, so it reads on light and dark pages."""
    fig = plt.figure(figsize=(w, h))
    fig.patch.set_alpha(0)
    fig.patches.append(FancyBboxPatch((0.01, 0.01), w - 0.02, h - 0.02, boxstyle="round,pad=0,rounding_size=0.14",
                                      transform=fig.dpi_scale_trans, facecolor="#ffffff",
                                      edgecolor=(0.04, 0.04, 0.04, 0.12), linewidth=0.8, zorder=-10))
    fig._wh = (w, h)
    return fig


def ax_in(fig, l, b, w, h, **kw):
    W, H = fig._wh
    return fig.add_axes([l / W, b / H, w / W, h / H], **kw)


def text_in(fig, x, y_top, s, **kw):
    """Figure text placed in inches from the left / from the top."""
    W, H = fig._wh
    kw.setdefault("va", "top")
    kw.setdefault("color", INK)
    return fig.text(x / W, 1 - y_top / H, s, **kw)


def heading(fig, title, sub=None, x=0.32):
    text_in(fig, x, 0.24, title, fontsize=14, fontweight="semibold")
    if sub:
        text_in(fig, x, 0.52, sub, fontsize=9, color=INK2)


def footer(fig, s, x=0.32):
    W, H = fig._wh
    fig.text(x / W, 0.14 / H, s, fontsize=7.5, color=MUTED, va="bottom")


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, f"{name}.svg"), metadata={"Date": None, "Creator": None})
    fig.savefig(os.path.join(OUT, f"{name}.png"), dpi=200)
    plt.close(fig)
    print("wrote", f"assets/{name}.svg", f"assets/{name}.png")


def data_date(recs):
    ds = [r["date"] for r in recs if re.match(r"\d{4}-\d{2}-\d{2}$", r.get("date") or "")]
    return max(ds)


def hand_names(recs, hand):
    """record id -> short system name from data/hand_labelled.json."""
    by_url = {h["url"].rstrip("/"): h["name"] for h in hand}
    out = {}
    for r in recs:
        if r.get("tag_source") != "hand":
            continue
        u = (r.get("links", {}).get("paper") or "").rstrip("/")
        out[r["id"]] = by_url.get(u) or B.short_name(r["title"])
    return out


def glyph(s):
    """Inter draws the empty-set sign like the letter o-slash; use DejaVu for it."""
    return {"fontfamily": "DejaVu Sans"} if "∅" in s else {}


def nice_step(v, n=4):
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000):
        if v / s <= n:
            return s
    return 10000


def grid_y(ax, top, step):
    ax.set_ylim(0, top)
    ax.set_yticks(np.arange(0, top + 0.1, step))
    ax.yaxis.grid(True, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)


# ---------------------------------------------------------------- 1 banner
def fig_banner(recs, today):
    sec = Counter(r["section"] for r in recs)
    n_papers = sum(1 for r in recs if r["type"] == "paper")
    n_weights = len(weights_list(recs))
    fig = fig_card(9, 2.3)
    text_in(fig, 0.42, 0.50, "Awesome Robot-Use Agents", fontsize=25, fontweight="semibold")
    text_in(fig, 0.44, 1.06, "Papers, code and benchmarks on foundation-model agents\nthat operate robots through tools, programs and feedback.",
            fontsize=10.5, color=INK2, linespacing=1.45)
    stats = f"{n_papers} papers  ·  {sec['tools']} projects  ·  {sec['benchmarks']} benchmarks  ·  {n_weights} open checkpoints  ·  {today}"
    text_in(fig, 0.44, 1.78, stats, fontsize=8.5, color=MUTED)
    # loop: agent -> interface -> robot, returns back to the agent
    ax = ax_in(fig, 5.55, 0.2, 3.25, 1.9)
    ax.set_xlim(0, 3.25)
    ax.set_ylim(0, 1.9)
    ax.axis("off")
    boxes = [("Agent", "model + harness", P[0]), ("Interface", "tools, code, skills", P[6]), ("Robot", "sensors, actuators", P[1])]
    bw, bh, gap, y0 = 0.9, 0.62, 0.275, 0.98
    xs = []
    for i, (name, sub, c) in enumerate(boxes):
        x = i * (bw + gap)
        xs.append(x)
        ax.add_patch(FancyBboxPatch((x, y0), bw, bh, boxstyle="round,pad=0,rounding_size=0.08",
                                    facecolor=TINT[c], edgecolor=c, linewidth=1.4))
        ax.text(x + bw / 2, y0 + bh * 0.62, name, ha="center", va="center", fontsize=9.5, fontweight="semibold", color=INK)
        ax.text(x + bw / 2, y0 + bh * 0.28, sub, ha="center", va="center", fontsize=7, color=INK2)
    for i in range(2):
        ax.add_patch(FancyArrowPatch((xs[i] + bw + 0.03, y0 + bh / 2), (xs[i + 1] - 0.03, y0 + bh / 2),
                                     arrowstyle="-|>,head_length=4,head_width=2.6", color=INK2, linewidth=1.2))
    ax.add_patch(FancyArrowPatch((xs[2] + bw / 2, y0 - 0.04), (xs[0] + bw / 2, y0 - 0.04),
                                 connectionstyle="arc3,rad=-0.32", arrowstyle="-|>,head_length=4,head_width=2.6",
                                 color=INK2, linewidth=1.2))
    ax.text(xs[1] + bw / 2, 0.36, "tool returns, observations", ha="center", va="center", fontsize=7.5, color=INK2,
            bbox=dict(boxstyle="round,pad=0.18", facecolor="#ffffff", edgecolor="none"))
    save(fig, "banner")


# ---------------------------------------------------------------- 2 loop (definition)
def fig_loop():
    fig = fig_card(9, 3.25)
    heading(fig, "One step of a robot-use agent", "A model M inside a harness H acts through an interface I and reads what the world W returns.")
    ax = ax_in(fig, 0.3, 0.2, 8.4, 2.3)
    ax.set_xlim(0, 8.4)
    ax.set_ylim(0, 2.3)
    ax.axis("off")

    def box(x, y, w, h, c, fill, lw=1.4):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.09", facecolor=fill, edgecolor=c, linewidth=lw))

    def arrow(a, b, rad=0.0, c=INK2):
        ax.add_patch(FancyArrowPatch(a, b, connectionstyle=f"arc3,rad={rad}", arrowstyle="-|>,head_length=4.5,head_width=2.8",
                                     color=c, linewidth=1.3, shrinkA=0, shrinkB=0))
    # harness with model inside
    box(0.15, 0.62, 2.35, 1.2, P[0], "#ffffff")
    ax.text(0.3, 1.66, "Harness H", fontsize=9.5, fontweight="semibold", va="center")
    ax.text(0.3, 1.44, "prompts, memory, tools, checks", fontsize=7.5, color=INK2, va="center")
    box(0.35, 0.78, 1.95, 0.48, P[0], TINT[P[0]], lw=1.1)
    ax.text(1.325, 1.02, "Model M  (foundation model)", fontsize=8.5, ha="center", va="center")
    # interface
    box(3.35, 0.82, 1.7, 0.8, P[6], TINT[P[6]])
    ax.text(4.2, 1.34, "Interface I", fontsize=9.5, fontweight="semibold", ha="center", va="center")
    ax.text(4.2, 1.06, "tool calls, programs, skills", fontsize=7.5, color=INK2, ha="center", va="center")
    # world
    box(5.9, 0.82, 2.3, 0.8, P[1], TINT[P[1]])
    ax.text(7.05, 1.34, "World W", fontsize=9.5, fontweight="semibold", ha="center", va="center")
    ax.text(7.05, 1.06, "robot, sensors, scene", fontsize=7.5, color=INK2, ha="center", va="center")
    arrow((2.52, 1.22), (3.33, 1.22))
    ax.text(2.92, 1.36, "P1", fontsize=8, fontweight="semibold", ha="center", color=INK)
    ax.text(2.92, 1.06, "a program\nor tool call", fontsize=6.8, ha="center", va="top", color=INK2, linespacing=1.2)
    arrow((5.07, 1.22), (5.88, 1.22))
    ax.text(5.475, 1.36, "runs", fontsize=7.2, ha="center", color=INK2)
    # return path
    arrow((7.05, 0.8), (1.32, 0.6), rad=-0.12)
    ax.text(4.2, 0.18, "P2  tool returns and new observations come back before the next decision"
            "\nP3  the agent decides what to look at: moves cameras, calls perception tools",
            fontsize=7.6, ha="center", va="center", color=INK2, linespacing=1.5)
    # improvement loop on the harness
    arrow((2.1, 1.85), (0.6, 1.85), rad=0.28, c=P[3])
    ax.text(2.4, 2.02, "P4  skills, code libraries, memory and the harness itself can improve with experience",
            fontsize=7.6, va="center", color=INK2)
    save(fig, "rua_loop")


# ---------------------------------------------------------------- 3 timeline
def fig_timeline(recs, hand, today):
    papers = [r for r in recs if r["type"] == "paper" and re.match(r"\d{4}-\d{2}", r.get("date") or "")]
    cat_of = {k: i for i, (keys, _, _) in enumerate(B.SVG_CATS) for k in keys}
    papers = [r for r in papers if r["section"] in cat_of]
    last = data_date(recs)
    years = sorted({int(r["date"][:4]) for r in papers if r["date"] < "2025"})
    years = list(range(years[0], 2025)) if years else []
    months = []
    y, m = 2025, 1
    while f"{y:04d}-{m:02d}" <= last[:7]:
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    nc = len(B.SVG_CATS)
    Y = np.zeros((nc, len(years)))
    M = np.zeros((nc, len(months)))
    for r in papers:
        c = cat_of[r["section"]]
        if r["date"] < "2025":
            Y[c, years.index(int(r["date"][:4]))] += 1
        else:
            M[c, months.index(r["date"][:7])] += 1
    names = hand_names(recs, hand)
    # pins: earliest hand-checked core system per year (before 2025) or per quarter (2025 on)
    pins = {}
    for r in sorted([r for r in papers if r["id"] in names], key=lambda r: r["date"]):
        d = r["date"]
        key = d[:4] if d < "2025" else f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}"
        pins.setdefault(key, (d, names[r["id"]]))

    FH = 5.3
    fig = fig_card(9, FH)
    n_total = len(papers)
    heading(fig, "Robot-use agent papers over time",
            f"{n_total} papers by first arXiv version, stacked by README section. Data to {last}.")
    # legend, two rows
    lx, ly = 0.32, 0.86
    for i, (_, en, _) in enumerate(B.SVG_CATS):
        col, row = i % 4, i // 4
        x = lx + col * 2.12
        yy = ly + row * 0.22
        fig.patches.append(FancyBboxPatch(((x) / 9, 1 - (yy + 0.09) / FH), 0.11 / 9, 0.11 / FH, boxstyle="round,pad=0,rounding_size=0.004",
                                          transform=fig.transFigure, facecolor=P[i], edgecolor="none"))
        text_in(fig, x + 0.17, yy - 0.015, en, fontsize=8.3, color=INK2)
    # left panel: per year
    axL = ax_in(fig, 0.62, 0.74, 1.55, FH - 2.37)
    xL = np.arange(len(years))
    bottom = np.zeros(len(years))
    for c in range(nc):
        axL.bar(xL, Y[c], bottom=bottom, width=0.72, color=P[c], edgecolor="#ffffff", linewidth=0.8)
        bottom += Y[c]
    st = nice_step(bottom.max() * 1.25 if len(bottom) else 10)
    top = int(np.ceil(bottom.max() * 1.2 / st)) * st
    grid_y(axL, top, st)
    axL.set_xticks(xL, [f"'{str(y)[2:]}" for y in years])
    axL.set_xlim(-0.6, len(years) - 0.4)
    axL.set_title("before 2025, per year", fontsize=8.3, color=INK2, loc="left", pad=6)
    for key, (d, name) in pins.items():
        if "Q" in key:
            continue
        j = years.index(int(key))
        yv = bottom[j]
        axL.annotate(name, (j, yv + top * 0.02), (j, yv + top * 0.22), ha="center", fontsize=7.2, color=INK,
                     arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.7))
    # right panel: per month, smooth stacked area
    axR = ax_in(fig, 2.62, 0.74, 6.1, FH - 2.37)
    x = np.arange(len(months))
    xf = np.linspace(0, len(months) - 1, 600)
    # interpolate each stacked boundary (monotone cubic, so no curve rises above its own data points),
    # then keep boundaries ordered
    bounds = [np.zeros_like(xf)]
    for c in range(nc):
        bnd = np.clip(PchipInterpolator(x, M[: c + 1].sum(0))(xf), 0, None)
        bounds.append(np.maximum(bnd, bounds[-1]))
    for c in range(nc):
        axR.fill_between(xf, bounds[c], bounds[c + 1], color=P[c], linewidth=0)
        axR.plot(xf, bounds[c + 1], color="#ffffff", linewidth=0.7)
    cum = bounds[-1]
    tot = M.sum(0)
    st = nice_step(tot.max())
    top = int(np.ceil(tot.max() * 1.15 / st)) * st
    grid_y(axR, top, st)
    axR.set_xlim(0, len(months) - 1)
    ticks = [i for i, mm in enumerate(months) if mm[5:7] in ("01", "04", "07", "10")]
    axR.set_xticks(ticks, [("Jan\n" + months[i][:4]) if months[i][5:7] == "01" else
                           {"04": "Apr", "07": "Jul", "10": "Oct"}[months[i][5:7]] for i in ticks])
    axR.set_title("from 2025, per month", fontsize=8.3, color=INK2, loc="left", pad=6)
    imax = int(tot.argmax())
    axR.annotate(f"{int(tot[imax])} in {months[imax]}", (imax, tot[imax]), (imax - 3.2, tot[imax] + top * 0.04),
                 ha="right", va="center", fontsize=7.4, color=INK2, arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.7))
    qpins = sorted((k, v) for k, v in pins.items() if "Q" in k)
    lifts = [0.30, 0.48, 0.30, 0.48, 0.66, 0.84]
    for n, (key, (d, name)) in enumerate(qpins):
        j = months.index(d[:7]) + (int(d[8:10]) - 1) / 31
        yv = float(np.interp(j, xf, cum))
        ty = min(yv + top * lifts[n % len(lifts)], top * 0.95)
        axR.annotate(f"{name}\n{d[:7]}", (j, yv + top * 0.01), (j, ty), ha="center", va="bottom", fontsize=7, color=INK,
                     linespacing=1.15, arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.7))
        axR.plot([j], [yv], "o", ms=3.2, color=INK, zorder=5)
    partial = f" {months[-1]} is partial ({int(tot[-1])} papers up to {last})." if last[8:10] < "28" else ""
    footer(fig, "Pins: earliest hand-checked core system in each year (before 2025) or quarter." + partial)
    save(fig, "timeline")


# ---------------------------------------------------------------- 4 taxonomy map
AXES = [
    ("A1", "Action interface", "what is one decision?", [("T", "tool call"), ("C", "code / program"), ("N", "native stack"), ("S", "learned skill (VLA)")]),
    ("A2", "Perception & grounding", "how do pixels become quantities?", [("I", "returned images"), ("P", "perception tools"), ("G", "metric geometry"), ("Tc", "touch")]),
    ("A3", "Control hierarchy", "who moves the robot now?", [("S2", "agent only"), ("S2→S1", "agent calls a skill"), ("S1→S2", "agent on demand"), ("S2▷S1", "agent reviews the policy")]),
    ("A4", "Memory & context", "what persists?", [("H", "episode history"), ("D", "demonstrations"), ("E", "experience"), ("L", "skill / code library")]),
    ("A5", "Improvement locus", "what changes with experience?", [("∅", "nothing"), ("Ctx", "context / store"), ("Har", "harness"), ("W", "weights"), ("Co", "co-evolution")]),
]


def tagged_papers(recs):
    return [r for r in recs if r["type"] in ("paper", "report") and r.get("tags")]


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


def bez(ax, p0, p1, c, lw):
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    mx = (p0[0] + p1[0]) / 2
    path = Path([p0, (mx, p0[1]), (mx, p1[1]), p1], [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
    ax.add_patch(PathPatch(path, facecolor="none", edgecolor=c, linewidth=lw, capstyle="round"))


def fig_taxonomy(recs):
    t, cnt = label_counts(recs)
    src = Counter(r.get("tag_source") for r in t)
    rows = sum(len(a[3]) for a in AXES)
    rh, gh = 0.235, 0.2
    body = rows * rh + (len(AXES) - 1) * gh
    H = body + 1.45
    fig = fig_card(9, H)
    heading(fig, "Five-axis taxonomy, with paper counts",
            f"{len(t)} tagged papers: {src['hand']} hand-checked, {src['manual']} judged by hand from the abstract, {src['auto']} keyword-tagged.")
    ax = ax_in(fig, 0, 0.42, 9, body + 0.2)
    ax.set_xlim(0, 9)
    ax.set_ylim(-0.1, body + 0.1)
    ax.axis("off")
    vmax = max(max(c.values()) for c in cnt.values())
    ytop = body
    root_y = body / 2
    ax.add_patch(FancyBboxPatch((0.32, root_y - 0.3), 1.5, 0.6, boxstyle="round,pad=0,rounding_size=0.1", facecolor=INK, edgecolor="none"))
    ax.text(1.07, root_y + 0.08, "Robot-use", color="#ffffff", ha="center", va="center", fontsize=10, fontweight="semibold")
    ax.text(1.07, root_y - 0.13, "agent", color="#ffffff", ha="center", va="center", fontsize=10, fontweight="semibold")
    y = ytop
    for a, name, q, labels in AXES:
        c = AXIS_COLOR[a]
        n = len(labels)
        ys = [y - rh / 2 - i * rh for i in range(n)]
        ay = (ys[0] + ys[-1]) / 2
        bez(ax, (1.82, root_y), (2.2, ay), c, 2.2)
        ax.add_patch(FancyBboxPatch((2.2, ay - 0.27), 2.05, 0.54, boxstyle="round,pad=0,rounding_size=0.08", facecolor=TINT[c], edgecolor=c, linewidth=1.3))
        ax.text(2.33, ay + 0.09, f"{a}  {name}", fontsize=9, fontweight="semibold", va="center", color=INK)
        ax.text(2.33, ay - 0.13, q, fontsize=7.4, va="center", color=INK2)
        for (lab, desc), yy in zip(labels, ys):
            bez(ax, (4.25, ay), (4.55, yy), c, 1.0)
            ax.add_patch(Circle((4.6, yy), 0.045, facecolor=c, edgecolor="none"))
            ax.text(4.72, yy, lab, fontsize=8.6, fontweight="semibold", va="center", color=INK, **glyph(lab))
            ax.text(5.32, yy, desc, fontsize=8.2, va="center", color=INK2)
            v = cnt[a].get(lab, 0)
            w = 1.75 * v / vmax
            ax.add_patch(FancyBboxPatch((6.75, yy - 0.065), max(w, 0.02), 0.13, boxstyle="round,pad=0,rounding_size=0.03", facecolor=c, edgecolor="none"))
            ax.text(6.75 + max(w, 0.02) + 0.07, yy, str(v), fontsize=8, va="center", color=INK)
        y -= n * rh + gh
    footer(fig, "One A3 and one A5 label per paper; a paper can carry several A1, A2 and A4 labels. Labels n/a and ? are not drawn.")
    save(fig, "taxonomy_map")


# ---------------------------------------------------------------- 5 A3 x A5 heat map
def fig_heatmap(recs):
    t = tagged_papers(recs)
    src = Counter(r.get("tag_source") for r in t)
    rows = [a for a in B.A5_ORDER if any(B.a5k(r) == a for r in t)]
    cols = B.A3_ORDER
    Mx = np.array([[sum(1 for r in t if B.a5k(r) == a5 and B.a3k(r) == a3) for a3 in cols] for a5 in rows])
    rname = {"∅": "nothing", "Ctx": "context / store", "Har": "harness", "W": "weights", "Co": "co-evolution",
             "?": "not determinable", "n/a": "does not apply"}
    cname = {"S2": "agent only", "S2→S1": "agent calls\na skill", "S1→S2": "agent on\ndemand", "S2▷S1": "agent reviews\nthe policy", "n/a": "does not\napply"}
    H = 1.15 + 0.5 * len(rows) + 2.3
    fig = fig_card(9, H)
    heading(fig, "Who moves the robot (A3) vs. what improves (A5)",
            f"Paper counts over {len(t)} tagged papers ({src['hand']} hand-checked, {src['manual']} judged by hand, {src['auto']} keyword-tagged).")
    cw, chh = 0.95, 0.5
    gw = cw * len(cols)
    gh_ = chh * len(rows)
    left, bottom = 2.25, 0.62
    ax = ax_in(fig, left, bottom, gw, gh_)
    cmap = LinearSegmentedColormap.from_list("b", BLUE_RAMP)
    norm = PowerNorm(0.5, vmin=0, vmax=Mx.max())
    for i, a5 in enumerate(rows):
        for j, a3 in enumerate(cols):
            v = Mx[i, j]
            fc = "#f4f3ef" if v == 0 else cmap(norm(v))
            ax.add_patch(FancyBboxPatch((j + 0.04, len(rows) - 1 - i + 0.06), 0.92, 0.88, boxstyle="round,pad=0,rounding_size=0.06",
                                        facecolor=fc, edgecolor="none"))
            dark = v > 0 and norm(v) > 0.45
            ax.text(j + 0.5, len(rows) - 1 - i + 0.5, str(v), ha="center", va="center", fontsize=9.5,
                    color="#ffffff" if dark else (MUTED if v == 0 else INK), fontweight="semibold" if v else "normal")
    ax.set_xlim(0, len(cols))
    ax.set_ylim(0, len(rows))
    ax.axis("off")
    for i, a5 in enumerate(rows):
        yy = len(rows) - 1 - i + 0.5
        ax.text(-0.12, yy + 0.12, a5, ha="right", va="center", fontsize=9, fontweight="semibold", color=INK, **glyph(a5))
        ax.text(-0.12, yy - 0.16, rname[a5], ha="right", va="center", fontsize=7.4, color=INK2)
    # column totals (top) and row totals (right) as thin bars
    axT = ax_in(fig, left, bottom + gh_ + 0.78, gw, 0.62)
    ct = Mx.sum(0)
    axT.bar(np.arange(len(cols)) + 0.5, ct, width=0.5, color=AXIS_COLOR["A3"], edgecolor="none")
    axT.set_xlim(0, len(cols))
    axT.set_ylim(0, ct.max() * 1.35)
    axT.axis("off")
    for j, v in enumerate(ct):
        axT.text(j + 0.5, v + ct.max() * 0.05, str(v), ha="center", va="bottom", fontsize=7.6, color=INK2)
    for j, a3 in enumerate(cols):
        fig.text((left + (j + 0.5) * cw) / 9, (bottom + gh_ + 0.56) / H, a3, ha="center", va="center", fontsize=9, fontweight="semibold")
        fig.text((left + (j + 0.5) * cw) / 9, (bottom + gh_ + 0.08) / H, cname[a3].replace("\n", " ") if len(cname[a3]) < 12 else cname[a3],
                 ha="center", va="bottom", fontsize=7, color=INK2, linespacing=1.1)
    axR = ax_in(fig, left + gw + 0.12, bottom, 1.3, gh_)
    rt = Mx.sum(1)
    axR.barh(len(rows) - 1 - np.arange(len(rows)) + 0.5, rt, height=0.45, color=AXIS_COLOR["A5"], edgecolor="none")
    axR.set_ylim(0, len(rows))
    axR.set_xlim(0, rt.max() * 1.3)
    axR.axis("off")
    for i, v in enumerate(rt):
        axR.text(v + rt.max() * 0.04, len(rows) - 1 - i + 0.5, str(v), va="center", fontsize=7.6, color=INK2)
    # axis names with their axis colour chips
    ytop_lab = bottom + gh_ + 1.58
    fig.patches.append(Rectangle((left / 9, (ytop_lab - 0.05) / H), 0.1 / 9, 0.1 / H, transform=fig.transFigure, facecolor=AXIS_COLOR["A3"]))
    fig.text((left + 0.16) / 9, ytop_lab / H, "A3 control hierarchy  (columns; bars = column totals)", va="center", fontsize=8.3, color=INK2)
    fig.patches.append(Rectangle(((left + gw + 0.12) / 9, (bottom + gh_ + 0.35) / H), 0.1 / 9, 0.1 / H, transform=fig.transFigure, facecolor=AXIS_COLOR["A5"]))
    fig.text((left + gw + 0.28) / 9, (bottom + gh_ + 0.4) / H, "A5 improvement\nlocus (rows,\nbars = totals)", va="center", fontsize=7.6, color=INK2, linespacing=1.15)
    footer(fig, "Hand-checked, hand-judged and keyword tags are pooled; keyword tags are a first guess. Same counts as the table below it.")
    save(fig, "a3_a5_heatmap")


# ---------------------------------------------------------------- 6 benchmarks
TOPIC_NAME = {"training": "training", "selfimprove": "self-improvement", "mobile": "mobile, legged, aerial", "safety": "safety",
              "multirobot": "multi-robot", "perspective": "perspective", "dataset": "dataset"}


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
    topics = [t for t, _ in Counter(t for r in bs for t in r.get("topics", []) if t != "benchmark").most_common()]
    rows = ["all"] + topics
    cnt = defaultdict(Counter)
    for r in bs:
        p = period(r.get("date"))
        cnt["all"][p] += 1
        for t in r.get("topics", []):
            if t != "benchmark":
                cnt[t][p] += 1
    rh = 0.46
    H = 1.6 + rh * len(rows) + 0.5
    fig = fig_card(9, H)
    heading(fig, "Benchmarks by date and by what else they are tagged with",
            f"{len(bs)} entries in the Benchmarks section. Circle area = number of benchmarks.")
    left, cw = 2.35, 0.66
    ax = ax_in(fig, left, 0.5, cw * len(cols) + 1.0, rh * len(rows))
    ax.set_xlim(0, len(cols) + 1.0 / cw)
    ax.set_ylim(0, len(rows))
    ax.axis("off")
    vmax = max(cnt["all"].values())
    green = P[5]
    for i, row in enumerate(rows):
        yy = len(rows) - 1 - i + 0.5
        for j, c in enumerate(cols):
            v = cnt[row][c]
            if not v:
                ax.plot([j + 0.5], [yy], "o", ms=1.6, color=BASE)
                continue
            d = 0.42 * np.sqrt(v / vmax)  # diameter in column units, area-true
            rad_in = max(d * cw / 2, 0.045)
            ax.add_patch(Ellipse((j + 0.5, yy), 2 * rad_in / cw, 2 * rad_in / rh, facecolor=green if i == 0 else TINT[green],
                                 edgecolor=green, linewidth=1.0))
            inside = rad_in > 0.11
            ax.text(j + 0.5 if inside else j + 0.5 + rad_in / cw + 0.06, yy, str(v), ha="center" if inside else "left", va="center",
                    fontsize=7.8, color=("#ffffff" if i == 0 else INK) if inside else INK2, fontweight="semibold" if inside else "normal")
        tot = sum(cnt[row].values())
        ax.text(len(cols) + 0.35, yy, str(tot), va="center", fontsize=8.5, color=INK, fontweight="semibold")
        lab = "All benchmarks" if row == "all" else "also " + TOPIC_NAME.get(row, row)
        fig.text((left - 0.15) / 9, (0.5 + yy * rh) / H, lab, ha="right", va="center", fontsize=8.6,
                 color=INK if row == "all" else INK2, fontweight="semibold" if row == "all" else "normal")
    for j, c in enumerate(cols):
        fig.text((left + (j + 0.5) * cw) / 9, (0.5 + rh * len(rows) + 0.2) / H, c.replace("2026 ", "2026\n") if c.startswith("2026") else c,
                 ha="center", va="bottom", fontsize=8.2, color=INK2, linespacing=1.15)
    fig.text((left + (len(cols) + 0.35) * cw) / 9, (0.5 + rh * len(rows) + 0.2) / H, "total", ha="left", va="bottom", fontsize=8.2, color=INK2)
    footer(fig, "Rows use the topic tags in data/papers.json; one benchmark can appear in several rows. Dates are first arXiv versions.")
    save(fig, "benchmarks")


# ---------------------------------------------------------------- 7 leaderboard
def num_pair(s):
    v = [float(x) for x in re.findall(r"\d*\.\d+|\d+", s)]
    return v[0], (v[1] if len(v) > 1 else None)


def fig_leaderboard(lb):
    bench = next(b for b in lb["benchmarks"] if b["name"].startswith("RoboDojo (official"))
    es = bench["entries"]
    n = len(es)
    H = 1.55 + 0.27 * n + 0.55
    fig = fig_card(9, H)
    heading(fig, "RoboDojo official leaderboard: agent entries",
            f"{es[0]['subset']}. In the board's order. Accessed {lb.get('accessed')}; {bench.get('note', '').split(';')[0].lower()}.")
    levels = Counter(e.get("info_level", "n/d") for e in es)
    lvl_col = {"I0": P[0], "I1": P[2], "I2": P[1], "I3": P[7]}
    one = len(levels) == 1
    ax = ax_in(fig, 2.75, 0.62, 5.4, 0.27 * n)
    for i, e in enumerate(es):
        sc, sr = num_pair(e["score"])
        yy = n - 1 - i
        lv = e.get("info_level", "n/d")
        c = P[6] if one else lvl_col.get(lv.lstrip("≤")[:2], MUTED)
        ax.plot([0, sc], [yy, yy], color=TINT.get(c, GRID), linewidth=2.2, solid_capstyle="round", zorder=1)
        if sr is not None:
            ax.plot([sr], [yy], "o", ms=6.5, markerfacecolor="#ffffff", markeredgecolor=c, markeredgewidth=1.5, zorder=3)
        ax.plot([sc], [yy], "o", ms=7, color=c, markeredgecolor="#ffffff", markeredgewidth=1.2, zorder=4)
        ax.text(max(sc, sr or 0) + 2.2, yy, f"{e['score'].split('/')[0].strip()}", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(n), [e["system"] for e in es][::-1], fontsize=8.3)
    ax.tick_params(axis="y", labelcolor=INK)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.7, n - 0.3)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.xaxis.grid(True, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    # legend
    W = 9
    lx = 2.75
    ly = 0.98
    fig.lines.append(plt.Line2D([lx / W], [1 - ly / H], marker="o", ms=7, color=P[6] if one else INK2, transform=fig.transFigure))
    text_in(fig, lx + 0.12, ly - 0.07, "avg. score (number shown)", fontsize=8.2, color=INK2)
    fig.lines.append(plt.Line2D([(lx + 2.15) / W], [1 - ly / H], marker="o", ms=6.5, markerfacecolor="#ffffff",
                                markeredgecolor=P[6] if one else INK2, markeredgewidth=1.5, transform=fig.transFigure))
    text_in(fig, lx + 2.27, ly - 0.07, "avg. success rate (%)", fontsize=8.2, color=INK2)
    if one:
        lv = next(iter(levels))
        text_in(fig, lx + 4.1, ly - 0.07, f"info level: {lv} for all {n}", fontsize=8.2, color=INK2)
    footer(fig, f"Source: {es[0]['source_url']} ({es[0]['source_label']}). The board does not state information levels; "
                "do not compare with paper-reported numbers.")
    save(fig, "leaderboard_robodojo")


# ---------------------------------------------------------------- 8 repos by stars
def stars_num(r):
    g = (r.get("github") or [{}])[0]
    if g.get("stars") is not None:
        return float(g["stars"])
    t = str(g.get("stars_text") or "0").lower().replace(",", "")
    try:
        return float(t[:-1]) * 1000 if t.endswith("k") else float(t)
    except ValueError:
        return 0.0


def fig_repos(recs, k=15):
    tools = [r for r in recs if r["section"] == "tools" and r.get("github")]
    top = sorted(tools, key=stars_num, reverse=True)[:k]
    fetched = max((r["github"][0].get("fetched") or "") for r in tools)
    kinds = [("project", "harness / framework", P[0]), ("tool", "tool / utility", P[1]), ("environment", "environment / sandbox", P[2])]
    kc = {a: c for a, _, c in kinds}
    H = 1.45 + 0.27 * len(top) + 0.5
    fig = fig_card(9, H)
    heading(fig, f"Most-starred open-source projects in the list (top {len(top)})",
            f"GitHub stars as fetched on {fetched}, from the Harnesses & tools section ({len(tools)} repositories).")
    lx = 0.32
    for _, lab, c in kinds:
        fig.patches.append(FancyBboxPatch((lx / 9, 1 - 0.95 / H), 0.11 / 9, 0.11 / H, boxstyle="round,pad=0,rounding_size=0.004",
                                          transform=fig.transFigure, facecolor=c, edgecolor="none"))
        text_in(fig, lx + 0.17, 0.82, lab, fontsize=8.3, color=INK2)
        lx += 0.17 + len(lab) * 0.068 + 0.35
    ax = ax_in(fig, 2.75, 0.6, 5.6, 0.27 * len(top))
    n = len(top)
    vals = [stars_num(r) for r in top]
    for i, r in enumerate(top):
        yy = n - 1 - i
        ax.barh(yy, vals[i], height=0.56, color=kc.get(r["type"], MUTED), edgecolor="none")
        g = r["github"][0]
        s = f"{int(g['stars']):,}" if g.get("stars") is not None else str(g.get("stars_text"))
        ax.text(vals[i] + max(vals) * 0.012, yy, s, va="center", fontsize=8, color=INK)
    ax.set_yticks(range(n), [f"{r['title']}" for r in top][::-1], fontsize=8.3)
    ax.tick_params(axis="y", labelcolor=INK)
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_xlim(0, max(vals) * 1.12)
    st = nice_step(max(vals))
    ax.set_xticks(np.arange(0, max(vals) * 1.12, st))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:g}k" if v else "0"))
    ax.xaxis.grid(True, color=GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    footer(fig, "Stars change daily; the README table has live badges. Source: data/papers.json (github.stars).")
    save(fig, "top_repos")


# ---------------------------------------------------------------- 9 open weights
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


def fig_weights(recs):
    ws = weights_list(recs)
    groups = []  # (section label, colour) in timeline order, then the tools section
    for i, (keys, en, _) in enumerate(B.SVG_CATS):
        groups.append((keys, en, P[i]))
    groups.append((("tools",), "Harnesses & tools", MUTED))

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
    rows_max = max((len(v) + ncol - 1) // ncol for v in per.values())
    sq, gap = 0.2, 0.05
    used = sorted({g for v in per.values() for g in v})
    H = 1.55 + rows_max * (sq + gap) + 0.95
    fig = fig_card(9, H)
    heading(fig, "Open checkpoints linked from the list, by year",
            f"{len(ws)} unique Hugging Face links. One square = one checkpoint or collection, coloured by the section of the work that released it.")
    colw = ncol * (sq + gap) + 0.55
    x0 = (9 - colw * len(cols) + 0.55) / 2
    base = 0.95
    for j, c in enumerate(cols):
        xs = x0 + j * colw
        for k, g in enumerate(per[c]):
            rr, cc = divmod(k, ncol)
            in_row = min(ncol, len(per[c]) - rr * ncol)
            off = (ncol - in_row) * (sq + gap) / 2
            fig.patches.append(FancyBboxPatch(((xs + off + cc * (sq + gap)) / 9, (base + rr * (sq + gap)) / H), sq / 9, sq / H,
                                              boxstyle="round,pad=0,rounding_size=0.006", transform=fig.transFigure,
                                              facecolor=groups[g][2], edgecolor="none"))
        cx = xs + (ncol * (sq + gap) - gap) / 2
        fig.text(cx / 9, (base - 0.12) / H, c, ha="center", va="top", fontsize=9, color=INK, fontweight="semibold")
        nrow = (len(per[c]) + ncol - 1) // ncol
        fig.text(cx / 9, (base + nrow * (sq + gap) + 0.05) / H, str(len(per[c])), ha="center", va="bottom", fontsize=8.5, color=INK2)
    # legend: only groups that occur, with counts
    gc = Counter(g for v in per.values() for g in v)
    lx, ly = 0.32, 0.86
    for n_, g in enumerate(used):
        lab = f"{groups[g][1]} ({gc[g]})"
        w = 0.17 + len(lab) * 0.062 + 0.3
        if lx + w > 8.8:
            lx, ly = 0.32, ly + 0.22
        fig.patches.append(FancyBboxPatch((lx / 9, 1 - (ly + 0.09) / H), 0.11 / 9, 0.11 / H, boxstyle="round,pad=0,rounding_size=0.004",
                                          transform=fig.transFigure, facecolor=groups[g][2], edgecolor="none"))
        text_in(fig, lx + 0.17, ly - 0.015, lab, fontsize=8.2, color=INK2)
        lx += w
    footer(fig, "Year = first arXiv version of the releasing paper; n.d. = released with an undated project. Source: data/papers.json (links.weights).")
    save(fig, "open_weights")


def main():
    recs, lb, hand = load()
    today = B.TODAY
    fig_banner(recs, today)
    fig_loop()
    fig_timeline(recs, hand, today)
    fig_taxonomy(recs)
    fig_heatmap(recs)
    fig_benchmarks(recs)
    fig_leaderboard(lb)
    fig_repos(recs)
    fig_weights(recs)


if __name__ == "__main__":
    main()
