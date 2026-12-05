"""Hand-laid-out SVG figures, typeset in TeX Gyre Termes and rendered with headless Chromium.

Each figure is built as an SVG document in design units (UNIT_W wide, y down) with exact coordinates,
wrapped in an HTML page that loads the Termes fonts through CSS @font-face, and rendered by Chromium:

  * PNG: a screenshot of the <svg> at 2x device pixels;
  * SVG: the same drawing with every glyph written as a path (outlines from the same font files,
    placed at the same advances), so GitHub, which shows SVG through <img> without web fonts, draws
    it identically. verify() rasterises that SVG in Chromium and compares it with the PNG.

Text widths for layout come from the font files (advance widths; the page turns kerning and
ligatures off so Chromium sets text with exactly these advances).
"""
import colorsys
import html
import os

from fontTools.ttLib import TTFont

UNIT_W = 500.0        # design width in units
PX_W = 900            # CSS pixel width of the rendered figure (README shows it at 900)
SCALE = PX_W / UNIT_W

# ---------------------------------------------------------------- fonts
_FONT_DIRS = ["/usr/share/texmf/fonts/opentype/public", "/usr/share/fonts/opentype",
              "/usr/share/texlive/texmf-dist/fonts/opentype/public"]


def _find(sub, name):
    for d in _FONT_DIRS:
        p = os.path.join(d, sub, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(name)


FONT_FILES = {
    (400, "normal"): _find("tex-gyre", "texgyretermes-regular.otf"),
    (700, "normal"): _find("tex-gyre", "texgyretermes-bold.otf"),
    (400, "italic"): _find("tex-gyre", "texgyretermes-italic.otf"),
    (700, "italic"): _find("tex-gyre", "texgyretermes-bolditalic.otf"),
}
MATH_FILE = _find("tex-gyre-math", "texgyretermes-math.otf")
FAMILY = "Termes, TermesSym"


class _Metrics:
    def __init__(self, path, key):
        f = TTFont(path, lazy=True)
        self.font, self.key = f, key
        self.upm = f["head"].unitsPerEm
        self.cmap = f.getBestCmap()
        self.hmtx = f["hmtx"].metrics
        self._paths = {}

    def outline(self, gname):
        """SVG path data of a glyph in font units (y up)."""
        if gname not in self._paths:
            from fontTools.pens.svgPathPen import SVGPathPen
            gs = self.font.getGlyphSet()
            pen = SVGPathPen(gs, ntos=lambda v: ("%.1f" % v).rstrip("0").rstrip("."))
            gs[gname].draw(pen)
            self._paths[gname] = pen.getCommands()
        return self._paths[gname]

    def adv(self, ch):
        g = self.cmap.get(ord(ch))
        return None if g is None else self.hmtx[g][0] / self.upm


_MET = {k: _Metrics(p, f"{k[0]}{k[1][0]}") for k, p in FONT_FILES.items()}
_MATH = _Metrics(MATH_FILE, "m")


def glyph_runs(s, weight, style):
    """[(metrics, glyph name, advance in em, synthetic bold)] for each character, with the math font as fallback."""
    m = _MET[(700 if weight in (700, "bold") else 400, style)]
    out = []
    for ch in s:
        g = m.cmap.get(ord(ch))
        if g is not None:
            out.append((m, g, m.hmtx[g][0] / m.upm, False))
            continue
        g = _MATH.cmap.get(ord(ch))
        if g is not None:
            out.append((_MATH, g, _MATH.hmtx[g][0] / _MATH.upm, weight in (700, "bold")))
        else:
            out.append((None, None, 0.5, False))
    return out


def tw(s, size, weight=400, style="normal"):
    """Advance width of s in units at font size `size`."""
    m = _MET[(700 if weight in (700, "bold") else 400, style)]
    w = 0.0
    for ch in s:
        a = m.adv(ch)
        if a is None:
            a = _MATH.adv(ch) or 0.5
        w += a
    return w * size


def spans_w(spans, size):
    return sum(tw(s, size * a.get("scale", 1.0), a.get("weight", 400), a.get("style", "normal")) for s, a in spans)


def wrap(s, size, maxw, weight=400, style="normal"):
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


# ---------------------------------------------------------------- colour
INK = "#1A1A1A"
INK2 = "#4D5656"       # secondary text (7.5:1 on white)
GRID = "#D5D8DC"
AXIS = "#333333"


def _rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(x * 255))) for x in rgb)


