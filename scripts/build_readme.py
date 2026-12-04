#!/usr/bin/env python3
"""Render README.md, README_zh.md and TAXONOMY_INDEX(_zh).md from data/papers.json.

    python3 scripts/build_readme.py

Never edit README.md by hand: edit data/*.json (or the strings below) and rebuild.
Figures in assets/ are drawn by scripts/make_figures.py from the same data.
Inputs: data/papers.json, data/core_systems.md (verbatim hand-labelled tables),
        data/leaderboard.json (numbers quoted from papers / official leaderboards).
"""
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date
from urllib.parse import quote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TODAY = os.environ.get("AWESOME_RUA_DATE", date.today().isoformat())

# categorical palette (validated reference order; light surface), shared with scripts/make_figures.py
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SVG_CATS = [  # (section keys, label en, label zh)
    (("taxonomy", "foundations"), "Methods (by taxonomy)", "方法（按分类）"),
    (("selfimprove",), "Self-improvement & RSI", "自我改进与 RSI"),
    (("training",), "Training RUA models", "训练 RUA 模型"),
    (("safety",), "Safety & recovery", "安全与恢复"),
    (("multirobot",), "Multi-robot & mobile", "多机器人与移动"),
    (("benchmarks",), "Benchmarks", "基准"),
    (("datasets",), "Datasets", "数据集"),
    (("surveys", "articles"), "Surveys & perspectives", "综述与观点"),
]

A3_ORDER = ["S2", "S2→S1", "S1→S2", "S2▷S1", "n/a"]
A5_ORDER = ["∅", "Ctx", "Har", "W", "Co", "?", "n/a"]
A1_ORDER = ["T", "C", "N", "S", "?", "n/a"]

