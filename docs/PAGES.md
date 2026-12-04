# Pages and routes

状态：`0.2.0` 已实现。以下为实际路由合同。

| 路由 | 方法 | 作用 |
| --- | --- | --- |
| `/` | GET | 总览、统计、最近卷宗 |
| `/reviews` | GET | 卷宗列表 |
| `/reviews/new` | GET | 新建检查表单 |
| `/reviews` | POST | 解析仓库/修订、生成卷宗、303 到详情 |
| `/reviews/{id}` | GET | diff、影响链、检查清单、逐条意见、AI 任务列表 |
| `/reviews/{id}/check/{index}` | POST | 切换单项检查状态 |
| `/reviews/{id}/export` | GET | Markdown 导出 |
| `/settings` | GET/POST | 模型连接、Key 掩码、版本与指纹 |
| `/reviews/{id}/ai/preview` | POST | 保存发送范围，303 到待确认任务 |
| `/reviews/{id}/ai/tasks/{task_id}` | GET | 待确认/运行/完成/失败/取消/中断 |
| `/reviews/{id}/ai/tasks/{task_id}/confirm` | POST | 校验配置指纹并启动后台任务 |
| `/reviews/{id}/ai/tasks/{task_id}/cancel` | POST | 请求取消或直接取消非 running 任务 |
| `/reviews/{id}/ai/tasks/{task_id}/resume` | POST | 恢复 failed/cancelled/interrupted |
| `/reviews/{id}/ai/tasks/{task_id}/state` | GET | JSON 状态，供轮询 |
| `/help` | GET | 能力与边界 |

## 布局

- 总览：大标题 + 检查单示意 + 统计条 + 最近卷宗。
- 详情：卷宗抬头、六格摘要、左侧 diff、右侧影响链与检查清单、底部逐条意见、AI 复核区块。
- AI 任务：抬头、六格摘要（配置版本/调用/尝试/变更文件/规则结论/上下文字符）、发送范围、判断/解释/生成/工具观察/反馈与待核实。
- 设置：表单 + 当前连接（版本、模型、Key 末四位、指纹、更新时间）。
- 980px 以下：侧栏移到 diff 下方，两列；720px 以下单列。
- 360/390：行号列收窄，代码横向滚动，不隐藏证据；AI 卡片与按钮单列。

## 错误

- 非 Git 根目录、无法解析修订、同提交、无差异、diff 超过 4 MB：422 表单错误。
- 配置在预览后变化：409，页面提示重新预览。
- 不存在的卷宗/任务/路由：404。
- 未配置模型或 Key 无效：页面错误，任务不启动。
- 模型输出非 JSON、网络失败、预算不足：任务 `failed` 或保留首轮并写明待核实，不伪造成功。
