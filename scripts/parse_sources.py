#!/usr/bin/env python3
"""Parse the two upstream Awesome-Robot-Use-Agent READMEs and our draft README
into a flat list of raw entries (title, date, venue hint, links, source section).

Only *facts* are kept (titles, links, dates, section names). Upstream summary
sentences are deliberately NOT stored, so nothing downstream can copy them.

Usage:
  python3 scripts/parse_sources.py --kairunwen /tmp/awrua1.md \
      --visitworld /tmp/awrua2.md --draft README.draft.md --out data/raw_entries.json
"""
import argparse
import html
import json
import re
from bs4 import BeautifulSoup

DATE_RE = re.compile(r"\b(20\d\d-\d\d(?:-\d\d)?)\b")
MD_LINK_RE = re.compile(r"\[\[?([^\]]*)\]?\]\((https?://[^)\s]+)\)")
ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?", re.I)


def clean(t):
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", t).strip()


def links_from(fragment):
    """All outbound links in a markdown/HTML fragment (excluding badge images)."""
    out = []
    soup = BeautifulSoup(fragment, "html.parser")
    for a in soup.find_all("a"):
        href = a.get("href") or ""
        label = a.get("title") or a.get_text(" ", strip=True) or ""
        if not label:
            img = a.find("img")
            label = img.get("alt", "") if img else ""
        if href.startswith("http"):
            out.append({"url": html.unescape(href), "label": clean(label)})
    for m in MD_LINK_RE.finditer(fragment):
        label, url = m.group(1), m.group(2)
        if label.startswith("![") or "img.shields.io" in url:
            continue
        out.append({"url": html.unescape(url), "label": clean(label)})
    seen, uniq = set(), []
    for l in out:
        u = l["url"].rstrip("/")
        if "img.shields.io" in u or u in seen:
            continue
        seen.add(u)
        uniq.append(l)
    return uniq


def first_date(text):
    text = re.sub(r"https?://\S+", "", text)
    m = DATE_RE.search(text)
    return m.group(1) if m else None


CURRENT_RAW = {"text": ""}


def entry(source, section, title, date, venue, links, kind_hint):
    # upstream_text is kept ONLY in the cache (never written to data/ or README); it is
    # used as background when we write our own summaries for non-arXiv items.
    return {"source": source, "section": section, "title": clean(title), "date": date,
            "venue_hint": venue, "links": links, "kind_hint": kind_hint,
            "upstream_text": clean(BeautifulSoup(CURRENT_RAW["text"], "html.parser").get_text(" "))[:1200]}


# ---------------------------------------------------------------- kairunwen
K_KIND = {
    "Articles": "article", "Surveys": "survey", "Methods & Frameworks": "paper",
    "Dataset Papers": "dataset-paper", "Benchmarks/paper": "benchmark",
    "Systems & Frameworks": "project", "Environment & Sandbox": "environment",
    "Tools & Utilities": "tool", "Social Demos": "demo", "Datasets": "dataset",
    "Benchmarks": "benchmark", "Learning Resources": "learning", "Related Links": "related-list",
}


