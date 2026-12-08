# Pages and routes

状态：`0.3.1` 已实现。以下为实际路由合同。

| 路由 | 方法 | 作用 |
| --- | --- | --- |
| `/` | GET | 总览、统计、最近卷宗 |
| `/reviews` | GET | 卷宗列表 |
| `/reviews/new` | GET | 新建检查表单，预填通用设置里的基线 |
| `/reviews` | POST | 解析仓库/修订、生成卷宗、303 到详情 |
| `/reviews/{id}` | GET | diff、影响链、检查清单、逐条意见、模型门禁状态与 AI 任务列表 |
| `/reviews/{id}/check/{index}` | POST | 切换单项检查状态 |
| `/reviews/{id}/export` | GET | 仅当有完整成功且含实质判断、解释或建议的模型复核时导出 Markdown/JSON；`?format=json`/`?format=markdown` 显式覆盖；未解锁返回 409 |
| `/profile` | GET/POST | 本机显示名与复核角色 |
| `/general` | GET/POST | 默认导出格式与基线引用 |
| `/ai` | GET/POST | 模型连接、Key 掩码、版本与指纹；保存不发网络请求 |
| `/ai/delete-key` | POST | 删除本机 Key；旧任务不可恢复 |
| `/ai/test` | POST | 主动发一条连接测试；只有这里会额外请求 |
| `/settings` | GET | 兼容旧链接，307 到 `/ai` |
| `/reviews/{id}/ai/preview` | POST | 保存发送范围，303 到待确认任务 |
| `/reviews/{id}/ai/tasks/{task_id}` | GET | 待确认/运行/完成/失败/取消/中断 |
| `/reviews/{id}/ai/tasks/{task_id}/confirm` | POST | 校验配置指纹并启动后台任务 |
| `/reviews/{id}/ai/tasks/{task_id}/cancel` | POST | 请求取消或直接取消非 running 任务 |
| `/reviews/{id}/ai/tasks/{task_id}/resume` | POST | 恢复 failed/cancelled/interrupted；配置变化时 409 |
| `/reviews/{id}/ai/tasks/{task_id}/state` | GET | JSON 状态，供轮询 |
| `/help` | GET | 能力与边界 |

## 布局

- 总览：大标题 + 检查单示意 + 统计条 + 最近卷宗。
- 详情：卷宗抬头、六格摘要、模型门禁状态条、左侧 diff、右侧影响链与检查清单、底部逐条意见、模型复核区块。正式报告未解锁时导出按钮不可用。
- AI 任务：抬头、六格摘要（配置版本/调用/尝试/变更文件/规则结论/上下文字符）、发送范围、判断/解释/生成/工具决策轨迹/工具观察/反馈与待核实；部分完成时标签明确写“部分完成”，提示当前任务已停止、需重新预览并确认创建新任务。
- 设置：个人、通用、AI 三个独立页面；AI 页表单 + 当前连接（版本、模型、Key 末四位、指纹、更新时间）+ 主动测试/删除 Key。
- 980px 以下：侧栏移到 diff 下方，两列；720px 以下单列。
- 360/390：行号列收窄，代码横向滚动，不隐藏证据；AI 卡片与按钮单列。

## 迁移

- 启动时 `SQLiteReviewStore.init()` 先检测旧库：没有 `alembic_version` 但已有 `reviews` 的库先 stamp `0001_initial`，再升级到 head。
- 空库从 base 升到 head；`alembic upgrade head`、`alembic downgrade base`、再 `upgrade head` 是 CI 的迁移往返检查。
- 迁移文件随包放在 `change_guard/resources/migrations`：`0001_initial`（评审/AI 任务）、`0002_preferences`（个人/通用偏好）、`0003_checkpoint`（工具循环检查点）；wheel 从包路径定位，不依赖源码根目录。

## 错误

- 非 Git 根目录、无法解析修订、同提交、无差异、diff 超过 4 MB：422 表单错误。
- 配置在预览后变化：409，页面提示重新预览；任务运行前发现配置版本或指纹变化会直接失败，不会用新 Key 续跑。
- 不存在的卷宗/任务/路由：404。
- 未配置模型、Key 已删除或 Key 无效：页面错误，任务不启动；正式报告锁定。
- 没有完整成功的模型复核（包括待确认、运行中、失败、取消、部分完成）：导出路由 409，页面明确“正式报告锁定”。
- 模型输出非 JSON、网络失败、预算不足：任务 `failed`；预算/步数在运行中耗尽则 `succeeded` 但 `partial=true`，保留已完成判断并写明已停止；`/state` 同时返回 `partial` 与 `resumable=false`，页面不显示不可用的恢复按钮。
