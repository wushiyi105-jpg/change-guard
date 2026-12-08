# Build status

版本：`0.3.1`（CG-MC1 空输出门禁修复）。状态：**实现与证据脚本提交 `58a29f0e7db8217068faf036d3a110b244fed53e` 的同 SHA 远端 CI `48095143525` 三个 job 全 success；JUnit 两版各 40 例零失败；UI 19 PNG + `ui-flow.json` + `review-export.md`，空输出失败/锁定后同评审合法重试解锁；wheel 0.3.1 在源码目录外构建、安装并启动成功。本文档回写不改变实现。0.3.0 的 CI `48078884505` 与历史 0.2.2 证据继续保留，不移动旧 tag，不写成整组已验收。**

## 0.3.1 CG-MC1 空输出门禁（本轮）

| 项 | 改动 |
| --- | --- |
| 实质内容判定 | 新增领域层共享判定：至少一条非空判断（有效 finding + 理由）、解释（业务路径 + why）或建议（标题 + 正文）；空对象、空白字段、全部无效引用过滤后无内容均失败 |
| 首轮解析 | `normalize_first` 逐条过滤空判断/解释/建议；过滤后无实质内容直接 `ModelFailure`，不写 succeeded |
| 历史门禁 | `model_gate.is_complete`、`build_gate`、`model_review_payload` 与 `latest_complete_ai_task` 共用同一判定；即使数据库里遗留空结果 succeeded 行，也不能解锁或导出 |
| 测试 | 单测覆盖 `{"generate":[{}]}`、空白标题/正文/理由、全部无效引用与合法“未发现新增风险”依据；合成 HTTP Web 路径覆盖空输出失败、导出 409、同评审合法重试后 finalized JSON |
| UI 证据 | 新增空输出失败页与卷宗“模型复核无有效内容”锁定页截图；随后同评审合法重试解锁 |

### 0.3.1 同 SHA CI

- 实现与证据脚本提交：`58a29f0e7db8217068faf036d3a110b244fed53e`
- CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/48095143525>，`source-map (3.10)`、`source-map (3.12)`、`ui-evidence` 全 success。
- JUnit：Python 3.10 与 3.12 各 40 例、0 failures / 0 errors / 0 skipped。
- UI：19 PNG + `ui-flow.json` + `review-export.md`；空输出任务 `failed`，错误为“模型没有给出有实质内容的判断、解释或建议”，导出 409；同评审合法重试 `succeeded`，正式 Markdown 导出 200（3,571 B）。
- wheel：两个 source-map job 均构建 `change_guard-0.3.1-py3-none-any.whl`，在源码目录外安装并启动 `change-guard-web`；迁移往返与真实 Web 健康检查步骤 success。
- 首次 run `48094276789` 的 UI job 只因证据脚本断言写错失败：非法任务实际是 `failed`，页面标签为“模型复核失败”，脚本误断言“模型复核无有效内容”。该断言在 `58a29f0` 修正；门禁实现未因此改动，最终 run 全绿。

- 本地只做 Ruff、`compileall`、直接门禁逻辑 smoke 与源码路径复核；按约束不跑本机项目 pytest/E2E。
- 正式结果以同 SHA 远端 CI 的 JUnit、UI 与 wheel 步骤证据为准。

## 0.3.0 同 SHA CI

- 功能提交：`0d9177daf05e1511a0b217a9301ba560f211dadb`
- CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/48077314115>，`source-map (3.10)`、`source-map (3.12)`、`ui-evidence` 全 success。
- JUnit：Python 3.10 与 3.12 各 36 例、0 失败。
- UI evidence：17 PNG + `ui-flow.json`；创建后导出 409，完整模型复核后导出 200。

## 0.3.0 正式报告模型门禁（历史）

| 项 | 改动 |
| --- | --- |
| 模型必选 | 创建卷宗只生成确定性规则底稿；正式 Markdown/JSON 报告必须由一次经校验、非 `partial` 的模型任务成功解锁 |
| 导出锁定 | 未配置模型、待确认、排队、运行中、失败、取消、中断、部分完成均返回 409/页面锁定；不把规则结果包装成已完成评审 |
| 报告内容 | 正式报告写入模型判断、解释、补充意见、工具反馈、修订清单、待核实项；规则事实、影响链、检查清单独立分节 |
| UI | 卷宗抬头与门禁状态条显示“模型不可用/等待复核/未完成/失败/部分完成/已解锁”；解锁前导出按钮不可用 |
| 证据 | 合成模型从真实 Web 入口创建卷宗→配置→预览→确认→模型处理→解锁正式导出；未复核前导出 409；正式测试只走远端 CI |
| 测试 | 新增门禁状态单测、未复核导出 409、完整模型后 Markdown/JSON 含模型结论与署名；正式结果以远端 CI 为准 |

- 本地只做 Ruff 与语法/模板编译检查；按复检要求不跑本机项目 pytest/E2E。
- 本轮不新建 tag/Release，不移动旧 tag，不重开已关闭整改项。

## 0.2.2 历史记录

- 0.2.2 代码提交：`1ba85e557a0548b9be423a8be309f2ed931b5dc4`（`codex/initial-build`）
- 0.2.2 CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/47364237772>，`source-map (3.10)`、`source-map (3.12)`、`ui-evidence` 全 success；两个 Python 版本均含迁移往返、wheel 源码外启动、真实 web 健康检查
- 0.2.1 提交：`380c4dba0b9d2e337eb91ea970a968184acf56ff`
- 0.2.1 CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/47352672901>，三 job 全绿
- 0.2.0 提交：`15dc9174155bc64074460e6b6d17eb56cb4136ed`
- 0.2.0 CI：<https://github.com/wushiyi105-jpg/change-guard/actions/runs/47286283418>，三 job 全绿
- UI：真实表单创建卷宗、设置模型、预览、确认、两轮模型调用、只读工具、完成与导出在 1280/768/390/360 跑通；截图与 `ui-flow.json` 由 CI artifact `change-guard-ui-evidence` 保存

