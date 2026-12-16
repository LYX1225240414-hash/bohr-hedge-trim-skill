---
name: discussion-hedge-trimmer
description: Trim redundant defensive wording from a paper discussion while keeping every necessary limit, negative result and follow-up commitment, with one deterministic command that writes ten checkable products (revised text, change log, material evidence, boundary list, audit counts, sentence table, run log, summary, result.json). Use when a case ships a draft discussion with research notes and asks for a cleaner draft whose edits can be re-checked; standard library only, deterministic, no network, no plotting.
---

# 讨论稿冗余防御性表达清理器

一条命令把堆了多余退让的讨论稿变成十件可核验产物（修订稿/改动表/证据/边界/审计计数/分类表/运行日志/小结/result.json）。
纯标准库，不联网、不读时钟、无随机数，同输入两次运行逐字节一致。

## 1. 何时使用 / 何时不用

适用：中文（或中英混排）论文讨论/结论稿 + 研究记录/设计说明/编辑要求，交付「完整修订稿 + 改动说明 + 材料依据」。
不适用：重做统计、改图表、整篇翻译、投稿排版。只动措辞，不改数据、不新增事实；无冗余句时原样交付（`changes=[]`，`status=ok`）。

## 2. 输入与路径契约

| 路径 | 必需 | 含义 |
|---|---|---|
| `/input/case.json` | 是 | 案例主文件：原稿、编辑要求、`case_id`、可选 `output_contract`（字段名不同也能定位，见第 8 节） |
| `/input/materials/` | 预期 | 研究记录、设计说明等文本材料；题面默认提供，缺失或为空时降级为 `partial`（`no_material_files`），仍出全部产物 |
| `/app/work/` | 是 | 工作目录：写 `index.json`、`candidates.json`、`revised.md` 供检查（不是交付物） |
| `/app/output/` | 是 | 产物目录：十件产物全部写在这里，`result.json` 必须存在 |
| `/skills/weekly-skill/` | 是 | 本 Skill 安装位置；脚本在 `scripts/` 下 |

### 2.1 提交包根文件

| 文件 | 内容 |
|---|---|
| `SKILL.md` | 本文件；YAML frontmatter 含 `name` 与 `description` |
| `SUBMISSION.md` | 提交说明，三段小标题：好任务 / 好作品 / 好效果 |
| `GITHUB_URL.txt` | 第一行作品公开仓库地址，第二行包内相对路径 `SKILL.md` |
| `scripts/` | 六个标准库脚本（第 3 节） |
| `example/` | 自造练习样例（`public-task/P01–P03`，作者自编，非任何评测案例）与单文件真跑摘要（`outputs/P01–P03.md`），以及跨领域盲测样例（`blind/B01`，作者独立撰写，非规则模板生成）；与评测固定案例无关，不含其输入或答案 |

包内只放文本文件（`.md/.py/.json/.txt`），不放 pdf/docx/pptx/png，不写账号、密码或令牌。

## 3. 资源清单

| 文件 | 作用 | 依赖 |
|---|---|---|
| `scripts/case_io.py` | 读 case.json、发现草稿/要求/case_id/契约字段、读材料、分句、数值与 n-gram、sha256 | 标准库 `json os re hashlib` |
| `scripts/defense_scan.py` | 边界规则与冗余规则、逐句分类、缺口对象抽取、材料句对齐 | 标准库 `re` |
| `scripts/rewrite.py` | 确定性改写：删冗余句、裁剪缺口句道歉从句、长度护栏 | 上面两个 |
| `scripts/reconcile.py` | 句级 diff 生成 `changes[]`、六项审计、`evidence[]`、`boundary[]` | 标准库 `difflib re` |
| `scripts/run_case.py` | **唯一入口**：一次运行落盘十件产物；任何异常也落契约同形产物 | 上述四个 |
| `scripts/verify_outputs.py` | 对账复核脚本（不 import 内核）：回原稿/材料重算全部计数、哈希、证据行；与内核同作者同规则，只防产物对不上或被改，不能发现规则本身误判 | 标准库 |
| `example/public-task/`、`example/outputs/`、`example/blind/` | 自造练习案例、每案一份真跑摘要（`outputs/P01–P03.md`）与盲测样例 B01（含人工逐句核对表） | — |

