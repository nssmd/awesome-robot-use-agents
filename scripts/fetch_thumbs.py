#!/usr/bin/env python3
"""Paper thumbnails: the first figure of each arXiv paper's HTML version, as a small WebP.

    python3 scripts/fetch_thumbs.py            # needs Pillow (and cairosvg for SVG figures)

For every record with an arXiv id: fetch https://arxiv.org/html/<id> (<= 1 request/s to arxiv.org,
gzip-cached in $AWESOME_RUA_CACHE/html), take the first <figure class="ltx_figure"> that holds a raster
or SVG image (the largest image in it when it has panels; a logo strip or other figure flatter than 0.12 falls
through to the next figure), trim white margins, download it (cached in .../figimg) and write
assets/thumbs/<id>.webp, at most THUMB_W x THUMB_H px. Papers without an HTML version or without a
figure get no thumbnail. Results are logged in .../thumbs.json.
"""
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("AWESOME_RUA_CACHE", "/data/v-boxiuli/awesome-rua-cache")
HTML_DIR = os.path.join(CACHE, "html")
IMG_DIR = os.path.join(CACHE, "figimg")
OUT_DIR = os.path.join(ROOT, "assets", "thumbs")
LOG = os.path.join(CACHE, "thumbs.json")
THUMB_W, THUMB_H = 320, 200
UA = "Mozilla/5.0 (compatible; awesome-robot-use-agents thumbnail builder)"
_last = [0.0]


def get(url):
    wait = 1.05 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.geturl(), r.read()
    except urllib.error.HTTPError as e:
        return e.code, url, b""
    except Exception as e:  # noqa: BLE001
        return f"error:{type(e).__name__}", url, b""


class FirstFigure(HTMLParser):
    """Collect (src, w, h) of images inside each top-level <figure class="ltx_figure">, in order."""

    def __init__(self):
        super().__init__()
        self.figs, self.depth, self.base = [], 0, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base" and a.get("href"):
            self.base = a["href"]
        if tag == "figure":
            cls = a.get("class") or ""
            if self.depth:
                self.depth += 1
            elif "ltx_figure" in cls.split() and "ltx_table" not in cls:
                self.depth = 1
                self.figs.append([])
        elif tag == "img" and self.depth and a.get("src"):
            def num(k):
                try:
                    return int(float(a.get(k) or 0))
                except ValueError:
                    return 0
            self.figs[-1].append((a["src"], num("width"), num("height")))

    def handle_endtag(self, tag):
        if tag == "figure" and self.depth:
            self.depth -= 1


def pick_images(html, page_url, k=3):
    """Largest image of each of the first k figures, as absolute URLs."""
    p = FirstFigure()
    p.feed(html)
    out = []
    base = p.base or page_url
    for imgs in p.figs:
        imgs = [i for i in imgs if not (0 < i[1] < 100 and 0 < i[2] < 100)]
        if imgs:
            src = max(imgs, key=lambda i: (i[1] * i[2], -imgs.index(i)))[0]
            out.append(urljoin(base, src))
        if len(out) == k:
            break
    return out


def load_trimmed(data, url):
    """Decode, flatten on white and cut near-white margins (keeps a 2% border)."""
    from PIL import Image, ImageChops
    if url.lower().endswith(".svg"):
        import cairosvg
        data = cairosvg.svg2png(bytestring=data, output_width=THUMB_W * 2)
    im = Image.open(io.BytesIO(data))
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    im = im.convert("RGB")
    diff = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).convert("L").point(lambda v: 255 if v > 18 else 0)
    box = diff.getbbox()
    if box:
        pad = int(0.02 * max(im.size))
        im = im.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(im.width, box[2] + pad), min(im.height, box[3] + pad)))
    return im


def save_thumb(im, out):
    from PIL import Image
    im = im.copy()
    im.thumbnail((THUMB_W, THUMB_H), Image.LANCZOS)
    im.save(out, "WEBP", quality=78, method=6)
    return im.size


def main():
    os.makedirs(HTML_DIR, exist_ok=True)
    os.makedirs(IMG_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    recs = json.load(open(os.path.join(ROOT, "data", "papers.json")))
    ids = sorted({r["arxiv"] for r in recs if r.get("arxiv")}, reverse=True)
    rebuild = "--rebuild" in sys.argv
    for n, aid in enumerate(ids):
        out = os.path.join(OUT_DIR, f"{aid}.webp")
        st = log.get(aid, {})
        if st.get("status") in ("ok", "no_html", "no_figure") and not rebuild and (st["status"] != "ok" or os.path.exists(out)):
            continue
        hpath = os.path.join(HTML_DIR, f"{aid}.html.gz")
        if os.path.exists(hpath):
            meta = json.load(open(hpath + ".json"))
            html = gzip.open(hpath).read().decode("utf-8", "replace")
        else:
            code, final, body = get(f"https://arxiv.org/html/{aid}")
            meta = {"code": code, "url": final}
            if code != 200:
                if code == 404:
                    json.dump(meta, open(hpath + ".json", "w"))
                    gzip.open(hpath, "wb").write(b"")
                log[aid] = {"status": "no_html" if code == 404 else "error", "code": code}
                json.dump(log, open(LOG, "w"), indent=1)
                continue
            html = body.decode("utf-8", "replace")
            gzip.open(hpath, "wb").write(body)
            json.dump(meta, open(hpath + ".json", "w"))
        if meta["code"] != 200:
            log[aid] = {"status": "no_html", "code": meta["code"]}
            continue
        cands = pick_images(html, meta["url"])
        if not cands:
            log[aid] = {"status": "no_figure"}
            json.dump(log, open(LOG, "w"), indent=1)
            continue
        log[aid] = {"status": "no_figure"}
        for img_url in cands:   # skip logo strips and other very flat first figures
            ipath = os.path.join(IMG_DIR, aid + "_" + re.sub(r"[^\w.]", "_", img_url.rsplit("/", 1)[-1])[-60:])
            if os.path.exists(ipath):
                data = open(ipath, "rb").read()
            else:
                code, _, data = get(img_url)
                if code != 200 or not data:
                    log[aid] = {"status": "error", "code": code, "img": img_url}
                    continue
                open(ipath, "wb").write(data)
            try:
                im = load_trimmed(data, img_url)
            except Exception as e:  # noqa: BLE001
                log[aid] = {"status": "bad_image", "img": img_url, "err": f"{type(e).__name__}: {e}"[:200]}
                continue
            if im.height < 0.12 * im.width:
                log[aid] = {"status": "no_figure", "skipped_flat": img_url}
                continue
            size = save_thumb(im, out)
            log[aid] = {"status": "ok", "img": img_url, "size": size, "bytes": os.path.getsize(out)}
            break
        if log[aid]["status"] != "ok" and os.path.exists(out):
            os.remove(out)
        json.dump(log, open(LOG, "w"), indent=1)
        if n % 25 == 0:
            print(n, aid, log[aid]["status"], flush=True)
    json.dump(log, open(LOG, "w"), indent=1)
    from collections import Counter
    print(Counter(v["status"] for v in log.values()))


if __name__ == "__main__":
    main()
