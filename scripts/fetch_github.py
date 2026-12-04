#!/usr/bin/env python3
"""Fetch GitHub repo stars / last push.

Order of preference per repo (all cached):
  1. api.github.com/repos/<o>/<r>  (unauthenticated; stops when X-RateLimit-Remaining hits a floor)
  2. img.shields.io/github/stars/<o>/<r>.json + /github/last-commit/<o>/<r>.json  (fallback)
A repo is flagged when the API returns 404 or shields says "repo not found".

Usage: python3 scripts/fetch_github.py --repos repos.txt --cache DIR --out github_meta.json
"""
import argparse
import json
import os
import time

import requests

UA = "awesome-rua-metadata/0.2"


def cached_get(sess, url, path, delay):
    if os.path.exists(path):
        return json.load(open(path))
    try:
        r = sess.get(url, timeout=30)
    except requests.RequestException as e:
        return {"_status": f"error:{type(e).__name__}"}
    time.sleep(delay)
    try:
        body = r.json()
    except ValueError:
        body = {}
    rec = {"_status": r.status_code, "_headers": {k: v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}, "body": body}
    if r.status_code in (200, 404):
        json.dump(rec, open(path, "w"))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--api-floor", type=int, default=3, help="stop using the API when remaining <= floor")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.cache, "api"), exist_ok=True)
    os.makedirs(os.path.join(a.cache, "shields"), exist_ok=True)
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    repos = [l.strip() for l in open(a.repos) if l.strip()]
    out = {}
    api_ok = True
    for full in repos:
        key = full.replace("/", "__")
        rec = {"repo": full}
        apath = os.path.join(a.cache, "api", key + ".json")
        if os.path.exists(apath) or api_ok:
            r = cached_get(sess, f"https://api.github.com/repos/{full}", apath, 1.0)
            rem = r.get("_headers", {}).get("X-RateLimit-Remaining") or r.get("_headers", {}).get("x-ratelimit-remaining")
            if rem is not None and int(rem) <= a.api_floor:
                api_ok = False
            if r.get("_status") == 200:
                b = r["body"]
                rec.update(source="api", status=200, stars=b.get("stargazers_count"), pushed_at=b.get("pushed_at"),
                           description=b.get("description"), archived=b.get("archived"),
                           canonical=b.get("full_name"), license=(b.get("license") or {}).get("spdx_id"))
                out[full] = rec
                continue
            if r.get("_status") == 404:
                rec.update(source="api", status=404)
                out[full] = rec
                continue
            if r.get("_status") == 403:
                api_ok = False
        s = cached_get(sess, f"https://img.shields.io/github/stars/{full}.json", os.path.join(a.cache, "shields", key + ".stars.json"), 1.0)
        c = cached_get(sess, f"https://img.shields.io/github/last-commit/{full}.json", os.path.join(a.cache, "shields", key + ".commit.json"), 1.0)
        sv = (s.get("body") or {}).get("value") or (s.get("body") or {}).get("message")
        cv = (c.get("body") or {}).get("value") or (c.get("body") or {}).get("message")
        notfound = sv is not None and "not found" in str(sv).lower()
        rec.update(source="shields", status=404 if notfound else (200 if sv else s.get("_status")),
                   stars_text=sv, last_commit_text=cv)
        out[full] = rec
    json.dump(out, open(a.out, "w"), indent=1)
    from collections import Counter
    print(Counter(v["source"] for v in out.values()), Counter(str(v["status"]) for v in out.values()))


if __name__ == "__main__":
    main()
