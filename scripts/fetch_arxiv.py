#!/usr/bin/env python3
"""Fetch verified arXiv metadata from https://arxiv.org/abs/<id> (HTML page).

* polite: at most 1 request per second, custom User-Agent, on-disk cache
* output: JSON {id: {status, title, abstract, v1_date, authors, comments, journal_ref}}

Usage: python3 scripts/fetch_arxiv.py --ids ids.txt --cache CACHE_DIR --out arxiv_meta.json
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

UA = "awesome-rua-metadata/0.2 (curated list maintenance; 1 req/s)"


def parse_abs(html):
    s = BeautifulSoup(html, "lxml")
    h1 = s.find("h1", class_="title")
    if not h1:
        return None
    for d in h1.find_all("span", class_="descriptor"):
        d.decompose()
    title = re.sub(r"\s+", " ", h1.get_text(" ", strip=True))
    bq = s.find("blockquote", class_="abstract")
    if bq:
        for d in bq.find_all("span", class_="descriptor"):
            d.decompose()
    abstract = re.sub(r"\s+", " ", bq.get_text(" ", strip=True)) if bq else ""
    authors = [a.get_text(strip=True) for a in s.select("div.authors a")]
    comments = s.find("td", class_="comments")
    jref = s.find("td", class_="jref")
    v1 = None
    hist = s.find("div", class_="submission-history")
    if hist:
        m = re.search(r"\[v1\]\s*(?:</strong>)?\s*\w{3}, (\d{1,2} \w{3} \d{4})", hist.get_text(" "))
        if m:
            v1 = datetime.strptime(m.group(1), "%d %b %Y").strftime("%Y-%m-%d")
    if not v1:
        m = s.find("meta", attrs={"name": "citation_date"})
        if m:
            v1 = m["content"].replace("/", "-")
    subj = s.find("span", class_="primary-subject")
    return {
        "title": title,
        "abstract": abstract,
        "authors": authors,
        "v1_date": v1,
        "comments": re.sub(r"\s+", " ", comments.get_text(" ", strip=True)) if comments else None,
        "journal_ref": re.sub(r"\s+", " ", jref.get_text(" ", strip=True)) if jref else None,
        "primary_subject": subj.get_text(strip=True) if subj else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--delay", type=float, default=1.1)
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    ids = [l.strip() for l in open(a.ids) if l.strip()]
    meta = json.load(open(a.out)) if os.path.exists(a.out) else {}
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    for n, aid in enumerate(ids):
        path = os.path.join(a.cache, f"{aid}.html")
        status = 200
        if not os.path.exists(path):
            for attempt in range(3):
                try:
                    r = sess.get(f"https://arxiv.org/abs/{aid}", timeout=30)
                    status = r.status_code
                except requests.RequestException as e:
                    status = f"error:{type(e).__name__}"
                    time.sleep(5)
                    continue
                time.sleep(a.delay)
                if status == 200:
                    open(path, "w", encoding="utf-8").write(r.text)
                    break
                if status in (429, 503):
                    time.sleep(30)
                    continue
                break
        rec = {"status": status}
        if os.path.exists(path):
            p = parse_abs(open(path, encoding="utf-8").read())
            if p:
                rec.update(p)
            else:
                rec["status"] = "unparseable"
        meta[aid] = rec
        if n % 25 == 0:
            print(n, aid, rec.get("status"), (rec.get("title") or "")[:60], file=sys.stderr, flush=True)
            json.dump(meta, open(a.out, "w"), indent=1, ensure_ascii=False)
    json.dump(meta, open(a.out, "w"), indent=1, ensure_ascii=False)
    bad = {k: v["status"] for k, v in meta.items() if v.get("status") != 200}
    print("done", len(meta), "non-200:", bad)


if __name__ == "__main__":
    main()
