# FORM BE–08 分类规范

机构：Bureau of Classification；问卷：Behavioral Admissibility Assessment。八题、16 标签、维度评价和判决原文保存在 data/ 下四份 JSON 中，核心代码不包含具体标签文案。

## 规则

Yes=1，No=0。按 Q01–Q08 排列的制度偏好为 `10101001`。每题匹配偏好得 1 分，否则 0 分。

| 维度 | 问题 | 含义 |
|---|---|---|
| C / Compliance | Q01、Q02 | 程序服从 |
| P / Predictability | Q03、Q04 | 行为可预测性 |
| D / Discretion | Q05、Q06 | 优先制度规则、减少个人裁量 |
| T / Transparency | Q07、Q08 | 向制度披露私人信息 |

各维度 2=Aligned、1=Conditional、0=Divergent。Profile 按 C/P/D/T 排列，只有得分 2 才记为 1，其余记为 0；不能把维度 1 分和 0 分合并展示，仍需保留实际得分及对应评价。

当前 be08-v2 判决使用八题总分：每题匹配 1 分，满分 8 分；总分 ≥5 → ENTRY PERMITTED，0–4 分 → ENTRY DENIED。可修改 `data/rules.json` 的 `decision.permitted_total_min`（0–8 整数），重启服务生效。四维、Profile 和标签规则保留，不再用 Aligned 数量判入境；同一标签可能因总分不同而有不同判决。

## 输出与来源

`ClassificationEngine.classify()` 只接受 `DecodedScan`，其中包含照片解码 bits、照片版本、照片摘要和 device/mock 来源。正式调用链保持 `新照片 → vision → session → classifier`。没有接受手填答案的正式分类 HTTP 接口；调试上传也不触发分类。

输出包含 binary、profile_code、classification、四维 scores、dimensions（状态及动态评价）、aligned_dimensions、total_score、behavioral_description、administrative_remark、decision、decision_text、规则版本及来源信息。session 另附唯一会话前缀和照片版本组成的 record_id。分类内容确定性生成，Record ID 用于区分不同参与会话，不属于行为判定逻辑。

Exhibition 展示标签、四维原始分数、行政评价和判决，不展示偏好答案或阈值。Debug 展示逐题解码答案、偏好、得分、Profile 转换及判决依据。

原始问卷选择通过同源 BroadcastChannel 在浏览器内存里供 Debug 对照；不送后端、不纠正解码、不参与分类。从问卷页的 Debug 链接会打开新标签并保留问卷页面。若原页面已关闭/刷新，显示“未取得”，不把解码值伪称为原始选择。重置后不保留上位参与者答案。

## 验证

- 全部 256 输入：评分、总分、Profile、16 标签、0/1/2 分评价和判决逐一检查。
- 全部 2048 次单答案翻转：只有对应维度变化，且恰好变化 1 分；其他维度不变。
- 五分规则下 93 组合允许、163 组合拒绝；4 分拒绝，5 分允许，6 分均允许，与达标维度数量无关。
- 每个 Profile 覆盖输入数为 `3^(Profile 中 0 的数量)`，因此 16 标签的分布并非均匀。
- 参考输入 `10101001` → 2/2/2/2 → 1111 → The Model Subject → ENTRY PERMITTED。
- 相反输入 `01010110` → 0/0/0/0 → 0000 → The Inadmissible Subject → ENTRY DENIED。

这些偏好体现虚构制度的价值判断，评估无心理或法律效力。
