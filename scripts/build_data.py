#!/usr/bin/env python3
"""Merge parsed upstream entries + verified metadata + our summaries/tags into
data/papers.json (one record per entry) and CHECK.md (flagged / dropped links).

Inputs (cache dir = $AWESOME_RUA_CACHE, default /data/v-boxiuli/awesome-rua-cache):
  raw_entries.json   from scripts/parse_sources.py
  arxiv_meta.json    from scripts/fetch_arxiv.py
  github_meta.json   from scripts/fetch_github.py
  link_status.json   from scripts/check_links.py
Repo inputs:
  data/hand_labelled.json   hand-assigned taxonomy labels for some works (exact labels from the survey)
  data/summaries.json       our one-sentence summaries {record_id: {"summary": ..., "summary_zh": ..., "stresses": ...}}
  data/granularity.json     A3g control granularity judged by hand {record_id: {"A3g": [...], "note": ...}}; other records
                            get the keyword rule in scripts/taxonomy_rules.py (a3g_source "rules" or "manual")
  data/overrides.json       per-record manual fixes {record_id: {field: value}}; tags judged by hand from the
                            abstract where the keyword rules gave "?" are stored here with tag_source "manual"
"""
import difflib
import json
import os
import re
import sys
from collections import defaultdict
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(__file__))
from taxonomy_rules import tag, primary_section, tag_granularity  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get("AWESOME_RUA_CACHE", "/data/v-boxiuli/awesome-rua-cache")
ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", re.I)
GH_RE = re.compile(r"https?://github\.com/([^/#?]+)/([^/#?]+)")

VENUES = ["ICRA", "IROS", "CoRL", "RSS", "NeurIPS", "ICLR", "ICML", "CVPR", "ICCV", "ECCV", "AAAI", "IJCAI",
          "ACL", "EMNLP", "NAACL", "RA-L", "RAL", "T-RO", "TRO", "HRI", "Humanoids", "CASE", "ISRR", "WACV", "TMLR",
          "Science Robotics", "IJRR", "ACM MM", "KDD", "WWW", "ISER", "ICLR Workshop", "NeurIPS Workshop", "COLM"]
VENUE_RE = re.compile(r"\b(" + "|".join(re.escape(v) for v in VENUES) + r")[\s'’]*(?:20)?(\d\d)\b")


