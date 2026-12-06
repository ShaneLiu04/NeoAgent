# 全仓代码检视报告（2026-12）

## 基本信息

| 项 | 内容 |
|---|---|
| 检视范围 | 全仓：98 个 Python 文件（约 23k 行）+ 6 个 JavaScript 文件（Studio 前端、Electron 外壳、录制脚本） |
| 检视语言 | Python / JavaScript / TOML / Markdown |
| 方法 | 自动化基线 → 5 路并行逐文件检视 → 每条结论回到代码复核 → 修复 + 回归测试 |
| 严重度 | Fatal（安全漏洞、崩溃、数据丢失）/ Major（功能缺陷、稳定性）/ Minor / Suggestion |
| 密度控制 | Minor + Suggestion 上限 ⌈总行数 / 200⌉ = 116；Fatal / Major 不设上限、全部处理 |
| 依据 | CWE、OWASP Top 10 / ASVS、JSON-RPC 2.0、MCP 规范、PEP 8、DORA 指标定义、渐进式发布（canary）实践 |

自动化基线使用扩展 ruff 规则集（`B,S,SIM,PERF,PLE,PLW,RUF,UP,C4,BLE,TRY,RET,PIE,ARG,ERA,C90`），得到 1034 条原始告警，筛出 74 条高信号项作为线索。其中大部分是误报，例如枚举名 `TOKEN` / `PASS`、来自配置文件的流水线命令，所以真正的缺陷靠逐文件阅读确认。

## 检视统计

| 严重度 | 发现并修复 | 说明 |
|---|---|---|
| Fatal | 11 | 全部修复并附回归测试 |
| Major | 51 | 全部修复；其中 1 条被证实为测试固化的缺陷，已同步更正该测试 |
| Minor | 22 | 在密度上限内，只处理有真实风险的项 |
| 登记未改 | 11 | 见“遗留项”，均为设计层面的后续工作 |

检视前，五个子域的平均评分为 ★★☆☆☆（2.4 / 5）；修复后自评为 ★★★★☆。

## Fatal

| # | 位置 | 问题 | 修复 | 标准 |
|---|---|---|---|---|
| F1 | `desktop/server.py`、`blueprint/executor.py` | 本地 Studio 不校验 Host / Origin / Content-Type；`acceptance` 动作把请求体里的 `cmd` 以 `shell=True` 执行，任意网页都能构造“建环 → 蓝图 → 验收”三连请求，在用户机器上执行命令 | Host 白名单（防 DNS 重绑定）、同源 Origin、强制 JSON（触发预检）；HTTP 层不再接受命令；验收命令拆成 argv、不经 shell | CWE-352、CWE-78、CWE-350 |
| F2 | `core/config.py`、`server/app.py` | FastAPI 默认监听 `0.0.0.0`、无 API Key、CORS `*` 且允许凭据；WebSocket 不鉴权 | 默认 `127.0.0.1`、CORS 默认关闭且禁止通配符带凭据；非回环地址缺 `API_KEY` 时拒绝启动；`hmac.compare_digest`；WebSocket 同样校验 | CWE-306、CWE-942 |
| F3 | `core/notify.py` | 提醒文本拼进 PowerShell 双引号 here-string，`$(...)` 会被执行 | 脚本保持常量，文本经环境变量传入，在 PowerShell 内做 XML 转义 | CWE-94 |
| F4 | `core/notify.py` | 提醒文本拼进 AppleScript 源码，可经 `do shell script` 执行命令 | 改用 `on run argv`，文本只作为参数 | CWE-78 |
| F5 | `core/tools/vision.py` | `analyze_image` 不限路径，可把 `~/.ssh/id_rsa` 上传给模型服务商；先读全文件再检查大小 | 复用工作区路径约束；按扩展名白名单；读文件前先校验大小 | CWE-22、CWE-200 |
| F6 | `core/tools/browser.py` | `browse_webpage` 可访问云元数据地址、localhost 控制面；自动跟随重定向；响应体不设上限 | 解析域名并拒绝非公网地址；手动跟随重定向并逐跳复核；流式读取，上限 2 MB；内网访问需显式开启 | CWE-918、CWE-400 |
| F7 | `core/tools/executor.py` | Docker 不可用时静默改为在宿主机执行 | 失败即关闭：只有 `SANDBOX_MODE=process` 显式开启才允许宿主机执行 | CWE-636 |
| F8 | `core/orchestrator.py` | 子代理不继承能力令牌，拿到的是 `Capability.ALL`，受限代理可借委派提权 | 用 `ContextVar` 传递父代理令牌，子代理只能同权或降权 | CWE-269 |
| F9 | `core/security.py` | 安全计算器的 `9**9**9`、`'a'*10**9` 会卡死共享事件循环 | 按结果位数和序列长度设上限 | CWE-400 |
| F10 | `devops/ledger.py` | Studio 多线程下，loop ID 分配和哈希链追加都是“先读后写”，会产生重复 ID、链分叉；删除一个 loop 文件后新 ID 会覆盖已有记录 | 线程 + 进程两级可重入锁；ID 取 max+1；唯一临时文件名；尾部读取最后一条事件；尾部损坏时拒绝续链 | CWE-362 |
| F11 | `devops/engine.py`、`mcp/server.py` | AI 客户端可通过 MCP `devops_approve` 为 HIGH 风险变更签署“人工审批” | 审批记录来源渠道；HIGH 风险拒绝来自 agent 渠道的审批 | 职责分离 |

