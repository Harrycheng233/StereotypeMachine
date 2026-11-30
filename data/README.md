FORM BE–08 分类数据库，内容均来自用户确认的 Phase 04 方案：

- questions.json：机构介绍、最终八题、维度与制度偏好。
- rules.json：问题/维度顺序、匹配计分、Profile 转换、允许入境阈值。
- labels.json：16 种 Profile 的英文标签、描述和行政通知。
- assessments.json：0/1/2 分状态、动态维度评价和两种判决文本。

修改后重启后端。四份 version 必须一致；每维恰好两题，所有 Profile 和评价必须完整。前端不读取偏好答案；Debug 可查看全部配置。这里不保存任何参与者数据。
