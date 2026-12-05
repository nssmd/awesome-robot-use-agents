#!/usr/bin/env python3
"""Transparent keyword rules that auto-tag papers on our five axes and topics.

Input text = arXiv title + abstract (lower-cased).  Every rule is a list of
regular expressions; a label fires when ANY of its patterns matches.  Auto tags
are rendered in plain code font in the README, while the 26 hand-checked systems
that were hand-checked keep their exact labels and are rendered in **bold**.

These rules are deliberately simple and auditable: if a tag looks wrong, fix the
pattern here (or add a per-paper override in data/overrides.json) and rebuild.
"""
import re

# ------------------------------------------------------------------ A1 interface
A1_RULES = {
    "T": [r"\btool[- ]?call", r"\bfunction[- ]call", r"\bmcp\b", r"model context protocol",
          r"\btool[- ]use\b", r"\btool[- ]using\b", r"\buses? tools\b", r"\btool librar", r"\btool interface",
          r"\bapi calls?\b", r"\brobot apis?\b", r"\btoolkit of\b", r"\bperception (and|&) control tools",
          r"\btools\b", r"\bprimitives?\b", r"\bapis?\b", r"\bpredefined (actions|skills|capabilities)", r"\batomic actions?"],
    "C": [r"\bcode\b", r"\bcode[- ]as[- ]polic", r"\bprograms?\b", r"\bprogramm", r"\bpython\b",
          r"\bcoding (agent|model|llm)", r"\bscripts?\b", r"\bcode generation\b", r"\bwrites? code"],
    "N": [r"\bros ?2\b", r"\bros\b", r"\bterminal\b", r"\bshell\b", r"\bcommand[- ]line\b", r"\bcli\b",
          r"\bnative (robot )?(software )?stack", r"\bbash\b"],
    "S": [r"\bvla\b", r"\bvlas\b", r"vision[- ]language[- ]action", r"\bπ0", r"\bpi0", r"\bpi-0",
          r"\bdiffusion polic", r"\bvisuomotor polic", r"\blearned (skills?|polic)", r"\blow[- ]level polic",
          r"\bpretrained polic", r"\bgeneralist polic", r"\bskill polic", r"\bworld[- ]action model"],
}

# ------------------------------------------------------------------ A2 perception
A2_RULES = {
    "I": [r"\bimages?\b", r"\bcamera", r"\brgb\b", r"\bvisual (observation|feedback)", r"\bvlms?\b", r"\bmultimodal\b"],
    "P": [r"\bdetect(or|ion)\b", r"\bsegment", r"\bperception (tools?|modules?|apis?)", r"\bgrounding dino",
          r"\bsam ?2?\b", r"\bpose estimat", r"\bopen[- ]vocabulary"],
    "G": [r"\bdepth\b", r"\bpoint clouds?\b", r"\b3d\b", r"\bmetric\b(?! of)", r"\bgeometr", r"\bmesh", r"\bspatial"],
    "Tc": [r"\btactile", r"\btouch\b", r"\bforce[- /](torque|feedback|sensing)", r"\bhaptic"],
}

# ------------------------------------------------------------------ A3 control hierarchy
# evaluated in priority order; first hit wins.  S2 is the default.
A3_RULES = [
    ("S2▷S1", [r"\bpolicy steering\b", r"\bsteer(s|ing)? (a |the )?(vla|polic)", r"\bmonitor(s|ing)? (a |the )?(vla|polic)",
               r"\bsupervis(es|ing|e) (a |the )?(vla|polic)", r"\bcorrect(s|ing)? (a |the )?(vla|polic)",
               r"\bintervene", r"\breview(s|ing)? (the )?(vla|polic)"]),
    ("S1→S2", [r"\bon[- ]demand\b", r"\bwhen (the )?(vla|policy|low-level controller) fails",
               r"\bescalat", r"\bfalls? back to (an? |the )?(llm|vlm|agent|planner)", r"\binvokes? (the )?(llm|vlm) only"]),
    ("S2→S1", [r"\bhierarch", r"\bdual[- ]system", r"\bsystem[- ]?2\b", r"\bhigh[- ]level planner",
               r"\b(invok|call|orchestrat|sequenc|compos)\w* (pre-?trained |learned |low-level )?(vla|skills?|polic)",
               r"\bvla", r"vision[- ]language[- ]action", r"\blow[- ]level polic", r"\bskill polic"]),
]