无第三方包，无需安装步骤，容器内没有 pandas/numpy 也能跑。

## 4. 调用方式

```bash
python3 /skills/weekly-skill/scripts/run_case.py \
  --case /input/case.json --work /app/work --out /app/output
```

| 参数 | 默认 | 作用 |
|---|---|---|
| `--case` | 自动查找 | case.json 路径；省略时依次尝试 `/input/case.json` → `/app/work/case.json` → `./case.json` → `./input/case.json` |
| `--work` | `/app/work` | 工作目录（写入检查用中间件） |
| `--out` | `/app/output` | 产物目录（十件产物全部写在这里） |

退出码：`0` = 十件产物全部写齐（`status=ok` 或 `partial` 均如此；是否降级一律看
`status` / `audit` / `uncertainties`，不靠退出码判定）；
`3` = case 不可用（缺 `case.json` / 非法 JSON / 无草稿），此时仍写齐十件契约同形产物
（`status=partial`，`issue_code` 标明原因），产物目录永不为空。

复核：

```bash
python3 /skills/weekly-skill/scripts/verify_outputs.py --case /input/case.json --out /app/output
# 期望输出 problems: 0；非 0 表示产物之间有对不上的数字/哈希/引文
```

## 5. 判定标准

逐句分类（`candidates.json` 每行一个 `kind`）：`protected`（必须保留）/ `redundant`（冗余）/
`neutral`（不动）。优先级：`protected` 逐字 > 缺口对象 > 含数值 > 冗余 > 中性。

### 5.1 必须保留的边界（`kind=protected`）

| 标签 | 判据（正则要点） | 处置 |
|---|---|---|
| `negative_result` | 未见显著差异 / 无显著差异 / 不显著 / 未检出 / 无统计学意义 / `p = 0.41` 之类阴性表述 | **逐字保留** |
| `necessary_limit` | 非随机 / 单中心 / 单臂 / 回顾性 / 探索性 / 样本量小 / `n = 24` / 仅纳入 / 不能外推 / 不适用于 / 缺乏对照 / 检测限 / 混杂 / 偏倚 / 无法排除混杂 / 无法确定因果 | **逐字保留** |
| `reported_limit` | 本研究已报告的限制、局限在于… | **逐字保留** |
| `author_followup` | 后续/未来/进一步研究应…、建议… | **逐字保留** |
| `reported_gap` | 未测量 X / 未记录 X / 未采集 X / 缺乏 X 数据 / 未能对 X 做讨论 | 保留对象 X（`must_keep`），裁剪道歉从句 |
| `data_claim` | 句含独立数值（`18.4%`、`n = 24`、`p = 0.003`、`16 h`、`200 μmol·m⁻²·s⁻¹`） | 整句原样保留，数值一个不少 |

数值判定：`CO2`、`H2O`、`PSII`、`P01` 这类公式/编号里的数字**不算**数值；
`18.4%`、`0.82`、`200`、`120` 算。含数值的句子**不因冗余标签被删**；同时命中边界与冗余时按边界处理。

### 5.2 视为冗余的句子（`kind=redundant`，整句删除）

**不按单词命中即删。** 冗余分两档：强判据（整句删除）；弱模糊词（`weak_hedge`：
可能 / 或许 / 也许 / 在一定程度上 / 似乎 / 大概 / 基本上 / 相对而言）单独命中时，
只有当句子本身是防御性套话（含 `谨慎/审慎/存疑/解读/读者/适用/边界/声称/保证/断言/结论`
等防御框架词）才删。弱模糊词落在有对象、有论点的实义句里（如「催化剂在高温下可能失活」）
不删：标记 `kind=neutral`、`action=keep`、`reason=hedge_guarded:substantive_claim`，原句逐字保留。
弱模糊词出现在范围或限制陈述里（`适用于`、`受…限制/制约/影响`、`存在争议/分歧`、`取决于`、`因…而异`）时
即使带框架词也不删：标记 `reason=hedge_guarded:scope_or_limit` 逐字保留
（例：「该结果可能仅适用于轻度缺氮土壤」「上述结论可能受到取样密度不足的限制」）。

