#!/usr/bin/env bash
# Full refresh pipeline. All network steps are rate-limited (<=1 req/s per host) and cached in $AWESOME_RUA_CACHE.
# Usage: bash scripts/refresh.sh [path/to/kairunwen_README.md] [path/to/visitworld_README.md]
set -euo pipefail
cd "$(dirname "$0")/.."
export AWESOME_RUA_CACHE="${AWESOME_RUA_CACHE:-/data/v-boxiuli/awesome-rua-cache}"
C="$AWESOME_RUA_CACHE"; mkdir -p "$C"
K="${1:-/tmp/awrua1.md}"; V="${2:-/tmp/awrua2.md}"
python3 scripts/parse_sources.py --kairunwen "$K" --visitworld "$V" --draft data/draft_README.md \
    --out "$C/raw_entries.json" --hand-out data/hand_labelled.json
python3 - <<'PY'
import json, os, re
C = os.environ["AWESOME_RUA_CACHE"]
E = json.load(open(f"{C}/raw_entries.json"))
ids = sorted({i for e in E for i in e["arxiv_ids"]}, reverse=True)
open(f"{C}/arxiv_ids.txt", "w").write("\n".join(ids))
repos, urls, seen = [], set(), set()
for e in E:
    for l in e["links"]:
        u = l["url"]
        m = re.match(r"https?://github\.com/([^/#?]+)/([^/#?]+)", u)
        if m and m.group(1) not in ("orgs", "topics", "sponsors"):
            full = f"{m.group(1)}/{m.group(2).removesuffix('.git')}"
            if full.lower() not in seen:
                seen.add(full.lower()); repos.append(full)
        if "arxiv.org" not in u and not re.match(r"https?://github\.com/[^/]+/[^/#?]+/?$", u):
            urls.add(u)
open(f"{C}/repos.txt", "w").write("\n".join(repos))
open(f"{C}/urls.txt", "w").write("\n".join(sorted(urls)))
PY
python3 scripts/fetch_arxiv.py --ids "$C/arxiv_ids.txt" --cache "$C/arxiv" --out "$C/arxiv_meta.json"
python3 scripts/fetch_github.py --repos "$C/repos.txt" --cache "$C/github" --out "$C/github_meta.json"
python3 scripts/check_links.py --urls "$C/urls.txt" --out "$C/link_status.json"
python3 scripts/fetch_leaderboards.py
python3 scripts/build_data.py
python3 scripts/check_overlap.py --max-ratio 0.12
"${VIZ_PYTHON:-python3}" scripts/fetch_thumbs.py   # needs Pillow; first figure of each arXiv HTML page -> assets/thumbs/
python3 scripts/build_readme.py
"${VIZ_PYTHON:-python3}" scripts/make_figures.py   # needs playwright (Chromium), fonttools, Pillow, numpy