## 0.2.2 R8/R9 剩余项（已实现，待同提交 CI）

| 项 | 改动 |
| --- | --- |
| R8a 逐请求门禁 | 每次任务模型请求前重新读取配置快照，要求 Key 非空、版本/指纹与确认值一致，并用同一快照原子预留一次预算；运行中删除或替换 Key，后续请求不再发出 |
| R8b 安装包资源 | 模板、静态与 Alembic 迁移移到 `change_guard/resources`，声明 package-data；CI 构建 wheel，在源码目录外安装、空目录启动并检查 `/`、`/profile`、`/general`、`/ai` 与数据目录 |
| R8c 真实导出 | 默认导出读取通用设置；JSON 返回可解析内容与 `application/json`，Markdown 返回 `text/markdown`，文件名/扩展名一致；显式 `?format=` 可覆盖；报告含个人署名与固定项目作者 |
| R8d 运行期 SQLAlchemy | 评审、偏好、AI 配置/任务 CRUD 与原子 CAS 改用 SQLAlchemy 2 连接/事务；Alembic 继续负责 schema；R4 租约/取消/预算条件保留 |
| R9a 部分完成口径 | 预算/步数耗尽仍 `succeeded + partial=true`，但页面标签为“部分完成”，明确当前任务已停止、需重新预览并确认新任务；`/state` 返回 `partial` 与 `resumable=false`，不再显示不可用的直接恢复按钮；重新预览会记录 `continued_from` 旧任务来源 |
| 测试 | 新增删除/替换 Key 中途停止后续请求、JSON/Markdown 默认导出与署名、包内资源、预算/步数两种 partial 及无恢复按钮断言；正式测试在远端 CI 执行 |

- 本地只做 Ruff 与语法编译检查；按复检要求不再用本机 pytest/项目 E2E 作为验收。
- 本轮不新建 tag/Release，不移动旧 tag，不重开 R1—R7 已关闭项。

## 已实现

| 模块 | 实现 |
| --- | --- |
| Git | 只读 `rev-parse`、`diff`、`ls-tree`、`show`；引用先解析完整 SHA；4 MB diff 上限；拒绝子目录与非 Git 目录 |
| Diff | 文件状态、hunk、旧/新行号、增删计数、二进制标记 |
| 影响链 | 终点提交 Python import 解析、相对/绝对导入、两层反向依赖、最多 80 项 |
| 规则 | 公开符号移除、签名变化、删除、改名、缺测试、依赖扇出、大变更 |
| 工作台 | 总览、卷宗列表、新建、三栏详情、检查项切换、默认 Markdown/JSON 报告导出与显式覆盖 |
| 存储 | 本机 SQLite；运行期 CRUD/CAS 走 SQLAlchemy 2 连接/事务；Alembic 版本化（`0001` 卷宗/AI、`0002` 偏好、`0003` 检查点）；旧库自动 stamp 后升级 |
| 打包 | `change_guard/resources` 随 wheel 携带模板、静态与迁移；数据/Key 默认写当前工作目录的 `data/` |
| BYOK | OpenAI-compatible Base URL/Model/Key；Key Fernet 加密存 SQLite；页面只显示末四位；可删除；保存零 HTTP |
| 发送确认 | 预览只保存发送范围；确认时校验配置版本与指纹；运行前再校验；不一致 409/失败 |
| AI 任务 | 判断/解释/生成/工具决策；首轮最多 3 个只读工具，之后最多 3 步工具循环；每请求配置门禁；预算 5 次；输出必须 JSON |
| 状态机 | 原子抢占、120 秒 lease、调用预扣（预算 5）、取消原子终态、恢复（最多 3 次尝试）、owner + lease + 取消守卫最终化；`checkpoint_json` 逐步保存 |
| UI | 模型设置、AI 待确认/运行/完成/部分完成/失败/取消/中断；1280/768/390/360 四档 |
| 测试 | 新增逐请求 Key 撤销/替换、导出格式与署名、wheel 资源、预算/步数 partial 与无恢复按钮断言；正式结果以远端 CI 为准 |
| CI | 三 job：Python 3.10、3.12、UI；两版均含迁移往返、wheel 源码外启动与真实 web 健康检查 |

## 本地 AI smoke（不作为验收）

- fake model `127.0.0.1:8052` + Uvicorn `127.0.0.1:8051` + 真实 Playwright。
- 卷宗 `rev_b6acf3531789`，AI 任务 `ait_7103294b6cb7`，状态 `succeeded`，`calls_used=2`。
- 1 条判断、1 次只读工具观察、1 条反馈、2 条待核实；Markdown 导出 1913 bytes。
- 14 张截图：核心 7 张、设置 1 张、AI 待确认 2 张、AI 完成 4 张。
- 本地服务已停止，页面地址不可再访问。

## 未完成

- 0.3.0/0.3.1 没有 tag/Release/ZIP；0.2.2 的历史 CI/证据保留。
- 没有真实第三方 Key、真实模型质量、误报/漏报对照或安全审计。
- 本机不跑项目 pytest/E2E；正式测试以 GitHub Actions 同提交结果为准。

## 边界

- 只分析 Python 静态 import；动态导入、反射、字符串路由、外部调用不解析。
- 不执行目标仓库代码或测试；规则命中与模型判断都不等于行为正确。
- 本机单人、无认证，不适合直接暴露公网。
- AI 结果与规则结论分开保存；模型不能自动批准、合并或修改代码。
