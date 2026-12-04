# Build status

版本：`0.2.0`。状态：**确定性核心与 AI 复核层均已实现；核心分支 CI 全绿，0.2.0 的 AI 测试与四档 UI 证据待远端 CI 验证。未发 tag/Release。**

- 核心闭环提交：`238523d562d7738090129a33d0125feacc4f7220`（`codex/initial-build`）
- 核心分支 CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/47284393731>，三 job 全绿
- 核心测试：Python 3.10 `12 passed`，Python 3.12 `12 passed`，0 失败
- AI 阶段：代码在本地工作树，尚未提交；不得把本地 smoke 当成远端 CI 或商用验收

## 已实现

| 模块 | 实现 |
| --- | --- |
| Git | 只读 `rev-parse`、`diff`、`ls-tree`、`show`；引用先解析完整 SHA；4 MB diff 上限；拒绝子目录与非 Git 目录 |
| Diff | 文件状态、hunk、旧/新行号、增删计数、二进制标记 |
| 影响链 | 终点提交 Python import 解析、相对/绝对导入、两层反向依赖、最多 80 项 |
| 规则 | 公开符号移除、签名变化、删除、改名、缺测试、依赖扇出、大变更 |
| 工作台 | 总览、卷宗列表、新建、三栏详情、检查项切换、Markdown 导出 |
| 存储 | 本机 SQLite；每份卷宗一个 JSON 文档；检查状态可回写 |
| BYOK | OpenAI-compatible Base URL/Model/Key；Key Fernet 加密存 SQLite；页面只显示末四位 |
| 发送确认 | 预览只保存发送范围；确认时校验配置版本与指纹；不一致 409 |
| AI 任务 | 判断/解释/生成/工具规划；最多两轮调用、三个只读工具；输出必须 JSON |
| 状态机 | 原子抢占、120 秒 lease、调用预扣（预算 2）、取消、恢复（最多 3 次尝试）、owner 守卫最终化 |
| UI | 模型设置、AI 待确认/运行/完成/失败/取消/中断；1280/768/390/360 四档 |
| 测试 | 既有 12 项核心测试；新增 6 项 AI 测试（待 CI 执行） |
| CI | 三 job：Python 3.10、3.12、source map/UI；UI job 启 fake model 跑完整流程 |

## 本地 AI smoke（不作为验收）

- fake model `127.0.0.1:8052` + Uvicorn `127.0.0.1:8051` + 真实 Playwright。
- 卷宗 `rev_b6acf3531789`，AI 任务 `ait_7103294b6cb7`，状态 `succeeded`，`calls_used=2`。
- 1 条判断、1 次只读工具观察、1 条反馈、2 条待核实；Markdown 导出 1913 bytes。
- 14 张截图：核心 7 张、设置 1 张、AI 待确认 2 张、AI 完成 4 张。
- 本地服务已停止，页面地址不可再访问。

## 未完成

- AI 阶段尚未提交、推送，远端没有 0.2.0 CI run。
- 0.2.0 没有 tag/Release/ZIP。
- 没有真实第三方 Key、真实模型质量、误报/漏报对照或安全审计。
- 本机不跑项目 pytest；正式测试以 GitHub Actions 为准。

## 边界

- 只分析 Python 静态 import；动态导入、反射、字符串路由、外部调用不解析。
- 不执行目标仓库代码或测试；规则命中与模型判断都不等于行为正确。
- 本机单人、无认证，不适合直接暴露公网。
- AI 结果与规则结论分开保存；模型不能自动批准、合并或修改代码。
