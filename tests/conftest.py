from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

FIRST = {
    "judge": [{
        "finding_id": "signature-1",
        "priority": "high",
        "reason": "公开签名变化应先核对调用方。",
        "evidence": ["app.py:1"],
    }],
    "explain": [{
        "path": "app.py", "line": 1,
        "why": "cancel 少了一个参数，旧调用会失败。",
        "confidence": "high",
    }],
    "generate": [{
        "title": "补参数兼容验证",
        "detail": "覆盖省略 reason 的调用。",
        "checklist": ["导入 consumer 并调用一次"],
    }],
    "tool_plan": [{"tool": "read_diff", "args": {"path": "app.py"}}],
    "uncertainties": ["没有运行目标仓库测试。"],
}

FEEDBACK = {
    "feedback": [{
        "tool": "read_diff",
        "observation": "diff 删除 reason 参数。",
        "effect": "签名变化确定。",
        "next": "补旧参数兼容断言。",
    }],
    "revised_checklist": ["运行导入 smoke"],
    "uncertainties": ["静态导入不等于运行时路径。"],
}


class FakeModelHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        return

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length).decode("utf-8"))
        text = "\n".join(str(item.get("content", "")) for item in request.get("messages", []))
        step_call = "有界只读工具循环" in text
        feedback_call = "工具已执行" in text
        self.server.requests.append({"text": text, "authorization": self.headers.get("Authorization")})
        delay = self.server.delay_second if feedback_call else self.server.delay_first
        if delay:
            time.sleep(delay)
        if self.server.mode == "bad":
            content = "this is not json"
        elif step_call:
            action = (self.server.step_actions.pop(0) if self.server.step_actions
                      else {"action": "finish", "reason": "已有观察足够"})
            content = json.dumps(action, ensure_ascii=False)
        elif feedback_call:
            content = json.dumps(FEEDBACK, ensure_ascii=False)
        elif self.server.first_override is not None:
            content = json.dumps(self.server.first_override, ensure_ascii=False)
        else:
            first = json.loads(json.dumps(FIRST, ensure_ascii=False))
            path_match = re.search(r"## 变更文件\n- ([^\s]+) \[", text)
            path = path_match.group(1) if path_match else "app.py"
            first["explain"][0]["path"] = path
            first["tool_plan"][0]["args"]["path"] = path
            if self.server.first_tool_plan is not None:
                first["tool_plan"] = json.loads(json.dumps(self.server.first_tool_plan))
            match = re.search(r"id=([A-Za-z0-9_-]+)", text)
            if match:
                first["judge"] = [{
                    "finding_id": match.group(1),
                    "priority": "high",
                    "reason": "公开签名变化应先核对调用方。",
                    "evidence": [f"{path}:1"],
                }]
            content = json.dumps(first, ensure_ascii=False)
        self._send(200, {
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                         "finish_reason": "stop"}],
        })


@pytest.fixture
def fake_model():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModelHandler)
    server.delay_first = 0.0
    server.delay_second = 0.0
    server.mode = "ok"
    server.requests = []
    server.step_actions = []
    server.first_tool_plan = None
    server.first_override = None
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    server.base_url = f"http://127.0.0.1:{server.server_port}/v1"
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def wait_task(client, url: str, statuses: set[str], timeout: float = 12.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        task = client.get(url).json()
        if task.get("status") in statuses:
            return task
        time.sleep(0.05)
    raise AssertionError(f"task did not reach {statuses}: {task}")


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def make_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.com")
    (repo / "app.py").write_text(
        "def cancel(order_id, reason):\n    return order_id\n\n\ndef helper():\n    return 1\n", encoding="utf-8")
    (repo / "consumer.py").write_text("from app import cancel\n\n\ndef use():\n    return cancel(1, 'x')\n",
                                      encoding="utf-8")
    (repo / "caller.py").write_text("from app import helper\n\n\ndef value():\n    return helper()\n",
                                    encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "app.py").write_text(
        "def cancel(order_id):\n    return order_id\n\n\ndef helper():\n    return 2\n", encoding="utf-8")
    (repo / "consumer.py").write_text("from app import cancel\n\n\ndef use():\n    return cancel(1)\n",
                                      encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "change signature")
    head = git(repo, "rev-parse", "HEAD")
    return repo, base, head