# ------------------------------------------------------------------ A3g control granularity (sub-axis of A3)
# What one agent decision commands, coarse to fine, named after what consumes it.  Several labels may fire
# (e.g. Program + Motion).
#   Skill    a learned policy or scripted skill consumes it: names a skill, subgoal or plan step, or gives a VLA language
#   Program  an interpreter, planner or solver consumes it: code with control flow or computation, or a declarative
#            specification (value maps, constraints, cost functions, PDDL); one API or tool call is not a program
#   Motion   an executor only converts and executes it: end-effector, base or gripper pose, waypoint or joint command
A3G_ORDER = ["Skill", "Program", "Motion"]
A3G_RULES = {
    "Skill": [r"\bskill librar", r"\bsub-?goals?\b", r"\bsub-?tasks?\b", r"\btask (plan|decompos)", r"\baction primitives?",
              r"\bskill primitives?", r"\bmotion primitives?", r"\bpredefined (skills|actions|primitives)", r"\batomic (skills|actions)",
              r"\b(call|invok|select|sequenc|orchestrat|compos|chain|dispatch)\w* (a |the )?(set of )?(pre-?trained |learned |low-level |robot |"
              r"manipulation |navigation )?(skills?|primitives?|vlas?|polic(y|ies))\b",
              r"\bhigh[- ]level (plans?|actions?|commands?|steps?)\b", r"\blanguage (sub-?tasks?|instructions?|commands?) (to|for) (a |the )?(vla|polic)"],
    "Program": [r"\bcode[- ]as[- ]polic", r"\bcoding (agents?|llms?|models?)\b",
                r"\b(generat|writ|synthesiz|produc|emit)\w* (executable |python |robot |policy |control )?(code|programs?|scripts?)\b",
                r"\bpython (code|programs?|scripts?)\b", r"\bprogram synthesis", r"\bcode generation\b", r"\bpolicy code\b",
                r"\bexecutable (code|programs?)", r"\bpddl\b", r"\bvalue maps?\b", r"\b(constraint|cost) functions?\b"],
    "Motion": [r"\bend[- ]effector (poses?|positions?|targets?|waypoints?|goals?)", r"\bwaypoints?\b", r"\b6-?do?f (poses?|grasps?)",
               r"\bgrasp poses?", r"\btarget poses?", r"\bcartesian (targets?|poses?|commands?|space)", r"\bkeypoint targets?",
               r"\b(outputs?|predicts?|generates?|specif(y|ies)) (a |the )?(trajector(y|ies)|waypoints?|poses?)\b", r"\b2d (paths?|trajector)"],
}
# joint-level patterns also mean Motion, except under S2→S1 / S2▷S1 where they describe the learned skill below the agent
JOINT_RULES = [r"\bjoint (angles?|positions?|torques?|velocit\w*|commands?|targets?|space)", r"\btorque (control|commands?)",
               r"\baction chunks?\b", r"\bcontrol (rate|frequency)", r"\blow[- ]level (actions?|motor commands?|control commands?)",
               r"\bmotor commands?", r"\bcontinuous (robot )?actions?", r"\baction tokens?"]
_A3G = {k: [re.compile(p, re.I) for p in v] for k, v in A3G_RULES.items()}
_JOINT = [re.compile(p, re.I) for p in JOINT_RULES]
NOT_A_CONTROL_SETUP = ("benchmarks", "datasets", "surveys", "related")


def tag_granularity(title, abstract, a3, section):
    """A3g by rule.  n/a when A3 is n/a or the record is a benchmark, dataset or survey.  When the agent hands control
    to a learned skill (S2→S1, S2▷S1), joint-level hits describe that skill and are ignored, and Skill is the default.
    "?" means no rule fired and the abstract has to be read."""
    if a3 == "n/a" or section in NOT_A_CONTROL_SETUP:
        return ["n/a"]
    text = f"{title}. {abstract}".lower()
    hits = [k for k in A3G_ORDER if any(p.search(text) for p in _A3G[k])]
    if a3 in ("S2→S1", "S2▷S1"):
        return hits or ["Skill"]
    if "Motion" not in hits and any(p.search(text) for p in _JOINT):
        hits.append("Motion")
    return hits or ["?"]


