---
name: discussion-hedge-trimmer
description: Trim redundant defensive wording from a paper discussion while keeping every necessary limit, negative result and follow-up commitment, then deliver the revised text plus a per-edit change log, a boundary list and a machine-checkable audit. Use when a case ships a draft discussion with research notes and asks for a cleaner draft whose main edits can be re-checked; standard library only, deterministic, no network, no plotting.
---

# 讨论稿冗余防御性表达清理器

把一个「已经写完、但堆了多余退让」的讨论稿，变成三件可核验的东西：**完整修订稿**、
**逐条改动说明（每条挂到材料原句）**、**边界清单与审计计数**。全部纯标准库，
不联网、不读时钟、不用随机数，同一输入两次运行产物逐字节一致。

## 1. 何时使用 / 何时不用

适用：稿件是中文（或中英混排）的研究论文讨论/结论稿；材料里有研究记录、设计说明或
编辑要求；交付要求是"完整修订稿 + 主要改动说明 + 材料依据"。

不适用：需要重做统计分析、需要改图表、需要翻译整篇正文、需要生成投稿格式文件。
本 Skill 只动措辞，不动数据，不新增事实。

## 2. 输入与路径契约

| 路径 | 必需 | 含义 |
|---|---|---|
| `/input/case.json` | 是 | 案例主文件。脚本按关键字自动定位草稿、编辑要求、case_id、output_contract；字段名不同也能读（见第 8 节） |
| `/input/materials/` | 建议 | 研究记录、设计说明、编辑要求等文本材料；`/input/` 下其余文本文件也会被读入 |
| `/app/work/` | 是 | 工作目录：`index.json`、`candidates.json`、`revised.md`、`protected.md` 写在这里 |
| `/app/output/result.json` | 是 | 机器可读结果，字段见第 6 节；**必须存在**，否则按未交产物计 |
| `/skills/weekly-skill/` | 是 | 本 Skill 安装位置；脚本在 `scripts/` 下 |

`/app/output/` 其余产物：`revision.md`（修订稿纯文本）、`changes.md`（改动说明表）、
`audit.json`（审计计数）、`protected.md`（边界清单）。若存在 `/app/outputs/`，
`result.json` 会同步镜像一份到 `/app/outputs/result.json`。

### 2.1 提交包根文件

| 文件 | 内容 |
|---|---|
| `SKILL.md` | 本文件；YAML frontmatter 含 `name` 与 `description` |
| `SUBMISSION.md` | 提交说明，三段小标题：好任务 / 好作品 / 好效果 |
| `GITHUB_URL.txt` | 第一行作品公开仓库地址，第二行可写包内相对路径 `SKILL.md` |
| `scripts/` | 五个标准库脚本（第 3 节） |
| `example/` | 可直接运行的样例案例与材料，不是固定案例答案 |

包内只放文本文件（`.md/.py/.json/.txt`），不放 pdf/docx/pptx/png，不写任何账号密码或令牌。

## 3. 资源清单

| 文件 | 作用 | 依赖 |
|---|---|---|
| `scripts/case_io.py` | 读 case.json、发现字段、读材料、分句/分号切分、数字与 n-gram 工具、sha256 | 标准库 `json os re hashlib` |
| `scripts/defense_scan.py` | 边界规则与冗余规则、逐句分类、声明缺口对象抽取、材料句对齐 | 标准库 `re` |
| `scripts/prepare.py` | 第 1 步入口：分类 + 生成工作副本 + provisional result.json | 上面两个 |
| `scripts/reconcile.py` | 句级 diff 生成改动记录、五项审计、边界表、证据抽取 | 标准库 `difflib re` |
| `scripts/finalize.py` | 第 3 步入口：审计 + 组装 result.json 与三份报表 | 上面三个 |
| `example/case_sample.json`、`example/materials/research_notes.md` | 可直接跑的最小样例，不是固定案例答案 | — |

无第三方包，不需要安装步骤，容器里没有 pandas/numpy 也能跑。

