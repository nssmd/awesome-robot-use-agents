#!/usr/bin/env python3
"""HTTP status check for non-arXiv, non-GitHub-repo links (project pages, blogs,
Hugging Face, X posts, videos).  At most 1 request/second per host, hosts in
parallel, results cached.  GET with redirects (many sites reject HEAD).

Usage: python3 scripts/check_links.py --urls urls.txt --out link_status.json
"""
import argparse
import json
import os
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

UA = "Mozilla/5.0 (compatible; awesome-rua-linkcheck/0.2; +curated-list maintenance)"


def check_host(urls, results, lock):
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    for u in urls:
        rec = {}
        try:
            r = sess.get(u, timeout=25, allow_redirects=True, stream=True)
            rec = {"status": r.status_code, "final_url": r.url}
            ctype = r.headers.get("content-type", "")
            if "html" in ctype and r.status_code == 200:
                body = r.raw.read(200_000, decode_content=True).decode("utf-8", "ignore")
                import re
                m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
                rec["page_title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else None
                m = re.search(r'<meta[^>]+(?:property|name)="(?:og:description|description)"[^>]+content="([^"]*)"', body, re.I)
                rec["description"] = m.group(1)[:400] if m else None
            r.close()
        except requests.RequestException as e:
            rec = {"status": f"error:{type(e).__name__}"}
        with lock:
            results[u] = rec
        time.sleep(1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    results = json.load(open(a.out)) if os.path.exists(a.out) else {}
    todo = [u.strip() for u in open(a.urls) if u.strip() and u.strip() not in results]
    by_host = defaultdict(list)
    for u in todo:
        by_host[urlparse(u).netloc].append(u)
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=16) as ex:
        for host, us in by_host.items():
            ex.submit(check_host, us, results, lock)
    json.dump(results, open(a.out, "w"), indent=1, ensure_ascii=False)
    from collections import Counter
    print(len(results), Counter(str(v.get("status")) for v in results.values()))


if __name__ == "__main__":
    main()