def lum(h):
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in _rgb(h)]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def deepen(h, target, bgs):
    """Darken h (same hue) until it reaches `target` contrast against every colour in bgs."""
    H, L, S = colorsys.rgb_to_hls(*_rgb(h))
    c = h
    while min(contrast(c, b) for b in bgs) < target and L > 0:
        L -= 0.004
        c = _hex(colorsys.hls_to_rgb(H, L, S))
    return c


def mix(a, b, t):
    return _hex([x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))])


# Base hues (the flat palette of the reference figures). For each: base for lines, dots and ribbons;
# solid for filled shapes that carry white text; ink for coloured text on white and on the tints;
# tint and wash for light fills.
_BASE = {
    "blue": ("#2E86DE", "#D6EAF8", "#EBF5FB"),
    "green": ("#27AE60", "#D5F5E3", "#EAFAF1"),
    "orange": ("#F39C12", "#FDEBD0", "#FEF5E7"),
    "purple": ("#8E44AD", "#E8DAEF", "#F4ECF7"),
    "pink": ("#E84393", "#FADBEA", "#FDEEF5"),
    "teal": ("#16A085", "#D0F0E8", "#E8F8F5"),
    "red": ("#E74C3C", "#FADBD8", "#FDEDEC"),
    "slate": ("#34495E", "#E5E8EB", "#F2F4F5"),
    "brown": ("#A0643A", "#F0E2D6", "#F8F1EA"),
}
HUE = {}
for _k, (_b, _t, _w) in _BASE.items():
    HUE[_k] = {
        "base": _b, "tint": _t, "wash": _w,
        "solid": deepen(_b, 4.5, ["#FFFFFF"]),
        "ink": deepen(_b, 4.6, ["#FFFFFF", _t, _w]),
    }
# white text on the amber base would be 2.2:1; filled orange shapes that carry text use a burnt orange instead
HUE["orange"]["solid"] = "#C0560F"
YEAR_FILL = "#566573"      # past years on time axes (white text 6.4:1)


def C(h, k="base"):
    return HUE[h][k]