L = {
    "en": {
        "title": "Awesome Robot-Use Agents",
        "tagline": "Papers, code and benchmarks on foundation-model agents that operate robots through tools, programs and feedback.",
        "nav_groups": [
            ("Overview", [("Definition", "definition"), ("Taxonomy", "taxonomy-at-a-glance"), ("Core systems", "core-rua-systems")]),
            ("Papers", [("By taxonomy", "papers-by-taxonomy"), ("Self-improvement", "self-improvement--rsi"), ("Training", "training-open-rua-models"),
                        ("Safety", "safety--recovery"), ("Multi-robot & mobile", "multi-robot--mobile"), ("Surveys", "related-surveys")]),
            ("Evaluation", [("Benchmarks", "benchmarks"), ("Leaderboard", "leaderboard-snapshot"), ("Reporting", "how-to-report-results")]),
            ("Resources", [("Weights", "open-models--weights"), ("Harnesses & tools", "open-source-harnesses--tools"), ("Datasets", "datasets"),
                           ("Articles", "articles--perspectives"), ("Demos", "social-demos")]),
        ],
        "why": [
            "Titles and first-version dates are taken from arxiv.org. Repositories were checked with the GitHub API or shields.io and other links with an HTTP request; dead links were removed and are listed in [CHECK.md](CHECK.md).",
            "Each paper has three tags: A1 action interface, A3 control hierarchy and A5 improvement locus. **Bold** tags were checked by hand ({n_hand} core systems), plain tags were judged by hand from the abstract, and `code` tags come from [keyword rules](scripts/taxonomy_rules.py).",
            "The [leaderboard snapshot](#leaderboard-snapshot) only quotes published numbers and gives the information level (I0–I3) when the source states it.",
            "All of it is generated from [`data/papers.json`](data/papers.json). [`scripts/update.py`](scripts/update.py) searches arXiv for new candidates and puts them in a review queue.",
        ],
        "fig": {
            "banner": "Awesome Robot-Use Agents. An agent (model and harness) acts through an interface (tools, code, skills) on a robot and reads back tool returns and observations.",
            "timeline": ("Papers per month by first arXiv version",
                         "Papers per month from 2025 and per year before that, by first arXiv version and stacked by section. Pins mark the earliest hand-checked core system in each period."),
            "rua_loop": ("Diagram of one robot-use agent step: harness with model, interface, world, and the return path",
                         "One step of a robot-use agent and where P1 to P4 apply."),
            "taxonomy_map": ("Five-axis taxonomy tree with the number of papers for each label",
                             "Papers per label. A paper has one A3 and one A5 label and can have several A1, A2 and A4 labels."),
            "a3_a5_heatmap": ("Heat map of paper counts, A5 improvement locus by A3 control hierarchy",
                              "A3 × A5 counts over all tagged papers. Hand-checked, hand-judged and keyword tags are pooled; the table below has the same numbers."),
            "benchmarks": ("Bubble grid of benchmarks by period and co-occurring topic tag",
                           "Benchmarks per period. The lower rows count benchmarks that also carry another topic tag."),
            "leaderboard_robodojo": ("Dot chart of RoboDojo official leaderboard agent entries, average score and success rate",
                                     "Agent entries on the official RoboDojo board, simulation track (accessed {d}). The board does not state information levels."),
            "top_repos": ("Bar chart of the most-starred repositories in the list",
                          "The 15 repositories in Harnesses & tools with the most GitHub stars on {d}."),
            "open_weights": ("Unit chart of open checkpoints by year, coloured by section",
                             "Hugging Face checkpoints linked from the list, by year of the work that released them."),
        },
        "matrix_table": "Show the counts as a table",
        "h": {"definition": "Definition", "taxonomy": "Taxonomy at a glance", "core": "Core RUA systems",
              "papers": "Papers by taxonomy", "selfimprove": "Self-improvement & RSI", "training": "Training open RUA models",
              "safety": "Safety & recovery", "multirobot": "Multi-robot & mobile", "benchmarks": "Benchmarks",
              "leaderboard": "Leaderboard snapshot", "weights": "Open models & weights", "tools": "Open-source harnesses & tools",
              "datasets": "Datasets", "articles": "Articles & perspectives", "demos": "Social demos", "surveys": "Related surveys",
              "report": "How to report results", "contrib": "Contributing", "ack": "Acknowledgements", "cite": "Citation",
              "license": "License", "contents": "Contents"},
        "show": "Show {n} entries",
        "idx_title": "Taxonomy index of all tagged papers", "idx_intro": "Generated by `scripts/build_readme.py` from `data/papers.json`. Keyword tags come from `scripts/taxonomy_rules.py`; hand-checked core systems and tags judged by hand from the abstract are marked. Back to [README](README.md).",
        "idx_cols": "| Label | Papers | Most recent |",
        "foundations": "Foundations", "foundations_intro": "Earlier work that robot-use agents build on: LLM planning and program synthesis, VLA policies used as System-1 skills, digital agents and sim-to-real.",
        "by_a5": "By improvement locus (A5)", "by_a3": "Index by control hierarchy (A3)", "by_a1": "Index by action interface (A1)",
        "matrix": "Paper counts by improvement locus (rows) and control hierarchy (columns), over all tagged papers.",
        "papers_intro": "Method papers that are not in one of the sections below, grouped first by what improves with experience (A5) and then by who moves the robot (A3). Papers whose improvement locus is the harness (Har), the weights (W) or both (Co) are listed in full under [Self-improvement & RSI](#self-improvement--rsi) and [Training](#training-open-rua-models). The two tables at the end count every paper by A3 and by A1 and link to the full lists in [TAXONOMY_INDEX.md](TAXONOMY_INDEX.md).",
        "a5_names": {"∅": "∅ · nothing improves (fixed agent)", "Ctx": "Ctx · context, memory or skill store improves",
                     "Har": "Har · the harness improves", "W": "W · the weights improve", "Co": "Co · model and harness co-evolve",
                     "?": "? · improves with experience, but the abstract does not say where",
                     "n/a": "n/a · axis does not apply (survey, benchmark, dataset, simulator, hardware)"},
        "a3_names": {"S2": "S2 · agent only", "S2→S1": "S2→S1 · agent calls a learned skill", "S1→S2": "S1→S2 · agent on demand",
                     "S2▷S1": "S2▷S1 · agent reviews / steers the policy",
                     "n/a": "n/a · no agent control hierarchy (survey, benchmark, dataset, simulator, hardware, end-to-end policy)"},
        "a1_names": {"T": "T · tool calls", "C": "C · code / programs", "N": "N · native stack (terminal, ROS 2)",
                     "S": "S · learned-skill (VLA) invocation", "?": "? · not determinable from the abstract",
                     "n/a": "n/a · axis does not apply (survey, benchmark, dataset, simulator, hardware, end-to-end policy)"},
        "elsewhere": "{n} more papers with this locus are listed in full under [{sec}](#{anchor}).",
        "selfimprove_intro": "Agents whose skills, memory, harness or weights change with experience, including recursive self-improvement (RSI) of the harness. Grouped by improvement locus.",
        "training_intro": "Supervised fine-tuning, reinforcement learning and distillation of models for robot use; many of them release weights.",
        "safety_intro": "Safety guardrails, attacks and red-teaming, verification, failure detection and recovery.",
        "multirobot_intro": "Multi-robot coordination, and robot-use agents on mobile, legged, humanoid and aerial platforms.",
        "mr_sub": ("Multi-robot coordination", "Mobile, legged, humanoid & aerial"),
        "bench_intro": "Benchmarks, arenas and evaluation suites. *What it stresses* says what each one mainly tests.",
        "bench_cols": "| Benchmark | Date | What it stresses | Links |",
        "lb_intro": "Numbers are quoted from the cited paper abstract or the official leaderboard page (accessed {d}) and are not recomputed. Rows with different information levels (I0–I3) or task subsets are not comparable; do not rank across them. `n/d` means the level cannot be determined from the source.",
        "lb_cols": "| System | Score | Metric | Task subset | Info level | Source |",
        "weights_intro": "Open checkpoints released with robot-use agent papers and projects. Each Hugging Face link was checked to resolve.",
        "weights_cols": "| Weights | Released with | Links |",
        "tools_intro": "Harnesses, runtimes, MCP servers, simulators and utilities. ★ is the star count from the GitHub API or shields.io on {d}; the badges are live.",
        "tools_cols": "| Project | Kind | What it does | ★ | Last push | Links |",
        "tool_kinds": {"project": "harness / framework", "tool": "tool / utility", "environment": "environment / sandbox"},
        "datasets_intro": "Datasets of robot-use trajectories, tool calls and demonstrations, and dataset papers.",
        "datasets_cols": "| Dataset | Date | What it contains | Links |",
        "articles_intro": "Blog posts, perspective papers, evaluation reports and talks.",
        "art_sub": ("Blogs, reports & talks", "Perspective & position papers"),
        "demos_intro": "Demonstrations of general-purpose agents driving robots, mostly posted on X. They are reported by their authors and not peer-reviewed.",
        "demos_cols": "| Demo | Date | Platform · task | What happens | Links |",
        "surveys_intro": "Surveys and reviews of agentic, embodied and robot-use systems.",
        "report_intro": "Published RUA numbers are often not comparable because systems get different amounts of task information. We suggest giving the information level and the metric with every number:",
        "tag_legend": "Tags: **bold** with ✔︎ = checked by hand ({n_hand} core systems). Plain = judged by hand from the full abstract where the keyword rules could not decide ({n_manual} records, `tag_source: manual` in the data). `code` = assigned from the abstract by the keyword rules in [`scripts/taxonomy_rules.py`](scripts/taxonomy_rules.py); treat these as a first guess and send corrections. `n/a` = the axis does not apply (surveys, benchmarks, datasets, simulators, hardware, end-to-end policies). `?` = the abstract does not say.",
    },
    "zh": {
        "title": "Awesome Robot-Use Agents（机器人使用智能体，RUA）",
        "tagline": "收录通过工具、程序和反馈操作机器人的基础模型智能体，包括论文、代码和基准。",
        "nav_groups": [
            ("概览", [("定义", "定义"), ("分类法", "分类法速览"), ("核心系统", "核心-rua-系统")]),
            ("论文", [("按分类", "按分类法组织的论文"), ("自我改进", "自我改进与-rsi"), ("训练", "训练开放-rua-模型"), ("安全", "安全与恢复"),
                      ("多机器人与移动", "多机器人与移动平台"), ("综述", "相关综述")]),
            ("评测", [("基准", "基准"), ("排行榜", "排行榜快照"), ("报告方式", "如何报告结果")]),
            ("资源", [("权重", "开放模型与权重"), ("开源工具", "开源-harness-与工具"), ("数据集", "数据集"), ("文章", "文章与观点"), ("社区演示", "社区演示")]),
        ],
        "why": [
            "论文标题和首版日期取自 arxiv.org。代码仓库用 GitHub API 或 shields.io 检查，其他链接用 HTTP 请求检查；失效链接已删除，记录在 [CHECK.md](CHECK.md)。",
            "每篇论文有三个标签：A1 动作接口、A3 控制层级、A5 改进位置。**粗体**标签经过人工核对（{n_hand} 个核心系统），普通文本是读摘要后人工判定的，`代码体`标签由[关键词规则](scripts/taxonomy_rules.py)自动给出。",
            "[排行榜快照](#排行榜快照)只引用已发表的数字；来源写明信息等级（I0–I3）时一并列出。",
            "全部内容由 [`data/papers.json`](data/papers.json) 生成。[`scripts/update.py`](scripts/update.py) 会在 arXiv 上检索新论文，放进待审队列。",
        ],
        "fig": {
            "banner": "Awesome Robot-Use Agents。智能体（模型加 harness）通过接口（工具、代码、技能）操作机器人，再读回工具返回和观测。",
            "timeline": ("按 arXiv 首版日期统计的每月论文数",
                         "2025 年起按月、此前按年统计的论文数（arXiv 首版日期），按章节堆叠。标注点是每个时段里最早的人工核对核心系统。"),
            "rua_loop": ("机器人使用智能体的一步：含模型的 harness、接口、外部世界，以及返回路径",
                         "机器人使用智能体的一步，以及 P1 到 P4 各自对应的位置。"),
            "taxonomy_map": ("五轴分类树，附每个标签的论文数", "每个标签的论文数。每篇论文只有一个 A3 和一个 A5 标签，A1、A2、A4 可以有多个。"),
            "a3_a5_heatmap": ("热力图：A5 改进位置 × A3 控制层级的论文数",
                              "全部已标注论文的 A3 × A5 计数，人工核对、人工判定和关键词标签合并统计；下方表格是同一组数字。"),
            "benchmarks": ("气泡图：各时段的基准数量，以及同时带有其他主题标签的基准", "各时段的基准数量。下面几行统计同时带有其他主题标签的基准。"),
            "leaderboard_robodojo": ("点图：RoboDojo 官方榜单上智能体条目的平均分和成功率",
                                     "RoboDojo 官方榜单仿真赛道的智能体条目（访问于 {d}）。榜单没有给出信息等级。"),
            "top_repos": ("条形图：列表中 GitHub 星标最多的仓库", "开源工具一节中 GitHub 星标最多的 15 个仓库（{d} 的数据）。"),
            "open_weights": ("单位图：按年份统计的公开权重，按所属章节着色", "列表中链接的 Hugging Face 权重，按发布它的工作的年份统计。"),
        },
        "matrix_table": "以表格查看",
        "h": {"definition": "定义", "taxonomy": "分类法速览", "core": "核心 RUA 系统", "papers": "按分类法组织的论文",
              "selfimprove": "自我改进与 RSI", "training": "训练开放 RUA 模型", "safety": "安全与恢复", "multirobot": "多机器人与移动平台",
              "benchmarks": "基准", "leaderboard": "排行榜快照", "weights": "开放模型与权重", "tools": "开源 harness 与工具",
              "datasets": "数据集", "articles": "文章与观点", "demos": "社区演示", "surveys": "相关综述", "report": "如何报告结果",
              "contrib": "参与贡献", "ack": "致谢", "cite": "引用", "license": "许可证", "contents": "目录"},
        "show": "展开 {n} 条",
        "idx_title": "全部已标注论文的分类索引", "idx_intro": "由 `scripts/build_readme.py` 根据 `data/papers.json` 生成。关键词标签来自 `scripts/taxonomy_rules.py`；人工核对的核心系统和读摘要后人工判定的标签都有标注。返回 [README](README_zh.md)。",
        "idx_cols": "| 标签 | 论文数 | 最新 |",
        "foundations": "基础工作", "foundations_intro": "RUA 所依赖的早期工作：LLM 规划与程序生成、作为 System-1 技能的 VLA 策略、数字智能体和 sim-to-real。",
        "by_a5": "按改进位置（A5）", "by_a3": "按控制层级索引（A3）", "by_a1": "按动作接口索引（A1）",
        "matrix": "全部已标注论文按改进位置（行）和控制层级（列）计数。",
        "papers_intro": "不属于下面各专题的方法论文。先按随经验改进的部分（A5）分组，再按由谁驱动机器人（A3）分组。改进位置是 harness（Har）、权重（W）或两者（Co）的论文，完整条目在[自我改进与 RSI](#自我改进与-rsi)和[训练](#训练开放-rua-模型)两节。最后两张表按 A3 和 A1 统计全部论文，完整列表见 [TAXONOMY_INDEX_zh.md](TAXONOMY_INDEX_zh.md)。",
        "a5_names": {"∅": "∅ · 不改进（固定智能体）", "Ctx": "Ctx · 上下文、记忆或技能库改进", "Har": "Har · harness 改进",
                     "W": "W · 模型权重改进", "Co": "Co · 模型与 harness 共同演化",
                     "?": "? · 会随经验改进，但摘要没有说明改进位置",
                     "n/a": "n/a · 不适用（综述、基准、数据集、仿真器、硬件）"},
        "a3_names": {"S2": "S2 · 仅智能体", "S2→S1": "S2→S1 · 智能体调用学习到的技能", "S1→S2": "S1→S2 · 按需调用智能体",
                     "S2▷S1": "S2▷S1 · 智能体审查 / 引导策略",
                     "n/a": "n/a · 无智能体控制层级（综述、基准、数据集、仿真器、硬件、端到端策略）"},
        "a1_names": {"T": "T · 工具调用", "C": "C · 代码 / 程序", "N": "N · 原生软件栈（终端、ROS 2）",
                     "S": "S · 调用学习到的技能（VLA）", "?": "? · 摘要中无法判断",
                     "n/a": "n/a · 不适用（综述、基准、数据集、仿真器、硬件、端到端策略）"},
        "elsewhere": "另有 {n} 篇这一类的论文，完整条目在[{sec}](#{anchor})。",
        "selfimprove_intro": "技能、记忆、harness 或权重会随经验变化的智能体，包括对 harness 的递归自我改进（RSI）。按改进位置分组。",
        "training_intro": "用监督微调、强化学习和蒸馏训练面向机器人使用的模型，其中不少公开了权重。",
        "safety_intro": "安全护栏、攻击与红队测试、验证、失败检测与恢复。",
        "multirobot_intro": "多机器人协作，以及移动、足式、人形和空中平台上的机器人使用智能体。",
        "mr_sub": ("多机器人协作", "移动、足式、人形与空中平台"),
        "bench_intro": "基准、竞技场和评测套件。“考察重点”一列说明每个基准主要测什么。",
        "bench_cols": "| 基准 | 日期 | 考察重点 | 链接 |",
        "lb_intro": "数字直接引自所列论文的摘要或官方榜单页面（访问于 {d}），没有重新计算。信息等级（I0–I3）或任务子集不同的行不能相互比较，请不要跨行排名。`n/d` 表示从来源无法判断信息等级。",
        "lb_cols": "| 系统 | 分数 | 指标 | 任务子集 | 信息等级 | 来源 |",
        "weights_intro": "随机器人使用智能体论文和项目发布的公开权重。每个 Hugging Face 链接都确认可以打开。",
        "weights_cols": "| 权重 | 所属工作 | 链接 |",
        "tools_intro": "Harness、运行时、MCP 服务器、仿真器和工具。★ 是 {d} 从 GitHub API 或 shields.io 取得的数字；徽章实时更新。",
        "tools_cols": "| 项目 | 类型 | 功能 | ★ | 最近推送 | 链接 |",
        "tool_kinds": {"project": "harness / 框架", "tool": "工具", "environment": "环境 / 沙盒"},
        "datasets_intro": "机器人使用轨迹、工具调用和示范数据集，以及数据集论文。",
        "datasets_cols": "| 数据集 | 日期 | 内容 | 链接 |",
        "articles_intro": "博客、观点论文、评测报告和讲座。",
        "art_sub": ("博客、报告与讲座", "观点与立场论文"),
        "demos_intro": "通用智能体操作机器人的演示，大多发在 X 上，由作者自己发布，未经同行评审。",
        "demos_cols": "| 演示 | 日期 | 平台 · 任务 | 内容 | 链接 |",
        "surveys_intro": "关于智能体、具身系统和机器人使用系统的综述。",
        "report_intro": "已发表的 RUA 数字常常不能直接比较，因为各系统拿到的任务信息不一样。建议每个数字都注明信息等级和指标：",
        "tag_legend": "标签说明：**粗体**加 ✔︎ 表示人工核对（{n_hand} 个核心系统）；普通文本表示关键词规则判断不了、读完整摘要后人工判定（{n_manual} 条，数据中为 `tag_source: manual`）；`代码体`表示由 [`scripts/taxonomy_rules.py`](scripts/taxonomy_rules.py) 根据摘要自动给出，只作初步参考，欢迎指正。`n/a` 表示该轴不适用（综述、基准、数据集、仿真器、硬件、端到端策略）；`?` 表示摘要里没有相关信息。",
    },
}