def parse_kairunwen(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    h2 = h3 = h4 = ""
    out = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("## "):
            h2, h3, h4 = clean(ln[3:]), "", ""
        elif ln.startswith("### "):
            h3, h4 = clean(ln[4:]), ""
        elif "<h4>" in ln:
            h4 = clean(re.search(r"<h4>(.*?)</h4>", ln).group(1))
        sec = h4 or h3 or h2
        CURRENT_RAW["text"] = ln
        if h2 == "Papers" and h3 == "Benchmarks":
            kind = K_KIND["Benchmarks/paper"]
        else:
            kind = K_KIND.get(h4) or K_KIND.get(h3) or K_KIND.get(h2) or "other"
        if h2 in ("Contents", "🤝 Contributing", "🙏 Acknowledgements", "📖 Citation", "Getting started"):
            i += 1
            continue
        if ln.startswith("<tr><td>"):
            soup = BeautifulSoup(ln, "html.parser")
            strong = soup.find("strong")
            meta = soup.find("sub")
            metat = clean(meta.get_text()) if meta else ""
            date = first_date(metat)
            venue = metat.split("·")[-1].strip() if "·" in metat else None
            out.append(entry("kairunwen", f"{h2} / {sec}", strong.get_text() if strong else "", date,
                             venue, links_from(ln), kind))
        elif ln.startswith('<td class="demo-gallery-card"'):
            soup = BeautifulSoup(ln, "html.parser")
            name = soup.find(class_="gallery-name")
            strong = name.find("strong") if name else None
            meta = name.find("sub") if name else None
            env = soup.find(class_="gallery-environment")
            tags = [img.get("alt", "") for img in env.find_all("img")] if env else []
            links = [l for l in links_from(ln) if "pbs.twimg.com" not in l["url"]]
            e = entry("kairunwen", f"{h2}", strong.get_text() if strong else "",
                      first_date(meta.get_text()) if meta else None, None, links, "demo")
            e["demo_tags"] = [clean(t) for t in tags]
            out.append(e)
        elif ln.startswith("| ") and not ln.startswith("| ---") and not re.match(r"\|\s*(Resource|Date)\s*\|", ln):
            cells = [c.strip() for c in ln.strip().strip("|").split(" | ")]
            title, date = "", None
            for c in cells:
                m = re.search(r"\*\*(.+?)\*\*", c)
                if m:
                    title = m.group(1)
                    break
            if DATE_RE.fullmatch(cells[0].strip()) or re.fullmatch(r"20\d\d-\d\d", cells[0].strip()):
                date = cells[0].strip()
            # role column (projects) is a factual short label; keep as hint for our own rewrite
            e = entry("kairunwen", f"{h2} / {sec}", title, date, None, links_from(ln), kind)
            out.append(e)
        elif ln.startswith("- ") and h2 in ("Articles", "Learning Resources", "Related Links"):
            m = re.search(r"\*\*\[(.+?)\]\((https?://[^)]+)\)\*\*", ln) or re.search(r"\[(.+?)\]\((https?://[^)]+)\)", ln)
            title = m.group(1) if m else clean(ln[2:80])
            after = ln[m.end():] if m else ln
            author = None
            am = re.match(r"\s*—\s*([^·]+?)\s*·", after)
            if am:
                author = clean(am.group(1))
            typ = re.search(r"·\s*\*\*([^*]+)\*\*\.", after)
            e = entry("kairunwen", h2, title, first_date(after), None, links_from(ln), kind)
            e["author"] = author
            e["article_type"] = clean(typ.group(1)) if typ else None
            out.append(e)
        i += 1
    return out


# ---------------------------------------------------------------- visitworld
def parse_visitworld(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    out, h3, h4 = [], "", ""
    buf = None

    def flush():
        if not buf:
            return
        text = "\n".join(buf)
        CURRENT_RAW["text"] = text
        first = buf[0][2:]
        title = re.split(r"\s+—\s+\*", first)[0]
        title = re.sub(r"\s+—\s*$", "", title)
        if "Perspectives" in h3:
            title = re.split(r"\s+[—-]\s+", title)[0]
        sec = f"{h3} / {h4}" if h4 else h3
        kind = "paper"
        if "Benchmarks" in h3:
            kind = "infra-or-benchmark"
        if "Perspectives" in h3:
            kind = "perspective"
        out.append(entry("visitworld", sec, title, first_date(text) if "arxiv" not in text else None,
                         None, links_from(text), kind))

    for ln in lines:
        if ln.startswith("### "):
            flush(); buf = None
            h3, h4 = clean(ln[4:]), ""
            continue
        if ln.startswith("#### "):
            flush(); buf = None
            h4 = clean(ln[5:])
            continue
        if ln.startswith("- ") and h3 and h3 != "Contents" and not ln.startswith("- ["):
            flush()
            buf = [ln]
        elif buf is not None and ln.strip():
            buf.append(ln)
        elif buf is not None and not ln.strip():
            flush(); buf = None
    flush()
    return out


# ---------------------------------------------------------------- draft README
def parse_draft(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    out, h2, h3 = [], "", ""
    hand = []
    for ln in lines:
        if ln.startswith("## "):
            h2, h3 = clean(ln[3:]), ""
            continue
        if ln.startswith("### "):
            h3 = clean(ln[4:])
            continue
        sec = f"{h2} / {h3}" if h3 else h2
        CURRENT_RAW["text"] = ln
        if h2 == "Robot-use agent systems" and ln.startswith("| [") :
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            m = MD_LINK_RE.search(cells[0])
            hand.append({"name": m.group(1), "url": m.group(2), "year": cells[1], "decision_model": cells[2],
                         "A1": cells[3], "A2": cells[4], "A3": cells[5], "A4": cells[6], "A5": cells[7],
                         "evaluated_on": cells[8], "group": h3})
            out.append(entry("draft", sec, m.group(1), cells[1], None, [{"url": m.group(2), "label": "Paper"}], "paper"))
        elif ln.startswith("- **"):
            m = re.match(r"- \*\*(.+?)\*\*", ln)
            title = m.group(1)
            if "—" in ln and h2.startswith("Open models"):
                kind = "project"
            else:
                kind = {"Benchmarks": "benchmark", "Safety": "paper", "Related surveys": "survey"}.get(h2, "paper")
            ym = re.search(r"\((20\d\d)\)", ln)
            out.append(entry("draft", sec, title, ym.group(1) if ym else None, None, links_from(ln), kind))
        elif h2 == "Benchmarks" and ln.startswith("| ["):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            m = MD_LINK_RE.search(cells[0])
            e = entry("draft", sec, m.group(1), cells[1], None, [{"url": m.group(2), "label": "Paper"}], "benchmark")
            e["stresses_draft"] = cells[2]
            out.append(e)
    return out, hand


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kairunwen", required=True)
    ap.add_argument("--visitworld", required=True)
    ap.add_argument("--draft", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--hand-out", required=True)
    a = ap.parse_args()
    k = parse_kairunwen(a.kairunwen)
    v = parse_visitworld(a.visitworld)
    d, hand = parse_draft(a.draft)
    for e in k + v + d:
        ids = sorted({m.group(1) for l in e["links"] for m in [ARXIV_RE.search(l["url"])] if m})
        e["arxiv_ids"] = ids
    json.dump(k + v + d, open(a.out, "w"), indent=1, ensure_ascii=False)
    json.dump(hand, open(a.hand_out, "w"), indent=1, ensure_ascii=False)
    from collections import Counter
    print("kairunwen", len(k), Counter(e["kind_hint"] for e in k))
    print("visitworld", len(v), Counter(e["kind_hint"] for e in v))
    print("draft", len(d), "hand-labelled", len(hand))


if __name__ == "__main__":
    main()