# ---------------------------------------------------------------- icons (24-unit grid, stroked)
ICONS = {
    "code": "M8.5 6.5 3 12l5.5 5.5 M15.5 6.5 21 12l-5.5 5.5 M13.5 4 10.5 20",
    "eye": "M1.5 12C5 5.5 19 5.5 22.5 12 19 18.5 5 18.5 1.5 12z M12 9a3 3 0 1 0 .01 0",
    "layers": "M12 2.5 21.5 7.5 12 12.5 2.5 7.5z M2.5 12 12 17l9.5-5 M2.5 16.5 12 21.5l9.5-5",
    "database": "M4.5 5.5c0-1.7 3.4-3 7.5-3s7.5 1.3 7.5 3-3.4 3-7.5 3-7.5-1.3-7.5-3z M4.5 5.5v13c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-13 M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3",
    "cycle": "M20 12a8 8 0 1 1-2.35-5.65 M20 3.5v5h-5",
    "arm": "M3 21.5h12 M5.5 21.5v-3h7v3 M9 18.5v-6.5 M9 12l6.5-5.5 M15.5 6.5l4.5 2.2 M15.5 6.5l3-3.4 M9 10.4a1.6 1.6 0 1 0 .01 0",
    "person": "M12 3a4 4 0 1 0 .01 0 M4 21c0-4.4 3.6-7.5 8-7.5s8 3.1 8 7.5",
    "camera": "M3 8h4l2-3h6l2 3h4v11H3z M12 10a3.4 3.4 0 1 0 .01 0",
    "flag": "M5.5 21.5V3.5 M5.5 4h12l-2.5 4 2.5 4h-12",
    "doc": "M6 2.5h8.5l4 4v15H6z M14.5 2.5v4h4 M9 11h6.5 M9 14.5h6.5 M9 18h4",
    "star": "M12 2.8l2.8 6 6.4.7-4.8 4.3 1.4 6.4L12 17l-5.8 3.2 1.4-6.4-4.8-4.3 6.4-.7z",
    "clock": "M12 3a9 9 0 1 0 .01 0 M12 7v5.2l3.4 2",
    "cube": "M12 2.5l8.5 4.7v9.6L12 21.5l-8.5-4.7V7.2z M3.5 7.2 12 12l8.5-4.8 M12 12v9.5",
    "wrench": "M14.5 6.2a4.6 4.6 0 0 0 5.8 5.8l-8.6 8.6a2.2 2.2 0 0 1-3.1-3.1l8.6-8.6z M14.5 6.2l2.2-2.6a4.6 4.6 0 0 1 3.6 3.6",
    "box": "M3 7.5 12 3l9 4.5v9L12 21l-9-4.5z M3 7.5l9 4.5 9-4.5 M12 12v9",
    "grid": "M3.5 3.5h7v7h-7z M13.5 3.5h7v7h-7z M3.5 13.5h7v7h-7z M13.5 13.5h7v7h-7z",
    "check": "M4.5 12.5l5 5 10-11",
    "axes": "M12 13.5V3 M9.6 5.4 12 3l2.4 2.4 M12 13.5l8.6 4.9 M17.2 19.7l3.4-1.3-.6-3.5 M12 13.5l-8.6 4.9 M6.8 19.7l-3.4-1.3.6-3.5",
}


