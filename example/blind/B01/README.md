# 盲测样例 B01（人工逐句核对）

**性质**：作者独立撰写的一段催化讨论稿（非从 5.2 规则模板反向构造），12 句，配一份研究记录。
**目的**：检查「弱模糊词不得单词命中即删」的护栏是否按契约工作，以及删/留是否符合人工判读。
**局限**：仍是作者自撰，不是正式发表论文文本；人工判读由同一作者完成（标注时未看程序输出）。

`case.json` + `materials/research_notes.md` 可直接跑：

```bash
python3 scripts/run_case.py --case example/blind/B01/case.json --work /tmp/w --out /tmp/o
python3 scripts/verify_outputs.py --case example/blind/B01/case.json --out /tmp/o  # problems: 0
```

## 逐句核对（人工判读 vs 程序结果）

| 句号 | 原句要点 | 人工判读（该删/该留） | 程序结果 |
|---|---|---|---|
| P1-S1 | 常压固定床、600 ℃、CH4 转化率 62.4% | 留（含数值与条件） | protected / keep，逐字保留 |
| P1-S2 | 高镍负载量可能在一定程度上提高转化率，或许还需更多样品验证 | 留（有论点的实义句，弱模糊词不等于冗余） | **neutral / keep（hedge_guarded:substantive_claim）** |
| P1-S3 | 催化剂在高温下可能失活，积碳与烧结可能影响稳定性 | 留（机制主张，删了就是删结论） | **neutral / keep（hedge_guarded:substantive_claim）** |
| P2-S1 | 需要指出的是，未测量 H2/CO 比值随时间变化，也未记录出口温度…谨慎 | 留对象、裁道歉句 | protected / rewrite（对象保留） |
| P2-S2 | 并不声称一定适用于所有工业反应器，任何情况下都不能保证 | 删（先设立再否认 + 范围膨胀） | redundant / delete（setup_then_deny） |
| P3-S1 | 所有催化剂均能保持活性，无一例外，完全适用于所有负载量 | 删（范围膨胀） | redundant / delete（scope_inflation） |
| P3-S2 | 8 h 两组积碳量未见显著差异（1.8 vs 1.7 wt%，p = 0.42） | 留（阴性结果+数值） | protected / keep，逐字保留 |
| P3-S3 | 由于时间所限，未对积碳类型做深入分析，有待进一步研究 | 留对象、裁套话 | protected / rewrite（对象保留） |
| P4-S1 | 仅一个批次测试，不能外推至加压条件 | 留（必要限定） | protected / keep，逐字保留 |
| P4-S2 | 后续研究应开展 100 h 稳定性测试并考察加压条件 | 留（作者后续建议） | protected / keep，逐字保留 |
| P4-S3 | 也许我们能做得更好，但这仍需更多研究 | 删（空泛退让） | redundant / delete（empty_hedge） |
| P4-S4 | 读者或许需要对其适用边界保持谨慎，这可能影响解读 | 删（纯防御套话，弱模糊词+框架词） | redundant / delete（weak_hedge） |

**汇总**：应留 8 句、应删 4 句；程序实际留 8 句、删 4 句 → **误删 0/8、漏删 0/4**；
其中 2 句「弱模糊词实义主张」（P1-S2、P1-S3）被护栏（`hedge_guarded`）保留，正是 Kimi 第二轮 P1 所指的
「单词命中即删」问题所在。真跑结果：`status=ok`，453→292 字，`verify_outputs.py` problems: 0。