## Major（按子域归类）

- **交付闭环：**
  - 审批不绑定 diff：返工回到 BUILD 时会清除 review / release 审批。
  - 审计链被篡改时，指标和 Harness 视图会整体崩溃：改用不抛异常的 `audit_chain_status`。
  - dry-run 发布会真实 sleep 20 分钟，并被计入 DORA：现在 dry-run 不再 sleep、不计入，单独统计。
  - NaN 遥测会被判为健康：拒绝非有限值和越界值。
  - canary 一次健康就提前结束观察：改为观察完整个窗口。
  - 发布命令在 Windows 上会残留引号。
  - 流水线、发布、蓝图三处命令超时后不会杀掉整棵进程树：统一改用 `run_bounded`。
- **检视引擎：**
  - 删除整个测试文件可以绕过反作弊。
  - 被删的 SQL 注释行 `-- x` 被当成文件头：diff 解析改为按 hunk 行数计数。
  - `yaml.load(..., Loader=SafeLoader)` 被误报为 CRITICAL。
  - 重命名文件中的既有问题被同时记成“引入”和“修复”。
  - 同类问题重复出现会虚增“修复”计数。
  - 基线分支解析失败时被静默吞掉，所有已提交改动都不会被检视。
  - 未暂存的新源码文件不进入检视。
  - 隐私扫描的整行豁免可被 `<b>` 或 “example” 绕过。
- **需求蓝图：**
  - NO_GO 验收会显示为 COMPLETE。
  - 验收不检查前置条件，空规格也会判 GO。
  - lite 与 full 轨道的产物互相残留。
  - 状态文件非原子写入，损坏后被当作空状态，下一次保存会把规格丢掉。
  - G3 闸门的“裸数字”漏洞：任何数字都能让模糊描述过关。
  - 两个正则存在 ReDoS（多项式回溯）。
  - 解析不了 Markdown 标签形式的 5D 自检，包括仓库自己生成的格式。
  - 脚本化实现器会伪造“已验证”证据：现在明确标注“模拟、未执行”。
- **规范栈：**
  - 分析“修改前”代码时实际读的是新文件：改为对工作区文件应用反转 diff，重建修改前的源码。
  - 只改函数体导致超长的情况不被检查。
  - 三条规则的误报：`finally` 中清理循环里的 `continue`、立即使用的 `key=lambda`、pydantic / `Meta` 这类声明式类。
- **MCP / CLI / 技能：**
  - 一行畸形 JSON 就能让 MCP 进程退出。
  - 对通知消息也发了回复。
  - 错误码不符合 JSON-RPC 规范。
  - `skills --validate` 永远返回 0。
  - CLI 会把 traceback 直接抛给 `--json` 调用方。
  - 聊天中 `/devops` 后跟不配对的引号会导致会话崩溃。
  - 普通的逗号列表会触发付费的子代理并行调研。
  - 无 PyYAML 时，front-matter 解析在 BOM、块标量、行内注释、`null` 上出错。
