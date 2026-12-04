# Dependencies

运行时（`pyproject.toml`，版本由 `uv.lock` 固定）：

| 包 | 约束 | 用途 |
| --- | --- | --- |
| fastapi | `>=0.115,<1` | HTTP 路由与表单 |
| uvicorn | `>=0.30,<1` | 本地服务 |
| jinja2 | `>=3.1,<4` | 服务端模板 |
| python-multipart | `>=0.0.9,<1` | 表单解析 |

开发：pytest、Ruff、Playwright、httpx2（Starlette 测试客户端）。CI 在 Python 3.10 / 3.12 跑测试与 lint；UI job 在 3.12 安装 Chromium。

外部前置：本机 `git` 可执行文件；被分析仓库必须是 Git 根目录。没有模型 SDK、没有数据库服务、没有第三方 Key。
