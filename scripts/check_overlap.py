#!/usr/bin/env python3
"""Guard against copying upstream summary prose: report summaries whose word 6-grams
overlap the upstream lists' entry text (excluding 6-grams that also occur in the
paper's own arXiv abstract or title, i.e. shared facts/terminology).

Usage: python3 scripts/check_overlap.py [--max-ratio 0.25]   (exit 1 if any exceed)
"""
import argparse, json, os, re, sys
CACHE = os.environ.get("AWESOME_RUA_CACHE", "/data/v-boxiuli/awesome-rua-cache")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
toks = lambda t: re.findall(r"[a-z0-9]+", (t or "").lower())
grams = lambda t: {tuple(t[i:i + 6]) for i in range(len(t) - 5)}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--max-ratio", type=float, default=0.25); a = ap.parse_args()
    up = set()
    for e in json.load(open(os.path.join(CACHE, "raw_entries.json"))):
        up |= grams(toks(e.get("upstream_text", "")))
    inp = json.load(open(os.path.join(CACHE, "summary_inputs.json")))
    S = json.load(open(os.path.join(ROOT, "data", "summaries.json")))
    bad = []
    for k, v in S.items():
        g = grams(toks(v.get("summary", "")))
        if not g:
            continue
        own = " ".join(toks((inp.get(k, {}).get("abstract") or "") + " " + inp.get(k, {}).get("title", "")))
        hit = [x for x in g & up if " ".join(x) not in own]
        r = len(hit) / len(g)
        if r > a.max_ratio:
            bad.append((round(r, 2), k, v["summary"]))
    for b in sorted(bad, reverse=True):
        print(*b, sep="\t")
    print(f"{len(bad)} summaries above ratio {a.max_ratio}", file=sys.stderr)
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
