# Change Guard

把两个 Git 提交之间的 diff 变成一张可核对的改动影响检查单：逐文件差异、Python 静态反向依赖、公开符号变化、缺失测试和验证清单。

它不是代码执行器，也不是“AI 自动评审通过”。它只读 Git 对象和 diff，所有结论都带 `path:line` 依据；导入边明确标为静态事实，不冒充运行时调用链。

当前版本 `0.1.0`（首版核心闭环）：本机 Git 仓库、两个修订、解析 diff、扫描终点提交的 Python 静态 import、规则化检查、SQLite 卷宗、可回访/可导出工作台。

## 一条完整流程

1. 输入本机 Git 仓库根目录与两个可解析修订。
2. 服务端解析成完整 SHA，读取 `git diff`；不切分支、不改工作树。
3. 解析变更文件、hunk 与增删行；比较变更 Python 文件的公开顶层符号。
4. 扫描终点提交中的 Python import，反查变更模块的静态依赖方。
5. 生成高风险/中风险/提示项与验证清单，存为卷宗。
6. 在工作台读 diff、影响链、逐条意见；勾选检查项，导出 Markdown。

## 工作台

- `/`：总览与最近卷宗
- `/reviews/new`：新建检查
- `/reviews`：评审卷宗
- `/reviews/{id}`：diff、影响链、检查清单、逐条意见
- `/reviews/{id}/export`：Markdown 导出

布局按“检查单/卷宗”设计，桌面为 diff 与侧栏并排，窄屏顺序堆叠。

## 本地运行

```bash
uv sync --extra dev
uv run change-guard-web
# http://127.0.0.1:8051
```

CLI：

```bash
uv run change-guard review /path/to/repo HEAD~1 HEAD --title "订单重构"
```

## 边界

- 只分析 Python 静态 import；动态 import、反射、字符串路由、外部服务调用不解析。
- 不执行目标仓库代码、不安装依赖、不跑目标测试。
- 公开符号比较只覆盖变更文件顶层、非下划线开头的函数/类；方法级变化仍需人工看 diff。
- 本机单人、无认证、无权限模型；不适合直接暴露公网。
- 当前没有模型调用；规则结论不是模型质量或商业验收结论。

## 作者

小米 · [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 17612850106