# ---------------------------------------------------------------- SVG builder
def _f(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def esc(s):
    return html.escape(s, quote=True)


class Fig:
    """An SVG drawing in design units. Elements are appended in paint order."""

    def __init__(self, name, h=100.0, w=UNIT_W):
        self.name, self.W, self.H = name, w, h
        self.els, self.markers = [], {}
        self.texts = []      # (fg, bg, where) for the contrast check

    # primitives -------------------------------------------------------
    def add(self, s):
        self.els.append(s)

    def rect(self, x, y, w, h, fill="none", stroke="none", sw=0.0, rx=0.0, dash=None, opacity=None):
        a = f'<rect x="{_f(x)}" y="{_f(y)}" width="{_f(max(w, 0.0))}" height="{_f(max(h, 0.0))}" rx="{_f(rx)}" fill="{fill}"'
        if stroke != "none" and sw:
            a += f' stroke="{stroke}" stroke-width="{_f(sw)}"'
        if dash:
            a += f' stroke-dasharray="{dash}"'
        if opacity is not None:
            a += f' opacity="{_f(opacity)}"'
        self.add(a + "/>")

    def path(self, d, stroke="none", sw=0.0, fill="none", dash=None, cap=None, join=None, marker=None, opacity=None,
             marker_start=None):
        a = f'<path d="{d}" fill="{fill}"'
        if stroke != "none":
            a += f' stroke="{stroke}" stroke-width="{_f(sw)}"'
        if dash:
            a += f' stroke-dasharray="{dash}"'
        if cap:
            a += f' stroke-linecap="{cap}"'
        if join:
            a += f' stroke-linejoin="{join}"'
        if marker:
            a += f' marker-end="url(#{self.marker(marker)})"'
        if marker_start:
            a += f' marker-start="url(#{self.marker(marker_start)})"'
        if opacity is not None:
            a += f' opacity="{_f(opacity)}"'
        self.add(a + "/>")

    def line(self, x0, y0, x1, y1, stroke, sw=0.8, dash=None, cap=None, marker=None):
        self.path(f"M{_f(x0)},{_f(y0)} L{_f(x1)},{_f(y1)}", stroke, sw, dash=dash, cap=cap, marker=marker)

    def poly(self, pts, stroke, sw=1.0, dash=None, marker=None, r=0.0):
        """Polyline through pts; corners rounded with radius r."""
        if r <= 0 or len(pts) < 3:
            d = "M" + " L".join(f"{_f(x)},{_f(y)}" for x, y in pts)
        else:
            d = f"M{_f(pts[0][0])},{_f(pts[0][1])}"
            for i in range(1, len(pts) - 1):
                (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
                l0 = max(abs(x1 - x0), abs(y1 - y0))
                l1 = max(abs(x2 - x1), abs(y2 - y1))
                rr = min(r, l0 / 2, l1 / 2)
                ax_ = x1 - (x1 - x0) / l0 * rr if l0 else x1
                ay_ = y1 - (y1 - y0) / l0 * rr if l0 else y1
                bx_ = x1 + (x2 - x1) / l1 * rr if l1 else x1
                by_ = y1 + (y2 - y1) / l1 * rr if l1 else y1
                d += f" L{_f(ax_)},{_f(ay_)} Q{_f(x1)},{_f(y1)} {_f(bx_)},{_f(by_)}"
            d += f" L{_f(pts[-1][0])},{_f(pts[-1][1])}"
        self.path(d, stroke, sw, dash=dash, marker=marker, join="round")

    def circle(self, cx, cy, r, fill="none", stroke="none", sw=0.0, dash=None):
        a = f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}" fill="{fill}"'
        if stroke != "none" and sw:
            a += f' stroke="{stroke}" stroke-width="{_f(sw)}"'
        if dash:
            a += f' stroke-dasharray="{dash}"'
        self.add(a + "/>")

    def diamond(self, cx, cy, r, fill, stroke="none", sw=0.0):
        self.path(f"M{_f(cx)},{_f(cy - r)} l{_f(r)},{_f(r)} l{_f(-r)},{_f(r)} l{_f(-r)},{_f(-r)} z", stroke, sw, fill=fill)

    def marker(self, color, size=5.2):
        key = (color, size)
        if key not in self.markers:
            self.markers[key] = f"ah{len(self.markers)}"
        return self.markers[key]

    def icon(self, name, x, y, size, color, sw=1.9):
        """Stroked icon in a size x size box with top-left (x, y)."""
        k = size / 24
        self.add(f'<path transform="translate({_f(x)},{_f(y)}) scale({k:.4f})" d="{ICONS[name]}" fill="none" stroke="{color}" '
                 f'stroke-width="{_f(sw)}" stroke-linecap="round" stroke-linejoin="round"/>')

    def text(self, x, y, s, size=6.2, fill=INK, weight=400, style="normal", anchor="start", bg="#FFFFFF", spacing=None):
        """Text at baseline y. s is a string or a list of (string, attrs) spans; attrs may set weight, style,
        fill, scale (relative size) and dy. bg is the colour behind the text (for the contrast check)."""
        spans = [(s, {})] if isinstance(s, str) else s
        self.els.append(("text", dict(x=x, y=y, spans=spans, size=size, fill=fill, weight=weight, style=style, anchor=anchor)))
        a = (f'<text x="{_f(x)}" y="{_f(y)}" font-family="{FAMILY}" font-size="{_f(size)}" font-weight="{weight}" '
             f'font-style="{style}" text-anchor="{anchor}" fill="{fill}"')
        if spacing:
            a += f' letter-spacing="{_f(spacing)}"'
        out = [a + ">"]
        for t, at in spans:
            if not at:
                out.append(esc(t))
                continue
            sa = ""
            if "weight" in at:
                sa += f' font-weight="{at["weight"]}"'
            if "style" in at:
                sa += f' font-style="{at["style"]}"'
            if "fill" in at:
                sa += f' fill="{at["fill"]}"'
            if "scale" in at:
                sa += f' font-size="{_f(size * at["scale"])}"'
            if "dy" in at:
                sa += f' dy="{_f(at["dy"])}"'
            out.append(f"<tspan{sa}>{esc(t)}</tspan>")
            self.texts.append((at.get("fill", fill), bg, "".join(t for t, _ in spans)))
        self.texts.append((fill, bg, "".join(t for t, _ in spans)))
        self.els[-1][1]["svg"] = "".join(out) + "</text>"
        return spans_w([(t, {**{"weight": weight, "style": style}, **at}) for t, at in spans], size)

    # composites -------------------------------------------------------
    def chip(self, x, y, label, h=8.4, size=6.1, fill="#FFFFFF", stroke="none", sw=0.6, color=INK, weight=400,
             style="normal", dash=None, padx=2.8, anchor="start", rx=None, bg_check=None):
        """Rounded tag with its vertical centre at y. Returns (x0, x1)."""
        spans = [(label, {})] if isinstance(label, str) else label
        w = spans_w([(t, {**{"weight": weight, "style": style}, **a}) for t, a in spans], size) + 2 * padx
        x0 = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
        self.rect(x0, y - h / 2, w, h, fill, stroke, sw, rx=h / 2 if rx is None else rx, dash=dash)
        self.text(x0 + padx, y + size * 0.34, spans, size, color, weight, style, bg=bg_check or fill)
        return x0, x0 + w

    def title(self, title, sub=None, x=6.0, y=13.0):
        self.text(x, y, title, 9.8, INK, 700)
        if sub:
            self.text(x, y + 10.2, sub, 6.5, INK2, 400, "italic")
        return y + (17.5 if sub else 8)

    # output -----------------------------------------------------------
    def _text_paths(self, t, glyphs):
        """A text element as glyph references (same advances as the browser with kerning off)."""
        x, y, size = t["x"], t["y"], t["size"]
        runs = []
        for txt, at in t["spans"]:
            sz = size * at.get("scale", 1.0)
            wgt, sty, fill = at.get("weight", t["weight"]), at.get("style", t["style"]), at.get("fill", t["fill"])
            runs.append((glyph_runs(txt, wgt, sty), sz, fill, at.get("dy", 0.0)))
        total = sum(adv * sz for g, sz, _, _ in runs for _, _, adv, _ in g)
        cx = x - (total / 2 if t["anchor"] == "middle" else total if t["anchor"] == "end" else 0)
        cy = y
        out = []
        for g, sz, fill, dy in runs:
            cy += dy
            for m, gname, adv, fake in g:
                if m is not None and m.outline(gname):
                    gid = f"{m.key}-{gname}"
                    glyphs[gid] = m
                    k = sz / m.upm
                    extra = f' stroke="{fill}" stroke-width="{sz * 0.035 / k:.1f}"' if fake else ""
                    out.append(f'<use xlink:href="#{gid}" href="#{gid}" transform="translate({cx:.2f},{cy:.2f}) scale({k:.5f},{-k:.5f})"'
                               f' fill="{fill}"{extra}/>')
                cx += adv * sz
        return "".join(out)

    def svg(self, paths=False):
        defs = []
        for (color, size), mid in self.markers.items():
            defs.append(f'<marker id="{mid}" viewBox="0 0 10 10" refX="8.6" refY="5" markerWidth="{_f(size)}" '
                        f'markerHeight="{_f(size)}" orient="auto-start-reverse" markerUnits="userSpaceOnUse">'
                        f'<path d="M0,0.8 L10,5 L0,9.2 z" fill="{color}"/></marker>')
        pw, ph = round(self.W * SCALE), round(self.H * SCALE)
        vh = ph / SCALE
        glyphs, body = {}, []
        for e in self.els:
            if isinstance(e, tuple):
                body.append(self._text_paths(e[1], glyphs) if paths else e[1]["svg"])
            else:
                body.append(e)
        if paths:
            for gid, m in sorted(glyphs.items()):
                defs.append(f'<path id="{gid}" d="{m.outline(gid.split("-", 1)[1])}"/>')
        ns = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if paths else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg"{ns} width="{pw}" height="{ph}" viewBox="0 0 {_f(self.W)} {vh:.3f}">'
                f'<defs>{"".join(defs)}</defs><rect x="0" y="0" width="{_f(self.W)}" height="{vh:.3f}" fill="#FFFFFF"/>'
                + "\n".join(body) + "</svg>"), pw, ph

    def check_contrast(self, minimum=4.5):
        bad = []
        for fg, bg, t in self.texts:
            if fg.upper() != bg.upper() and contrast(fg, bg) < minimum:
                bad.append((round(contrast(fg, bg), 2), fg, bg, t[:40]))
        return bad


