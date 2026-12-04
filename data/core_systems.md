### Precursors: language-model planning and program synthesis

| System | Year | Decision model | A1 | A2 | A3 | A4 | A5 | Evaluated on |
|---|---|---|---|---|---|---|---|---|
| [SayCan](https://arxiv.org/abs/2204.01691) | 2022 | LLM + skill value functions | S | I | S2→S1 | H | ∅ | real mobile manipulator |
| [Inner Monologue](https://arxiv.org/abs/2207.05608) | 2022 | LLM + language feedback | S | I | S2→S1 | H | ∅ | sim/real tabletop, real kitchen |
| [ProgPrompt](https://arxiv.org/abs/2209.11302) | 2023 | LLM, program prompts | C | P | S2 | – | ∅ | household sim, real tabletop |
| [Code as Policies](https://arxiv.org/abs/2209.07753) | 2023 | code-writing LLM | C | P | S2 | – | ∅ | sim and real robots |
| [VoxPoser](https://arxiv.org/abs/2307.05973) | 2023 | LLM + VLM | C | P,G | S2 | – | ∅ | sim and real manipulation |
| [Voyager](https://arxiv.org/abs/2305.16291) | 2023 | GPT-4 | C | – | S2 | H,L | Ctx | Minecraft (non-robot) |
| [Eureka](https://arxiv.org/abs/2310.12931) | 2024 | coding LLM writes rewards | C | – | S1 trained | E | Ctx | simulated dexterity |

### Hierarchical reasoning over learned skills

| System | Year | Decision model | A1 | A2 | A3 | A4 | A5 | Evaluated on |
|---|---|---|---|---|---|---|---|---|
| [Hi Robot](https://arxiv.org/abs/2502.19417) | 2025 | high-level VLM + VLA | S | I | S2→S1 | H | ∅ | 3 real platforms |
| [Gemini Robotics 1.5](https://arxiv.org/abs/2510.03342) | 2025 | ER 1.5 + VLA 1.5 | S | I,P | S2→S1 | H | ∅ | multi-embodiment real |
| [S2+S1 harness](https://arxiv.org/abs/2610.22471) | 2026 | GPT-6-Astra + π0.5 | S,T | I | S2→S1 | H,D | ∅ | 12 benchmarks, 8 real configs |
| [Next-Manip](https://arxiv.org/abs/2611.32533) | 2026 | multimodal agent + policy | S | I | S1→S2 | D | ∅ | 2 sim benchmarks, real |
| [Boundary-Aware PL](https://arxiv.org/abs/2611.32238) | 2026 | multimodal agent + policy | S | I | S2→S1 | H | W (S1) | RoboTwin 2.0, RoboDojo |
| [RoboDoctor](https://arxiv.org/abs/2610.35604) | 2026 | LM agent + generalist policy | S,T | I | S1→S2 | E | Har | RoboDojo-Sim (54 entries) |

### Agent harnesses over primitives

| System | Year | Decision model | A1 | A2 | A3 | A4 | A5 | Evaluated on |
|---|---|---|---|---|---|---|---|---|
| [CaP-Agent0 (CaP-X)](https://arxiv.org/abs/2603.22435) | 2026 | 12 frontier LLMs/VLMs | C | I,P | S2 | H,L | Ctx | CaP-Bench, real |
| [OpenETA](https://arxiv.org/abs/2608.03924) | 2026 | replaceable Planner; Codex | T | I,P | S2 | H,E | Ctx | sim and real interfaces |
| [Tactile-ETA](https://arxiv.org/abs/2610.27613) | 2026 | agent on OpenETA tools | T | I,Tc | S2 | D | Ctx | 4 sim tasks, real |
| [HexaShell](https://arxiv.org/abs/2610.23479) | 2026 | GPT-6-Astra | C | P,G | S2 | H,L | ∅/Ctx | RoboDojo, RoboCasa365, LIBERO-PRO, RoboTwin 2.0, real |
| [PyRUA-Lean](https://arxiv.org/abs/2610.01939) | 2026 | GPT-6 Astra; Coder 4B | C,S | I,P | S2→S1 | H | W (4B) | LIBERO-PRO, RoboTwin 2.0, RoboCasa365, RoboDojo |
| [uni-robot-agent](https://arxiv.org/abs/2611.01560) | 2026 | Qwen3.8-Flash-Next, GPT-6 Astra, others | C | P,G | S2 | H,L | ∅ | RoboDojo, 19 real tasks |
| [JustRUA](https://arxiv.org/abs/2611.16009) | 2026 | GPT-6 Astra | T,C | I,G | S2 | H,E | ∅ | RoboDojo |

### Native-stack and infrastructure layers

| System | Year | Decision model | A1 | A2 | A3 | A4 | A5 | Evaluated on |
|---|---|---|---|---|---|---|---|---|
| [ROSClaw](https://arxiv.org/abs/2603.26997) | 2026 | 4 foundation-model backends | T | I | S2 | H | ∅ | wheeled, quadruped, humanoid |
| [OpenRUA](https://arxiv.org/abs/2610.02459) | 2026 | Claude Code (Claude Opus 5) | N | I,G | S2 | H | ∅ | CaP-Bench, LIBERO-PRO |
| [Kinex](https://github.com/stacx-lab/kinex) | 2026 | Pi, Claude Code, Codex | N,C | I,P | S2 | H,L | ∅ | 8 simulators via kinex-sim; hardware |

### Self-improving and trained robot-use agents

| System | Year | Decision model | A1 | A2 | A3 | A4 | A5 | Evaluated on |
|---|---|---|---|---|---|---|---|---|
| [HexaAnything](https://arxiv.org/abs/2609.35432) | 2026 | coding agent + VLA/WAM tools | C,S | P,G | S2→S1 | E,L | Co | RoboCasa365, PhyBench, real |
| [RoboRSI](https://arxiv.org/abs/2610.12424) | 2026 | GPT-5.6-SOL | C,T | I,P | S2 | H,E,L | Ctx | LIBERO, LIBERO-PRO, LIBERO-Plus, RoboTwin, real robot |
| [CaPtain](https://arxiv.org/abs/2610.40799) | 2026 | CaPtain-4B (Qwen3.5-4B) | C | P,G | S2 | H | W | LIBERO(-PRO), SimplerEnv, CaP-Bench, real |
| [SenseNova-RoboRSI](https://github.com/OpenSenseNova/SenseNova-RoboRSI) | 2026 | GPT-6 Astra; RoboRSI-27B | C,S | I,P | S2▷S1 | H,D,E | Co | RoboDojo, RoboCasa365, LIBERO-PRO, others; real |