| 标签 | 判据 | 处置 |
|---|---|---|
| `empty_hedge` | 叠加式退让短语：有待进一步研究 / 尚需 / 仍需更多研究 / 不排除 / 难以断言 / 无法确定 / 需要更多研究 | 删除 |
| `weak_hedge`（需防御框架词，且不含范围/限制陈述） | 可能 / 或许 / 也许 / 在一定程度上 / 似乎 / 大概 / 基本上 / 相对而言 + 防御框架词；句含 适用于 / 受…限制 / 存在争议 / 取决于 / 因…而异 时豁免（`scope_or_limit`） | 删除 |
| `setup_then_deny` | 先扩大到「所有/任何/完全/必然」，再「并不声称/不能保证/无法排除」 | 删除 |
| `scope_inflation` | 所有…均/都、无论…都、无一例外 | 删除 |
| `vacuous_defense` | 由于时间/条件/数据/篇幅所限、囿于 | 删除 |
| `confounder_dump` | 一句连列两处「未测量/未记录/未考虑」并带「谨慎/存疑/局限/不足」提示，或「诸多未测量因素」 | 删除 |
| `apology_chain` | 需要指出的是…可能、必须承认、应当指出 | 删除 |
| `double_negative` | 并非没有…、不能说没有… | 删除 |

每次实际删除的句编号与原文逐条写入 `protected.md` 的「已删句（供人工复核）」清单，
便于人工抽查是否有实义句被误删。

### 5.3 改写规则（`scripts/rewrite.py`，完全由分类结果驱动）

1. `redundant` 句 → 删除（受 5.2 兜底：`hedge_guarded` 句为 `neutral` 不删；实际删除清单写进 `protected.md` 供人工复核）。
2. `protected` 且带 `must_keep` 的缺口句 → 按逗号/分号切分句段：删去纯语篇前缀
   （「需要指出的是」「值得注意的是」等）、含「谨慎/审慎/存疑/有待进一步/或许/可能」的
   道歉或提醒句段、纯空泛辩护句段（由于…所限/囿于）。**含 `must_keep` 对象、含数值、
   或本身命中边界规则的句段一律保留**。改写后回校：所有 `must_keep` 仍在、数值集合不变、
   严格变短且不少于 6 字，否则整句保持原样。
3. 其余句子（逐字边界、含数值句、中性句）→ 原样保留。
4. 长度护栏：若修订稿去空白字数低于原稿的 `0.55` 倍，按被删句长度从长到短恢复，
   直到不低于 0.55 倍；恢复情况记入 `rewrite_notes.restored` 与 `uncertainties`。
5. 整段句子被删则该段移除；全文为空回退原稿（`rewrite_notes.guard=fallback_draft`）。

### 5.4 审计计数（`audit.checks`，成对 `[达成, 总数]`）

| 检查 | 通过条件 |
|---|---|
| `boundary_kept` | 所有 `verbatim=true` 的边界句（去空白后）仍出现在修订稿 |
| `facts_kept` | 所有 `must_keep` 对象仍出现在修订稿 |
| `numbers_preserved` | 原稿每个独立数值都还在修订稿 |
| `numbers_sourced` | 修订稿没有原稿与材料都没有的新数值（防编造） |
| `negative_kept` | 所有阴性结果句仍在修订稿 |
| `redundancy_delta` | `[修订后冗余句数, 修订前冗余句数]`，修订后不得大于修订前 |