DEF_EN = """A robot-use agent (RUA) is a tuple (M, H, I, W): a foundation model M runs inside a harness H, acts through an interface I (tool calls, programs, skills), and closes the loop on what the world W returns. Compared with end-to-end VLA policies, Code-as-Policies and task planners, an RUA has four properties:

| | Property | Meaning |
|---|---|---|
| **P1** | Actions are programs | one decision is a tool call or a program over an interface, not a motor command at a fixed rate |
| **P2** | The loop closes over returns | the agent reads tool returns and new observations before deciding again |
| **P3** | The agent chooses what to observe | it moves cameras, queries perception tools and checks state on demand |
| **P4** | Improvement can live outside the weights | skills, code libraries, memory and the harness itself can improve with experience |"""

DEF_ZH = """机器人使用智能体（RUA）是一个四元组 (M, H, I, W)：基础模型 M 运行在 harness H 中，通过接口 I（工具调用、程序、技能）行动，并根据外部世界 W 的返回形成闭环。与端到端 VLA 策略、Code-as-Policies 和任务规划器相比，RUA 有四个性质：

| | 性质 | 含义 |
|---|---|---|
| **P1** | 动作即程序 | 一次决策是对接口的一次工具调用或一段程序，而不是固定频率的电机指令 |
| **P2** | 闭环建立在返回之上 | 智能体先读取工具返回和新的观测，再做下一次决策 |
| **P3** | 智能体决定观察什么 | 它按需移动相机、调用感知工具、检查状态 |
| **P4** | 改进可以发生在权重之外 | 技能、代码库、记忆乃至 harness 本身都能随经验改进 |"""