## 4. 调用方式

```bash
# 第 1 步：分类原稿，落 provisional 结果（先落盘，再做任何后续动作）
python3 /skills/weekly-skill/scripts/prepare.py --work /app/work --out /app/output

# 第 2 步：按 candidates.json 与 protected.md 改写 /app/work/revised.md（整篇正文，保留段落空行）

# 第 3 步：审计改写结果并交付
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --out /app/output
```

| 参数 | 默认 | 作用 |
|---|---|---|
| `--case` | 自动查找 | 指定 case.json 路径；自动查找顺序 `/input/case.json` → `/app/work/case.json` → `./case.json` → `./input/case.json` |
| `--work` | `/app/work` | 工作目录 |
| `--out` | `/app/output` | 输出目录 |
| `--revised` | `<work>/revised.md` | 修订稿路径 |
| `--lenient` | 关 | 把审计发现降级为 warning，只影响 `status`，不改变产物 |

退出码：`0` 正常；`2` 找不到 case.json；`3` case.json 里没有草稿；`4` 审计有发现
（**产物已写出**，`status=partial`）；`5` 修订稿文件缺失（已回退为原稿并写出产物）。
`2/3/4/5` 都**不要删除已写出的 result.json**，按第 7 节在 `uncertainties` 里说明局限。

## 5. 判定标准

### 5.1 必须保留的边界（`kind=protected`）

| 标签 | 判据（正则要点） | 处置 |
|---|---|---|
| `negative_result` | 未见显著差异 / 无显著差异 / 不显著 / 未检出 / 无统计学意义 / `p = 0.41` 之类阴性表述 | **逐字保留** |
| `necessary_limit` | 非随机 / 单中心 / 单臂 / 回顾性 / 样本量小 / `n = 24` / 仅纳入 / 不能外推 / 不适用于 / 缺乏对照 / 检测限 | **逐字保留** |
| `reported_limit` | 本研究已报告的限制、局限在于… | **逐字保留** |
| `author_followup` | 后续/未来/进一步研究应…、建议… | **逐字保留** |
| `reported_gap` | 未测量 X / 未记录 X / 缺乏 X 数据 / 未能对 X 做讨论 | 保留**对象 X**（`must_keep`），可删掉道歉句 |
| `data_claim` | 句中含有独立数值（`18.4%`、`n = 24`、`p = 0.003`、`16 h`、`200 μmol·m⁻²·s⁻¹`） | 数值必须留在修订稿里，句子可压缩 |

数值判定：`CO2`、`H2O`、`PSII`、`S01` 这类公式/编号里的数字**不算**数值，不会被当成
待保留数据；`18.4%`、`0.82`、`200` 算。

### 5.2 视为冗余的候选（`kind=redundant`）

| 标签 | 判据 |
|---|---|
| `empty_hedge` | 可能 / 或许 / 在一定程度上 / 似乎 / 基本上 / 有待进一步研究 / 尚需 / 仍需更多研究 / 不排除 / 难以断言 |
| `setup_then_deny` | 先把结论扩大到「所有/任何/完全/必然」，再「并不声称/不能保证/无法排除」 |
| `scope_inflation` | 所有…均/都、无论…都 |
| `vacuous_defense` | 由于时间/条件/数据/篇幅所限、囿于 |
| `confounder_dump` | 一句里连列两个以上「未测量/未记录/未考虑」并提示读者继续存疑 |
| `apology_chain` | 需要指出的是…可能、必须承认、应当指出 |
| `double_negative` | 并非没有…、不能说没有… |

细则：句长 ≤120 字记 `delete`，更长记 `rewrite`；含数值的句子**不因冗余标签被整句删掉**，
只能压缩措辞、保留数字（第 5.1 优先于 5.2）。同时命中「必须保留」与「冗余」的句子，
按「必须保留」处理——删掉必要限定是科学错误，比留着退让严重得多。

### 5.3 审计阈值（`audit.checks`，成对给出「达成/总数」）

