# dsh-flymemory

[English](README.md) | 中文

[![npm](https://img.shields.io/npm/v/dsh-flymemory)](https://www.npmjs.com/package/dsh-flymemory)
[![Listed on dsh-plugin.org](https://dsh-plugin.org/badges/listed.svg)](https://dsh-plugin.org/plugins/aujurd22/dsh-flymemory)

给 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 用的长期记忆插件——
**它还记得"什么已经变了"。**

你大概熟悉这个场景：新开一个会话，又得从头讲一遍——这项目是干什么的、我们定过什么、试过什么、
哪儿炸过。讲完十分钟，它信心满满给你一套你三周前就放弃的方案，因为那套方案还在记忆里，
而记忆里没人记下"它已经不作数了"。

这个插件主要解决的就是后半句。市面上的记忆工具大多在解决"记得更多"，
它顺手解决另一个问题：**别再拿过期的当真。**

## 试一下

三种装法，装的是同一个插件：

```bash
npm i dsh-flymemory          # 命令行，永远是最新版
```

- **在 DSH 里**：侧栏 → 插件 → 市场 → 搜 `flymemory` → 安装。
  （市场索引每天同步一次，今天的版本可能明天才显示；想立刻拿到最新版就用
  `npm i dsh-flymemory@latest`。）
- **网页**：[dsh-plugin.org](https://dsh-plugin.org/plugins/aujurd22/dsh-flymemory) 和
  [awesome-dsh-plugin.com](https://awesome-dsh-plugin.com/p/aujurd22/dsh-flymemory/) 都有条目。

装完先看状态：

```bash
dsh-flymemory status         # 在不在跑、库在哪、里面有多少条
```

然后在 DSH 里问一个"你昨天那个对话里说过的事"。如果它能接上你没交代的上下文，就是通了。

装的时候有两件事会慢一次：

- **第一次启动约 10–13 秒**（要把嵌入模型读进内存），之后服务常驻，回答是毫秒级的；
- **首次安装会下载一个 915 MB 的多语言嵌入模型**，只下一次。

所有东西都在你本机：一个库文件、一份使用账本，都在 `$DSH_HOME/flymemory-data`。
不往任何地方发。

## 它到底干了什么

| | 你得到的 |
|---|---|
| **跨会话、跨客户端记得住** | ZCode / Qoder / DSH 可以共用一份库，每条都标着是哪个客户端写的，召回时能看出"是谁告诉谁的" |
| **知道什么过期了** | 结论变了，旧的那条不是删掉而是**退役**：留着 `valid_from`/`valid_to` 和取代它的那条，但不再出现在正常召回里 |
| **能回答"当初我为什么这么以为"** | 退役的条目连日期一起留着，历史可以翻，而不是被覆盖 |
| **更新时顺带带回历史** | 命中一条替换过旧结论的条目时，会把它和旧状态作为一个证据单元（`[lifecycle: ...]`）一起返回，同样受字符预算约束 |
| **每轮开销很小** | 每轮只注入一段有上限的指针索引（≤1.2 KB），模型需要哪条再去拉全文 |
| **避免冗余命中** | 命中按互补相关性排序：与已选中的条目过于相似的会被扣分，重复记忆不会挤掉不同的证据 |
| **能看见"用了没有"** | `usegate.jsonl` 记录每个被注入的指针：展开了、又召回了、还是被取代了——记忆到底有没有用，第一次能查 |
| **信任边界 U > T > A** | 用户通道条目（U）不会被模型条目（A）静默改写、直接被 supersede 或抢占 `state_key`；工具/auto/import 为 T |
| **拒绝无出处字面量** | dream 蒸馏与 components 抽取会丢弃 cited source 里没有的 URL、路径、IP、端口、版本号、错误码和反引号标识；合并带保留证书 |
| **保留数字证据与更广候选** | 分句不会拆坏千分位（`1,800` 保持完整），`flymemory_recall_block` 先在 top-50 候选池里选再按预算打包 |
| **会自己收拾** | 每日一趟：用模型合并重复、退役过期状态、整组折叠、把文件缩小；合并必须保留数字、日期、URL 和路径 |

## v2.0：状态时间线 + 候选隔离区

v2.0 把本地合成记忆实验里验证出的两个最关键机制做成正式能力，重点解决“同一事实更新多次之后怎么查、低可信写入怎么不污染主库”：

- **类型化状态时间线侧车** — `flymemory_state_resolve(state_key, mode, at_time, min_trust)` 支持 `current`（最新版本）、`initial`（最早版本）、`at_time`（时间戳/日期当时有效的版本）、`history`（完整版本链）；`flymemory_timeline_stats` 查看 key 数、版本数、U/T/A 信任分布、重叠与空洞。时间线是从现有条目字段（`state_key`/`state_value`/`valid_from`/`valid_to`/`source`）重建的投影，**不修改 pickle 格式**，原有 23 个工具行为不变；`min_trust=U/T/A` 可过滤低信任版本。
- **未验证写入的隔离区** — `flymemory_candidate_add` 把低置信/候选记忆写入 append-only JSONL 侧车（不进入召回）；`flymemory_candidate_list` / `flymemory_candidate_drop` 查看或丢弃；`flymemory_candidate_promote` 在审核后把候选转入主库，`source=auto`（信任 T），并保留候选 id 审计。未 promote 的候选永远不会被回忆；两个入口都先拒绝凭据类内容。

**真实 LoCoMo10 MCP pilot（2026-12-24）**：与外部验证完全同一批 seed42 分层 100 QA，使用 v2.0 默认 raw 路径（`flymemory_remember` 入库 sessions → `flymemory_recall_block` 检索 → 同 `deepseek-v4.1-flash` reader 与 LoCoMo judge）得 **34/100 = 34.0%**（Wilson 95% [25.5%, 43.7%]；0 judge 错误、0 空检索）。这明显低于旧 research harness 同题 62%；抽查发现 `recall_block` 默认打包约 22 条碎片短发言（2.4k 字符），缺少完整 session/邻窗连贯上下文。标准 LoCoMo 没有结构化 `state_key`，所以它测的是默认 raw 记忆路径，不是新 timeline resolver 的效果。机制端到端已 48/48 通过，但默认 raw 检索在真实 LoCoMo 上仍不具竞争力；详见 lab workspace `locomo_v2_mcp/LOCOMO_V2_MCP_REPORT.md`。

**v2.1 恢复（2026-12-24）**：同一 seed42 LoCoMo100，保留原始 timestamp + `force_new`、逐 turn 带日期/speaker 文本、修复 `recall_block` 邻窗（raw top hits ±2 chunks、同 session 批次）、top_k100 与 14k/900/parent0.30/neighbor0.12 上下文配置。纯检索 + 旧回答协议达 **56/100 = 56.0%**（原34%）；通用回答协议 v3.1 达 **59/100**；再经多候选（v2/v3/v3.1/v3.2）verifier/selector 达 **63/100 = 63.0%**，Wilson 95% [53.2%,71.8%]（注意：仅比旧62%多1题、CI重叠，不是稳健领先；63%依赖评估层多候选 verifier 和多次 reader 调用，不是单次自动收益；纯检索修复尚未达旧62%）。完整报告见 lab workspace `locomo_v2_mcp/V21_RECOVERY_REPORT.md`。

**v2.2 全新 holdout 验证（2026-12-24）**：从1,886道从未参与调参的 LoCoMo QA 中全新分层冻结 holdout100（seed777），经真实 MCP 服务运行：v2.1 fine100 配置只有50%；复杂 v3.1/v3.2 协议45/51%；多候选 verifier 53%——之前的63%带乐观偏差。把插件默认上下文改成紧凑 **parity 格式**（fine top50 使用原始日期标签 → 3个session parent 各首1500字符 → raw top2 hits ±2邻居，按预算缩放）并用 `source=import` 回放历史，fresh holdout 提升到 **60/100 = 60.0%**，Wilson [50.2%,69.1%]，同 holdout 旧 research harness 为 **57%**（配对 old-only5 / new-only8；+3不显著）。有效改进是上下文组织，不是多加 verifier 调用。默认已改为 `parity_format=True, top_k=50`；v2.1 未泛化的 prompt 追加规则已撤销。完整报告见 lab workspace `locomo_v2_mcp/V22_HOLDOUT_REPORT.md`。

**v2.2 全套 LoCoMo10（2026-12-24）**：全部 **1,986** QA（10对话，不抽样，v2.2默认MCP parity上下文，8并发，0 judge/harness错误）→ **1246/1986 = 62.74%**，Wilson 95% **[60.59%, 64.84%]**。分类别：Cat1 multi-hop 31.2%（88/282）、Cat2 temporal 69.8%（224/321）、Cat3 open-domain 36.5%（35/96）、Cat4 single-hop 73.0%（614/841）、Cat5 adversarial 63.9%（285/446）；对话间57.7%–70.5%。失败归因：Cat1–4的579个错误中244个是误弃答（42%），其中许多答案关键词其实已在上下文；Cat5弃答259题中256题判对，而不弃答的187题仅29题判对。优先改进：证据span核验的答/弃答协议（减少误弃答但不放松对抗门控）、多跳/计数聚合、低top_sim自适应检索（<0.45正确率52.5% vs ≥0.75 75.2%）。报告见lab workspace `locomo_v22_mcp_full/FULL1986_REPORT.md`。

**v2.2 LongMemEval-S full500（2026-12-25）**：同一500题、同reader/judge/回答协议，v2.2默认parity上下文 **370/500 = 74.0%**，Wilson [69.98,77.65]，0 errors；旧 research harness v4 为 **377/500 = 75.4%**（old-only27/new-only20/both350；exact McNemar p≈0.382，不显著）。分题型：single-session-user 70/70（+2）、temporal-reasoning 90/133（+2），preference 11/30、assistant 48/56、knowledge-update 68/78、multi-session 83/133各低2–3。LongMemEval基本同水平略低1.4pp，LoCoMo fresh holdout为60% vs旧57%。报告见lab workspace `full500_v22/FULL500_V22_REPORT.md`。

**v2.3 语义建议门控 + Advice 协议（2026-12-25）**：先做一个**语义请求门控**（不是关键词匹配；排除“X曾建议什么”这类事实回顾），LongMemEval500中32题进入“抽取用户物品/计划/约束/喜恶→生成建议”协议。完整基准结果：LongMemEval-S full500 **385/500 = 77.00%**，Wilson [73.11%,80.47%]（基线370、旧research377；配对new-only34/old-only26，p≈0.366）；preference **11/30→25/30**；gate TP29/30、FP3/470。LoCoMo full1986 **1249/1986 = 62.89%**（基线1246；gate触发17、修好3、回退0）。`EXTRACT_PROTOCOL` 顶部已加入语义请求门控并强化建议分支。注意：基准用的是独立的一次单词LLM gate + advice 协议（0 errors）；插件prompt把门控写成模型自身的语义判断，77.0%是协议结果，不能据此断言默认单次调用每题都达到。
报告见lab workspace `full500_v22/V23_ADVICE_REPORT.md`。

依据（仅合成实验机制验证，不是真实基准成绩承诺）：在本地合成更新实验里，无门控追加注意力的当前值准确率约 60%，而热槽+历史版本层达到 100%；任意中间 at-time 查询只有完整版本链+时间索引达到 100%；当后来 90% 的写入不可信时，trust-gated 热槽仍 100%，无门控“后写覆盖”掉到 42%。真实泛化请以下方 LoCoMo 外测限制为准。

## 最常用的三条

```bash
dsh-flymemory doctor     # 为什么跑不起来（python / 模型 / 端口 / 库）一屏看完
dsh-flymemory ledger     # 上一轮注入了什么，哪些真的被用了
dsh-flymemory wiki       # 把库导成一份能读的「当前真相」页
```

想让它自己想想：

```bash
dsh-flymemory dream --window 90          # 把最近 90 分钟蒸馏成能长期用的结论
dsh-flymemory dream --reorganize         # 每日宏观整理（见下）
dsh-flymemory dream --components-apply   # 派生 components + groups 侧车索引，不改原始库
dsh-flymemory organize --apply           # 退役过期状态、合并完全相同文本
dsh-flymemory vacuum --older-than 30     # 真把文件变小
```

## 为什么不直接用「笔记表 + 余弦检索」

笔记表负责存和找相似的，这只干了一半。另一半是：**这么多条里，哪条还是真的。**

| | 笔记表 + 余弦 | dsh-flymemory |
|---|---|---|
| 一个事实变了 | 新旧一起被召回 | 旧条目退役，正常召回看不见 |
| 同一句话说了两遍 | 越堆越多 | 分级去重：合并或加强 |
| "X 现在是什么" | 你自己拼查询 | `state_key` 保留当前值 + 完整历史值 |
| 新旧 | 都一样新 | 幂律衰减按保留度加权 |
| 哪来的 | 丢了 | 每条带 `source` 和 `app:<名字>` |
| 有没有用 | 不知道 | 使用账本 |

## 每天醒一次

只按时间窗口整理，看不出"两个话题其实是一件事"；整库重写能看出来，但容易漂。每日那一趟卡在中间：
读一份有上限的摘要（8 个主题桶 × 12 条），让模型给最多三条长期结论 + 重复对，然后写成**一条**
playbook；昨天的 playbook 会被退役进这条，所以宏观视图永远只有一份，而且不会跟证据打架。

Windows 上是每天 04:30 的计划任务；其它系统一行 cron：

```
30 4 * * *  dsh-flymemory dream --reorganize --reorganize-apply
```

## 效果到底怎么样

一句话：公开的长记忆基准（LongMemEval oracle，120 题，同一个 reader、同一个 judge）上，
这个插件的协议是 **69.2%**，朴素检索 50.8%，而 token 只有"把整段历史塞进 prompt"的三分之一。
和市面上常用的那个记忆库比是**平手**（58.3% vs 56.7%）。

**LongMemEval-S pilot（2026-12-23）**：两个 stratified 20 题种子去重后共 38 题，同
`deepseek-v4.1-flash` reader/judge 路径：基线 FlyMemory 读取协议 **29/38 = 76.3%**；
修复千分位 chunk、扩大 fine 命中覆盖（top-50 / 约 5.95k 字符）、加 ±2 chunk 邻窗、
完善日期更新与算术回答规则后 **33/38 = 86.8%**（无记忆对照 9/38 = 23.7%）。
这是小样本 pilot，不能直接和 MemKernel 的 500 题横比；优化后的读取也更贵
（含 extract/answer/judge 三调用约 3.7k vs 2.5k prompt tokens/题）。剩余 5 个错题：
两类计数/聚合、两类时间题、一个历史状态题。原始行与分析见 lab workspace 的
`lme_memkernel_eval/RESULTS.md`。

**Full-500 正式规模（同协议，2026-12-23）**：500 题全部跑完，**377/500 = 75.40%**
（Wilson 95% [71.44%, 78.97%]，5 能力 macro 76.94%）。分类：single-session-user 97.1%、
single-session-assistant 91.1%、knowledge-update 89.7%、multi-session 64.7%、
temporal-reasoning 66.2%、preference 46.7%、abstention 80.0%。平均每题约
3,752 prompt + 148 completion tokens（extract/answer/judge 三次调用）。MemKernel 自报
严格 128KB 固定存储为 67.80%；这里是同数据、同 reader/judge 下我们更大上下文协议的准确率，
**不是同字节预算对比**。

**路由协议 v5 研究结果（2026-12-23）**：把建议/时间/事实问题路由到不同回答协议后，full-500 合并成绩 **409/500 = 81.80%**（Wilson 95% [78.18%, 84.94%]；496/500 实测，4 道按基线 PASS 假定）。组件：preference 专用模式 14/30→26/30（文本 router TP 30、FP 0）；temporal 事件/日期表协议 88/133→105/133，temporal router 额外命中的 39 道非 temporal 对照 30→33；独立 abstention verifier 门控 abs 24/30→29/30，同时 60/60 非 abs 对照保持不变。完整路由结果包含默认插件 prompt 之外的独立 verifier 调用；`EXTRACT_PROTOCOL` 已加入建议类、近义目标拒答和日期表指导。

**外部验证 — LoCoMo10（冻结 v5，2026-12-23）**：分层 100 QA、同 `deepseek-v4.1-flash` reader 与 MemKernel LoCoMo judge 模板下，baseline v4 **62/100 = 62.0%**，routed v5 **61/100 = 61.0%**（0 提升、1 回退：一道 Cat5 对抗题被误路由到 preference）。LongMemEval-S 的路由增益**没有迁移到 LoCoMo**；81.8% 应按样本内结果对待。LongMemEval-V2 small 未跑（其 UI 轨迹与评分器需要独立适配）。

它**不是**什么：不比模型更聪明，历史很短时不如直接全塞进去，也不擅长猜你的偏好。
完整数字、协议和我们自己**证伪掉的**结论都在 [docs/COMPARISON.md](docs/COMPARISON.md)。

## 诚实的局限

- **同一时间只能有一个写者。** 服务串行化写入；两个进程指向同一个库会打架，
  现在第二份会写成 `*.conflict-<时间>`，而不是悄悄覆盖。
- **偏好类很弱。** 基准数字就是这么说的，别指望画像功能。
- **比纯 JS 插件重。** Python + 915 MB 模型，对面是 SQLite 文件。想要零依赖，还有更简单的选择。
- **召回是 top-k。** 语义离得远的条目就是回不来——这是检索的本质，不是能许愿解决的问题。

## 环境要求

- DeepSeek Harness（这是个 bundle 插件）
- Python 3.10+，装 `torch` 和 `sentence-transformers`（CLI 会自己找，找不到时 `doctor` 会直说）
- Node 20+

## 配置

写在 profile 的 `cordis.patch.yml` 里，不写就用默认值：

| 键 | 默认 | 作用 |
|---|---|---|
| `port` | `8791` | 记忆服务监听的端口 |
| `libraryPath` | 数据目录下 | 用哪个库（多个客户端指同一个） |
| `workingContextChars` | `1200` | 每轮注入的指针索引大小 |
| `workingContextRefreshMs` | `45000` | 指针索引多久刷新一次 |
| `recallProtocol` | `true` | 「需要什么自己拉」的提示段 |
| `answerProtocol` | `true` | 「先抄事实再算」的提示段 |
| `checkpointContract` | `true` | 把压缩摘要折回记忆 |

## 模型能调的工具

共 29 个 MCP 工具，最常用的：

`flymemory_recall_block`（按预算读）、`flymemory_recall`（排序检索）、`flymemory_remember`、
`flymemory_supersede`（让一条事实退役）、`flymemory_state_lookup`、`flymemory_wiki`（当前真相页）、
`flymemory_organize`（日常整理）、`flymemory_vacuum`（瘦身）、`flymemory_redact`（擦掉密钥、保留审计）、
`flymemory_digest`、`flymemory_clusters`。
`flymemory_state_resolve`（current/initial/at-time/history 时间线解析）、`flymemory_timeline_stats`、
`flymemory_candidate_add/list/drop/promote`（隔离区 + 审核转正）。

## 数据放在哪

```
$DSH_HOME/flymemory-data/
  flymemory_v3.pkl                 库（单文件；v2.0 格式不变）
  flymemory_v3.candidates.jsonl    追加式候选隔离事件（v2.0 新增）
  usegate.jsonl                    注入 → 使用 账本
  dream.json                       给 `dream` 用的免费端点 key（只在本地）
```

## 许可

MIT。引擎在 [aujurd22/flymemory](https://github.com/aujurd22/flymemory)，这个包把它 vendored 到
`python/flymemory/` 并接进 harness。