TAX_EN = """| Axis | Question | Labels |
|---|---|---|
| **A1 Action interface** | What is one decision? | T tool call · C code cell or program · N native stack (terminal, ROS 2) · S learned-skill (VLA) invocation |
| **A2 Perception & grounding** | How do pixels become quantities? | I returned images · P perception tools · G metric geometry · Tc touch |
| **A3 Control hierarchy** | Who moves the robot now? | S2 agent only · S2→S1 agent calls a skill · S1→S2 agent on demand · S2▷S1 agent reviews the policy |
| **A4 Memory & context** | What persists? | H episode history · D demonstrations · E experience · L skill or code library |
| **A5 Improvement locus** | What changes with experience? | ∅ nothing · Ctx context or store · Har harness · W weights · Co model and harness co-evolve |"""

TAX_ZH = """| 轴 | 问题 | 标签 |
|---|---|---|
| **A1 动作接口** | 一次决策是什么？ | T 工具调用 · C 代码单元或程序 · N 原生软件栈（终端、ROS 2） · S 调用学习到的技能（VLA） |
| **A2 感知与落地** | 像素如何变成数量？ | I 返回图像 · P 感知工具 · G 度量几何 · Tc 触觉 |
| **A3 控制层级** | 现在由谁驱动机器人？ | S2 仅智能体 · S2→S1 智能体调用技能 · S1→S2 按需调用智能体 · S2▷S1 智能体审查策略 |
| **A4 记忆与上下文** | 什么会被保留？ | H 回合历史 · D 示范 · E 经验 · L 技能或代码库 |
| **A5 改进位置** | 什么随经验改变？ | ∅ 无 · Ctx 上下文或存储 · Har harness · W 权重 · Co 模型与 harness 共同演化 |"""


REPORT_TABLE = {
    "en": """| Level | The agent receives |
|---|---|
| **I0** | instruction, sensors and generic tools only |
| **I1** | + task-agnostic skills |
| **I2** | + in-domain skills, prompts or demonstrations |
| **I3** | + privileged state, resets, or revision on the test tasks |

Metrics: pass@1, unbiased pass@k, pass^k (all k trials succeed), cumulative coverage CC_R over R revision rounds, the paraphrase gap, cost per success and wall-clock latency. Give the task subset and the number of episodes, and do not rank numbers from different levels together.

Reporting card, to copy into a paper or PR:

```text
System:            <name>            Model(s): <decision model / skill policy>
Taxonomy:          A1=<T|C|N|S>  A2=<I|P|G|Tc>  A3=<S2|S2→S1|S1→S2|S2▷S1>  A4=<H|D|E|L>  A5=<∅|Ctx|Har|W|Co>
Benchmark/subset:  <benchmark, task subset, #episodes, seeds>
Information level: <I0|I1|I2|I3>  (what skills, prompts, demos, privileged state or revisions were given)
Metric:            <pass@1 | pass@k | pass^k | CC_R>  = <number>
Cost & latency:    <$ or tokens per success>, <wall-clock per episode>
```""",
    "zh": """| 等级 | 智能体获得的信息 |
|---|---|
| **I0** | 仅指令、传感器与通用工具 |
| **I1** | + 与任务无关的技能 |
| **I2** | + 领域内技能、提示或示范 |
| **I3** | + 特权状态、重置，或在测试任务上的修订 |

指标：pass@1、无偏 pass@k、pass^k（k 次全部成功）、R 轮修订后的累计覆盖率 CC_R、改写差距（paraphrase gap）、每次成功的成本和实际耗时。请写明任务子集和回合数，不同等级的数字不要放在一起排名。

报告卡，可直接贴到论文或 PR 里：

```text
System:            <name>            Model(s): <decision model / skill policy>
Taxonomy:          A1=<T|C|N|S>  A2=<I|P|G|Tc>  A3=<S2|S2→S1|S1→S2|S2▷S1>  A4=<H|D|E|L>  A5=<∅|Ctx|Har|W|Co>
Benchmark/subset:  <benchmark, task subset, #episodes, seeds>
Information level: <I0|I1|I2|I3>  (what skills, prompts, demos, privileged state or revisions were given)
Metric:            <pass@1 | pass@k | pass^k | CC_R>  = <number>
Cost & latency:    <$ or tokens per success>, <wall-clock per episode>
```""",
}