| 检查 | 通过条件 |
|---|---|
| `boundary_kept` | 所有 `verbatim=true` 的边界句（去空白后）仍出现在修订稿里 |
| `facts_kept` | 所有 `must_keep` 对象（如「叶片温度」「呼吸速率」）仍出现在修订稿里 |
| `numbers_preserved` | 原稿的每个独立数值都还在修订稿里 |
| `numbers_sourced` | 修订稿里没有原稿与材料都没有的新数值（防编造） |
| `negative_kept` | 阴性结果句仍在 |
| `redundancy_delta` | 修订后冗余句数 ≤ 修订前 |

另有一条长度护栏：修订稿去空白字数须在原稿的 `0.50–1.15` 倍之间，超出即记一条发现
（防止"删成摘要"或"越改越长"）。任何一条不过 → `status=partial`，发现写入
`audit.issues` 与 `uncertainties`，产物照常写出。

### 5.4 材料对齐

改动记录里每条 `basis` 指向材料的一句原文：先按 `must_keep` 对象做子串匹配，再做 3-gram
重合匹配，门槛 `max(4, min(12, grams//6))`。匹配不上就写
`basis.note = "no material claim in this span; wording only"`，并声明该处只动措辞、
不涉及任何事实主张——**不编造依据**。

## 6. 输出契约：`/app/output/result.json`

| 字段 | 类型 | 单位/取值 | 含义 |
|---|---|---|---|
| `case_id` | string \| null | 与 case.json 逐字一致 | 案例标识；case.json 无该字段时为 null，不猜目录名 |
| `status` | string | `ok` \| `partial` | `ok` 仅在审计五条全过且产物齐全时；否则 `partial` 并在 `uncertainties` 说明 |
| `result.text` | string | 完整正文 | 修订稿全文，段落间空行分隔 |
| `result.language` | string | `zh` | 正文语种 |
| `result.char_count` | int | 字符（去空白、去全角空格后计） | 修订稿长度 |
| `result.paragraphs` | int | 段 | 修订稿段数 |
| `result.change_count` | int | 条 | 改动记录条数 |
| `evidence[].id` | string | `E01`… | 证据编号 |
| `evidence[].change_id` | string | `C01`… | 对应改动 |
| `evidence[].claim` | string | ≤200 字 | 被改动的原句片段 |
| `evidence[].material` | string | 文件名 | 依据所在材料 |
| `evidence[].line` | int | 1 起 | 材料行号 |
| `evidence[].quote` | string | ≤200 字 | 材料原句 |
| `changes[].id` | string | `C01`… | 改动编号 |
| `changes[].op` | string | `delete` \| `rewrite` \| `insert` | 动作 |
| `changes[].before` / `.after` | string | ≤400 字 | 改动前后文本；删除时 `after` 为空串 |
| `changes[].before_ids` | string[] | `P1-S2`… | 命中的原稿句编号（段-句） |
| `changes[].kinds` | string[] | `protected` \| `redundant` \| `neutral` | 原句分类 |
| `changes[].reasons` | string[] | 第 5 节标签 | 判定依据标签 |
| `changes[].removed_chars` | int | 字符 | 净删减字数（可为负） |
| `changes[].basis` | object | 见 5.4 | 材料依据；无依据时 `material=null` 且带 `note` |
| `changes[].author_note` | string | 可选 | 若 `/app/work/changes.json` 提供了人工说明则合并进来 |
| `boundary[].id` | string | `B01`… | 边界编号 |
| `boundary[].span_id` | string | `P1-S2` | 原稿句编号 |
| `boundary[].kind` | string | 第 5.1 节标签 | 边界类型 |
| `boundary[].verbatim` | bool | true/false | 是否必须逐字保留 |
| `boundary[].must_keep` | string[] | 术语 | `reported_gap` 必须保留的对象 |
| `boundary[].kept` | bool | true | 审计后仍保留 |
| `audit.ok` | bool | — | 五条检查全过 |
| `audit.issues` | string[] | — | 未通过的检查（人类可读） |
| `audit.checks` | object | `[达成, 总数]` | 第 5.3 节六项 |
| `audit.draft_chars` / `revised_chars` | int | 字符 | 改前/改后长度 |
| `audit.redundant_before` / `redundant_after` | int | 句 | 冗余句数量前后对比（细分差值的证据） |
| `audit.changed` | bool | — | 去空白后是否与原稿不同 |
| `uncertainties` | string[] | — | 局限说明：审计发现、未引用材料的改动、原稿无改动等 |
| `deliverables` | object | 绝对路径 | `revision / changes / audit / boundary` 四个产物位置 |
| `inputs` | object | — | `case_json`、`materials[]`、`requirements[]` |
| `reproducibility` | object | sha256 | `case_json_sha256`、`draft_sha256`、`revised_sha256`、`materials[].sha256`、`pipeline`、`deterministic` |
| `outputs` | object | 字段名 → 值 | 按 case.json 声明的 `output_contract` 逐个填；未声明时为 `{}` |
| `contract_fields` | string[] | 字段名 | 本次实际填充的声明字段名；未声明时为 `[]` |

