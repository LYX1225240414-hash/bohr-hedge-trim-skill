# 公开示例任务（非固定案例答案）

本目录是随 Skill 附带的公开练习案例，与评测端固定案例无关，也不含其答案。

| 目录 | 定位 | 覆盖点 |
|---|---|---|
| `P01/` | 基础 | 空泛退让（empty_hedge）、先设立再否认（setup_then_deny）、两处声明缺口的道歉裁剪、阴性结果与设计限定逐字保留 |
| `P02/` | 进阶 | 双段否定（double_negative）、两处声明缺口、空泛辩护（vacuous_defense）、带数值的依从性句原样保留 |
| `P03/` | 挑战 | 中英混排、必要限定句内含「可能」仍须逐字保留（边界优先于冗余）、范围膨胀（scope_inflation）、三处声明缺口、回顾性限定 |

每个案例一个 `case.json`（含 `case_id` / `draft` / `edit_requirement`）与 `materials/research_notes.md`（研究记录）。
`../outputs/<case_id>.md` 是用 `scripts/run_case.py` 真跑结果的**单文件摘要**（每案 1 件，不再随包堆放 30 件产物）；
完整十件产物用下面的命令跑一遍即可复现（与摘要逐项一致）。

另见 `../blind/B01/`：作者独立撰写的跨领域盲测讨论稿（非规则模板生成）与逐句人工核对表。

运行：

```bash
python3 scripts/run_case.py --case example/public-task/P01/case.json --work /tmp/w --out /tmp/o
python3 scripts/verify_outputs.py --case example/public-task/P01/case.json --out /tmp/o
```
