<p align="center">
  <img src="docs/assets/banner.png" alt="NeoAgent Studio" width="100%" />
</p>

<p align="center">
  <b>Agentic Engineering, governed.</b><br/>
  从一句需求到金丝雀上线 —— 可审计、可自愈、可演进的 AI 交付闭环。
</p>

<p align="center">
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-111114?style=flat-square&logo=python&logoColor=white" />
  <img alt="tests" src="https://img.shields.io/badge/tests-93%20passed-34c759?style=flat-square" />
  <img alt="ruff" src="https://img.shields.io/badge/ruff-clean-0a84ff?style=flat-square" />
  <img alt="dlp" src="https://img.shields.io/badge/privacy--scan-CLEAN-34c759?style=flat-square" />
  <img alt="harness" src="https://img.shields.io/badge/Harness-L1%E2%80%93L7-7c83ff?style=flat-square" />
  <img alt="deps" src="https://img.shields.io/badge/control%20plane-zero%20deps-e37bff?style=flat-square" />
</p>

<p align="center">
  <a href="#-功能导览">功能导览</a> ·
  <a href="#-快速开始">快速开始</a> ·
  <a href="#-架构">架构</a> ·
  <a href="#-harness-l1l7">Harness L1–L7</a> ·
  <a href="#-设计语言">设计语言</a> ·
  <a href="#-质量门禁">质量门禁</a>
</p>

<p align="center">
  <img src="docs/assets/hero.jpg" alt="NeoAgent Studio — 浅色交付闭环 × 深色 Agent 会话" width="100%" />
</p>

**NeoAgent Studio** 是一套生产级的 AI 工程平台：**CLI 与桌面 Studio 双端**共享同一个引擎，把 DeepSeek 推理-行动 Harness、Harness Engineering **L1–L7** 七层治理、**三级渐进式技能库**与**全链路 DLP** 组合成一个可落地的交付闭环。生成者与评审者上下文物理隔离、CI 失败三分类自动修复、金丝雀分级发布与自动回滚、线上反馈聚类派生迭代 —— 每一步都写进 SHA-256 哈希链账本。

> 没有 API Key 也能完整运行：自动降级为本地确定性 Harness 引擎（静态检视 / AST / 反作弊 / 隐私扫描），适合内网与离线环境。

---

## ✦ 为什么是 NeoAgent Studio

| | |
|---|---|
| **闭环，而不是聊天** | 需求接入 → 编码 → 独立检视 → 流水线 → 金丝雀发布 → 观测 → 演进，七阶段全部可自动推进，也可在任一门禁人工签署。 |
| **治理，而不是祈祷** | L1 信息边界、L4 40% 上下文红线、L5 读写分离评估、L6 反作弊与防篡改账本、L7 SAFE 自演进 —— 约束是机械执行的，不靠提示词自觉。 |
| **知识，而不是堆砌** | 技能库按 Tier 1 目录 → Tier 2 `SKILL.md` → Tier 3 `references/` 渐进加载，按阶段与语言路由注入，F1–F4 合规校验。 |
| **零泄露** | 出站提示词自动脱敏，静态检视阻断敏感信息，全仓 `privacy-scan` 作为发布门禁。 |

---

## ✦ 功能导览