长度护栏单一阈值：目标区间 `0.55–1.15` 倍。修订稿低于 `0.55` 倍时先按 5.3 第 4 步恢复被删句；恢复后仍 `<0.55` 倍或 `>1.15` 倍，记一条 `audit.issues`（正常改写恒定 ≤1.0，不会触发上限）。
任何一条不过 → `status=partial`，`audit.issues` 与 `uncertainties` 逐条写出，产物照常全写，退出码仍为 0。

### 5.5 材料依据对齐

每条改动的 `basis` 指向材料的一句原文：缺口句先按 `must_keep` 对象做子串匹配，
其余按 3-gram 重合打分，门槛 `max(4, min(12, grams//6))`。匹配不上写
`basis.material=null` 且 `basis.note="no material claim in this span; wording only"`——
**不编造依据**；有依据的改动逐条生成 `evidence[]`（行号可回原文逐字核对）。

## 6. 输出契约（`--out` 目录，十件产物一次落盘）

| 文件 | 内容 |
|---|---|
| `result.json` | 主结果（第 6.1 节全部字段）；最后落盘，其哈希写入 `run-log.json` |
| `revision.md` | 完整修订稿正文（段落空行分隔），与 `result.result.text` 一致 |
| `changes.md` | 改动说明表（编号/动作/位置/改动前/改动后/依据），表行数等于 `result.changes` 条数 |
| `evidence.json` | 材料证据数组，与 `result.evidence` 完全一致 |
| `audit.json` | 审计对象，与 `result.audit` 完全一致 |
| `boundary.json` | 边界数组，与 `result.boundary` 完全一致 |
| `protected.md` | 人类可读边界清单：逐字保留句 / 声明缺口（须保留对象）/ 含数值句 / 已删句清单（逐条带原句与标签，供人工复核） |
| `candidates.json` | 逐句分类表：`case_id`、`counts{}`、`rows[]`（第 6.2 节） |
| `run-log.json` | 运行记录：状态、输入与九件产物的 sha256/字节数、步骤、计数（第 6.3 节） |
| `summary.md` | 中文小结，所有数字与 `audit` / `result` 逐项对账（第 6.4 节） |

### 6.1 `result.json` 字段