CONTRIB = {
    "en": """1. Add or fix a record in [`data/papers.json`](data/papers.json) (or add the arXiv id to `data/review_queue.json` and run `python3 scripts/update.py --accept <id>`).
2. Write a one-line summary in your own words and, if you can, A1–A5 labels.
3. Run `python3 scripts/build_readme.py` (and `scripts/make_figures.py` if the counts changed) and open a PR with the regenerated files.
4. Only add public work that can be checked. Leaderboard numbers must come from a paper or an official leaderboard, with a link, metric, subset and, if known, information level.

Maintainers refresh metadata with `scripts/fetch_arxiv.py`, `scripts/fetch_github.py` and `scripts/check_links.py` (rate-limited and cached), then run `scripts/build_data.py`, `scripts/build_readme.py` and `scripts/make_figures.py` (needs matplotlib and scipy). `scripts/update.py` searches arXiv for new candidates with queries such as "robot-use agent", "coding agent robot", "harness robot manipulation" and "embodied agent tool use", and puts them in a review queue.""",
    "zh": """1. 在 [`data/papers.json`](data/papers.json) 中新增或修正条目（或把 arXiv id 加入 `data/review_queue.json` 后运行 `python3 scripts/update.py --accept <id>`）。
2. 用自己的话写一句摘要，能给的话再加上 A1–A5 标签。
3. 运行 `python3 scripts/build_readme.py`（数量有变化时再运行 `scripts/make_figures.py`），把重新生成的文件一起提交 PR。
4. 只收录公开、可以核实的工作。排行榜数字必须出自论文或官方榜单，并附上链接、指标、子集，以及能确定时的信息等级。

维护者先用 `scripts/fetch_arxiv.py`、`scripts/fetch_github.py`、`scripts/check_links.py`（限速并缓存）刷新元数据，再运行 `scripts/build_data.py`、`scripts/build_readme.py` 和 `scripts/make_figures.py`（需要 matplotlib 和 scipy）。`scripts/update.py` 用 “robot-use agent”“coding agent robot”“harness robot manipulation”“embodied agent tool use” 等查询在 arXiv 上找新论文，放进待审队列。""",
}

ACK = {
    "en": """This list started from two community lists. We reuse their facts (titles, links, dates) and write our own summaries and tags. Thanks to their maintainers and contributors:

- [kairunwen/Awesome-Robot-Use-Agent](https://github.com/kairunwen/Awesome-Robot-Use-Agent): articles, papers, open-source projects, social demos, datasets and benchmarks. Licensed under the MIT License (Copyright (c) the Awesome-Robot-Use-Agent contributors); the MIT notice applies to any material reused from it.
- [visitworld123/Awesome-Robot-Use-Agent](https://github.com/visitworld123/Awesome-Robot-Use-Agent): papers on general-purpose RUAs, dual-system architectures, self-evolving agents, runtimes and multi-robot coordination (no license stated; only bibliographic facts and links are reused).
- The term *robot-use agent* follows Phillip Isola's essay [Robot-Use Agents](https://web.mit.edu/phillipi/www/writing/robot-use-agents.html).

Related awesome lists: {related}""",
    "zh": """本列表起步于两个社区列表。我们复用其中的事实信息（标题、链接、日期），摘要和标签由我们自己撰写。感谢它们的维护者和贡献者：

- [kairunwen/Awesome-Robot-Use-Agent](https://github.com/kairunwen/Awesome-Robot-Use-Agent)：文章、论文、开源项目、社区演示、数据集和基准。采用 MIT 许可证（Copyright (c) the Awesome-Robot-Use-Agent contributors），复用其内容的部分适用该 MIT 声明。
- [visitworld123/Awesome-Robot-Use-Agent](https://github.com/visitworld123/Awesome-Robot-Use-Agent)：通用 RUA、双系统架构、自我演化智能体、运行时和多机器人协作方面的论文（未声明许可证，只复用书目信息和链接）。
- *robot-use agent* 一词沿用 Phillip Isola 的文章 [Robot-Use Agents](https://web.mit.edu/phillipi/www/writing/robot-use-agents.html)。

相关 awesome 列表：{related}""",
}



# ---------------------------------------------------------------- helpers
def a5k(r):
    v = (r["tags"].get("A5") or ["∅"])[0]
    return v if v == "n/a" else re.split(r"[ /]", v)[0]


def a3k(r):
    v = (r["tags"].get("A3") or ["S2"])[0].split(" ")[0]
    return v if v in A3_ORDER else "S2"


def anchor(text):
    a = text.strip().lower()
    a = re.sub(r"[^\w\- \u4e00-\u9fff]", "", a)
    return a.replace(" ", "-")


def short_name(title):
    head = re.split(r":\s", title)[0]
    if len(head) <= 48:
        return head
    w = title.split()
    return " ".join(w[:7]) + "…"


def esc(t):
    return (t or "").replace("|", "\\|").replace("\n", " ")


def badge(label, msg, color, url, logo=None):
    q = lambda s: quote(s.replace("-", "--").replace("_", "__"), safe="")
    src = f"https://img.shields.io/badge/{q(label)}-{q(msg)}-{color}"
    return f"[![{label}]({src})]({url})"


def stars_badge(repo, label="Code"):
    return f"[![{label}](https://img.shields.io/github/stars/{repo}?label={label}&logo=github)](https://github.com/{repo})"


def link_badges(r, max_code=1):
    out = []
    lk = r.get("links", {})
    if r.get("arxiv"):
        out.append(badge("arXiv", r["arxiv"], "b31b1b", lk["paper"], "arxiv"))
    elif lk.get("pdf"):
        out.append(badge("Paper", "PDF", "b31b1b", lk["pdf"][0]))
    for g in r.get("github", [])[:max_code]:
        out.append(stars_badge(g["repo"]))
    if lk.get("project"):
        out.append(badge("Project", "page", "1f6feb", lk["project"][0]))
    if lk.get("weights"):
        out.append(badge("HF", "weights", "ffbf00", lk["weights"][0]))
    if lk.get("dataset"):
        out.append(badge("HF", "data", "ff9d00", lk["dataset"][0]))
    if lk.get("leaderboard"):
        out.append(badge("Leaderboard", "live", "6250d6", lk["leaderboard"][0]))
    if not r.get("arxiv") and not lk.get("project"):
        for c in ("article", "post", "video"):
            if lk.get(c):
                out.append(badge({"article": "Blog", "post": "Post", "video": "Video"}[c], "link", "555555", lk[c][0]))
                break
    return " ".join(out)