> 以下全部素材均来自本地真实运行：一个合成的 `payment-gateway` 演示仓库 + 15 项中性技能，驱动真实的 Studio 前端与 `neo-devops` CLI 录制（见 [复现展示素材](#-复现展示素材)）。

### 1 · Agent 会话 —— 推理可见、过程可折叠

Codex 式居中输入与建议卡片；按角色（架构师 / 编码 / 评审 / 安全）路由到强推理或高性价比模型；推理过程实时流式展开，完成后自动折叠为「已推理 N 步」，右侧上下文圆环实时显示 40% 红线占用。

<p align="center"><img src="docs/assets/ui-chat.gif" alt="Agent 会话：流式推理与折叠" width="92%" /></p>

### 2 · 交付闭环 —— Autopilot 自治愈到金丝雀全量

从 Git Diff 一键建环。Autopilot 驱动完整闭环：独立评审拦下「可变默认参数」→ 生成 `fix-brief.md` 修复 → 流水线发现折扣公式缺陷 → 三分类诊断后自动修复 → 5% → 25% → 100% 金丝雀发布。随后粘贴线上反馈，自动聚类并派生 HOTFIX 子闭环。

<p align="center"><img src="docs/assets/ui-closed-loop.gif" alt="交付闭环：Autopilot 自愈与反馈派生" width="92%" /></p>

### 3 · 技能库 —— 三级渐进式披露

按阶段筛选、按触达文件智能匹配；点开即读 Tier 2 `SKILL.md`，Tier 3 参考资料按需加载；一键运行 F1–F4 合规校验（frontmatter / 命名 / 目录一致 / 触发描述）。

<p align="center"><img src="docs/assets/ui-skills.gif" alt="技能库：渐进式加载与 F1–F4 校验" width="92%" /></p>

### 4 · Harness 治理与合规 —— 七层健康度一屏可见

L1–L7 实时健康卡片；一键补齐四层 AI 原生文档骨架；L7 自演进提案（来自历史回滚的预防规则）经人工确认后固化进 `AGENTS.md`；DORA 四项指标、AI 自治度与全仓隐私扫描同屏呈现。

<p align="center"><img src="docs/assets/ui-harness.gif" alt="Harness 治理：L1–L7、L7 自演进与隐私扫描" width="92%" /></p>

### 5 · CLI —— 同一引擎，终端原生

`neo-devops` 19 个子命令覆盖完整闭环，`--json` 输出机器可读结果，可直接接入 CI。下图是一次真实会话：初始化 → 骨架补齐 → 从 Git Diff 建环 → 评审拦截并生成修复简报 → 技能路由 → F1–F4 校验 → Harness 审计 → 隐私扫描 → 账本校验。

<p align="center"><img src="docs/assets/cli-devops.gif" alt="neo-devops CLI 真实会话" width="92%" /></p>

<details>
<summary><b>完整 CLI 会话转录（静态长图）</b></summary>
<p align="center"><img src="docs/assets/cli-devops.jpg" alt="CLI 会话转录" width="80%" /></p>
</details>

### 截图画廊

| 浅色 | 深色 |
|---|---|
| ![首页](docs/assets/ui-home.jpg) | ![深色 Agent 会话](docs/assets/ui-dark-chat.jpg) |
| ![交付闭环完成](docs/assets/ui-closed-loop.jpg) | ![深色交付闭环](docs/assets/ui-dark-loops.jpg) |
| ![Harness L1–L7](docs/assets/ui-harness.jpg) | ![深色 Harness](docs/assets/ui-dark-harness.jpg) |

<details>
<summary><b>更多截图：推理展开、新建闭环、Autopilot、技能校验、效能与合规</b></summary>

| | |
|---|---|
| ![推理展开](docs/assets/ui-chat-reasoning.jpg) | ![新建闭环底部弹层](docs/assets/ui-new-loop.jpg) |
| ![Autopilot 观测阶段](docs/assets/ui-autopilot.jpg) | ![技能 Tier 3 参考](docs/assets/ui-skills.jpg) |
| ![F1–F4 校验报告](docs/assets/ui-skills-validate.jpg) | ![效能与合规](docs/assets/ui-insights.jpg) |

</details>

---

## ✦ 快速开始

### 1. 安装

```bash
pip install -e .
# 可选数据面：LangGraph / FastAPI / Docker 沙箱 / PyWebView
pip install -e ".[full,desktop]"
```

控制平面只依赖 Python 3.11+ 标准库（`ThreadingHTTPServer` + SSE），安装后即可运行 Studio 与全部闭环命令。

### 2. 打开 NeoAgent Studio

```bash
neo-desktop                         # 打开 Studio 窗口（自动选择空闲端口）
neo-desktop --root path/to/repo     # 指定工作区
neo-desktop --headless --port 8765  # 仅启动服务，浏览器访问 http://127.0.0.1:8765
cd desktop && npm install && npm start   # 可选：Electron 外壳
```

外观支持浅色 / 深色（侧栏右上角切换，或 URL 参数 `?theme=dark`）。

### 3. 配置模型（可选）

```bash
export DEEPSEEK_API_KEY="sk-..."
export DEFAULT_PROVIDER="deepseek"
export POWERFUL_MODEL="deepseek-v4-pro"   # 架构师 / 评审 / 安全 等推理型角色
export CHEAP_MODEL="deepseek-chat"        # 编码 / 蒸馏 等执行型角色
export NEOAGENT_SKILL_REPO="path/to/skills"   # 技能库根目录；也会自动发现同级 ../skill
```

| 变量 | 作用 | 默认 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 解锁生成式编码与对话；未设置时使用本地 Harness 引擎 | — |
| `POWERFUL_MODEL` / `CHEAP_MODEL` | `HarnessRoleRouter` 的强推理 / 高性价比模型 | `deepseek-v4-pro` / `deepseek-chat` |
| `NEOAGENT_SKILL_REPO` | 主技能库根目录 | 同级 `../skill`（若存在） |
| `NEOAGENT_EXTRA_SKILL_DIRS` | 额外技能目录（`os.pathsep` 分隔） | — |
| `BUDGET_MAX_COST_USD` | 单会话成本上限 | `5.00` |

### 4. 终端里的 Agent

```bash
neo        # 流式终端 Agent：<think> 折叠渲染、40% 上下文徽标、并发工具
           # 内置命令：/skills  /devops  /desktop  /metrics  /tasks  /help
```

### 5. 闭环交付（CLI）

```bash
neo-devops init                      # 初始化 .neoagent-devops/ 账本与 devops.toml
neo-devops scaffold --apply          # L1：补齐四层 AI 原生文档骨架（非破坏）

neo-devops new "Add apply_discount pricing" --from-git --mode unattended
neo-devops autopilot <loop_id> --dry-run       # 编码 → 检视⇄修复 → CI⇄修复 → 金丝雀
neo-devops feedback <loop_id> --input feedback.jsonl   # 反馈聚类 → 派生 HOTFIX / ITERATION
neo-devops approve <loop_id> --point release --by tech-lead

neo-devops status | metrics | verify-ledger
neo-devops skills --stage review --files app/calculator.py
neo-devops harness-audit && neo-devops privacy-scan
```

### 6. IDE 集成（MCP）

```json
{
  "mcpServers": {
    "neoagent-devops": { "command": "neoagent-mcp", "args": ["--root", "."] }
  }
}
```

---

## ✦ 架构

<p align="center"><img src="docs/assets/architecture.jpg" alt="NeoAgent Studio 架构总览" width="100%" /></p>

```mermaid
flowchart LR
    I[INTAKE<br/>风险分级 · 技能路由] --> B[BUILD<br/>TDD 编码]
    B --> R{REVIEW<br/>独立评审}
    R -- 问题 --> F1[fix-brief.md] --> B
    R -- 通过 --> P{PIPELINE<br/>CI 门禁}
    P -- 失败 · 三分类 --> F2[repair brief] --> B
    P -- 通过 --> RL[RELEASE<br/>5% → 25% → 100%]
    RL -- SLO 劣化 --> RB[自动回滚] --> L
    RL --> O[OBSERVE<br/>反馈聚类]
    O -- HOTFIX / ITERATION --> I
    O --> L[LEARN<br/>L7 SAFE 自演进]
```

| 层 | 组成 | 关键模块 |
|---|---|---|
| 交互层 | NeoAgent CLI · NeoAgent Studio · `neo-devops` · MCP / Webhook | `neoagent/cli/` · `neoagent/desktop/` · `neoagent/mcp/` |
| 推理层 | `<think>` 流解析 · 跨轮思维链折叠 · 角色路由 · 并发工具 + CapabilityToken | `neoagent/core/deepseek_harness.py` |
| 治理层 | Harness L1–L7 | `neoagent/devops/harness.py` |
| 执行层 | 七阶段闭环引擎 · 有界自愈 · 金丝雀发布 · 反馈派生 | `neoagent/devops/engine.py` |
| 能力层 | 渐进式技能库 · DLP 隐私引擎 · SHA-256 账本 · 交接产物 | `neoagent/skills/registry.py` · `neoagent/devops/privacy.py` |

---

## ✦ Harness L1–L7

| 层 | 名称 | 机械约束 |
|---|---|---|
| **L1** | 信息边界 | 每个阶段声明 `must_know` / `forbidden_know`；`lite` / `full` SDD 路由；四层仓库 `AGENTS.md → docs/AI-Map.md → specs / changes / architecture / knowledges` |
| **L2** | 工具结果提炼 | 单行 grep 式日志、失败输出蒸馏、超时重试守护 |
| **L3** | 子代理门禁 | 仅当 `自包含输入 ∧ 结构化输出 ∧ 高独立性` 才派发子代理 |
| **L4** | 记忆与上下文 | `SMART ≤ 30%` · `WARNING 30–40%` · `> 40%` 强制 Context Reset 与 `checkpoint-handoff.md` |
| **L5** | 独立评估 | 生成者与评审者上下文物理隔离；规格 / 设计阶段门禁 |
| **L6** | 机械约束 | 反作弊 AST 检视（禁止删断言 / skip / 降覆盖率）、路径越界防护、SHA-256 防篡改账本、出站 DLP |
| **L7** | SAFE 自演进 | Sense → Adapt → Formalize → Evaluate；`DATA` / `RULE` / `STRUCTURAL` 分级，结构性变更必须人工确认 |

---

## ✦ 设计语言

Studio 以 **iOS 的克制质感 × Codex 的专注工作流**为设计基调：

- **品牌标识** —— 圆角超椭圆应用图标，霓虹渐变 `N` 字形如一条从起点折返再上升的路径，象征「生成 → 评审 → 再上升」的闭环；环绕的轨道与卫星点代表持续运行的 Agent。源文件：[`neoagent/desktop/static/logo.svg`](neoagent/desktop/static/logo.svg)。
- **系统级组件** —— 毛玻璃侧栏、分段控件、iOS 开关、底部弹层、胶囊 Toast、SF 风格线性图标，全部手写零依赖。
- **Codex 式会话** —— 居中大标题与建议卡片、悬浮输入框、推理过程流式展开并自动折叠。
- **数据可视化** —— Apple Watch 式上下文圆环（带 40% 红线刻度）、七阶段步进器、KPI 卡片。
- **深浅双色** —— 完整的设计令牌体系，跟随偏好持久化。

<p align="center"><img src="docs/assets/logo.png" alt="NeoAgent Studio logo" width="140" /></p>

---

## ✦ 质量门禁

<p align="center"><img src="docs/assets/quality-gates.jpg" alt="ruff · pytest · privacy-scan · harness-audit" width="92%" /></p>

```bash
python -m ruff check neoagent tests
python -m pytest tests -v
python -m neoagent.cli.devops_cli privacy-scan
python -m neoagent.cli.devops_cli harness-audit
```

测试覆盖闭环端到端（评审拦截 → 修复 → CI 自愈 → 金丝雀 → 回滚 / 反馈派生）、评审器与安全、技能注册表、Harness 各层、Studio API 与 SSE、MCP 服务、记忆与上下文回归等。

---

## ✦ 复现展示素材

所有 GIF / JPG 均可在本地一键复现（需要 Node 18+ 与 Chrome / Edge，Python 依赖 Pillow）：

```bash
python scripts/showcase/serve_demo.py --port 8765          # 合成演示仓库 + 离线脚本化编码器
node scripts/showcase/capture_ui.mjs http://127.0.0.1:8765 out/   # 无头浏览器录制 Studio
python scripts/showcase/make_assets.py --ui-frames out/    # 合成 GIF / JPG / 架构图 / 质量门禁
```

演示数据完全合成：中性的支付网关仓库、15 项中性技能、临时目录路径在录制时统一替换为 `~/demo`，素材生成时技能发现被固定到合成技能包。

---

## ✦ 项目结构

```text
neoagent/
├── core/          # DeepSeek Harness、Provider、记忆与 40% 上下文、安全
├── devops/        # 闭环引擎、评审器、自动修复、发布、Harness L1–L7、DLP、指标
├── skills/        # 三级渐进式技能注册表与 F1–F4 校验
├── desktop/       # NeoAgent Studio：零依赖服务端 + static/（iOS × Codex 前端）
├── cli/           # neo（终端 Agent）与 neo-devops（闭环 CLI）
├── mcp/           # neoagent-mcp：IDE 集成
└── server/        # 可选 FastAPI 数据面
desktop/           # 可选 Electron 外壳
scripts/showcase/  # 演示仓库、录制与素材合成
docs/              # 架构文档与展示素材
```

更多细节见 [`AGENTS.md`](AGENTS.md)、[`docs/AI-Map.md`](docs/AI-Map.md) 与 [`docs/ARCHITECTURE_DEVOPS.md`](docs/ARCHITECTURE_DEVOPS.md)。

---

## ✦ 隐私承诺

本仓库不包含任何组织名称、内部系统名、内部网址、个人工作站路径或凭据。`privacy-scan` 在 CI 中作为强制门禁运行，可通过 `devops.toml` 的 `[privacy].blocked_terms` 追加自定义敏感词。