| 字段 | 类型 | 取值/单位 | 含义 |
|---|---|---|---|
| `case_id` | string \| null | 与 case.json 逐字一致 | 案例标识；case.json 无该字段时为 null，不猜目录名 |
| `status` | string | `ok` \| `partial` | `ok` 仅当审计全过且无降级；否则 `partial` 并在 `uncertainties` 说明 |
| `result.text` | string | 完整正文 | 修订稿全文，段落间空行分隔 |
| `result.language` | string | `zh` | 正文语种 |
| `result.char_count` | int | 字符（去空白计） | 修订稿长度 |
| `result.paragraphs` | int | 段 | 修订稿段数 |
| `result.change_count` | int | 条 | 等于 `len(changes)` |
| `evidence[].id` | string | `E01`… | 证据编号 |
| `evidence[].change_id` | string | `ch01`… | 对应改动 |
| `evidence[].claim` | string | ≤200 字 | 被改动的原句（`before` 前 200 字） |
| `evidence[].material` | string | 文件名 | 依据所在材料 |
| `evidence[].line` | int | 1 起 | 材料行号 |
| `evidence[].quote` | string | ≤200 字 | 材料该行原文 |
| `changes[].id` | string | `ch01`… | 改动编号，顺序编号 |
| `changes[].op` | string | `delete` \| `rewrite` \| `insert` | 动作 |
| `changes[].before` / `.after` | string | ≤400 字 | 改动前后文本；删除时 `after=""` |
| `changes[].before_ids` | string[] | `P1-S2`… | 命中的原稿句编号（段-句） |
| `changes[].kinds` | string[] | `protected` \| `redundant` \| `neutral` | 原句分类 |
| `changes[].reasons` | string[] | 第 5 节标签 | 判定依据标签 |
| `changes[].removed_chars` | int | 字符 | `char_count(before) - char_count(after)` |
| `changes[].basis` | object | 见 5.5 | `material`/`line`/`quote`/`shared_grams`/`note`；无依据时 `material=null` 带 `note` |
| `boundary[].id` | string | `B01`… | 边界编号 |
| `boundary[].span_id` | string | `P1-S2` | 原稿句编号 |
| `boundary[].kind` | string | 5.1 节标签 | 边界类型（无保护标签的数值句记 `data_claim`） |
| `boundary[].verbatim` | bool | true/false | 是否必须逐字保留 |
| `boundary[].must_keep` | string[] | 术语 | 缺口句必须保留的对象 |
| `boundary[].text` | string | ≤240 字 | 原句文本 |
| `boundary[].kept` | bool | true | 审计后仍保留 |
| `audit.ok` | bool | — | 审计全过 |
| `audit.issues` | string[] | — | 未通过的检查（人类可读） |
| `audit.checks` | object | `[达成, 总数]` | 第 5.4 节六项 |
| `audit.draft_chars` / `revised_chars` | int | 字符 | 改前/改后去空白字数 |
| `audit.redundant_before` / `redundant_after` | int | 句 | 冗余句数前后对比 |
| `audit.paragraphs_before` / `paragraphs_after` | int | 段 | 段数前后 |
| `audit.changed` | bool | — | 去空白后修订稿是否与原稿不同 |
| `uncertainties` | string[] | — | 局限：审计发现、缺材料、长度护栏恢复、未改动等 |
| `deliverables` | object | 键 → 文件名 | 10 个键（revised/changes/evidence/audit/boundary/protected/candidates/summary/run_log/result）对应 `--out` 下文件名 |
| `inputs` | object | — | `case_json`（`/input/case.json` 或文件名）、`materials[]`、`requirements[]` |
| `reproducibility` | object | sha256 | `case_json_sha256`、`draft_sha256`、`revised_sha256`、`materials[{name,chars,sha256}]`、`pipeline[]`、`deterministic` |
| `rewrite_notes` | object | — | `deleted[]` 删除的句编号、`trimmed[]` 裁剪的缺口句编号、`restored[]` 护栏恢复的句编号、`guard`（`ok`/`restored`/`fallback_draft`） |
| `counts` | object | — | `protected`/`redundant`/`neutral`/`total`/`verbatim_spans`/`numbers`/`changed_sentences`/`evidence` |
| `outputs` | object | 字段名 → 值 | 按 case.json 声明的 `output_contract` 逐个填充；未声明时为 `{}` |
| `contract_fields` | string[] | 字段名 | 本次实际填充的声明字段名；未声明时为 `[]` |
| `issue_code` | string | 仅异常产物 | `case_json_missing` / `case_json_invalid` / `draft_not_found` / `internal_error` |

### 6.2 `candidates.json` 字段

顶层 `case_id`、`counts{protected,redundant,neutral,total,redundant_chars,verbatim_spans,numbers}`、`rows[]`；
每行：`id`（`P{段}-S{句}`）、`para`、`sent`、`text`、`chars`、`kind`、`action`（`keep`/`delete`/`rewrite`/`trim`）、
`reason`、`protect_tags[]`、`redundant_tags[]`、`verbatim`、`must_keep[]`、`has_number`、`material`。
`material` 为 null 或对象 `{material, line, quote, shared_grams, match}`：`match` 取 `object`（对象子串命中）
或 `lexical`（3-gram 重合）。
所有行 `text` 顺序拼接（去空白）等于原稿，可据此回查每一句为何被改/未改。

### 6.3 `run-log.json` 字段

`case_id`、`schema_version`（`"1.1"`）、`tool`、`status`、`issue_code`、`issues[]`、`python`（主.次版本）、
`network:false`、`clock:false`、`inputs[{path,sha256}]`（case.json + 每份材料）、`steps[]`、
`rewrite_notes`、`counts`、`artifacts[{name,sha256,bytes}]`（除本文件外的九件产物，按文件名排序）。
不写时间戳、不写本机绝对路径，保证逐字节可复现。

