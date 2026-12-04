# Dependencies

运行时（`pyproject.toml`，版本由 `uv.lock` 固定）：

| 包 | 约束 | 用途 |
| --- | --- | --- |
| fastapi | `>=0.115,<1` | HTTP 路由与表单 |
| uvicorn | `>=0.30,<1` | 本地服务 |
| jinja2 | `>=3.1,<4` | 服务端模板 |
| python-multipart | `>=0.0.9,<1` | 表单解析 |
| cryptography | `>=43,<47` | 本机 Fernet 加密模型 Key |
| sqlalchemy | `>=2,<3` | 运行期业务存储连接/事务与 Alembic 迁移执行 |
| alembic | `>=1.13,<2` | 数据库版本化与 upgrade/downgrade；迁移资源随包 |

开发：pytest、Ruff、Playwright、httpx2（Starlette 测试客户端）。CI 在 Python 3.10 / 3.12 跑测试与 lint，并跑 `alembic upgrade head` → `downgrade base` → `upgrade head`；另构建 wheel 在源码目录外安装并启动，检查页面与数据目录。UI job 在 3.12 安装 Chromium，并启动本地 fake model。

外部前置：本机 `git` 可执行文件；被分析仓库必须是 Git 根目录；使用 AI 复核时需要用户自备 OpenAI-compatible Base URL、Model 和 Key。没有模型 SDK、没有数据库服务、没有平台统一 Key。
