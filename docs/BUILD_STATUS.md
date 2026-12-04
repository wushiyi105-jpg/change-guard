# Build status

版本：`0.1.0`。状态：**确定性核心闭环已通过分支 CI，AI 四能力尚未接入；待最终复验。**

- 当前 HEAD：`e2fe54968bd3d438a1e62f31653e0b93ba5498ad`（`codex/initial-build`）
- 分支 CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/47283848551>，三 job 全绿
- 测试：Python 3.10 `12 passed`，Python 3.12 `12 passed`，0 失败
- UI：真实表单建卷宗、详情、导出在 1280/768/390/360 跑通；7 张截图与 `ui-flow.json` 由 CI artifact `change-guard-ui-evidence` 保存

## 已实现

| 模块 | 实现 |
| --- | --- |
| Git | 只读 `rev-parse`、`diff`、`ls-tree`、`show`；引用先解析完整 SHA；4 MB diff 上限；拒绝子目录与非 Git 目录 |
| Diff | 文件状态、hunk、旧/新行号、增删计数、二进制标记 |
| 影响链 | 终点提交 Python import 解析、相对导入、两层反向依赖、最多 80 项 |
| 规则 | 公开符号移除、签名变化、删除、改名、缺测试、依赖扇出、大变更 |
| 工作台 | 总览、卷宗列表、新建、三栏详情、检查项切换、Markdown 导出 |
| 存储 | 本机 SQLite；每份卷宗一个 JSON 文档；检查状态可回写 |
| 测试 | diff 解析、签名/测试/影响链、同提交与非 Git 拒绝、导出、Web 表单与检查项 |

## 未完成

- 四项模型能力尚未接入；当前没有 BYOK、发送确认、任务租约/预算/恢复。`docs/AI_CAPABILITIES.md` 只记录计划，不算已实现。
- 没有 0.1.0 tag/Release；没有真实第三方仓库试用、真实模型质量或安全审计。

## 边界

- 只分析 Python 静态 import；动态导入、反射、字符串路由、外部调用不解析。
- 不执行目标仓库代码或测试；规则命中不等于行为正确。
- 本机单人、无认证，不适合直接暴露公网。
- 本机不跑项目 pytest；正式测试以 GitHub Actions 为准。

## 下一步

1. 接入四项模型能力和发送确认/预算/恢复，保持规则证据与模型建议分开。
2. 用真实小型仓库跑一轮人工对照，记录误报与漏报。
3. 核心与 AI 能力都稳定后再定 0.1.0 tag/Release。