def tag_str(r, axes=("A1", "A3", "A5")):
    # hand-checked core systems: **bold** ✔︎ · judged by hand from the abstract: plain text · keyword rules: `code`
    t = r.get("tags", {})
    src = r.get("tag_source")
    hand = src == "hand"
    parts = []
    for a in axes:
        v = ",".join(t.get(a) or []) or "–"
        parts.append(f"{a} **{v}**" if hand else f"{a} {v}" if src == "manual" else f"{a} `{v}`")
    s = " · ".join(parts)
    return f"<sub>{s}{' ✔︎' if hand else ''}</sub>"


def primary_url(r):
    lk = r.get("links", {})
    for c in ("paper", "project", "code", "article", "pdf", "post", "leaderboard", "video", "dataset", "weights"):
        if lk.get(c):
            return lk[c] if isinstance(lk[c], str) else lk[c][0]
    return ""


def meta_str(r):
    bits = [r.get("date") or "n.d."]
    if r.get("venue"):
        bits.append(f"*{r['venue']}*")
    return " · ".join(bits)


def entry(r):
    # the title is linked only when no paper badge carries the link (keeps the README < 512 KB)
    title = f"**{r['title']}**" if r.get("arxiv") else f"**[{r['title']}]({primary_url(r)})**"
    summ = r.get("summary") or ""
    return f"- {title} <sub>{meta_str(r)}</sub><br>{link_badges(r)}<br>{summ} {tag_str(r)}"


def details(items, lang, open_=False, threshold=12):
    body = "\n".join(items)
    if len(items) <= threshold:
        return body + "\n"
    return f"<details{' open' if open_ else ''}><summary><b>{L[lang]['show'].format(n=len(items))}</b></summary>\n\n{body}\n\n</details>\n"


def sort_date(rs):
    return sorted(rs, key=lambda r: r.get("date") or "0000", reverse=True)


def xesc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def figure(lang, name, d=None):
    """README block for one figure drawn by scripts/make_figures.py (same SVG for EN and ZH)."""
    alt, cap = L[lang]["fig"][name]
    return (f'<p align="center"><img src="assets/{name}.svg" alt="{xesc(alt)}" width="900"></p>\n'
            f'<p align="center"><sub>{xesc(cap.format(d=d))}</sub></p>\n')


# ---------------------------------------------------------------- README
INDEX_OUT = {}
SRC_MARK = {"en": {"hand": " · hand-checked", "manual": " · judged by hand"},
            "zh": {"hand": " · 人工核对", "manual": " · 人工判定"}}
CORE_ZH = {
    'Labels follow the taxonomy above; "Evaluated on" is as reported by each paper.': "标签遵循上方分类法（以下表格为人工核对的标注）；“Evaluated on” 为各论文自述的评测设置。",
    "### Precursors: language-model planning and program synthesis": "### 先导工作：语言模型规划与程序合成",
    "### Hierarchical reasoning over learned skills": "### 基于学习技能的分层推理",
    "### Agent harnesses over primitives": "### 基于原语的智能体 harness",
    "### Native-stack and infrastructure layers": "### 原生软件栈与基础设施层",
    "### Self-improving and trained robot-use agents": "### 自我改进与经训练的机器人使用智能体",
}