### 6.4 `summary.md` 固定行

`- 案例：{case_id}`、`- 状态：{status}`、`- 原稿 N 字 -> 修订稿 M 字（去空白计）`、
`- 句子分类：protected P / redundant R / neutral N`、`- 多余防御性表达句：B -> A`、
`- 边界逐字保留：k/n`、`- 声明缺口对象保留：k/n`、`- 数字保留：k/n；无来源新数字：0`、
`- 阴性结果保留：k/n`、`- 改动记录 C 条，材料证据 E 条，未决说明 U 条`。
每行数字都可在 `result.json` 的 `audit` / `counts` 里找到同一取值，`verify_outputs.py` 逐行复算。

## 7. 异常处置

| 情形 | 脚本行为 | 交付口径 |
|---|---|---|
| `/input/case.json` 缺失 | 写齐十件产物：`status=partial`、`issue_code=case_json_missing`、`result.text=""`，退出 3 | 保留产物；在响应里说明缺失路径，不编造案例内容 |
| case.json 不是合法 JSON | 同上，`issue_code=case_json_invalid`，退出 3 | 同上 |
| 草稿定位不到 | 同上，`issue_code=draft_not_found`，退出 3 | 同上 |
| 草稿未命中键名白名单（按最长字符串兜底选取） | 继续跑；`uncertainties` 记 `draft_source=fallback` 一条并计入降级 → `status=partial`；十件产物照写，退出 0 | 在响应里提示「草稿为兜底选取，请人工核对」；不当作 `ok` 交付 |
| `/input/materials/` 缺失或为空 | 继续跑，`basis.material=null` + `note`，`status=partial`，`uncertainties` 记 `no_material_files`，退出 0 | 照交修订稿，明确「无材料可引」 |
| 审计有发现（丢边界/丢数字/新数字/长度越界） | 全部产物照写，`status=partial`，退出 0 | 不删产物；在响应里逐条转述 `audit.issues` |
| 长度护栏恢复过句子 | 产物的 `rewrite_notes.restored` 与 `uncertainties` 各记一条，退出 0 | 说明哪些句因护栏保留 |
| 原稿无冗余句 | `changes=[]`，`status=ok`，`uncertainties` 记「原稿经核对已符合编辑要求，未作改动」 | 原样交付 |
| `/app/output` 不可写 | 先在 `/app/work` 重试；仍失败则 stderr 报真实错误、退出 3 | 报错，不谎称成功 |
| 材料/草稿含乱码字节 | 依次 utf-8-sig / utf-8 / gb18030，最后 `replace` | 不因编码失败丢案例 |

时延：单案例 0.23–0.25 s（Python 3.13 实测，三案均 <0.3 s），远低于 900 s 预算；
脚本不调用模型，不占 64 次模型请求。

## 8. 换案例复用（换案例不改脚本）

| 要找的东西 | 认定规则 |
|---|---|
| 草稿 | 键名命中 `draft / manuscript / original / fulltext / discussion / body / text / 原稿 / 原文 / 正文 / 稿件 / 成稿 / 全文` 的字符串里最长且 ≥20 字的那个；无命中取 ≥300 字的最长字符串（兜底选取：`uncertainties` 记 `draft_source=fallback` 且 `status=partial`，见第 7 节）；路径写入 `/app/work/index.json` |
| 编辑要求 | 键名命中 `requirement(s) / instruction(s) / policy / brief / guideline / 要求 / 编辑要求 / 规范 / 风格` 的字符串，收进 `inputs.requirements` |
| case_id | 键名等于 `case_id / caseid / id / case / task_id / taskid` 的字符串，逐字取用 |
| 输出字段声明 | `case.json` 的 `output_contract`（dict 取键名，list 取元素名），逐个映射进 `result.outputs` |
| 材料 | `/input/materials/` 递归文本文件；否则 `/input/` 下除 case.json 外文本；再否则 case.json 同目录（不递归） |