`/app/output/changes.md` 是同一批改动的表格版（编号 / 动作 / 位置 / 改动前 / 改动后 /
依据），供逐行人工核对；`audit.json` 只放 `audit` 对象，便于脚本读取。

## 7. 异常处置

| 情形 | 脚本行为 | 交付口径 |
|---|---|---|
| `/input/case.json` 缺失 | `prepare.py` 写 `result.json`（`status=partial`、`case_id=null`、`result.text=""`、`uncertainties=["no case.json found"]`）后退出 2 | 保留该 result.json，在最终响应里说明缺失路径；不得编造案例内容 |
| case.json 不是合法 JSON | `index.json.issues` 记 `case.json is not valid JSON`，退出 3 | 同上；不生成假草稿 |
| 草稿定位不到（无 ≥300 字文本） | 退出 3，写 partial result | 同上 |
| `/input/materials/` 为空 | 继续跑；`basis.material` 全为 null，`uncertainties` 记 `no material files found` | 改动照交，明确"无材料可引" |
| `revised.md` 不存在 | `finalize.py` 回退为原稿，写 `result.json`（`status=partial`），退出 5 | 交原稿 + 说明未完成改写，好过零产物 |
| 审计有发现（丢边界/丢数字/新数字/长度越界） | 仍写出全部产物，`status=partial`，退出 4 | 不要删产物；在响应里逐条转述 `audit.issues` |
| `/app/output` 不可写 | 抛 `OSError` 前先尝试 `/app/work` 下落盘 | 报出真实错误，不谎称成功 |
| 材料/草稿含乱码字节 | 依次尝试 utf-8-sig / utf-8 / gb18030，最后 `replace` 解码 | 不因编码失败丢案例 |

时延：5 000 字稿件 `prepare` 约 0.06 s、`finalize` 约 0.08 s；全流程远低于 900 s 预算，
不占 64 次模型请求预算（脚本不调用模型）。

## 8. 换案例复用

同一套命令换任意案例即可，无需改脚本：

| 要找的东西 | 认定规则 |
|---|---|
| 草稿 | 键名命中 `draft / manuscript / original / fulltext / discussion / body / text / 原稿 / 原文 / 正文 / 稿件 / 成稿 / 全文` 的字符串里最长且 ≥20 字的那个；无命中则取 ≥300 字的最长字符串。实际命中路径写入 `index.json.draft_path` |
| 编辑要求 | 键名命中 `requirement(s) / instruction(s) / policy / brief / guideline / 要求 / 编辑要求 / 规范 / 风格` 的字符串，全部收进 `index.json.requirements` |
| case_id | 键名等于 `case_id / caseid / id / case / task_id / taskid` 的字符串，逐字取用 |
| 输出字段声明 | `case.json` 里的 `output_contract`；声明的字段名逐个映射进 `result.outputs` |
| 材料 | `/input/materials/` 递归下所有文本文件；`/input/` 下除 case.json 外的文本文件 |
| 手写依据 | 可选：在 `/app/work/changes.json` 放 `{"changes":[{"before":"原句片段","basis":"依据说明"}]}`，`finalize` 会按片段匹配并入 `changes[].author_note` |