def build(lang, recs, leaderboard, core_md):
    S = L[lang]
    H = S["h"]
    papers = [r for r in recs if r["type"] in ("paper", "report")]
    sec = defaultdict(list)
    for r in recs:
        sec[r["section"]].append(r)
    n_papers = len([r for r in recs if r["type"] == "paper"])
    n_proj = len(sec["tools"])
    n_bench = len(sec["benchmarks"])
    weights = []
    seen_w = set()
    for r in recs:
        for u in r.get("links", {}).get("weights", []):
            k = urlparse(u).path.strip("/")
            if k.lower() in seen_w:
                continue
            seen_w.add(k.lower())
            weights.append((k, u, r))
    n_demo = len(sec["demos"])
    n_art = len([r for r in recs if r["section"] == "articles"])
    n_data = len(sec["datasets"])
    md = []
    other = "[中文](README_zh.md)" if lang == "en" else "[English](README.md)"
    n_hand = sum(1 for r in recs if r.get("tag_source") == "hand")
    md.append('<div align="center">\n')
    md.append(f'<img src="assets/banner.svg" alt="{xesc(S["fig"]["banner"])}" width="900">\n')
    if lang == "zh":
        md.append(f"{S['title']}：{S['tagline']}\n")
    b = [
        "[![Awesome](https://awesome.re/badge-flat2.svg)](https://awesome.re)",
        f"![Papers](https://img.shields.io/badge/papers-{n_papers}-b31b1b?style=flat-square)",
        f"![Projects](https://img.shields.io/badge/projects-{n_proj}-24292f?style=flat-square&logo=github)",
        f"![Benchmarks](https://img.shields.io/badge/benchmarks-{n_bench}-6250d6?style=flat-square)",
        f"![Open weights](https://img.shields.io/badge/open%20weights-{len(weights)}-ffbf00?style=flat-square)",
        f"![Demos](https://img.shields.io/badge/demos-{n_demo}-1baf7a?style=flat-square)",
        f"![Updated](https://img.shields.io/badge/updated-{TODAY.replace('-', '--')}-2a78d6?style=flat-square)",
        "![License: CC0](https://img.shields.io/badge/license-CC0--1.0-lightgrey?style=flat-square)",
    ]
    md.append(" ".join(b) + "\n")
    md.append("<br>\n".join(f"**{g}** &nbsp; " + " · ".join(f"[{t}](#{a})" for t, a in items) for g, items in S["nav_groups"]) + "\n")
    md.append(("English · " + other if lang == "en" else other + " · 中文") + "\n")
    md.append("</div>\n")
    md.extend(f"- {w.format(n_hand=n_hand)}" for w in S["why"])
    md.append("")
    md.append(figure(lang, "timeline"))

    # Definition / taxonomy
    md.append(f"## {H['definition']}\n")
    md.append((DEF_EN if lang == "en" else DEF_ZH) + "\n")
    md.append(figure(lang, "rua_loop"))
    md.append(f"## {H['taxonomy']}\n")
    md.append((TAX_EN if lang == "en" else TAX_ZH) + "\n")
    md.append(figure(lang, "taxonomy_map"))
    md.append(S["tag_legend"].format(n_hand=n_hand, n_manual=sum(1 for r in recs if r.get("tag_source") == "manual")) + "\n")
    # matrix: figure, with the same counts as a table underneath
    tagged = [r for r in recs if r["type"] in ("paper", "report") and r.get("tags")]
    md.append(figure(lang, "a3_a5_heatmap"))
    md.append(f"<details><summary>{S['matrix_table']}</summary>\n")
    md.append(S["matrix"] + "\n")
    md.append("| A5 \\ A3 | " + " | ".join(A3_ORDER) + " | Σ |")
    md.append("|---|" + "---:|" * (len(A3_ORDER) + 1))
    for a5 in A5_ORDER:
        row = [sum(1 for r in tagged if a5k(r) == a5 and a3k(r) == a3) for a3 in A3_ORDER]
        if not sum(row) and a5 in ("?", "n/a"):
            continue
        md.append(f"| **{a5}** | " + " | ".join(str(x) for x in row) + f" | {sum(row)} |")
    md.append("\n</details>\n")

    # Core systems (verbatim)
    md.append(f"## {H['core']}\n")
    core_txt = core_md.strip()
    if lang == "zh":   # translate headings only; the hand-labelled tables stay byte-identical
        for en, zh in CORE_ZH.items():
            core_txt = core_txt.replace(en, zh)
    md.append(core_txt + "\n")

    # Papers by taxonomy
    md.append(f"## {H['papers']}\n")
    md.append(S["papers_intro"] + "\n")
    md.append(f"### {S['by_a5']}\n")
    tax = sec["taxonomy"]
    for a5 in A5_ORDER:
        group = [r for r in tax if a5k(r) == a5]
        elsewhere = [r for r in papers if r["section"] != "taxonomy" and a5k(r) == a5]
        if not group and not elsewhere:
            continue
        md.append(f"#### {S['a5_names'][a5]}\n")
        for a3 in A3_ORDER:
            g = sort_date([r for r in group if a3k(r) == a3])
            if not g:
                continue
            md.append(f"**{S['a3_names'][a3]}** ({len(g)})\n")
            md.append(details([entry(r) for r in g], lang))
        if elsewhere and a5 in ("Har", "W", "Co"):
            bysec = defaultdict(list)
            for r in elsewhere:
                bysec[r["section"]].append(r)
            for s_, rs in bysec.items():
                if s_ not in H:
                    continue
                md.append(S["elsewhere"].format(sec=H[s_], anchor=anchor(H[s_]), n=len(rs)) + "\n")
    fnd = sort_date(sec["foundations"])
    if fnd:
        md.append(f"### {S['foundations']} ({len(fnd)})\n")
        md.append(S["foundations_intro"] + "\n")
        md.append(details([entry(r) for r in fnd], lang))
    # indices: compact table here, full lists in TAXONOMY_INDEX(.md|_zh.md) to keep README < 512 KB
    idx_file = "TAXONOMY_INDEX.md" if lang == "en" else "TAXONOMY_INDEX_zh.md"
    idx_md = [f"# {S['idx_title']}\n", S["idx_intro"] + "\n"]
    for axis, key, order, names in (("A3", "by_a3", A3_ORDER, S["a3_names"]), ("A1", "by_a1", A1_ORDER, S["a1_names"])):
        md.append(f"### {S[key]}\n")
        md.append(S["idx_cols"])
        md.append("|---|--:|---|")
        idx_md.append(f"## {S[key]}\n")
        for lab in order:
            rs = sort_date([r for r in tagged if lab in [x.split(" ")[0] for x in (r["tags"].get(axis) or [])]])
            if not rs:
                continue
            a = anchor(names[lab])
            recent = " · ".join(f"[{esc(short_name(r['title']))}]({primary_url(r)})" for r in rs[:4])
            md.append(f"| {names[lab]} | [{len(rs)}]({idx_file}#{a}) | {recent} |")
            idx_md.append(f"### {names[lab]}\n")
            idx_md.append("\n".join(f"- [{r['title']}]({primary_url(r)}) <sub>{r.get('date') or ''} · A1 {','.join(r['tags'].get('A1') or [])} · A3 {','.join(r['tags'].get('A3') or [])} · A5 {','.join(r['tags'].get('A5') or [])}{SRC_MARK[lang].get(r.get('tag_source'), '')}</sub>" for r in rs) + "\n")
        md.append("")
    INDEX_OUT[lang] = "\n".join(idx_md)

    # Self-improvement
    md.append(f"## {H['selfimprove']}\n")
    md.append(S["selfimprove_intro"] + "\n")
    si = sec["selfimprove"]
    for a5 in ["Co", "Har", "W", "Ctx", "∅", "?", "n/a"]:
        g = sort_date([r for r in si if a5k(r) == a5])
        if g:
            md.append(f"#### {S['a5_names'][a5]} ({len(g)})\n")
            md.append(details([entry(r) for r in g], lang))
    # Training
    md.append(f"## {H['training']}\n")
    md.append(S["training_intro"] + "\n")
    md.append(details([entry(r) for r in sort_date(sec["training"])], lang))
    # Safety
    md.append(f"## {H['safety']}\n")
    md.append(S["safety_intro"] + "\n")
    md.append(details([entry(r) for r in sort_date(sec["safety"])], lang))
    # Multi-robot
    md.append(f"## {H['multirobot']}\n")
    md.append(S["multirobot_intro"] + "\n")
    mr = sec["multirobot"]
    multi = [r for r in mr if "multirobot" in r.get("topics", [])]
    mob = [r for r in mr if "multirobot" not in r.get("topics", [])]
    for name, g in zip(S["mr_sub"], (multi, mob)):
        if g:
            md.append(f"#### {name} ({len(g)})\n")
            md.append(details([entry(r) for r in sort_date(g)], lang))

    # Benchmarks
    md.append(f"## {H['benchmarks']}\n")
    md.append(S["bench_intro"] + "\n")
    md.append(figure(lang, "benchmarks"))
    rows = [S["bench_cols"], "|---|---|---|---|"]
    for r in sort_date(sec["benchmarks"]):
        stress = r.get("stresses") or r.get("summary") or ""
        rows.append(f"| **[{esc(short_name(r['title']))}]({primary_url(r)})** | {r.get('date') or 'n.d.'} | {esc(stress)} | {link_badges(r)} |")
    md.append(details(rows[2:], lang, threshold=10).replace("<summary>", "<summary>", 1) if False else "")
    md.append(f"<details open><summary><b>{S['show'].format(n=len(rows) - 2)}</b></summary>\n\n" + "\n".join(rows) + "\n\n</details>\n")

    # Leaderboard
    md.append(f"## {H['leaderboard']}\n")
    md.append(S["lb_intro"].format(d=leaderboard.get("accessed", TODAY)) + "\n")
    md.append(figure(lang, "leaderboard_robodojo", leaderboard.get("accessed", TODAY)))
    for bench in leaderboard.get("benchmarks", []):
        md.append(f"#### {bench['name']}\n")
        if bench.get("note"):
            md.append(f"<sub>{bench['note']}</sub>\n")
        md.append(S["lb_cols"])
        md.append("|---|---:|---|---|:---:|---|")
        for e in bench["entries"]:
            md.append(f"| {esc(e['system'])} | {esc(e['score'])} | {esc(e['metric'])} | {esc(e['subset'])} | {e.get('info_level', 'n/d')} | [{esc(e['source_label'])}]({e['source_url']}) |")
        md.append("")

    # Weights
    md.append(f"## {H['weights']}\n")
    md.append(S["weights_intro"] + "\n")
    md.append(figure(lang, "open_weights"))
    rows = [S["weights_cols"], "|---|---|---|"]
    for k, u, r in sorted(weights, key=lambda x: x[2].get("date") or "", reverse=True):
        code = f" · [code](https://github.com/{r['github'][0]['repo']})" if r.get("github") else ""
        rows.append(f"| [`{esc(k)}`]({u}) | [{esc(short_name(r['title']))}]({primary_url(r)}) <sub>{r.get('date') or ''}</sub> | [{'paper' if r.get('arxiv') else 'page'}]({primary_url(r)}){code} |")
    md.append("\n".join(rows) + "\n")

    # Tools
    md.append(f"## {H['tools']}\n")
    md.append(S["tools_intro"].format(d=TODAY) + "\n")
    tools = sec["tools"]
    fetched = max((r.get("github") or [{}])[0].get("fetched") or "" for r in tools) or TODAY
    md.append(figure(lang, "top_repos", fetched))

    def stars_num(r):
        g = (r.get("github") or [{}])[0]
        if g.get("stars") is not None:
            return g["stars"]
        t = str(g.get("stars_text") or "0").lower().replace(",", "")
        try:
            return float(t[:-1]) * 1000 if t.endswith("k") else float(t)
        except ValueError:
            return 0

    for kind in ("project", "tool", "environment"):
        g = sorted([r for r in tools if r["type"] == kind], key=stars_num, reverse=True)
        if not g:
            continue
        md.append(f"#### {S['tool_kinds'][kind]} ({len(g)})\n")
        rows = [S["tools_cols"], "|---|---|---|--:|---|---|"]
        for r in g:
            gh = (r.get("github") or [{}])[0]
            st = gh.get("stars") if gh.get("stars") is not None else (gh.get("stars_text") or "–")
            push = gh.get("last_push") or "–"
            name = f"**[{esc(r['title'])}]({primary_url(r)})**"
            if r.get("tag_source") == "hand":
                name += f"<br>{tag_str(r, ('A1', 'A2', 'A3', 'A4', 'A5'))}"
            rows.append(f"| {name} | {S['tool_kinds'][kind]} | {esc(r.get('summary') or '')} | {st} | {push} | {link_badges(r)} |")
        md.append(details(rows[:2] + rows[2:], lang, open_=True, threshold=40) if False else
                  f"<details open><summary><b>{S['show'].format(n=len(g))}</b></summary>\n\n" + "\n".join(rows) + "\n\n</details>\n")

    # Datasets
    md.append(f"## {H['datasets']}\n")
    md.append(S["datasets_intro"] + "\n")
    rows = [S["datasets_cols"], "|---|---|---|---|"]
    for r in sort_date(sec["datasets"]):
        rows.append(f"| **[{esc(short_name(r['title']))}]({primary_url(r)})** | {r.get('date') or 'n.d.'} | {esc(r.get('summary') or '')} | {link_badges(r)} |")
    md.append("\n".join(rows) + "\n")

    # Articles
    md.append(f"## {H['articles']}\n")
    md.append(S["articles_intro"] + "\n")
    arts = sec["articles"]
    blogs = sort_date([r for r in arts if r["type"] in ("article", "learning")])
    pers = sort_date([r for r in arts if r["type"] in ("paper", "report")])
    md.append(f"#### {S['art_sub'][0]} ({len(blogs)})\n")
    lines = []
    for r in blogs:
        who = f", {r['author']}" if r.get("author") else ""
        typ = f" · *{r['article_type']}*" if r.get("article_type") else (" · *Talk*" if r["type"] == "learning" else "")
        lines.append(f"- **[{r['title']}]({primary_url(r)})**{who} <sub>{r.get('date') or 'n.d.'}{typ}</sub><br>{r.get('summary') or ''}")
    md.append("\n".join(lines) + "\n")
    md.append(f"#### {S['art_sub'][1]} ({len(pers)})\n")
    md.append(details([entry(r) for r in pers], lang))

    # Demos
    md.append(f"## {H['demos']}\n")
    md.append(S["demos_intro"] + "\n")
    rows = [S["demos_cols"], "|---|---|---|---|---|"]
    for r in sort_date(sec["demos"]):
        tags = " · ".join(t.replace("Task: ", "") for t in (r.get("demo_tags") or []))
        lk = r.get("links", {})
        bl = []
        if lk.get("post"):
            bl.append(f"[Post]({lk['post'][0]})")
        if lk.get("video"):
            bl.append(f"[Video]({lk['video'][0]})")
        for g in r.get("github", [])[:1]:
            bl.append(f"[Code](https://github.com/{g['repo']})")
        if lk.get("project"):
            bl.append(f"[Page]({lk['project'][0]})")
        rows.append(f"| **{esc(r['title'])}** | {r.get('date') or 'n.d.'} | {esc(tags)} | {esc(r.get('summary') or '')} | {' · '.join(bl)} |")
    md.append(f"<details><summary><b>{S['show'].format(n=len(rows) - 2)}</b></summary>\n\n" + "\n".join(rows) + "\n\n</details>\n")

    # Surveys
    md.append(f"## {H['surveys']}\n")
    md.append(S["surveys_intro"] + "\n")
    md.append(details([entry(r) for r in sort_date(sec["surveys"])], lang))

    # Report card
    md.append(f"## {H['report']}\n")
    md.append(S["report_intro"] + "\n")
    md.append(REPORT_TABLE[lang] + "\n")
    md.append(f"## {H['contrib']}\n")
    md.append(CONTRIB[lang] + "\n")
    md.append(f"## {H['ack']}\n")
    rel = " · ".join(f"[{r['title']}]({primary_url(r)})" for r in recs if r["type"] == "related-list")
    md.append(ACK[lang].format(related=rel) + "\n")
    md.append(f"## {H['license']}\n")
    md.append("[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) for our own text and data; material reused from kairunwen/Awesome-Robot-Use-Agent remains under its MIT License.\n"
              if lang == "en" else "我们自己撰写的文字与数据采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)；复用自 kairunwen/Awesome-Robot-Use-Agent 的内容仍遵循其 MIT 许可证。\n")
    return "\n".join(md)


def main():
    recs = json.load(open(os.path.join(DATA, "papers.json")))
    lb_path = os.path.join(DATA, "leaderboard.json")
    lb = json.load(open(lb_path)) if os.path.exists(lb_path) else {}
    core = open(os.path.join(DATA, "core_systems.md"), encoding="utf-8").read()
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    for lang, sfx in (("en", ""), ("zh", "_zh")):
        open(os.path.join(ROOT, f"README{sfx}.md"), "w", encoding="utf-8").write(build(lang, recs, lb, core))
        open(os.path.join(ROOT, f"TAXONOMY_INDEX{sfx}.md"), "w", encoding="utf-8").write(INDEX_OUT[lang])
    c = Counter(r["section"] for r in recs)
    print("sections:", dict(c))


if __name__ == "__main__":
    main()