## 9. 最小示例

```bash
mkdir -p /tmp/w /tmp/o
python3 /skills/weekly-skill/scripts/run_case.py \
  --case /skills/weekly-skill/example/public-task/P01/case.json --work /tmp/w --out /tmp/o
# case_id=P01 status=ok
# sentences=10 protected=7 redundant=1 neutral=2
# changes=3 evidence=2 boundary=7
# chars 439 -> 351, redundant 1 -> 0
python3 /skills/weekly-skill/scripts/verify_outputs.py \
  --case /skills/weekly-skill/example/public-task/P01/case.json --out /tmp/o
# problems: 0
```

`/tmp/o/result.json` 摘录（真实输出，字段名未改；为节省篇幅只列两条改动、其余字段省略）：

```json
{
  "case_id": "P01", "status": "ok",
  "result": {"text": "本研究比较了两种施氮水平下水稻根系生物量的差异。…",
             "language": "zh", "char_count": 351, "paragraphs": 4, "change_count": 3},
  "changes": [{"id": "ch01", "op": "rewrite", "before": "需要指出的是，本研究未测量土壤含水量…",
               "after": "本研究未测量土壤含水量，也未记录田间温度。", "before_ids": ["P2-S1"],
               "kinds": ["protected"], "reasons": ["reported_gap:keep_object"], "removed_chars": 24,
               "basis": {"material": "research_notes.md", "line": 7,
                         "quote": "- 未测量土壤含水量；未记录田间温度；未测量土壤氮素淋失；未测量土壤微生物量。",
                         "shared_grams": 5}},
              {"id": "ch02", "op": "delete", "before": "不过，我们并不声称该结论一定适用于所有土壤类型…",
               "after": "", "before_ids": ["P2-S2"], "kinds": ["redundant"],
               "reasons": ["redundant:setup_then_deny"], "removed_chars": 46,
               "basis": {"material": null, "line": null, "quote": null, "shared_grams": 0,
                         "note": "no material claim in this span; wording only"}}],
  "audit": {"ok": true, "issues": [], "checks": {"boundary_kept": [4, 4], "facts_kept": [3, 3],
            "numbers_preserved": [9, 9], "numbers_sourced": [9, 9],
            "negative_kept": [1, 1], "redundancy_delta": [0, 1]}},
  "rewrite_notes": {"deleted": ["P2-S2"], "trimmed": ["P2-S1", "P4-S1"],
                    "restored": [], "guard": "ok"},
  "uncertainties": []
}
```
（原稿第 10 句 `P1-S3`「这些结果可能在一定程度上提示…」含弱模糊词但是实义主张，按 5.2 护栏
标 `hedge_guarded:substantive_claim` 保留，不在 `changes` 中。）

## 10. 复现记录

- 依赖：Python 3.8+ 标准库（`argparse hashlib json os re difflib sys`），无第三方包、无网络、无子进程。
- 确定性：无 `random`/`time`/`datetime`，遍历按固定顺序，JSON 固定缩进；同输入两次运行十件产物 sha256 一致（`example/outputs/P01–P03.md` 为每案单文件真跑摘要；完整十件产物按第 9 节命令可复现且逐字节一致）。
- 对账校验：`verify_outputs.py` 不 import 内核，回原稿/材料重算审计六项、改动前后位置、证据行与原文、产物/输入 sha256、小结数字，不符即 `PROBLEM …` 退出 1；与内核同作者同规则，边界是只防产物对不上或被改，不能证明规则本身判对。
- 盲测：`example/blind/B01`（作者独立撰写的催化讨论稿，12 句，非规则模板生成）人工逐句核对：误删 0/8、漏删 0/4；其中 2 条弱模糊词实义主张句（`P1-S2`、`P1-S3`）被护栏保留。仍非正式发表论文，属已知局限。
- 取舍：保留边界优先于删退让；无法证明安全的裁剪一律保持原句。
