#!/usr/bin/env python3
"""Snapshot official leaderboard numbers (quoted verbatim, never recomputed).

* RoboDojo  — the public site embeds its sim/real tables in the JS bundle; we read
  the `average` field ({score, successRate}) of every *agent*-type entry.
* RoboTwin 2.0 — the official board publishes JSON; we quote easy_mean / hard_mean
  of the top entries in the board's default order (policies, shown for reference).

Output rows are merged into data/leaderboard.json under source_type == "official";
rows with source_type == "paper" (hand-curated quotes from abstracts) are kept.
"""
import json
import os
import re
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(os.environ.get("AWESOME_RUA_CACHE", "/data/v-boxiuli/awesome-rua-cache"), "lb")
UA = "awesome-rua-metadata/0.2"


def get(url, name):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if not os.path.exists(p):
        r = requests.get(url, headers={"User-Agent": UA}, timeout=40)
        r.raise_for_status()
        open(p, "w", encoding="utf-8").write(r.text)
        time.sleep(1.1)
    return open(p, encoding="utf-8").read()


def robodojo():
    page = get("https://robodojo-benchmark.com/leaderboard", "robodojo.html")
    js_path = re.search(r'src="(/assets/index-[^"]+\.js)"', page).group(1)
    s = get("https://robodojo-benchmark.com" + js_path, "robodojo.js")
    types = dict(re.findall(r'"?([^",:{}]+?)"?:"(agent|vla|wam|vla-wam|vlm-wam|vla-vlm)"', s))
    upd = re.search(r'Uo="(\d{4}-\d\d-\d\d)', s)
    i = s.find('Yo=[{model:"')
    depth, j = 0, i + 3
    for k in range(j, len(s)):
        depth += s[k] == "["
        depth -= s[k] == "]"
        if depth == 0:
            arr = s[j:k + 1]
            break
    rows = []
    for model, team, rest in re.findall(r'\{model:"([^"]+)",team:"([^"]*)"(.*?)\}(?=,\{model:|\]$)', arr):
        if types.get(model) != "agent":
            continue
        av = re.search(r"average:o\(([\d.]+),([\d.]+)\)", rest)
        if not av:
            continue
        rows.append({"system": f"{model} ({team})", "score": f"{av.group(1)} / {av.group(2)}",
                     "metric": "avg. score / avg. success rate (%)", "subset": "RoboDojo-Sim, all six dimensions",
                     "info_level": "n/d", "source_label": "official leaderboard", "source_type": "official",
                     "source_url": "https://robodojo-benchmark.com/leaderboard", "_sort": float(av.group(1))})
    rows.sort(key=lambda r: -r.pop("_sort"))
    return {"name": "RoboDojo (official leaderboard, simulation track, agent entries)",
            "note": f"Board data updated {upd.group(1) if upd else 'n/d'}; all agent-type entries, in the board's score order. The board does not state the information level of each entry.",
            "entries": rows}


def robotwin(top=3):
    d = json.loads(get("https://robotwin-platform.github.io/data/robotwin_leaderboard.json", "robotwin.json"))
    b = d["board"]
    rows = []
    # order by the board's own default ranking formula (stated in the JSON); used for ordering only
    elig = [e for e in d["entries"] if e.get("ranking_eligible", True) is not False]
    elig.sort(key=lambda e: -(e["easy_mean"] + e["hard_mean"]))
    for e in elig[:top]:
        rows.append({"system": f"{e['name']} ({e.get('contributor', '')}, policy)", "score": f"{e['easy_mean']} / {e['hard_mean']}",
                     "metric": "success rate (%): clean2clean / clean2random", "subset": f"50 tasks, {b.get('eval_protocol', '')}, setting={e.get('setting')}",
                     "info_level": "I2 (trained on in-domain demos)", "source_label": "official leaderboard", "source_type": "official",
                     "source_url": b["page_url"]})
    return {"name": "RoboTwin 2.0 (official leaderboard, policy reference rows)",
            "note": f"Board updated {b.get('updated')}; top {top} eligible entries under the board's default ranking ((easy+hard)/2, used only for ordering). These are VLA/WAM policies, shown as an S1 reference for the agent numbers below.",
            "entries": rows}


def main():
    path = os.path.join(ROOT, "data", "leaderboard.json")
    lb = json.load(open(path)) if os.path.exists(path) else {"accessed": time.strftime("%Y-%m-%d"), "benchmarks": []}
    official = {b["name"]: b for b in (robodojo(), robotwin())}
    kept = [b for b in lb["benchmarks"] if b["name"] not in official]
    lb["benchmarks"] = list(official.values()) + kept
    lb["accessed"] = time.strftime("%Y-%m-%d")
    json.dump(lb, open(path, "w"), indent=1, ensure_ascii=False)
    print({b["name"]: len(b["entries"]) for b in lb["benchmarks"]})


if __name__ == "__main__":
    main()