# ------------------------------------------------------------------ A4 memory & context
A4_RULES = {
    "H": [r"\bhistory\b", r"\bepisod\w* (memory|context)", r"\bcontext window", r"\bconversation"],
    "D": [r"\bdemonstration"],
    "E": [r"\bexperience", r"\bmemory\b", r"\breflect", r"\blessons?\b", r"\bepisodic memory"],
    "L": [r"\bskill librar", r"\bcode librar", r"\blibrary of (reusable )?(skills|programs|functions)", r"\breusable skills",
          r"\bskill (bank|repository|store)"],
}

# ------------------------------------------------------------------ A5 improvement locus
# evaluated in priority order; first hit wins.  ∅ is the default.
A5_RULES = [
    ("Co", [r"co-?evol", r"\bjointly (improv|optimi|evolv)\w* (the )?(model|weights) and (the )?harness",
            r"\bharness and (the )?(model|weights)\b.*\b(improv|evolv)"]),
    ("Har", [r"\bharness (optimi|evolution|improvement|search|engineering)", r"\bself[- ]modif", r"\brecursive(ly)? self[- ]improv",
             r"\b(rewrites?|edits?|revises?|evolves?|improves?) (its|their) own (code|harness|prompts?|tools?)",
             r"\bmeta[- ]agent", r"\bprompt optimi", r"\bautomated (harness|agent) design", r"\bself[- ]improving harness",
             r"\bauto[- ]?research", r"\bagent(ic)? self[- ]improv"]),
    ("W", [r"\bfine[- ]?tun", r"\bsft\b", r"\bsupervised fine", r"\bdistill", r"\bgrpo\b", r"\bppo\b",
           r"\bpost[- ]?train", r"\btrain(s|ed|ing)? (a|an|our|the)? ?(\d+b|small|compact|open|reasoning|vision-language|multimodal|language)\b",
           r"\breinforcement learning (fine|from|with verifiable)", r"\bwe train\b", r"\brl[- ]?(fine|train)"]),
    ("Ctx", [r"\bmemory\b", r"\bexperience (librar|reuse|replay|accum|bank|pool)", r"\bskill librar", r"\bcode librar",
             r"\blessons?\b", r"\bself[- ]evolv", r"\bself[- ]improv", r"\blifelong", r"\bcontinual", r"\bretriev",
             r"\breflection", r"\baccumulat", r"\bknowledge base"]),
]

# ------------------------------------------------------------------ topics (README sections)
TOPIC_RULES = {
    "survey": [r"^(a |an )?(comprehensive |systematic )?(survey|review)\b", r"\bsurvey\b", r":\s*a (comprehensive |systematic )?review\b"],
    "perspective": [r"\bposition paper\b", r"\bperspective\b", r"\bvision paper\b", r"\bwe argue\b"],
    "benchmark": [r"bench\b", r"benchmark", r"\barena\b", r"\bleaderboard", r"\bevaluation (suite|protocol|framework)",
                  r"\btestbed\b", r"\bexam\b"],
    "dataset": [r"\bdataset\b", r"\bcorpus\b", r"\btrajector(y|ies) data\b"],
    "safety": [r"\bsafe(ty|ly|r)?\b", r"\bjailbreak", r"\bhazard", r"\bharm", r"\bguardrail", r"\badversarial",
               r"\battack", r"\bconstitution", r"\bfailure (recovery|detection|reasoning|explanation)",
               r"\brecover(y|s|ing)? from", r"\berror recovery", r"\bfault", r"\bfailure[- ]aware"],
    "multirobot": [r"\bmulti[- ]robot", r"\bswarm", r"\bfleet", r"\bheterogeneous (robots|teams|agents)",
                   r"\bmulti[- ]agent (robot|system|collab|coordin)", r"\bteam of robots"],
    "mobile": [r"\bmobile manipulat", r"\bnavigat", r"\bquadruped", r"\bhumanoid", r"\bdrones?\b", r"\buavs?\b",
               r"\blegged", r"\bmobile robot", r"\blocomotion", r"\bwhole[- ]body", r"\bautonomous (vehicle|driving)"],
    "training": [r"\bfine[- ]?tun", r"\bsft\b", r"\bdistill", r"\bgrpo\b", r"\breinforcement learning", r"\bpost[- ]?train",
                 r"\bwe train\b", r"\btraining (data|recipe|pipeline|an? )", r"\bopen[- ]weight", r"\brl\b"],
    "selfimprove": [r"\bself[- ]evolv", r"\bself[- ]improv", r"\brecursive", r"\brsi\b", r"\blifelong", r"\bcontinual",
                    r"\bskill librar", r"\bexperience", r"\bmemory\b", r"\bautonomous (data|improvement)", r"\bself[- ]reflect",
                    r"\bautoresearch|\bauto[- ]research"],
}

