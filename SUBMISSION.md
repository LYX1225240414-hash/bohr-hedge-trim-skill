# SUBMISSION

题目：科研写作｜去除稿件中的冗余防御性表达（内容版本 v0.6.10）
作品目录：本仓库根目录（`SKILL.md` + `scripts/` + `example/`）

## 好任务

**适用对象与场景。** 面向"讨论已写完、但润色后堆了一层谨慎话"的中文科研稿件：研究记录、
完整原稿、编辑要求三样材料齐备，交付要求是"完整修订稿 + 主要改动说明 + 材料依据"。

**典型输入 → 期望产出。** 输入 `/input/case.json`（含原稿、编辑要求）与 `/input/materials/`
（研究记录、设计说明）；产出 `/app/output/result.json`：`result.text` 是整篇修订稿，
`changes[]` 逐条给出"改前 / 改后 / 判定标签 / 材料原句与行号"，`boundary[]` 列出必须保留的
必要限定与阴性结果，`audit.checks` 给出六组成对计数。

**明确不处理。** 不重跑统计、不改图表、不翻译整篇、不补写未做的实验；不含数值与事实主张的
纯措辞改动才允许在没有材料引用的情况下提交（`basis.note` 会写明"仅措辞调整"）。

**为什么值得做。** 这类任务的失败方式很固定：模型为了"稳妥"删掉真限制，或者为了"保守"
留下满篇退让。两种都会伤到 R2（必要信息与科学边界）与 R3（事实与证据力度）。把"哪些必须留、
哪些可以删、删改依据在哪一行"变成可机械核对的清单，任务就从"文风偏好"变成"可复核的编辑"。

## 好作品

**分工。** `SKILL.md` 是唯一契约：输入输出路径、六类边界判据、七类冗余判据、审计阈值、
异常处置表、跨案例的字段发现规则、最小示例。`scripts/case_io.py` 负责读案例与文本工具，
`scripts/defense_scan.py` 只放规则与逐句分类，`scripts/reconcile.py` 只做句级 diff 与审计，
两个入口 `prepare.py`（第 1 步）与 `finalize.py`（第 3 步）把它们串成三步流程。

**主要判断规则。** 边界优先于冗余：一个句子同时命中"必须保留"与"冗余"时，按必须保留处理，
因为删掉必要限定的代价高于留一句退让。数值不算公式里的数字——`CO2`、`H2O`、`S01` 不触发保护，
`18.4%`、`n = 24`、`p = 0.003` 触发。声明缺口（"未测量叶片温度"）保留对象、允许删掉道歉句，
对象清单直接进审计。

**怎么调用、怎么复用。** 三步命令，`--case/--work/--out` 三个参数；换案例不改代码：
草稿、编辑要求、case_id、材料目录全按关键字与候选路径发现，实际命中的 JSON 路径写进
`index.json.draft_path`。若某案例声明了 `output_contract`，声明字段名会逐个映射进 `result.outputs`。
无第三方依赖，容器里没有 pandas/numpy 也能跑。

**诚实降级。** 找不到 case.json、草稿为空、材料缺失、修订稿缺失、审计不过——五种情况都仍然写出
一份 `result.json`（`status=partial` + `uncertainties` 说明），不留空目录。

## 好效果

**做过的验证（本地，纯标准库执行）。**

1. 示例案例（445 字，4 段，10 句，含 1 份研究记录）：`prepare` 分出声明的 2 句冗余、
   4 句逐字边界、7 句受保护句；按边界改写后 `finalize` 得
   `boundary_kept 4/4、facts_kept 3/3、numbers_preserved 10/10、numbers_sourced 10/10、
   negative_kept 1/1、redundancy_delta 0/2`，`status=ok`，字数 445 → 296。
2. 七个样例（正常 / 单段短稿 / 无材料的脏案例 / 故意删边界与数字的反例 / 无草稿字段 /
   无修订稿 / 无 case.json）各连跑 2 次，产物逐字节一致（`result.json`、`revision.md`、
   `changes.md`、`audit.json` 的 md5 相同），单案例 `prepare+finalize` 约 0.44 s。
3. 反例对照：把阴性结果句和必要限定句删掉、把 `0.82/0.86` 抠掉后重跑，审计准确报出
   `boundary dropped: P3-S1,P3-S2`、`negative result dropped: P3-S1`、
   `number missing from revision: 0.82,0.86`，`status=partial`、退出码 4，产物照常落盘。
4. 独立复算：另写脚本只从 `revision.md` 与原稿重算字数与数值集合，与 `result.json` 的
   `char_count`、`numbers_preserved` 一致（0 误差）；`changes[]` 中每条 `delete` 的原文
   确认已不在修订稿里，每条 `rewrite` 的新文确认已在修订稿里。

**仍会失败或受限的情况。** 规则是正则与字典驱动的：中文长难句的语义级"先扩大后否认"若
不含题面常见措辞，可能只被标为 neutral 而漏掉；`reported_gap` 的对象抽取依赖"未测量/未记录/
缺乏…数据"等句式，改写幅度过大时会触发 `facts_kept` 发现（此时降级为 partial 并在
`uncertainties` 说明，不会静默通过）。英文稿件的措辞规则覆盖弱于中文，只做基础的
`may/might/could + all/any` 识别。未在平台真实案例上跑过，不声明任何平台分数。
