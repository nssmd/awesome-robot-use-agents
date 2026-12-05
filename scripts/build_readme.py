#!/usr/bin/env python3
"""Render README.md, README_zh.md, TAXONOMY_INDEX(_zh).md and GALLERY(_zh).md from data/papers.json.

    python3 scripts/build_readme.py

Never edit README.md by hand: edit data/*.json (or the strings below) and rebuild.
Figures in assets/ are drawn by scripts/make_figures.py from the same data.
Inputs: data/papers.json, data/selected.json (hand-picked influential works),
        data/leaderboard.json (numbers quoted from papers / official leaderboards),
        assets/thumbs/<arxiv id>.webp (first figure of each paper, from scripts/fetch_thumbs.py).
"""
import html
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date
from urllib.parse import quote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TODAY = os.environ.get("AWESOME_RUA_DATE", date.today().isoformat())

# categorical palette (validated reference order; light surface); the figures use their own palette in scripts/make_figures.py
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
A3G_ORDER = ["Skill", "Program", "Motion", "?", "n/a"]

L = {
    "en": {
        "title": "Awesome Robot-Use Agents",
        "intro": ("This list collects research on robot-use agents (RUAs): foundation-model agents that operate a robot "
                  "through tool calls, programs and learned skills, and decide again after reading what the robot and its "
                  "sensors return. It covers {n_papers} papers and technical reports, {n_proj} open-source projects, "
                  "{n_w} open model checkpoints and {n_demo} community demonstrations, organized by a five-axis taxonomy "
                  "and by topic, together with leaderboard results and a format for reporting evaluations. "
                  "Last updated {today}."),
        "nav_groups": [
            ("Overview", ["definition", "taxonomy", "selected"]),
            ("Papers", ["papers", "selfimprove", "training", "safety", "multirobot", "surveys"]),
            ("Evaluation", ["benchmarks", "leaderboard", "report"]),
            ("Resources", ["weights", "tools", "datasets", "articles", "demos", "gallery"]),
        ],
        "nav_short": {"definition": "Definition", "taxonomy": "Taxonomy", "selected": "Selected Works", "papers": "By Taxonomy",
                      "selfimprove": "Self-Improvement", "training": "Training", "safety": "Safety",
                      "multirobot": "Multi-Robot and Mobile", "surveys": "Surveys", "benchmarks": "Benchmarks",
                      "leaderboard": "Leaderboards", "report": "Reporting", "weights": "Weights",
                      "tools": "Harnesses and Tools", "datasets": "Datasets", "articles": "Articles", "demos": "Demos", "gallery": "Figure Gallery"},
        "fig": {
            "banner": "Awesome Robot-Use Agents. An agent (model and harness) acts through an interface (tools, code, skills) on a robot and reads back tool returns and observations.",
            "timeline": "Swim-lane timeline of the selected works by group and the most-starred benchmarks, with papers per month",
            "rua_loop": "Diagram of one robot-use agent step: harness with model, interface, world, the return path, and properties P1 to P4",
            "taxonomy_map": "Mind-map of the five-axis taxonomy with the number of papers for each label and selected works as examples",
            "a3_a5_heatmap": "Heat map of paper counts, A5 improvement locus by A3 control hierarchy, with totals",
            "rua_grid": "Three-by-three grid of robot-use agent paradigms: control granularity (skill, program, motion) by feedback loop (open loop, checkpoint feedback, step feedback), with example works; a loop mark shows works that keep improvements across episodes",
            "benchmarks": "Benchmarks per release period, and a bubble grid of the topic tags they share",
            "leaderboard_robodojo": "Dumbbell chart of the RoboDojo official leaderboard agent entries, average score and success rate",
            "top_repos": "Bar chart of the most-starred repositories in the list",
            "open_weights": "Unit chart of open checkpoints by year, coloured by section",
        },
        "matrix_table": "Counts as a table",
        "h": {"definition": "Definition", "taxonomy": "Taxonomy", "selected": "Selected Works",
              "papers": "Papers by Taxonomy", "selfimprove": "Self-Improvement and RSI", "training": "Training Open RUA Models",
              "safety": "Safety and Recovery", "multirobot": "Multi-Robot and Mobile Systems", "benchmarks": "Benchmarks",
              "leaderboard": "Leaderboards", "weights": "Open Models and Weights", "tools": "Open-Source Harnesses and Tools",
              "datasets": "Datasets", "articles": "Articles and Perspectives", "demos": "Community Demonstrations",
              "surveys": "Related Surveys", "report": "How to Report Results", "contrib": "Contributing",
              "ack": "Acknowledgements", "license": "License", "contents": "Contents", "gallery": "Gallery"},
        "more": "Show {n} more",
        "all": "Show all {n}",
        "idx_title": "Taxonomy Index of All Tagged Papers", "idx_intro": "Back to [README](README.md).",
        "idx_cols": "| Label | Papers | Most recent |",
        "foundations": "Foundations", "foundations_intro": "Earlier work that robot-use agents build on: LLM planning and program synthesis, VLA policies used as System-1 skills, digital agents and sim-to-real.",
        "by_a5": "By Improvement Locus (A5)", "by_a3": "Index by Control Hierarchy (A3)", "by_a1": "Index by Action Interface (A1)",
        "by_a3g": "Index by Control Granularity (A3g)",
        "a3g_names": {"Skill": "Skill · skills, subgoals, language to a VLA", "Program": "Program · code and specifications",
                      "Motion": "Motion · end-effector pose, waypoint, joint",
                      "?": "? · the source does not say what one decision commands",
                      "n/a": "n/a · not an agent control setup"},
        "defining": "Defining RUA",
        "grid_intro": "Robot-use agent systems differ in what one agent decision commands (A3g) and in when the agent is called again with execution feedback. In open loop the agent plans or writes the program once and gets no feedback while it runs. With checkpoint feedback it is called again at subgoal boundaries or on failure, after a skill, program or motion segment finishes. With step feedback it observes after every command and decides the next one. An executor's own control loop does not count. Each cell names a paradigm, with works placed there from their abstracts; ↻ marks works that also keep improvements across episodes (A5 is Ctx, Har, W or Co).",
        "grid_corner": "Feedback \\ granularity", "grid_table": "The grid as a table",
        "papers_intro": "Method papers not covered by the topical sections below, grouped by improvement locus (A5) and then by control hierarchy (A3).",
        "a5_names": {"∅": "∅ · nothing improves (fixed agent)", "Ctx": "Ctx · context, memory or skill store improves",
                     "Har": "Har · the harness improves", "W": "W · the weights improve", "Co": "Co · model and harness co-evolve",
                     "?": "? · improves with experience, but the abstract does not say where",
                     "n/a": "n/a · axis does not apply (survey, benchmark, dataset, simulator, hardware)"},
        "a5_heads": {"∅": "Fixed Agent (A5 = ∅)", "Ctx": "Context, Memory or Skill Store Improves (A5 = Ctx)",
                     "Har": "Harness Improves (A5 = Har)", "W": "Weights Improve (A5 = W)",
                     "Co": "Model and Harness Co-Evolve (A5 = Co)", "?": "Improvement Locus Not Stated (A5 = ?)",
                     "n/a": "Not Applicable (A5 = n/a)"},
        "a3_names": {"S2": "S2 · agent only", "S2→S1": "S2→S1 · agent calls a learned skill", "S1→S2": "S1→S2 · agent on demand",
                     "S2▷S1": "S2▷S1 · agent reviews / steers the policy",
                     "n/a": "n/a"},
        "a3_heads": {"S2": "Agent only (A3 = S2)", "S2→S1": "Agent calls a learned skill (A3 = S2→S1)",
                     "S1→S2": "Agent on demand (A3 = S1→S2)", "S2▷S1": "Agent reviews or steers the policy (A3 = S2▷S1)",
                     "n/a": "Not applicable (A3 = n/a)"},
        "a1_names": {"T": "T · tool calls", "C": "C · code / programs", "N": "N · native stack (terminal, ROS 2)",
                     "S": "S · learned-skill (VLA) invocation", "?": "? · not determinable from the abstract",
                     "n/a": "n/a · axis does not apply (survey, benchmark, dataset, simulator, hardware, end-to-end policy)"},
        "elsewhere": "{n} more in [{sec}](#{anchor}).",
        "selfimprove_intro": "Agents whose skills, memory, harness or weights change with experience, including recursive self-improvement (RSI) of the harness.",
        "mr_sub": ("Multi-Robot Coordination", "Mobile, Legged, Humanoid and Aerial Platforms"),
        "lb_official_cols": ("Rank", "Agent", "Organization", "Average score (0–100)", "Success rate (%)"),
        "lb_policy_cols": ("Rank", "Policy", "Organization", "Success rate, clean (%)", "Success rate, randomized (%)"),
        "lb_paper_cols": ("System", "Result", "Metric", "Evaluation subset", "Information level", "Ref."),
        "lb_official": "{b}: Official Leaderboard", "lb_policy": "{b}: Official Leaderboard (Policy Reference)",
        "lb_paper": "{b}: Results Reported in Papers",
        "lb_refs": "References",
        "lb_board_ref": "{b} official leaderboard, {track}. <{url}>, accessed {acc}.",
        "weights_cols": "| Checkpoint | Released with | Date | Links |",
        "tools_cols": "| Project | Description | Stars | Last push | Links |",
        "tool_kinds": {"project": "Harnesses and Frameworks", "tool": "Tools and Utilities", "environment": "Environments and Sandboxes"},
        "datasets_intro": "",
        "art_sub": ("Blogs, Reports and Talks", "Perspective and Position Papers"),
        "blog_cols": "| Title | Author | Date | Type | Summary |",
        "demos_cols": "| Demonstration | Date | Platform | Task | Description | Links |",
        "report_intro": "Give the information level and the metric with every number:",
        "selected_intro": "Influential works picked from the whole list, grouped by design.",
        "lk": {"paper": "Paper", "pdf": "PDF", "code": "Code", "project": "Project", "weights": "Weights", "dataset": "Data",
               "leaderboard": "Leaderboard", "article": "Blog", "post": "Post", "video": "Video"},
        "gallery_intro": "First figure of every listed arXiv paper that has an HTML version, newest first. Back to [README](README.md).",
    },
    "zh": {
        "title": "Awesome Robot-Use Agents（机器人使用智能体）",
        "intro": ("本列表收录机器人使用智能体（robot-use agent，RUA）方面的研究。这类基础模型智能体通过工具调用、程序和学习到的技能操作机器人，"
                  "并在读取机器人与传感器的返回后再做下一步决策。目前收录 {n_papers} 篇论文与技术报告、{n_proj} 个开源项目、"
                  "{n_w} 个公开模型权重和 {n_demo} 个社区演示，按五轴分类法和主题组织，并附排行榜结果和评测报告格式。"
                  "最近更新：{today}。"),
        "nav_groups": [
            ("概览", ["definition", "taxonomy", "selected"]),
            ("论文", ["papers", "selfimprove", "training", "safety", "multirobot", "surveys"]),
            ("评测", ["benchmarks", "leaderboard", "report"]),
            ("资源", ["weights", "tools", "datasets", "articles", "demos", "gallery"]),
        ],
        "nav_short": {"definition": "定义", "taxonomy": "分类法", "selected": "精选工作", "papers": "按分类", "selfimprove": "自我改进",
                      "training": "训练", "safety": "安全", "multirobot": "多机器人与移动平台", "surveys": "综述",
                      "benchmarks": "基准", "leaderboard": "排行榜", "report": "报告方式", "weights": "权重",
                      "tools": "Harness 与工具", "datasets": "数据集", "articles": "文章", "demos": "演示", "gallery": "论文图集"},
        "fig": {
            "banner": "Awesome Robot-Use Agents。智能体（模型加 harness）通过接口（工具、代码、技能）操作机器人，再读回工具返回和观测。",
            "timeline": "泳道时间线：按组排列的精选工作和星标最多的基准，附每月论文数",
            "rua_loop": "机器人使用智能体的一步：含模型的 harness、接口、外部世界、返回路径，以及性质 P1 至 P4",
            "taxonomy_map": "五轴分类思维导图，附每个标签的论文数和作为示例的精选工作",
            "a3_a5_heatmap": "热力图：A5 改进位置 × A3 控制层级的论文数，附合计",
            "rua_grid": "三乘三网格：控制粒度（技能、程序、动作）× 反馈环（开环、检查点反馈、逐步反馈）的机器人使用智能体范式，附示例工作；循环标记表示在回合之间保留改进的工作",
            "benchmarks": "各时段发布的基准数量，以及同时带有其他主题标签的基准（气泡图）",
            "leaderboard_robodojo": "哑铃图：RoboDojo 官方榜单上智能体条目的平均分和成功率",
            "top_repos": "条形图：列表中 GitHub 星标最多的仓库",
            "open_weights": "单位图：按年份统计的公开权重，按所属章节着色",
        },
        "matrix_table": "以表格查看计数",
        "h": {"definition": "定义", "taxonomy": "分类法", "selected": "精选工作", "papers": "按分类法组织的论文",
              "selfimprove": "自我改进与 RSI", "training": "训练开放 RUA 模型", "safety": "安全与恢复", "multirobot": "多机器人与移动平台",
              "benchmarks": "基准", "leaderboard": "排行榜", "weights": "开放模型与权重", "tools": "开源 Harness 与工具",
              "datasets": "数据集", "articles": "文章与观点", "demos": "社区演示", "surveys": "相关综述", "report": "如何报告结果",
              "contrib": "参与贡献", "ack": "致谢", "license": "许可证", "contents": "目录", "gallery": "图集"},
        "more": "展开其余 {n} 条",
        "all": "展开全部 {n} 条",
        "idx_title": "全部已标注论文的分类索引", "idx_intro": "返回 [README](README_zh.md)。",
        "idx_cols": "| 标签 | 论文数 | 最新 |",
        "foundations": "基础工作", "foundations_intro": "RUA 所依赖的早期工作：LLM 规划与程序生成、作为 System-1 技能的 VLA 策略、数字智能体和 sim-to-real。",
        "by_a5": "按改进位置（A5）", "by_a3": "按控制层级索引（A3）", "by_a1": "按动作接口索引（A1）",
        "by_a3g": "按控制粒度索引（A3g）",
        "a3g_names": {"Skill": "Skill · 技能、子目标、给 VLA 的语言指令", "Program": "Program · 代码与规约",
                      "Motion": "Motion · 末端位姿、路径点、关节",
                      "?": "? · 原文没有说明一次决策给出什么",
                      "n/a": "n/a · 不是智能体控制设置"},
        "defining": "RUA 的定义",
        "grid_intro": "机器人使用智能体系统的差别在于：一次决策给出什么（A3g），以及智能体何时带着执行反馈再次被调用。开环时，智能体只规划或编写一次程序，执行中得不到反馈。检查点反馈时，智能体在子目标边界或失败时再次被调用，即一个技能、一段程序或一段动作结束之后。逐步反馈时，智能体每条指令后都观察，再决定下一条。执行器自身的控制环不算。每格是一种范式，示例按摘要放入该格；↻ 表示该工作还在回合之间保留改进（A5 为 Ctx、Har、W 或 Co）。",
        "grid_corner": "反馈 \\ 粒度", "grid_table": "以表格查看网格",
        "papers_intro": "不属于下面各专题的方法论文，先按改进位置（A5）、再按控制层级（A3）分组。",
        "a5_names": {"∅": "∅ · 不改进（固定智能体）", "Ctx": "Ctx · 上下文、记忆或技能库改进", "Har": "Har · harness 改进",
                     "W": "W · 模型权重改进", "Co": "Co · 模型与 harness 共同演化",
                     "?": "? · 会随经验改进，但摘要没有说明改进位置",
                     "n/a": "n/a · 不适用（综述、基准、数据集、仿真器、硬件）"},
        "a5_heads": {"∅": "固定智能体（A5 = ∅）", "Ctx": "上下文、记忆或技能库改进（A5 = Ctx）", "Har": "Harness 改进（A5 = Har）",
                     "W": "模型权重改进（A5 = W）", "Co": "模型与 Harness 共同演化（A5 = Co）",
                     "?": "未说明改进位置（A5 = ?）", "n/a": "不适用（A5 = n/a）"},
        "a3_names": {"S2": "S2 · 仅智能体", "S2→S1": "S2→S1 · 智能体调用学习到的技能", "S1→S2": "S1→S2 · 按需调用智能体",
                     "S2▷S1": "S2▷S1 · 智能体审查 / 引导策略",
                     "n/a": "n/a"},
        "a3_heads": {"S2": "仅智能体（A3 = S2）", "S2→S1": "智能体调用学习到的技能（A3 = S2→S1）",
                     "S1→S2": "按需调用智能体（A3 = S1→S2）", "S2▷S1": "智能体审查或引导策略（A3 = S2▷S1）",
                     "n/a": "不适用（A3 = n/a）"},
        "a1_names": {"T": "T · 工具调用", "C": "C · 代码 / 程序", "N": "N · 原生软件栈（终端、ROS 2）",
                     "S": "S · 调用学习到的技能（VLA）", "?": "? · 摘要中无法判断",
                     "n/a": "n/a · 不适用（综述、基准、数据集、仿真器、硬件、端到端策略）"},
        "elsewhere": "另有 {n} 篇见[{sec}](#{anchor})。",
        "selfimprove_intro": "技能、记忆、harness 或权重会随经验变化的智能体，包括对 harness 的递归自我改进（RSI）。",
        "mr_sub": ("多机器人协作", "移动、足式、人形与空中平台"),
        "lb_official_cols": ("排名", "智能体", "机构", "平均分（0–100）", "成功率（%）"),
        "lb_policy_cols": ("排名", "策略", "机构", "成功率，clean（%）", "成功率，randomized（%）"),
        "lb_paper_cols": ("系统", "结果", "指标", "评测子集", "信息等级", "文献"),
        "lb_official": "{b}：官方榜单", "lb_policy": "{b}：官方榜单（策略参考）",
        "lb_paper": "{b}：论文报告结果",
        "lb_refs": "参考文献",
        "lb_board_ref": "{b} 官方榜单，{track}。<{url}>，访问日期 {acc}。",
        "weights_cols": "| 权重 | 所属工作 | 日期 | 链接 |",
        "tools_cols": "| 项目 | 简介 | 星标 | 最近推送 | 链接 |",
        "tool_kinds": {"project": "Harness 与框架", "tool": "工具", "environment": "环境与沙盒"},
        "datasets_intro": "",
        "art_sub": ("博客、报告与讲座", "观点与立场论文"),
        "blog_cols": "| 标题 | 作者 | 日期 | 类型 | 简介 |",
        "demos_cols": "| 演示 | 日期 | 平台 | 任务 | 内容 | 链接 |",
        "report_intro": "每个数字都注明信息等级和指标：",
        "selected_intro": "从全部条目中挑选的有影响力的工作，按设计方式分组。",
        "lk": {"paper": "论文", "pdf": "PDF", "code": "代码", "project": "主页", "weights": "权重", "dataset": "数据",
               "leaderboard": "榜单", "article": "文章", "post": "帖子", "video": "视频"},
        "gallery_intro": "列表中每篇有 HTML 版本的 arXiv 论文的第一张图，按日期从新到旧排列。返回 [README](README_zh.md)。",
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
| ↳ **A3g Control granularity** | What does one agent decision command? | Skill · Program · Motion, coarse to fine (below) |
| **A4 Memory & context** | What persists? | H episode history · D demonstrations · E experience · L skill or code library |
| **A5 Improvement locus** | What changes with experience? | ∅ nothing · Ctx context or store · Har harness · W weights · Co model and harness co-evolve |

A3g labels, named after what consumes the agent's output (a system that mixes levels gets more than one):

| A3g | One agent decision | Consumed by |
|---|---|---|
| **Skill** | names a skill or subgoal, or gives a VLA a language instruction | a learned policy or scripted skill |
| **Program** | code with control flow or computation, or a specification such as value maps, constraints or PDDL; a single tool call is not a program | an interpreter, planner or solver |
| **Motion** | an end-effector, base or gripper pose, a waypoint or a joint command | an executor that only converts and executes |
| **n/a** | not an agent control setup: benchmark, dataset, survey, hardware, end-to-end policy, or an agent that only builds rewards, environments or data for training | |"""

TAX_ZH = """| 轴 | 问题 | 标签 |
|---|---|---|
| **A1 动作接口** | 一次决策是什么？ | T 工具调用 · C 代码单元或程序 · N 原生软件栈（终端、ROS 2） · S 调用学习到的技能（VLA） |
| **A2 感知与落地** | 像素如何变成数量？ | I 返回图像 · P 感知工具 · G 度量几何 · Tc 触觉 |
| **A3 控制层级** | 现在由谁驱动机器人？ | S2 仅智能体 · S2→S1 智能体调用技能 · S1→S2 按需调用智能体 · S2▷S1 智能体审查策略 |
| ↳ **A3g 控制粒度** | 智能体的一次决策给出什么？ | Skill · Program · Motion，由粗到细（见下表） |
| **A4 记忆与上下文** | 什么会被保留？ | H 回合历史 · D 示范 · E 经验 · L 技能或代码库 |
| **A5 改进位置** | 什么随经验改变？ | ∅ 无 · Ctx 上下文或存储 · Har harness · W 权重 · Co 模型与 harness 共同演化 |

A3g 标签按接收智能体输出的模块命名（混合多个层级的系统可有多个标签）：

| A3g | 智能体的一次决策 | 由谁接收 |
|---|---|---|
| **Skill** | 指定技能或子目标，或给 VLA 一条语言指令 | 学习到的策略或脚本技能 |
| **Program** | 带控制流或计算的代码，或值图、约束、PDDL 等规约；单次工具调用不算程序 | 解释器、规划器或求解器 |
| **Motion** | 末端执行器、底盘或夹爪位姿、路径点或关节指令 | 只做转换和执行的执行器 |
| **n/a** | 不是智能体控制设置：基准、数据集、综述、硬件、端到端策略，或只为训练构建奖励、环境或数据的智能体 | |"""


REPORT_TABLE = {
    "en": """| Level | The agent receives |
|---|---|
| **I0** | instruction, sensors and generic tools only |
| **I1** | + task-agnostic skills |
| **I2** | + in-domain skills, prompts or demonstrations |
| **I3** | + privileged state, resets, or revision on the test tasks |

Metrics: pass@1, unbiased pass@k, pass^k (all k trials succeed), cumulative coverage CC_R over R revision rounds, the paraphrase gap, cost per success and wall-clock latency. Give the task subset and the number of episodes, and do not rank numbers from different levels together.

Reporting card:

```text
System:            <name>            Model(s): <decision model / skill policy>
Taxonomy:          A1=<T|C|N|S>  A2=<I|P|G|Tc>  A3=<S2|S2→S1|S1→S2|S2▷S1>  A3g=<Skill|Program|Motion>  A4=<H|D|E|L>  A5=<∅|Ctx|Har|W|Co>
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

报告卡：

```text
System:            <name>            Model(s): <decision model / skill policy>
Taxonomy:          A1=<T|C|N|S>  A2=<I|P|G|Tc>  A3=<S2|S2→S1|S1→S2|S2▷S1>  A3g=<Skill|Program|Motion>  A4=<H|D|E|L>  A5=<∅|Ctx|Har|W|Co>
Benchmark/subset:  <benchmark, task subset, #episodes, seeds>
Information level: <I0|I1|I2|I3>  (what skills, prompts, demos, privileged state or revisions were given)
Metric:            <pass@1 | pass@k | pass^k | CC_R>  = <number>
Cost & latency:    <$ or tokens per success>, <wall-clock per episode>
```""",
}

CONTRIB = {
    "en": "Add or fix a record in [`data/papers.json`](data/papers.json), run `python3 scripts/build_readme.py` and open a PR.",
    "zh": "在 [`data/papers.json`](data/papers.json) 中新增或修正条目，运行 `python3 scripts/build_readme.py` 后提交 PR。",
}

ACK = {
    "en": """Built on [kairunwen/Awesome-Robot-Use-Agent](https://github.com/kairunwen/Awesome-Robot-Use-Agent) (MIT License, Copyright (c) the Awesome-Robot-Use-Agent contributors) and [visitworld123/Awesome-Robot-Use-Agent](https://github.com/visitworld123/Awesome-Robot-Use-Agent). The term *robot-use agent* follows Phillip Isola's essay [Robot-Use Agents](https://web.mit.edu/phillipi/www/writing/robot-use-agents.html).

Related awesome lists: {related}""",
    "zh": """本列表基于 [kairunwen/Awesome-Robot-Use-Agent](https://github.com/kairunwen/Awesome-Robot-Use-Agent)（MIT 许可证，Copyright (c) the Awesome-Robot-Use-Agent contributors）和 [visitworld123/Awesome-Robot-Use-Agent](https://github.com/visitworld123/Awesome-Robot-Use-Agent)。*robot-use agent* 一词沿用 Phillip Isola 的文章 [Robot-Use Agents](https://web.mit.edu/phillipi/www/writing/robot-use-agents.html)。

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
    """GitHub heading anchor."""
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


def h(t):
    return html.escape(t or "", quote=False)


def hattr(t):
    return html.escape(t or "", quote=True)


def first(v):
    return v if isinstance(v, str) else (v[0] if v else None)


def primary_url(r):
    lk = r.get("links", {})
    for c in ("paper", "project", "code", "article", "pdf", "post", "leaderboard", "video", "dataset", "weights"):
        if lk.get(c):
            return first(lk[c])
    return ""


def stars_text(g):
    if g.get("stars") is not None:
        s = g["stars"]
        if s >= 1000:
            return f"{s / 1000:.1f}".rstrip("0").rstrip(".") + "k"
        return str(s)
    t = str(g.get("stars_text") or "").strip()
    return t


def stars_num(r):
    g = (r.get("github") or [{}])[0]
    if g.get("stars") is not None:
        return g["stars"]
    t = str(g.get("stars_text") or "0").lower().replace(",", "")
    try:
        return float(t[:-1]) * 1000 if t.endswith("k") else float(t)
    except ValueError:
        return 0


def links_html(r, lang, max_code=1):
    """Uniform text links: [Paper] [Code ★1.2k] [Project] [Weights] [Data]."""
    K = L[lang]["lk"]
    lk = r.get("links", {})
    out = []
    if lk.get("paper"):
        out.append((K["paper"], first(lk["paper"])))
    elif lk.get("pdf"):
        out.append((K["pdf"], first(lk["pdf"])))
    for g in r.get("github", [])[:max_code]:
        st = stars_text(g)
        out.append((K["code"] + (f" ★{st}" if st and st != "0" else ""), f"https://github.com/{g['repo']}"))
    for c in ("project", "weights", "dataset", "leaderboard"):
        if lk.get(c):
            out.append((K[c], first(lk[c])))
    if not lk.get("paper") and not lk.get("project"):
        for c in ("article", "post", "video"):
            if lk.get(c):
                out.append((K[c], first(lk[c])))
                break
    return " ".join(f'[<a href="{hattr(u)}">{h(t)}</a>]' for t, u in out)


def tag_text(r, axes=("A1", "A3", "A3g", "A5")):
    t = r.get("tags", {})
    vals = [(a, ",".join(t.get(a) or []) or "–") for a in axes]
    vals = [(a, v) for a, v in vals if not (a == "A3g" and v in ("n/a", "–"))]
    if all(v in ("n/a", "–") for _, v in vals):
        return ""
    return " · ".join(f"{a} {v}" for a, v in vals)


def summary(r, lang):
    if lang == "zh" and r.get("summary_zh"):
        return r["summary_zh"]
    return r.get("summary") or ""


def authors(r):
    a = [x for x in (r.get("authors") or []) if x != "et al."]
    if len(a) <= 2 and "et al." not in (r.get("authors") or []):
        return " and ".join(a)
    return f"{a[0]} et al." if a else ""


THUMBS = {}      # arxiv id -> (path, display width)
THUMB_W, THUMB_MAX_H = 220, 150


def webp_size(path):
    """(width, height) from a WebP header (VP8, VP8L or VP8X)."""
    b = open(path, "rb").read(30)
    kind = b[12:16]
    if kind == b"VP8 ":
        return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF
    if kind == b"VP8L":
        v = int.from_bytes(b[21:25], "little")
        return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1
    return None


def disp_width(path, w_max=THUMB_W, h_max=THUMB_MAX_H):
    wh = webp_size(path)
    if not wh:
        return w_max
    w, h_ = wh
    return max(60, min(w_max, round(h_max * w / h_)))


def thumb(r):
    t = THUMBS.get(r.get("arxiv") or "")
    return t[0] if t else None


def cell_img(r, show=True):
    t = THUMBS.get(r.get("arxiv") or "") if show else None
    if not t:
        return "<td></td>"
    return f'<td><img src="{t[0]}" width="{t[1]}"></td>'


def entry_row(r, lang, show_thumb=True):
    meta = [x for x in (authors(r), r.get("date") or "n.d.", f"<i>{h(r['venue'])}</i>" if r.get("venue") else "") if x]
    meta_s = " · ".join(h(x) if not x.startswith("<i>") else x for x in meta)
    tg = tag_text(r)
    shown = f"{r['display_name']}: {r['title']}" if r.get('display_name') and not r['title'].lower().startswith(r['display_name'].lower()) else r['title']
    right = f"<b>{h(shown)}</b><br><sub>{meta_s}</sub><br>{h(summary(r, lang))}<br><sub>{links_html(r, lang)}"
    right += (f" · {h(tg)}" if tg else "") + "</sub>"
    return f"<tr>{cell_img(r, show_thumb)}<td>{right}</td></tr>"


def entry_table(rs, lang, show=6, collapse_over=8, show_thumb=None):
    """Two-column illustrated table; long groups show the newest `show` rows and fold the rest."""
    show_thumb = show_thumb or (lambda r: True)
    rows = [entry_row(r, lang, show_thumb(r)) for r in rs]
    if len(rows) <= collapse_over:
        return "<table>\n" + "\n".join(rows) + "\n</table>\n"
    head, rest = rows[:show], rows[show:]
    return ("<table>\n" + "\n".join(head) + "\n</table>\n"
            f"<details><summary>{L[lang]['more'].format(n=len(rest))}</summary>\n\n<table>\n" + "\n".join(rest) + "\n</table>\n\n</details>\n")


def sort_date(rs):
    return sorted(rs, key=lambda r: r.get("date") or "0000", reverse=True)


def xesc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def figure(lang, name):
    """README block for one figure drawn by scripts/make_figures.py (same SVG for EN and ZH)."""
    return f'<p align="center"><img src="assets/{name}.svg" alt="{xesc(L[lang]["fig"][name])}" width="900"></p>\n'


def heading(level, text):
    return f"{'#' * level} {text}\n"


# ---------------------------------------------------------------- selected works
SELECTED_ZH = {
    "Language-model planning and programs": "语言模型规划与程序",
    "Hierarchies over learned skills": "基于学习技能的分层系统",
    "Agent harnesses and frontier models as policies": "智能体 harness 与前沿模型直接作为策略",
    "Self-improving robot-use agents": "自我改进的机器人使用智能体",
}


def load_selected():
    """data/selected.json: hand-picked influential works (id, short name, group)."""
    return json.load(open(os.path.join(DATA, "selected.json"), encoding="utf-8"))


def selected_section(lang, sel, recs):
    by_id = {r["id"]: r for r in recs}
    md = [L[lang]["selected_intro"] + "\n"]
    for g in sel["groups"]:
        rs = sort_date([by_id[w["id"]] for w in sel["works"] if w["group"] == g and w["id"] in by_id])
        if not rs:
            continue
        md.append(heading(3, SELECTED_ZH[g] if lang == "zh" else g))
        md.append(entry_table(rs, lang, collapse_over=99))
    return md


# ---------------------------------------------------------------- Defining RUA grid
def load_grid():
    return json.load(open(os.path.join(DATA, "rua_grid.json"), encoding="utf-8"))


def grid_examples(recs, sel):
    """{(row, col): [(record, short name, improves)]} from data/rua_grid.json. Rows are judged by hand from the abstract
    (row_note); every example's column is checked against its A3g tags, and the improvement mark comes from its A5 tag."""
    g = load_grid()
    by_id = {r["id"]: r for r in recs}
    names = {w["id"]: w["name"] for w in sel["works"]}
    cols = {c["key"]: c for c in g["cols"]}
    rows = {rw["key"] for rw in g["rows"]}
    keep = set(g["improve_marker"]["a5"])
    out = {}
    for c in g["cells"]:
        assert c["row"] in rows and c["col"] in cols, (c["row"], c["col"])
        ex = []
        for e in c["examples"]:
            r = by_id[e["id"]]
            assert set(cols[c["col"]]["a3g"]) & set(r["tags"].get("A3g") or []), (e["id"], c["col"], r["tags"].get("A3g"))
            assert e.get("row_note"), e["id"]
            nm = e.get("name") or names.get(r["id"]) or r.get("display_name") or re.split(r":\s", r["title"])[0]
            ex.append((r, nm, a5k(r) in keep))
        out[(c["row"], c["col"])] = ex
    return g, out


def paren(a, b, lang):
    return f"{a}（{b}）" if lang == "zh" else f"{a} ({b})"


def rua_grid_section(lang, recs, sel):
    g, ex = grid_examples(recs, sel)
    k = "zh" if lang == "zh" else "en"
    mark = g["improve_marker"]["glyph"]
    md = [L[lang]["grid_intro"] + "\n", figure(lang, "rua_grid")]
    md.append(f"<details><summary>{L[lang]['grid_table']}</summary>\n")
    md.append(f"| {L[lang]['grid_corner']} | " + " | ".join(paren(c[k], c['sub_' + k], lang) for c in g["cols"]) + " |")
    md.append("|---|" + "---|" * len(g["cols"]))
    cells = {(c["row"], c["col"]): c for c in g["cells"]}
    for rw in g["rows"]:
        row = []
        for c in g["cols"]:
            cell = cells[(rw["key"], c["key"])]
            names = " · ".join(f"[{esc(nm)}]({primary_url(r)})" + (" " + mark if imp else "")
                               for r, nm, imp in ex[(rw["key"], c["key"])])
            row.append(f"**{cell[k]}**{'：' if lang == 'zh' else ': '}{cell['def_' + k]}" + (f" {names}" if names else ""))
        md.append(f"| {paren('**' + rw[k] + '**', rw['sub_' + k], lang)} | " + " | ".join(row) + " |")
    md.append(f"\n{mark} {g['improve_marker'][k]}")
    md.append("\n</details>\n")
    return md


# ---------------------------------------------------------------- leaderboards
def split_system(s):
    m = re.match(r"^(.*?) \((.*)\)$", s)
    if not m:
        return s, ""
    org = re.sub(r",\s*policy$", "", m.group(2))
    return m.group(1), org


def fmt2(x):
    x = x.strip()
    try:
        return f"{float(x):.2f}"
    except ValueError:
        return x


def bench_base(name):
    return name.split(" (")[0]


def leaderboard_section(lang, lb, recs):
    S = L[lang]
    md = []
    refs = []          # (key, text)

    def ref(key, text):
        for i, (k, _) in enumerate(refs):
            if k == key:
                return i + 1
        refs.append((key, text))
        return len(refs)

    titles = {r["arxiv"]: r["title"] for r in recs if r.get("arxiv")}
    acc = lb.get("accessed", "")
    for bench in lb.get("benchmarks", []):
        name = bench["name"]
        b = bench_base(name)
        es = bench["entries"]
        if "official" in name:
            policy = "polic" in name
            track = re.search(r"\((.*)\)", name).group(1).replace("official leaderboard, ", "")
            n = ref(es[0]["source_url"], S["lb_board_ref"].format(b=b, track=track, url=es[0]["source_url"], acc=acc))
            md.append(heading(3, (S["lb_policy"] if policy else S["lb_official"]).format(b=b) + f" [{n}]"))
            if not policy and b == "RoboDojo":
                md.append(figure(lang, "leaderboard_robodojo"))
            cols = S["lb_policy_cols"] if policy else S["lb_official_cols"]
            md.append("| " + " | ".join(cols) + " |")
            md.append("|--:|---|---|--:|--:|")
            for i, e in enumerate(es, 1):
                agent, org = split_system(e["system"])
                a, s = [fmt2(x) for x in e["score"].split("/")]
                md.append(f"| {i} | {esc(agent)} | {esc(org)} | {a} | {s} |")
            md.append("")
        else:
            md.append(heading(3, S["lb_paper"].format(b=b)))
            md.append("| " + " | ".join(S["lb_paper_cols"]) + " |")
            md.append("|---|---|---|---|---|:-:|")
            for e in es:
                aid = e["source_label"].replace("arXiv:", "")
                n = ref(e["source_url"], f"{titles.get(aid, e['source_label'])}. arXiv:{aid}. <{e['source_url']}>")
                lvl = e.get("info_level", "n/d")
                md.append(f"| {esc(e['system'])} | {esc(e['score'])} | {esc(e['metric'])} | {esc(e['subset'])} | {esc(lvl)} | [[{n}]]({e['source_url']}) |")
            md.append("")
    md.append(heading(4, S["lb_refs"]))
    md.append("\n".join(f"{i}. {t}" for i, (_, t) in enumerate(refs, 1)) + "\n")
    return md


# ---------------------------------------------------------------- README
INDEX_OUT = {}
SRC_MARK = {"en": {"hand": " · judged by hand", "manual": " · judged by hand"},
            "zh": {"hand": " · 人工判定", "manual": " · 人工判定"}}


def build(lang, recs, leaderboard, sel):
    S = L[lang]
    H = S["h"]
    papers = [r for r in recs if r["type"] in ("paper", "report")]
    sec = defaultdict(list)
    for r in recs:
        sec[r["section"]].append(r)
    n_papers = len(papers)
    n_proj = len(sec["tools"])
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
    md = []
    other = '<a href="README_zh.md">中文</a>' if lang == "en" else '<a href="README.md">English</a>'
    md.append('<div align="center">\n')
    md.append(f'<img src="assets/banner.svg" alt="{xesc(S["fig"]["banner"])}" width="900">\n')
    md.append('<a href="https://awesome.re"><img src="https://awesome.re/badge.svg" alt="Awesome"></a> '
              '<a href="https://creativecommons.org/publicdomain/zero/1.0/"><img src="https://img.shields.io/badge/License-CC0_1.0-lightgrey.svg" alt="License: CC0-1.0"></a>\n')
    md.append(("English · " + other if lang == "en" else other + " · 中文") + "\n")
    md.append("</div>\n")
    md.append(S["intro"].format(n_papers=n_papers, n_proj=n_proj, n_w=len(weights), n_demo=n_demo, today=TODAY) + "\n")
    md.append(heading(2, H["contents"]))
    gal = "GALLERY.md" if lang == "en" else "GALLERY_zh.md"
    colon = ": " if lang == "en" else "："
    md.append("\n".join(f"- **{g}**{colon}" + " · ".join(f"[{S['nav_short'][k]}]({gal if k == 'gallery' else '#' + anchor(H[k])})" for k in items)
                        for g, items in S["nav_groups"]) + "\n")
    md.append(figure(lang, "timeline"))

    # Definition / taxonomy
    md.append(heading(2, H["definition"]))
    md.append((DEF_EN if lang == "en" else DEF_ZH) + "\n")
    md.append(figure(lang, "rua_loop"))
    md.append(heading(3, S["defining"]))
    md += rua_grid_section(lang, recs, sel)
    md.append(heading(2, H["taxonomy"]))
    md.append((TAX_EN if lang == "en" else TAX_ZH) + "\n")
    md.append(figure(lang, "taxonomy_map"))
    tagged = [r for r in recs if r["type"] in ("paper", "report") and r.get("tags")]
    md.append(figure(lang, "a3_a5_heatmap"))
    md.append(f"<details><summary>{S['matrix_table']}</summary>\n")
    md.append("| A5 \\ A3 | " + " | ".join(A3_ORDER) + " | Σ |")
    md.append("|---|" + "---:|" * (len(A3_ORDER) + 1))
    for a5 in A5_ORDER:
        row = [sum(1 for r in tagged if a5k(r) == a5 and a3k(r) == a3) for a3 in A3_ORDER]
        if not sum(row) and a5 in ("?", "n/a"):
            continue
        md.append(f"| **{a5}** | " + " | ".join(str(x) for x in row) + f" | {sum(row)} |")
    md.append("\n</details>\n")

    # Selected works
    md.append(heading(2, H["selected"]))
    md += selected_section(lang, sel, recs)

    # Papers by taxonomy
    md.append(heading(2, H["papers"]))
    tax = sec["taxonomy"]
    for a5 in A5_ORDER:
        group = [r for r in tax if a5k(r) == a5]
        elsewhere = [r for r in papers if r["section"] != "taxonomy" and a5k(r) == a5]
        if not group and not elsewhere:
            continue
        md.append(heading(3, S["a5_heads"][a5]))
        for a3 in A3_ORDER:
            g = sort_date([r for r in group if a3k(r) == a3])
            if not g:
                continue
            md.append(f"**{S['a3_heads'][a3]}**, {len(g)}\n")
            md.append(entry_table(g, lang))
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
        md.append(heading(3, S["foundations"]))
        md.append(entry_table(fnd, lang))
    # indices: compact table here, full lists in TAXONOMY_INDEX(.md|_zh.md)
    idx_file = "TAXONOMY_INDEX.md" if lang == "en" else "TAXONOMY_INDEX_zh.md"
    idx_md = [f"# {S['idx_title']}\n", S["idx_intro"] + "\n"]
    for axis, key, order, names in (("A3", "by_a3", A3_ORDER, S["a3_names"]), ("A3g", "by_a3g", A3G_ORDER, S["a3g_names"]),
                                    ("A1", "by_a1", A1_ORDER, S["a1_names"])):
        md.append(heading(3, S[key]))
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
            idx_md.append("\n".join(f"- [{r['title']}]({primary_url(r)}) <sub>{r.get('date') or ''} · A1 {','.join(r['tags'].get('A1') or [])} · A3 {','.join(r['tags'].get('A3') or [])} · A3g {','.join(r['tags'].get('A3g') or [])} · A5 {','.join(r['tags'].get('A5') or [])}{SRC_MARK[lang].get(r.get('tag_source'), '')}</sub>" for r in rs) + "\n")
        md.append("")
    INDEX_OUT[lang] = "\n".join(idx_md)

    # Self-improvement
    md.append(heading(2, H["selfimprove"]))
    si = sec["selfimprove"]
    for a5 in ["Co", "Har", "W", "Ctx", "∅", "?", "n/a"]:
        g = sort_date([r for r in si if a5k(r) == a5])
        if g:
            md.append(heading(3, S["a5_heads"][a5]))
            md.append(entry_table(g, lang))
    # Training / Safety
    md.append(heading(2, H["training"]))
    md.append(entry_table(sort_date(sec["training"]), lang))
    md.append(heading(2, H["safety"]))
    md.append(entry_table(sort_date(sec["safety"]), lang))
    # Multi-robot
    md.append(heading(2, H["multirobot"]))
    mr = sec["multirobot"]
    multi = [r for r in mr if "multirobot" in r.get("topics", [])]
    mob = [r for r in mr if "multirobot" not in r.get("topics", [])]
    for name, g in zip(S["mr_sub"], (multi, mob)):
        if g:
            md.append(heading(3, name))
            md.append(entry_table(sort_date(g), lang))
    # Surveys
    md.append(heading(2, H["surveys"]))
    md.append(entry_table(sort_date(sec["surveys"]), lang))

    # Benchmarks
    md.append(heading(2, H["benchmarks"]))
    md.append(figure(lang, "benchmarks"))
    md.append(entry_table(sort_date(sec["benchmarks"]), lang, show=8, collapse_over=10))

    # Leaderboards
    md.append(heading(2, H["leaderboard"]))
    md += leaderboard_section(lang, leaderboard, recs)

    # Report card
    md.append(heading(2, H["report"]))
    md.append(S["report_intro"] + "\n")
    md.append(REPORT_TABLE[lang] + "\n")

    # Weights
    md.append(heading(2, H["weights"]))
    md.append(figure(lang, "open_weights"))
    rows = [S["weights_cols"], "|---|---|---|---|"]
    for k, u, r in sorted(weights, key=lambda x: x[2].get("date") or "", reverse=True):
        rows.append(f"| [`{esc(k)}`]({u}) | {esc(short_name(r['title']))} | {r.get('date') or 'n.d.'} | {links_html(r, lang)} |")
    md.append("\n".join(rows) + "\n")

    # Tools
    md.append(heading(2, H["tools"]))
    md.append(figure(lang, "top_repos"))
    tools = sec["tools"]
    for kind in ("project", "tool", "environment"):
        g = sorted([r for r in tools if r["type"] == kind], key=stars_num, reverse=True)
        if not g:
            continue
        md.append(heading(3, S["tool_kinds"][kind]))
        rows = [S["tools_cols"], "|---|---|--:|---|---|"]
        for r in g:
            gh = (r.get("github") or [{}])[0]
            st = stars_text(gh) or "–"
            push = gh.get("last_push") or "–"
            rows.append(f"| **{esc(r['title'])}** | {esc(summary(r, lang))} | {st} | {push} | {links_html(r, lang)} |")
        md.append("\n".join(rows) + "\n")

    # Datasets
    md.append(heading(2, H["datasets"]))
    md.append(entry_table(sort_date(sec["datasets"]), lang))

    # Articles
    md.append(heading(2, H["articles"]))
    arts = sec["articles"]
    blogs = sort_date([r for r in arts if r["type"] in ("article", "learning")])
    pers = sort_date([r for r in arts if r["type"] in ("paper", "report")])
    md.append(heading(3, S["art_sub"][0]))
    rows = [S["blog_cols"], "|---|---|---|---|---|"]
    for r in blogs:
        typ = r.get("article_type") or ("Talk" if r["type"] == "learning" else "")
        rows.append(f"| **[{esc(r['title'])}]({primary_url(r)})** | {esc(r.get('author') or '')} | {r.get('date') or 'n.d.'} | {esc(typ)} | {esc(summary(r, lang))} |")
    md.append("\n".join(rows) + "\n")
    md.append(heading(3, S["art_sub"][1]))
    md.append(entry_table(pers, lang))

    # Demos
    md.append(heading(2, H["demos"]))
    rows = [S["demos_cols"], "|---|---|---|---|---|---|"]
    for r in sort_date(sec["demos"]):
        tg = r.get("demo_tags") or []
        plat = " · ".join(t for t in tg if not t.startswith("Task: "))
        task = " · ".join(t.replace("Task: ", "") for t in tg if t.startswith("Task: "))
        lk = r.get("links", {})
        K = S["lk"]
        bl = []
        for c in ("post", "video", "project"):
            if lk.get(c):
                bl.append(f'[<a href="{hattr(first(lk[c]))}">{K[c]}</a>]')
        for g in r.get("github", [])[:1]:
            bl.append(f'[<a href="https://github.com/{g["repo"]}">{K["code"]}</a>]')
        rows.append(f"| **{esc(r['title'])}** | {r.get('date') or 'n.d.'} | {esc(plat)} | {esc(task)} | {esc(summary(r, lang))} | {' '.join(bl)} |")
    head_n = 10
    md.append("\n".join(rows[:2 + head_n]) + "\n")
    if len(rows) > 2 + head_n:
        md.append(f"<details><summary>{S['more'].format(n=len(rows) - 2 - head_n)}</summary>\n\n" + "\n".join(rows[:2] + rows[2 + head_n:]) + "\n\n</details>\n")

    md.append(heading(2, H["contrib"]))
    md.append(CONTRIB[lang] + "\n")
    md.append(heading(2, H["ack"]))
    rel = " · ".join(f"[{r['title']}]({primary_url(r)})" for r in recs if r["type"] == "related-list")
    md.append(ACK[lang].format(related=rel) + "\n")
    md.append(heading(2, H["license"]))
    md.append("[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/); material from kairunwen/Awesome-Robot-Use-Agent stays under MIT.\n"
              if lang == "en" else "[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)；来自 kairunwen/Awesome-Robot-Use-Agent 的内容仍为 MIT 许可证。\n")
    return "\n".join(md)


def gallery(lang, recs, per_row=4):
    S = L[lang]
    rs = [r for r in sort_date(recs) if thumb(r)]
    md = [f"# {S['title']}{': ' if lang == 'en' else '：'}{S['h']['gallery']}\n", S["gallery_intro"] + "\n", "<table>"]
    for i in range(0, len(rs), per_row):
        cells = []
        for r in rs[i:i + per_row]:
            cells.append(f'<td width="25%" valign="top" align="center"><a href="{hattr(primary_url(r))}"><img src="{thumb(r)}" width="{disp_width(os.path.join(ROOT, thumb(r)), 200, 140)}" alt=""></a>'
                         f"<br><sub><b>{h(short_name(r['title']))}</b> · {r.get('date') or ''}</sub></td>")
        md.append("<tr>" + "".join(cells) + "</tr>")
    md.append("</table>\n")
    return "\n".join(md)


def main():
    recs = json.load(open(os.path.join(DATA, "papers.json")))
    for r in recs:   # display form of arXiv titles with TeX ($^2$, $π_{0.5}$)
        r["title"] = re.sub(r"\$([^$]*)\$", lambda m: re.sub(r"\^\{?2\}?", "²", re.sub(r"_\{?([^}]*)\}?", r"\1", m.group(1))), r["title"])
    lb_path = os.path.join(DATA, "leaderboard.json")
    lb = json.load(open(lb_path)) if os.path.exists(lb_path) else {}
    sel = load_selected()
    tdir = os.path.join(ROOT, "assets", "thumbs")
    if os.path.isdir(tdir):
        for f in os.listdir(tdir):
            if f.endswith(".webp"):
                THUMBS[f[:-5]] = (f"assets/thumbs/{f}", disp_width(os.path.join(tdir, f)))
    for lang, sfx in (("en", ""), ("zh", "_zh")):
        open(os.path.join(ROOT, f"README{sfx}.md"), "w", encoding="utf-8").write(build(lang, recs, lb, sel))
        open(os.path.join(ROOT, f"TAXONOMY_INDEX{sfx}.md"), "w", encoding="utf-8").write(INDEX_OUT[lang])
        open(os.path.join(ROOT, f"GALLERY{sfx}.md"), "w", encoding="utf-8").write(gallery(lang, recs))
    c = Counter(r["section"] for r in recs)
    print("sections:", dict(c))
    for f in ("README.md", "README_zh.md"):
        print(f, os.path.getsize(os.path.join(ROOT, f)), "bytes")


if __name__ == "__main__":
    main()