def page(svg, pw, ph):
    ff = []
    for (w, st), p in FONT_FILES.items():
        ff.append(f"@font-face{{font-family:Termes;src:url(file://{p});font-weight:{w};font-style:{st}}}")
    ff.append(f"@font-face{{font-family:TermesSym;src:url(file://{MATH_FILE})}}")
    return ("<!doctype html><html><head><meta charset='utf-8'><style>" + "".join(ff) +
            f"@page{{size:{pw}px {ph}px;margin:0}}html,body{{margin:0;padding:0;background:#fff}}svg{{display:block}}"
            "text{font-kerning:none;font-variant-ligatures:none;text-rendering:geometricPrecision}"
            "</style></head><body>" + svg + "</body></html>")


class Renderer:
    """One headless Chromium for all figures."""

    def __init__(self, build_dir):
        from playwright.sync_api import sync_playwright
        self.dir = build_dir
        os.makedirs(build_dir, exist_ok=True)
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch()

    def close(self):
        self.browser.close()
        self._pw.stop()

    def render(self, fig, out_dir):
        svg, pw, ph = fig.svg()
        hp = os.path.join(self.dir, fig.name + ".html")
        with open(hp, "w") as f:
            f.write(page(svg, pw, ph))
        pg = self.browser.new_page(device_scale_factor=2, viewport={"width": pw, "height": ph})
        pg.goto("file://" + hp)
        pg.evaluate("document.fonts.ready")
        png = os.path.join(out_dir, fig.name + ".png")
        pg.locator("svg").screenshot(path=png)
        pg.close()
        # the SVG for GitHub: same drawing, every glyph a path placed at the advances Chromium used
        svg_p, _, _ = fig.svg(paths=True)
        with open(os.path.join(out_dir, fig.name + ".svg"), "w") as f:
            f.write(svg_p)
        return png, os.path.join(out_dir, fig.name + ".svg"), pw, ph

    def verify(self, png, svg, pw, ph):
        """Rasterise the exported SVG as an <img> (as GitHub shows it) and compare with the PNG.
        Both are compared at 1x (2x2 averages, so sub-pixel anti-aliasing differences of glyph edges cancel).
        Returns (share of 1x pixels whose largest channel difference exceeds 48 levels, mean absolute difference)."""
        import numpy as np
        from PIL import Image
        hp = os.path.join(self.dir, "verify.html")
        with open(hp, "w") as f:
            f.write(f"<!doctype html><html><body style='margin:0;background:#fff'><img src='file://{svg}' "
                    f"style='display:block;width:{pw}px;height:{ph}px'></body></html>")
        pg = self.browser.new_page(device_scale_factor=2, viewport={"width": pw, "height": ph})
        pg.goto("file://" + hp)
        out = os.path.join(self.dir, os.path.basename(svg)[:-4] + ".verify.png")
        pg.locator("img").screenshot(path=out)
        pg.close()
        a = np.asarray(Image.open(png).convert("RGB")).astype(int)
        b = np.asarray(Image.open(out).convert("RGB")).astype(int)
        if a.shape != b.shape:
            return 1.0, 255.0
        h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
        a = a[:h, :w].reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3))
        b = b[:h, :w].reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3))
        d = np.abs(a - b)
        return float((d.max(axis=2) > 48).mean()), float(d.mean())