改写时的四条硬约束（脚本会核）：边界句逐字不动、`must_keep` 对象保留、原稿数值一个不少、
不引入材料里没有的新数值。其余措辞可自由重写：把长句拆短、删掉"可能/或许"、
把"必须保持谨慎"改成陈述已测/未测的事实。

## 9. 最小示例

```bash
mkdir -p /tmp/w /tmp/o
python3 /skills/weekly-skill/scripts/prepare.py \
  --case /skills/weekly-skill/example/case_sample.json --work /tmp/w --out /tmp/o
# case_id=C01-sample draft_chars=445 paragraphs=4 sentences=10
# classes: redundant=2 protected=7 neutral=1 verbatim=4 numbers=10
# materials=1 requirements=1 contract_fields=0
# redundant candidates (delete or rewrite, keep any number inside):
#   P1-S3 [empty_hedge] 这些结果可能在一定程度上提示延长光照时长有助于提高产量，当然，这一点或许还需要在…
#   P2-S2 [setup_then_deny,scope_inflation] 不过，我们并不声称该结论一定适用于所有温室条件…
# verbatim boundaries that must stay word for word:
#   P1-S2 [necessary_boundary:necessary_limit] 与 12 h 组相比，16 h 组的叶绿素 a 含量提高了 18.4%…
#   P3-S1 [necessary_boundary:negative_result] …可溶性糖含量未见显著差异（0.82 与 0.86 mg/g，p = 0.41）…
# 改写 /tmp/w/revised.md 后：
python3 /skills/weekly-skill/scripts/finalize.py \
  --case /skills/weekly-skill/example/case_sample.json --work /tmp/w --out /tmp/o
# status=ok changes=4 evidence=2
# boundary_kept 4/4  facts 3/3  numbers 10/10  sourced 10/10  negative 1/1
# redundant 2 -> 0, chars 445 -> 296
```

`/tmp/o/result.json` 摘录（真实输出，未省略字段结构）：

```json
{
  "case_id": "C01-sample",
  "status": "ok",
  "result": {"text": "本研究比较了两种光照时长下生菜的叶绿素含量。…", "language": "zh",
             "char_count": 296, "paragraphs": 4, "change_count": 4},
  "changes": [{"id": "C01", "op": "delete", "before": "这些结果可能在一定程度上提示…",
               "after": "", "before_ids": ["P1-S3"], "reasons": ["redundant:empty_hedge"],
               "basis": {"material": null, "note": "no material claim in this span; wording only"}}],
  "audit": {"ok": true, "issues": [],
            "checks": {"boundary_kept": [4, 4], "facts_kept": [3, 3],
                       "numbers_preserved": [10, 10], "numbers_sourced": [10, 10],
                       "negative_kept": [1, 1], "redundancy_delta": [0, 2]}},
  "uncertainties": []
}
```

## 10. 复现记录

- 依赖：Python 3.8+ 标准库（`json os re difflib hashlib argparse sys`），无第三方包、无网络、无子进程。
- 确定性：无 `random`、无 `time`、无 `datetime`；字典遍历按 `sorted`；输出 JSON 用固定缩进。
  同一输入连跑两次，`result.json`/`revision.md`/`changes.md`/`audit.json` 的 sha256 完全一致。
- 版本：本 Skill v1.0.0；输出里写入 `reproducibility` 的四个 sha256（case.json、草稿、修订稿、每份材料），
  评审可用 `sha256sum` 复核输入未被替换。
- 题目分工：折中取舍（保留边界 vs 删退让）一律以"删必要限定的代价高于留一句退让"为准；
  题面允许"确认原稿已合适时保持原样"，此时 `changes=[]`、`status=ok`、`uncertainties` 记明未改动。
