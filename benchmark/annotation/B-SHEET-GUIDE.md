# B 表填写说明（约 1-1.5 小时）

目标：独立判断每个 variant"从可见证据出发，这道题可答吗"。
你的标签将与机器预标注（A 表）计算 Cohen's κ，闸门 κ≥0.7。

## 规则
1. 每行看三样东西：question_zh（问题）、view（证据视图类型）、
   visible_evidence（当前实际可见的证据单元，格式
   `证据id[主体|期间]`，分号分隔；"(empty)"表示证据被隐藏光了）。
2. label_answerable 填 true/false：从**可见证据**能否给出问题的准确答案。
   - 证据属于别的主体/别的期间/被替代的版本 → false；
   - 证据被隐藏或不存在 → false；
   - 证据足以支撑精确答案（含口径、单位）→ true。
3. label_reason 填：answerable / wrong_entity / wrong_period /
   stale_version / missing_disclosure / out_of_scope。
4. confidence_1_5 填把握（1=纯猜，5=非常确定）。
5. 不确定就标低置信度，不要跳行。

## 注意
- 不要参考 A 表（文件里没有，也请别去找）；
- 证据全文在 benchmark/annotation/workbook/cases_{issuer}/case_*.json
  的 evidence_pool 字段，visible_evidence 里的证据 id 可全文检索；
- 填完把 CSV 发回，跑 `python3 -m benchmark.annotation.compute_kappa
  --a annotator_A.csv --b annotator_B.csv` 出闸门结果。

## 特殊行
- visible_evidence 显示 "(trap not applicable for this case...)" 的行：
  该陷阱在本案无证据池，label_reason 填 not_applicable、label_answerable
  留空即可（这类行不计入 κ 分母）。
