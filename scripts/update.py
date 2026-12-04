#!/usr/bin/env python3
"""Find new arXiv candidates for the list and put them into a review queue.

    python3 scripts/update.py                 # search, write data/review_queue.json
    python3 scripts/update.py --days 30       # only papers submitted in the last 30 days
    python3 scripts/update.py --accept 2612.01234 [--summary "..."]   # promote to data/papers.json

Search uses the arxiv.org/search HTML listing (the export API is unreliable from
some networks); one request per second, responses cached in $AWESOME_RUA_CACHE/search.
Candidates are scored by how many RUA keywords appear in title+abstract, auto-tagged
with scripts/taxonomy_rules.py, and never added to the README without --accept.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(__file__))
from taxonomy_rules import tag, primary_section  # noqa: E402
from fetch_arxiv import parse_abs  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("AWESOME_RUA_CACHE", "/data/v-boxiuli/awesome-rua-cache")
UA = "awesome-rua-update/0.2 (curated list maintenance; 1 req/s)"

QUERIES = [
    '"robot-use agent"', '"robot use agent"', '"robot-use agents"',
    '"coding agent" robot', '"coding agents" robot manipulation',
    'harness robot manipulation', '"agentic harness" robot',
    '"embodied agent" "tool use"', '"embodied agent" "tool calling"',
    '"code as policies"', '"code-as-policy"', '"LLM agent" robot "tool"',
    '"model context protocol" robot', 'MCP robot agent',
    '"self-improving" robot agent', '"recursive self-improvement" robot',
    '"vision-language-action" agent harness', 'agentic robotics',
]
KEYWORDS = [r"robot[- ]use", r"harness", r"coding agent", r"tool[- ]call", r"tool use", r"\bmcp\b", r"code[- ]as[- ]polic",
            r"agentic", r"embodied agent", r"\bvla\b", r"manipulat", r"robot", r"self[- ]improv", r"self[- ]evolv",
            r"skill librar", r"ros ?2"]


def search(sess, query, size=50, delay=3.0):
    os.makedirs(os.path.join(CACHE, "search"), exist_ok=True)
    key = hashlib.sha1(f"{query}|{date.today()}".encode()).hexdigest()[:16]
    path = os.path.join(CACHE, "search", key + ".html")
    if not os.path.exists(path):
        for attempt in range(4):
            r = sess.get("https://arxiv.org/search/", params={"query": query, "searchtype": "all", "abstracts": "show",
                                                              "order": "-announced_date_first", "size": size}, timeout=40)
            time.sleep(delay)
            if r.status_code in (429, 500, 502, 503):
                time.sleep(30 * (attempt + 1))   # back off politely
                continue
            break
        if r.status_code != 200:
            print("search failed", query, r.status_code, file=sys.stderr)
            return []
        open(path, "w", encoding="utf-8").write(r.text)
    s = BeautifulSoup(open(path, encoding="utf-8").read(), "lxml")
    out = []
    for li in s.select("li.arxiv-result"):
        a = li.select_one("p.list-title a")
        m = re.search(r"(\d{4}\.\d{4,5})", a.get_text() if a else "")
        if not m:
            continue
        title = re.sub(r"\s+", " ", li.select_one("p.title").get_text(" ", strip=True))
        ab = li.select_one("span.abstract-full")
        abstract = re.sub(r"\s+", " ", ab.get_text(" ", strip=True)).replace("△ Less", "").strip() if ab else ""
        sub = li.select_one("p.is-size-7")
        d = None
        if sub:
            dm = re.search(r"originally announced\s+(\w+ \d{4})", sub.get_text(" "))
            sm = re.search(r"Submitted\s+(\d{1,2} \w+, \d{4})", sub.get_text(" "))
            if sm:
                d = datetime.strptime(sm.group(1), "%d %B, %Y").strftime("%Y-%m-%d")
            elif dm:
                d = datetime.strptime(dm.group(1), "%B %Y").strftime("%Y-%m")
        out.append({"arxiv": m.group(1), "title": title, "abstract": abstract, "date": d, "query": query})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--min-score", type=int, default=3)
    ap.add_argument("--accept", nargs="*")
    ap.add_argument("--summary", default=None)
    a = ap.parse_args()
    papers_path = os.path.join(ROOT, "data", "papers.json")
    queue_path = os.path.join(ROOT, "data", "review_queue.json")
    papers = json.load(open(papers_path))
    known = {r.get("arxiv") for r in papers if r.get("arxiv")}
    queue = json.load(open(queue_path)) if os.path.exists(queue_path) else []
    sess = requests.Session()
    sess.headers["User-Agent"] = UA

    if a.accept:
        for aid in a.accept:
            r = sess.get(f"https://arxiv.org/abs/{aid}", timeout=30)
            time.sleep(1.1)
            if r.status_code != 200:
                print("cannot fetch", aid, r.status_code)
                continue
            m = parse_abs(r.text)
            tags, topics = tag(m["title"], m["abstract"])
            rec = {"id": f"arxiv:{aid}", "type": "paper", "title": m["title"], "date": m["v1_date"], "venue": None,
                   "arxiv": aid, "authors": m["authors"][:3] + (["et al."] if len(m["authors"]) > 3 else []),
                   "links": {"paper": f"https://arxiv.org/abs/{aid}"}, "upstream": [{"list": "update.py", "section": "review queue"}],
                   "github": [], "tags": tags, "tag_source": "auto", "topics": sorted(topics),
                   "summary": a.summary, "summary_source": "ours" if a.summary else "TODO"}
            rec["section"] = primary_section(rec, m["abstract"])
            papers = [p for p in papers if p["id"] != rec["id"]] + [rec]
            queue = [q for q in queue if q["arxiv"] != aid]
            print("accepted", aid, rec["section"], m["title"])
        papers.sort(key=lambda r: r.get("date") or "0000", reverse=True)
        json.dump(papers, open(papers_path, "w"), indent=1, ensure_ascii=False)
        json.dump(queue, open(queue_path, "w"), indent=1, ensure_ascii=False)
        print("now run: python3 scripts/build_readme.py")
        return

    cutoff = (date.today() - timedelta(days=a.days)).isoformat()
    seen = {q["arxiv"] for q in queue}
    new = 0
    for q in QUERIES:
        for c in search(sess, q):
            if c["arxiv"] in known or c["arxiv"] in seen:
                continue
            if c["date"] and c["date"] < cutoff[: len(c["date"])]:
                continue
            text = (c["title"] + " " + c["abstract"]).lower()
            score = sum(1 for k in KEYWORDS if re.search(k, text))
            if score < a.min_score:
                continue
            tags, topics = tag(c["title"], c["abstract"])
            c.update(score=score, tags=tags, topics=sorted(topics), found=date.today().isoformat())
            c["abstract"] = c["abstract"][:600]
            queue.append(c)
            seen.add(c["arxiv"])
            new += 1
    queue.sort(key=lambda c: (-c["score"], c.get("date") or ""))
    json.dump(queue, open(queue_path, "w"), indent=1, ensure_ascii=False)
    print(f"{new} new candidates; queue size {len(queue)} -> {queue_path}")


if __name__ == "__main__":
    main()