# Upstream section names are an additional, transparent signal (they are facts about
# where the curators filed the paper, not copied prose).
UPSTREAM_SECTION_TOPICS = [
    (r"Surveys|Related surveys", "survey"),
    (r"Perspectives", "perspective"),
    (r"Benchmark", "benchmark"),
    (r"Dataset", "dataset"),
    (r"Safe Planning|Safety", "safety"),
    (r"Multi-Robot", "multirobot"),
    (r"Self-Evolving|Capability Upgrades|Autonomous Data Collection", "selfimprove"),
]

_c = lambda pats: [re.compile(p, re.I) for p in pats]
_A1 = {k: _c(v) for k, v in A1_RULES.items()}
_A2 = {k: _c(v) for k, v in A2_RULES.items()}
_A3 = [(k, _c(v)) for k, v in A3_RULES]
_A4 = {k: _c(v) for k, v in A4_RULES.items()}
_A5 = [(k, _c(v)) for k, v in A5_RULES]
_TOP = {k: _c(v) for k, v in TOPIC_RULES.items()}


def _hits(rules, text):
    return [k for k, pats in rules.items() if any(p.search(text) for p in pats)]


def _first(rules, text, default):
    for k, pats in rules:
        if any(p.search(text) for p in pats):
            return k
    return default


def tag(title, abstract, upstream_sections=()):
    """Return dict with A1..A5 lists and topic set."""
    text = f"{title}. {abstract}".lower()
    t = {
        "A1": _hits(_A1, text) or ["?"],
        "A2": _hits(_A2, text),
        "A3": [_first(_A3, text, "S2")],
        "A4": _hits(_A4, text),
        "A5": [_first(_A5, text, "∅")],
    }
    title_l = title.lower()
    topics = set()
    for k, pats in _TOP.items():
        target = title_l if k in ("survey", "benchmark", "dataset") else text
        if any(p.search(target) for p in pats):
            topics.add(k)
    for sec in upstream_sections:
        for pat, topic in UPSTREAM_SECTION_TOPICS:
            if re.search(pat, sec):
                topics.add(topic)
    if t["A5"][0] in ("Har", "Co"):
        topics.add("selfimprove")
    if t["A5"][0] == "W":
        topics.add("training")
    return t, topics


# ------------------------------------------------------------------ primary README section
# Each record gets exactly one full entry; the first rule that fires wins.
STRONG_SELF = re.compile(r"self[- ]evolv|self[- ]improv|recursive|\brsi\b|lifelong|continual|autonomous(ly)? improv|"
                         r"skill librar|experience (librar|reuse|accum|bank)", re.I)
SECTION_ORDER = ["core", "taxonomy", "selfimprove", "training", "safety", "multirobot", "benchmarks", "leaderboard",
                 "weights", "tools", "datasets", "articles", "demos", "surveys"]


def primary_section(rec, abstract=""):
    t = rec["type"]
    if t in ("project", "tool", "environment"):
        return "tools"
    if t == "demo":
        return "demos"
    if t in ("article", "learning"):
        return "articles"
    if t == "dataset":
        return "datasets"
    if t == "benchmark":
        return "benchmarks"
    if t == "related-list":
        return "related"
    topics = set(rec.get("topics", []))
    a5 = (rec.get("tags", {}).get("A5") or ["∅"])[0]
    secs = [u["section"] for u in rec.get("upstream", [])]
    if secs and all(re.match(r"Foundations|Sim-to-real", x) for x in secs):
        return "foundations"
    ups = " ".join(u["section"] for u in rec.get("upstream", []))
    if "survey" in topics:
        return "surveys"
    if "perspective" in topics and "benchmark" not in topics:
        return "articles"
    if "benchmark" in topics:
        return "benchmarks"
    if "dataset" in topics:
        return "datasets"
    if a5 in ("Har", "Co") or re.search(r"Self-Evolving|Capability Upgrades", ups) or \
            STRONG_SELF.search(rec["title"] + " " + abstract):
        return "selfimprove"
    if a5.startswith("W"):
        return "training"
    if "safety" in topics:
        return "safety"
    if "multirobot" in topics or "mobile" in topics:
        return "multirobot"
    return "taxonomy"
