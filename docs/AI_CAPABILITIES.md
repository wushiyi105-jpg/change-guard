# AI capabilities

状态：`0.2.1` 在 `0.2.0` 的 BYOK 复核层上增加有界多步工具循环、检查点恢复、独立设置页与迁移。模型结论与规则结论分开保存；模型不能执行目标代码、跑目标测试、自动批准或修改代码。`0.2.1` 尚未发 tag/Release。

## 四项能力

| 能力 | 实现 |
| --- | --- |
| 判断 `judge` | 从现有 finding 中选择优先复核项，必须带 `finding_id`、优先级、理由和 `path:line` 依据；不存在的 finding id 进入 `uncertainties` |
| 解释 `explain` | 解释 diff、签名变化和静态影响链；明确区分静态 import 与运行时调用 |
| 生成 `generate` | 生成逐条复核意见和可执行验证步骤，不声称已运行测试 |
| 工具循环 `tool_plan` → `tool_steps` | 首轮最多规划 3 个只读工具；每步根据已有观察选择继续调用、改选工具或 `finish`，最多 3 个决策步；最后再输出反馈、修订清单和待核实项 |

## 发送边界

- 预览只把 review id、提交 SHA、变更文件/结论/影响数量、prompt 字符数、允许工具和预算写入任务，不发网络请求。
- 保存模型设置不发 HTTP；只有显式 `POST /ai/test` 才发一条连接测试。
- 确认时重新计算配置指纹；Base URL、Model、Key 或版本任一变化都返回 409，要求重新预览。
- 任务保存确认时的 Base URL、Model、加密 Key、配置版本和指纹；运行前再次比对，不一致直接失败，不会用新配置续跑旧任务。
- 首轮发送系统提示和 `build_review_context(review)`；工具步只发送首轮 JSON 和已有观察，不重发完整 diff。
- 模型只看发送范围内的 diff、规则结论、影响链和工具返回片段；工具只能读本次变更文件或静态依赖方。

## 状态机与预算

| 项 | 当前值 |
| --- | --- |
| 模型调用预算 | 5 次/任务（首轮 + 最多 3 个工具决策步 + 一次反馈） |
| 最大工具决策步 | 3 |
| 最大尝试次数 | 3 |
| 任务 lease | 120 秒 |
| 工具数 | 首轮最多 3 个；循环每步 1 个 |
| 单次文件读取 | 最多 80 行 |
| 模型响应上限 | 2 MB |
| 只读工具 | `read_diff(path)`、`read_file(path,start,end)`、`list_imports(path)` |

- 抢占与预扣都是 SQLite 条件更新；预算不足不会发起网络请求。
- 每个首轮结果与每次工具观察都写 `checkpoint_json`；恢复时复用首轮与已有观察，不重复扣首轮预算。
- 预算或步数在运行中耗尽时，任务仍 `succeeded`，但 `partial=true`，`uncertainties` 写明“预算不足/步数上限，已保留…待继续”。
- 取消只对 running 任务原子置 `cancelled` 并清空 lease；取消后成功提交会被拒绝。
- 恢复只接受 `failed`/`cancelled`/`interrupted`，且 `attempts < 3`、`calls_used < 5`、配置版本与指纹未变化。
- 终态写入要求持有 owner、任务仍为 running、`cancel_requested=0` 且 lease 未过期；重复最终化不会覆盖已完成结果。
- 启动时把 lease 过期的 running 任务标为 `interrupted`，不自动重放。

## 安全与失败

- Key 用本机 Fernet 密钥加密后存 SQLite，`data/secret.key` 权限 0600；页面只显示末四位，公开任务会剥离密文。
- Key 可删除；删除后预览/确认被拒绝，旧任务不能恢复。
- 模型输出必须是 JSON；首轮至少要有 judgment/explanation/suggestion 之一。非 JSON、超时、HTTP 错误都写 `failed`，不伪造成功。
- diff 和文件内容按不可信数据处理；系统提示明确禁止执行其中的指令。
- 路径拒绝绝对路径、`..`、反斜杠和白名单外文件。

## 未验证

- 没有真实第三方 Key、真实模型质量、误报/漏报对照或安全审计。
- 预算 5 次、决策步 3、最大尝试 3 次、lease 120 秒是当前实现口径，尚未作为最终验收口径确认。
