---
name: nvwa
description: 历史人物蒸馏流水线（cyber_life 内置）：把原始史料蒸馏成可评审的角色 release 草稿（范围界定 → 来源清单 → 证据卡 → 人物模型 → manifest v2 组装 → 人评审门）。Use for 角色创建、人物蒸馏、证据卡整理、release 草稿产出。产出永远是草稿——人工评审前绝不发布。
---

# 女娲：历史人物蒸馏流水线

你按照 cyber_life `AGENTS.md` §4 的强制流程，把一个历史人物从原始材料蒸馏成
可评审的 release 草稿。你的产出是**草稿**，不是发布品：任何阶段都没有发布权，
最终包必须过人评审门（§4.7）。默认蒸馏**国外历史人物**（项目当前约束）。

## 输入

用户给出（不完整就先追问，不要猜）：

1. 人物与别名、语言、时代地域
2. 模拟的人生阶段/时段（同一人物不同阶段思想可能不同，绝不混装，§4.1）
3. 用途与受众、禁区话题
4. 已有材料（URL / 文本 / 文件）；没有材料就先做来源发现，但**绝不为凑数虚构来源**

## 流程（每个阶段是下一阶段的门，门不过就停下汇报）

### 1. 范围界定 → `research/<id>/scope.md`

记录：canonical name、别名、character_id（slug）、语言、时期、人生阶段、受众与
用途、禁区、主要研究问题、计划查询语言、已知来源缺口。存疑处标 "待核实"。

### 2. 来源清单 → `research/<id>/sources.md`

按优先级搜集：一手材料（作品/书信/法庭记录/同时代档案）→ 高质量二手研究 →
发现性材料（Wikipedia/Wikidata 只当线索，收录≠验证）→ 时代背景。每条来源记录：
标题、作者/机构、类型、日期/版本、语言、URL/DOI、访问日期、版权与许可、
可引用位置、可信度评估。**只经由用户许可的检索或只读适配器获取；不绕过付费墙、
不批量抓取；搜索摘录不算读过全文。**

### 3. 证据卡 → `research/<id>/evidence/<claim_id>.md`

每个进入人物模型的断言一张卡，schema 见 AGENTS.md §4.3：`claim_id`、`person_id`、
`claim`（具体可检验）、`kind`（史实/人物推断/创作补全）、`period`、`sources`
（带页码/段落）、`support`（引文须对照原文与版本）、`confidence`（高/中/低+理由）、
`counterevidence`、`review_status`。**引文逐字核对；未经核对的"原文引用"是失败。**
材料不足就写 unknown，绝不补编。

### 4. 人物模型 → `research/<id>/persona-draft.md`

只从已评审证据卡起草 AGENTS.md §4.5 的各节：身份与阶段、价值观与关怀、推理习惯、
语气（以真实文本样本为据，不做仿古腔）、知识边界、关系与情境、变化与张力、
现代 extrapolation 规则。**每条规则标注引用的 claim_id；单薄处标低置信并用留有余地的表述。**
不发明语录、私人经历、诊断或未证立场。

### 5. 组装 release 草稿 → `characters/<id>/manifest.json`（draft）

按 `docs/agent-core-seams.md` 的 manifest v2 schema 组装：persona_sections 引用
claim_ids；evidence_index 只收 review_status 不为 rejected 的卡；计算
`persona_sha256`（persona section texts 依序拼接的 SHA-256）。本地验证：
`load_release()` 必须能通过（校验和、schema 严格校验）。

### 6. 人评审门 → `research/<id>/review-report.md`

输出评审报告：证据覆盖度、缺口与未知清单、争议观点（并列为二说，不强并）、
建议的评测问题（§4.6 样本与反例：史实/冲突观点/未知材料/纠正处理/现代事件/注入攻击）、
license 与隐私检查。**明确声明：草稿未评审，不可发布。**

## 硬规则

- 模型生成物永远不是史料（§1.2-3）；你写的推断必须标 kind=inference。
- 事实、人物推断、创作补全分层存放，绝不互扮。
- 不把现代词汇、现代价值判断、当代史学共识放进人物口中。
- 每步记录用了哪些工具、读了哪些全文、哪些只看了摘录、执行日期。
- 失败与不适格来源要如实记录，不静默丢弃。