- **Agent 运行时：**
  - OpenAI 的 key 会被发送给其他厂商。
  - 文件工具会剥掉开头的点（`.env` 被当成 `env`）。
  - 临时文件和备份文件会跟随符号链接，并发写入共用同一个临时名。
  - 输出无上限，超时后残留孤儿进程。
  - `run_python` 并发调用共用同一个脚本文件。
  - 工具超时、成本预算这两项都从未生效。
  - 智能路由几乎从不生效，便宜模型还用错了 provider。
  - 单个超大轮次会把整段对话（包括当前问题）删光。
  - LangGraph 递归上限比 `max_turns` 先触发。
  - `/clear` 并没有清除历史。
  - 周期任务首次触发后就无法删除，`repeat_count` 和起始时间被忽略。
- **桌面端：**
  - SSE 响应头发出之后出现的错误会让回答气泡为空。
  - Electron 后端起不来时进程崩溃，或残留孤儿后端。

## 行为变更（升级须知）

| 变更 | 影响 |
|---|---|
| `SANDBOX_MODE=docker` 且 Docker 不可用时，`run_shell` / `run_python` 直接拒绝执行 | 需要宿主机执行时请显式设置 `SANDBOX_MODE=process` |
| `neoagent-server` 默认只监听回环地址；对外监听必须配置 `API_KEY`；CORS 默认关闭 | `.env.example` 已同步 |
| Studio API 拒绝跨源请求和非 JSON 的 POST；Studio 发起的验收不再接受命令 | 前端本来就以同源 JSON 请求，行为不变 |
| `neo-devops acceptance --cmd` 不再经过 shell | 不能再使用管道、`&&` 或重定向 |
| dry-run 发布不再等待 soak 时间，也不计入 DORA | 新增 `dora.dry_run_releases` 字段 |
| `skills --validate` 有失败项时退出码为 2 | 可以直接作为 CI 门禁 |
| MCP `devops_approve` 拒绝 HIGH 风险变更 | HIGH 风险审批请使用 CLI 或 Studio |
| 返工回到 BUILD 时清除已有的 review / release 审批 | 需要对新 diff 重新审批 |
| 基线分支无法解析时报错；未暂存的源码文件纳入检视 | 请在 `devops.toml` 中正确配置 `base_branch` |
| 验收要求所有任务通过且 S/D/C 审查通过；空规格判为 NO_GO | — |
| 网页抓取默认拒绝内网地址 | 需要访问内网时设置 `NEOAGENT_ALLOW_PRIVATE_FETCH=1` |

## 遗留项（已登记，未在本轮修改）

1. 顶层代理默认仍持有完整能力。收紧需要配套的提权交互，本轮已用“沙箱失败即关闭”和“子代理继承令牌”两项缓解。
2. 网页抓取在“检查地址”和“建立连接”之间仍存在 DNS 重绑定窗口，需要做 IP 固定。
3. 长期记忆跨会话共享；用户画像写入可能被注入指令持久化。
4. 内部 LLM 调用（记忆摘要、子代理）可能混入用户看到的流式输出。
5. MR webhook 缺少 HMAC 签名校验。对外暴露时由 API Key 中间件兜底。
6. Docker 运行参数可进一步加固，例如 `--user`、`--ipc=none`、固定镜像 digest。
7. TDD 控制器还没有亲自重跑任务测试，目前依赖实现者回报的结果。
8. 合并 LLM 蓝图后，任务的 `produces` / `consumes` 没有随接口重建。
9. 可观测性指标在长时间运行的服务里会无限增长。
10. 用户画像和定时任务的 JSON 不是原子写入。
11. Studio 前端缺少统一的错误提示，请求进行中也没有禁用按钮。

## 验证

- `ruff check`（项目配置）：通过。
- `pytest tests -q`：218 通过，1 跳过（FastAPI 服务依赖 `apscheduler`，属于可选依赖）。新增回归测试 64 个，见 `tests/test_code_review_hardening.py`。
- `node --check`：Electron 主进程、preload、Studio 前端、录制脚本全部通过。
- `neo-devops privacy-scan`：CLEAN。
- 五个展示用 CLI 剧本端到端重放：闭环、检视协议、需求蓝图、蓝图护栏、规范栈，全部无错误，验收结果为 GO。
- 根因清单 `.bug-patterns/checklist.md`：9 条规则都能命中各自的真实缺陷样例，对本次改动零误报。由 `BugPatternReviewer` 在每次检视中自动执行。