def load(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def norm_title(t):
    t = (t or "").lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def classify(url, label=""):
    u = url.lower()
    lab = (label or "").lower()
    if "arxiv.org" in u:
        return "paper"
    if "github.com" in u:
        return "code"
    if "huggingface.co/datasets/" in u:
        return "dataset"
    if "huggingface.co/papers" in u:
        return "mirror"
    if "huggingface.co/blog" in u:
        return "article"
    if "huggingface.co/spaces/" in u:
        return "demo"
    if "huggingface.co/" in u:
        return "weights"
    if "x.com/" in u or "twitter.com/" in u or "xiaohongshu" in u or "linkedin.com" in u:
        return "post"
    if "youtube.com" in u or "youtu.be" in u or "video.twimg.com" in u or "bilibili.com" in u or u.endswith(".mp4"):
        return "video"
    if u.endswith(".pdf"):
        return "pdf"
    if "lab.noematrix" in u or "/blog" in u or "notion.site" in u or "medium.com" in u or "substack" in u:
        return "article" if "blog" in lab or "report" in lab or not lab else "project"
    if "leaderboard" in u or "leaderboard" in lab:
        return "leaderboard"
    return "project"


def gh_key(url):
    m = GH_RE.match(url)
    if not m or m.group(1) in ("orgs", "topics", "sponsors", "features"):
        return None
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"


def venue_of(hint, meta):
    if hint and not re.match(r"(?i)arxiv", hint) and re.search(r"\d{4}", hint):
        return hint.strip()
    for field in ("journal_ref", "comments"):
        txt = (meta or {}).get(field) or ""
        if re.search(r"(?i)under review|submitted to|in submission", txt):
            continue
        m = VENUE_RE.search(txt)
        if m and re.search(r"(?i)accept|appear|publish|camera|proceedings|conference|journal|oral|spotlight|poster|" + m.group(1), txt):
            ws = " Workshop" if re.search(r"(?i)workshop", txt) else ""
            return f"{m.group(1)} 20{m.group(2)}{ws}"
    return None


def title_matches(up, real, abstract=""):
    a, b = norm_title(up), norm_title(real)
    alias = norm_title(re.split(r"[(:]", up)[0])
    if alias and len(alias) >= 3 and alias.replace(" ", "") in norm_title(abstract).replace(" ", ""):
        return True
    if not a or not b:
        return True
    if a in b or b in a:
        return True
    if difflib.SequenceMatcher(None, a, b).ratio() >= 0.6:
        return True
    head = re.split(r"[:(\-—]", up)[0].strip().lower()
    head_n = norm_title(head)
    return bool(head_n) and len(head_n) >= 3 and head_n in b


MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def last_push(g, fetched):
    """Normalise GitHub API pushed_at or the shields.io relative 'last commit' text to an absolute date."""
    from datetime import date, timedelta
    if g.get("pushed_at"):
        return g["pushed_at"][:10]
    t = (g.get("last_commit_text") or "").lower().strip()
    if not t or "not found" in t or t == "invalid":
        return None
    f = date.fromisoformat(fetched)
    if t == "today":
        return f.isoformat()
    if t == "yesterday":
        return (f - timedelta(days=1)).isoformat()
    m = re.match(r"last (\w+)$", t)
    if m and m.group(1) in DAYS:
        back = (f.weekday() - DAYS.index(m.group(1))) % 7 or 7
        return (f - timedelta(days=back)).isoformat()
    m = re.match(r"(\w+)(?: (\d{4}))?$", t)
    if m and m.group(1) in MONTHS:
        mon = MONTHS.index(m.group(1)) + 1
        yr = int(m.group(2)) if m.group(2) else (f.year if mon <= f.month else f.year - 1)
        return f"{yr:04d}-{mon:02d}"
    return t


def main():
    raw = load(os.path.join(CACHE, "raw_entries.json"), [])
    ameta = load(os.path.join(CACHE, "arxiv_meta.json"), {})
    gmeta = load(os.path.join(CACHE, "github_meta.json"), {})
    lstat = load(os.path.join(CACHE, "link_status.json"), {})
    hand = load(os.path.join(ROOT, "data", "hand_labelled.json"), [])
    summ = load(os.path.join(ROOT, "data", "summaries.json"), {})
    over = load(os.path.join(ROOT, "data", "overrides.json"), {})
    gran = load(os.path.join(ROOT, "data", "granularity.json"), {}).get("labels", {})
    gmeta_l = {k.lower(): v for k, v in gmeta.items()}
    gpath = os.path.join(CACHE, "github_meta.json")
    from datetime import datetime as _dt
    gh_fetched = _dt.fromtimestamp(os.path.getmtime(gpath)).date().isoformat() if os.path.exists(gpath) else None

    check = {"dropped": [], "title_mismatch": [], "bad_links": [], "unverified": [], "repo_issues": []}

    # ---------------------------------------------------------------- group raw entries
    by_arxiv = defaultdict(list)     # primary arxiv id -> entries that are about that paper
    others = []
    for e in raw:
        kind = e["kind_hint"]
        prim = None
        for l in e["links"]:
            m = ARXIV_RE.search(l["url"])
            if m:
                prim = m.group(1)
                break
        if prim and kind in ("paper", "survey", "benchmark", "dataset-paper", "infra-or-benchmark", "perspective"):
            by_arxiv[prim].append(e)
        else:
            others.append(e)
        # secondary arxiv ids referenced by project/demo/dataset/article entries still become paper records
        for i in e["arxiv_ids"]:
            if i != prim or kind not in ("paper", "survey", "benchmark", "dataset-paper", "infra-or-benchmark", "perspective"):
                by_arxiv.setdefault(i, by_arxiv.get(i, []))

    hand_by_url = {h["url"]: h for h in hand}
    records = []

    def links_bucket(entries, own_arxiv=None):
        b = defaultdict(list)
        for e in entries:
            for l in e["links"]:
                c = classify(l["url"], l["label"])
                if c == "paper":
                    m = ARXIV_RE.search(l["url"])
                    if own_arxiv and m and m.group(1) != own_arxiv:
                        continue
                if c == "code":
                    k = gh_key(l["url"])
                    if not k:
                        continue
                    url = f"https://github.com/{k}"
                else:
                    url = l["url"]
                if url not in b[c]:
                    b[c].append(url)
        return dict(b)

    # ---------------------------------------------------------------- paper records
    for aid, entries in by_arxiv.items():
        m = ameta.get(aid, {})
        up_titles = [e["title"] for e in entries if e["title"]]
        rid = f"arxiv:{aid}"
        if m.get("status") != 200 or not m.get("title"):
            check["dropped"].append({"id": rid, "upstream_title": up_titles[:1], "reason": f"arxiv.org/abs status {m.get('status', 'not fetched')}"})
            continue
        if re.search(r"(?i)this (paper|submission) has been withdrawn|withdrawn by", m.get("abstract", "") + (m.get("comments") or "")):
            check["dropped"].append({"id": rid, "upstream_title": up_titles[:1], "reason": "withdrawn on arXiv"})
            continue
        for t in set(up_titles):
            if not title_matches(t, m["title"], m.get("abstract", "")):
                check["title_mismatch"].append({"id": rid, "upstream_title": t, "arxiv_title": m["title"]})
        # also attach code/project from project-type entries that cite this paper as their paper
        related = [e for e in others if aid in e["arxiv_ids"] and e["kind_hint"] in ("project", "tool", "environment", "dataset")]
        lb = links_bucket(entries + related, own_arxiv=aid)
        lb.pop("paper", None)
        upstream = sorted({(e["source"], e["section"]) for e in entries + related})
        kinds = {e["kind_hint"] for e in entries}
        venue = None
        for e in entries:
            venue = venue or venue_of(e.get("venue_hint"), None)
        venue = venue or venue_of(None, m)
        rec = {
            "id": rid, "type": "paper", "title": m["title"], "date": m.get("v1_date"), "venue": venue,
            "arxiv": aid, "authors": m.get("authors", [])[:3] + (["et al."] if len(m.get("authors", [])) > 3 else []),
            "links": {"paper": f"https://arxiv.org/abs/{aid}", **lb},
            "upstream": [{"list": s, "section": sec} for s, sec in upstream],
            "kind_hints": sorted(kinds),
            "_abstract": m.get("abstract", ""),
        }
        h = hand_by_url.get(f"https://arxiv.org/abs/{aid}")
        records.append((rec, h))

    # ---------------------------------------------------------------- non-arXiv records
    merged = {}
    for e in others:
        kind = e["kind_hint"]
        if kind == "related-list":
            t = "related-list"
        elif kind in ("project", "tool", "environment"):
            t = {"project": "project", "tool": "tool", "environment": "environment"}[kind]
        elif kind in ("demo",):
            t = "demo"
        elif kind in ("article", "perspective"):
            t = "article"
        elif kind == "learning":
            t = "learning"
        elif kind == "dataset":
            t = "dataset"
        elif kind in ("benchmark", "infra-or-benchmark"):
            t = "benchmark" if kind == "benchmark" else "project"
        else:
            t = "report"   # paper-like item without an arXiv id
        lb = links_bucket([e])
        code = lb.get("code", [None])[0]
        if t in ("demo",):
            key = "demo:" + norm_title(e["title"])
        elif t in ("project", "tool", "environment") and code:
            key = "gh:" + code.split("github.com/")[1].lower()
        elif t == "report" and code and not lb.get("project"):
            key = "gh:" + code.split("github.com/")[1].lower()
        else:
            key = t + ":" + norm_title(e["title"])
        if key in merged:
            r = merged[key]
            for c, us in lb.items():
                for u in us:
                    if u not in r["links"].setdefault(c, []):
                        r["links"][c].append(u)
            r["upstream"].append({"list": e["source"], "section": e["section"]})
            r["date"] = r["date"] or e.get("date")
            continue
        merged[key] = {
            "id": key, "type": t, "title": e["title"], "date": e.get("date"), "venue": None,
            "links": lb, "upstream": [{"list": e["source"], "section": e["section"]}],
            "author": e.get("author"), "article_type": e.get("article_type"), "demo_tags": e.get("demo_tags"),
            "_upstream_text": e.get("upstream_text", ""),
        }
    # merge draft "paper" rows that are really GitHub projects (Kinex, SenseNova-RoboRSI)
    for key, r in list(merged.items()):
        if r["type"] == "report" and key.startswith("gh:"):
            r["type"] = "project"
    for r in merged.values():
        h = None
        code = (r["links"].get("code") or [None])[0]
        for hh in hand:
            if code and hh["url"].rstrip("/").lower() == code.lower():
                h = hh
        records.append((r, h))

    # non-arXiv "report"/"benchmark" items whose title equals an arXiv paper's title (or its name before
    # the colon) are the same work: merge their links into the paper record.
    pidx = {}
    for rec, h in records:
        if rec["type"] == "paper":
            pidx[norm_title(rec["title"])] = rec
            pidx.setdefault(norm_title(re.split(r":\s", rec["title"])[0]), rec)
    keep = []
    for rec, h in records:
        if rec["type"] in ("report", "benchmark") and norm_title(rec["title"]) in pidx:
            p = pidx[norm_title(rec["title"])]
            for c, us in rec["links"].items():
                for u in us:
                    if u not in p["links"].setdefault(c, []):
                        p["links"][c].append(u)
            p["upstream"] += rec["upstream"]
            continue
        keep.append((rec, h))
    records = keep

    # ---------------------------------------------------------------- enrich: github, links, tags, summaries
    out = []
    summary_inputs = {}
    for rec, h in records:
        rid = rec["id"]
        # GitHub metadata
        gh = []
        for u in rec["links"].get("code", []):
            k = u.split("github.com/")[1]
            g = gmeta_l.get(k.lower())
            if g is None:
                check["unverified"].append({"id": rid, "url": u, "reason": "repo not yet fetched"})
                gh.append({"repo": k})
                continue
            if g.get("status") == 404:
                check["repo_issues"].append({"id": rid, "url": u, "reason": "GitHub repo not found (404)"})
                continue
            gh.append({"repo": g.get("canonical") or k, "stars": g.get("stars"), "stars_text": g.get("stars_text"),
                       "pushed_at": g.get("pushed_at"), "last_commit_text": g.get("last_commit_text"),
                       "archived": g.get("archived"), "license": g.get("license"), "via": g.get("source"),
                       "last_push": last_push(g, gh_fetched), "fetched": gh_fetched})
        rec["github"] = gh
        rec["links"]["code"] = [f"https://github.com/{g['repo']}" for g in gh]
        # other links
        for c in list(rec["links"].keys()):
            if c in ("paper", "code"):
                continue
            keep = []
            for u in rec["links"][c]:
                s = lstat.get(u)
                if s is None:
                    check["unverified"].append({"id": rid, "url": u, "reason": "not checked"})
                    keep.append(u)
                    continue
                st = s.get("status")
                if st == 200:
                    keep.append(u)
                elif c in ("post", "video") and st in (401, 403, 429, 400, 402):
                    check["unverified"].append({"id": rid, "url": u, "reason": f"HTTP {st} to automated client (bot-blocked host); kept"})
                    keep.append(u)
                elif st in (202, 403, 429, 999) or str(st).startswith("error:"):
                    check["unverified"].append({"id": rid, "url": u, "reason": f"{st} from this server (blocked/unreachable/rate-limited); kept, please verify manually"})
                    keep.append(u)
                else:
                    check["bad_links"].append({"id": rid, "title": rec["title"], "url": u, "status": st, "action": "link removed"})
            rec["links"][c] = keep
        rec["links"] = {k: v for k, v in rec["links"].items() if v}
        if rec["type"] != "paper" and not rec["links"]:
            check["dropped"].append({"id": rid, "upstream_title": [rec["title"]], "reason": "no working link left (all returned 404)"})
            continue
        # taxonomy tags
        upsecs = [u["section"] for u in rec["upstream"]]
        text_abs = rec.pop("_abstract", None)
        up_text = rec.pop("_upstream_text", "")
        summary_inputs[rid] = {"title": rec["title"], "type": rec["type"], "abstract": text_abs,
                               "background": None if text_abs is not None else up_text,
                               "link_descriptions": [lstat.get(u, {}).get("description") for c in rec["links"].values()
                                                     for u in (c if isinstance(c, list) else [c]) if lstat.get(u, {}).get("description")][:2]}
        s = summ.get(rid, {})
        if text_abs is not None:
            tags, topics = tag(rec["title"], text_abs, upsecs)
        else:
            tags, topics = tag(rec["title"], s.get("summary", "") + " " + (s.get("tag_text") or ""), upsecs)
        rec["tags"] = tags
        rec["tag_source"] = "auto"
        if h:
            rec["tags"] = {a: [x.strip() for x in h[a].split(",")] for a in ("A1", "A2", "A3", "A4", "A5")}
            rec["tag_source"] = "hand"
            rec["hand"] = {k: h[k] for k in ("name", "year", "decision_model", "evaluated_on", "group")}
        rec["topics"] = sorted(topics)
        rec["summary"] = s.get("summary")
        if s.get("summary_zh"):
            rec["summary_zh"] = s["summary_zh"]
        if s.get("stresses"):
            rec["stresses"] = s["stresses"]
        rec["summary_source"] = "ours (from arXiv abstract)" if text_abs is not None else "ours"
        if not rec["summary"] and text_abs:
            rec["summary"] = extractive(text_abs)
            rec["summary_source"] = "extractive (abstract sentence)"
        rec["section"] = primary_section(rec, text_abs or "")
        # curated as self-improving but the keyword rules found no locus: say "?" rather than a wrong ∅
        if rec["section"] == "selfimprove" and rec["tag_source"] == "auto" and rec["tags"]["A5"] == ["∅"]:
            rec["tags"]["A5"] = ["?"]
        rec.update(over.get(rid, {}))
        set_granularity(rec, gran, text_abs if text_abs is not None else s.get("summary", "") + " " + up_text)
        out.append(rec)

    # records added by hand that are not in the upstream lists (data/extra_records.json, same schema as papers.json)
    seen = {r["id"] for r in out}
    for rec in load(os.path.join(ROOT, "data", "extra_records.json"), []):
        if rec["id"] not in seen:
            s_extra = summ.get(rec["id"], {})
            rec.setdefault("summary", s_extra.get("summary"))
            if s_extra.get("summary_zh"):
                rec.setdefault("summary_zh", s_extra["summary_zh"])
            if s_extra.get("stresses"):
                rec.setdefault("stresses", s_extra["stresses"])
            rec.update(over.get(rec["id"], {}))
            set_granularity(rec, gran, rec.get("summary") or "")
            out.append(rec)
    out.sort(key=lambda r: (r.get("date") or "0000"), reverse=True)
    json.dump(out, open(os.path.join(ROOT, "data", "papers.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(check, open(os.path.join(CACHE, "check.json"), "w"), indent=1, ensure_ascii=False)
    for r in out:
        if r["id"] in summary_inputs: summary_inputs[r["id"]]["section"] = r["section"]
    json.dump(summary_inputs, open(os.path.join(CACHE, "summary_inputs.json"), "w"), indent=1, ensure_ascii=False)
    from collections import Counter
    print("records", len(out), Counter(r["type"] for r in out))
    print({k: len(v) for k, v in check.items()})


def set_granularity(rec, gran, text):
    """tags["A3g"]: hand label from data/granularity.json, else the keyword rule."""
    g = gran.get(rec["id"])
    if g:
        order = ["Skill", "Program", "Motion", "n/a", "?"]
        rec["tags"]["A3g"] = sorted(g["A3g"], key=order.index)
        rec["a3g_source"] = "manual"
        rec["a3g_note"] = g.get("note")
    else:
        rec["tags"]["A3g"] = tag_granularity(rec["title"], text or "", (rec["tags"].get("A3") or ["S2"])[0], rec["section"])
        rec["a3g_source"] = "rules"


def extractive(abstract):
    sents = re.split(r"(?<=[.!?])\s+", abstract)
    pick = next((s for s in sents if re.search(r"(?i)\bwe (propose|present|introduce|develop|build)", s)), sents[0] if sents else "")
    pick = re.sub(r"(?i)^(in this (paper|work|study),?\s*|to (address|tackle|bridge) (this|these) \w+,?\s*)", "", pick)
    pick = re.sub(r"(?i)^we (propose|present|introduce|develop|build)\s+", lambda m: m.group(1).capitalize() + "s ", pick)
    words = pick.split()
    return " ".join(words[:40]) + ("…" if len(words) > 40 else "")


if __name__ == "__main__":
    main()


def write_check_md():
    """Render CHECK.md (dropped / flagged links) from the last build_data run."""
    c = json.load(open(os.path.join(CACHE, "check.json")))
    recs = {r["id"]: r for r in json.load(open(os.path.join(ROOT, "data", "papers.json")))}
    L = ["# Link and metadata check\n",
         "Generated by `scripts/build_data.py`. arXiv pages were fetched from arxiv.org/abs (≤1 req/s), GitHub repos via the "
         "GitHub API (first 55, unauthenticated limit) and shields.io afterwards, other links with a GET (≤1 req/s per host).\n"]
    L.append(f"## Dropped entries ({len(c['dropped'])})\n")
    L += [f"- `{d['id']}` {', '.join(d['upstream_title'])} — {d['reason']}" for d in c["dropped"]] or ["- none"]
    L.append(f"\n## Links removed (HTTP 404 / gone) ({len(c['bad_links'])})\n")
    L += [f"- {d['title']} — <{d['url']}> → {d['status']}" for d in c["bad_links"]] or ["- none"]
    L.append(f"\n## GitHub repositories not found ({len(c['repo_issues'])})\n")
    L += [f"- `{d['id']}` <{d['url']}> — {d['reason']}" for d in c["repo_issues"]] or ["- none"]
    L.append(f"\n## Title differs from the upstream list ({len(c['title_mismatch'])})\n")
    L.append("The README always uses the title from arxiv.org. Most differences are system names used as aliases.\n")
    L += [f"- `{d['id']}` upstream: *{d['upstream_title']}* → arXiv: *{d['arxiv_title']}*" for d in c["title_mismatch"]]
    unv = [d for d in c["unverified"] if "not checked" not in d["reason"] and "not yet fetched" not in d["reason"]]
    L.append(f"\n## Kept but not verifiable from this server ({len(unv)})\n")
    L.append("These links did not return 200 to an automated client (bot-blocking, rate limits or network reachability) and were kept; please verify by hand.\n")
    L += [f"- {recs.get(d['id'], {}).get('title', d['id'])} — <{d['url']}> ({d['reason']})" for d in unv]
    nc = [d for d in c["unverified"] if "not checked" in d["reason"] or "not yet fetched" in d["reason"]]
    L.append(f"\n## Not checked ({len(nc)})\n")
    L += [f"- <{d['url']}>" for d in nc] or ["- none"]
    unk = [r for r in recs.values() if any("?" in (r.get("tags", {}).get(a) or []) for a in ("A1", "A3", "A5"))]
    L.append(f"\n## Taxonomy tags left as \"?\" ({len(unk)})\n")
    L.append("Judged by hand from the full abstract (or the project/demo text when there is no paper); the source gives no "
             "information for these axes. Please send the label if you know it.\n")
    L += [f"- `{r['id']}` {r['title']} — " + ", ".join(f"{a} ?" for a in ("A1", "A3", "A5") if "?" in (r["tags"].get(a) or []))
          + (f" ({r['tag_note']})" if r.get("tag_note") else "") for r in unk] or ["- none"]
    ug = [r for r in recs.values() if "?" in (r.get("tags", {}).get("A3g") or [])]
    L.append(f"\n## Control granularity (A3g) left as \"?\" ({len(ug)})\n")
    L.append("Judged by hand from the full abstract (or the project/demo text); the source does not say what one agent decision "
             "commands. Please send the label if you know it.\n")
    L += [f"- `{r['id']}` {r['title']} — A3g ?" + (f" ({r['a3g_note']})" if r.get("a3g_note") else "") for r in ug] or ["- none"]
    open(os.path.join(ROOT, "CHECK.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__" and os.environ.get("WRITE_CHECK", "1") == "1":
    write_check_md()
